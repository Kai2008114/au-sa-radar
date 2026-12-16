"""Load Data.SA layers into au_xlink.db: sa_lga_stats, sa_epa_extra, sa_mines. Safe to re-run.
Usage: python etl/au_data_sa.py
Reads DATA_SA_DIR (default work/data_sa). Licensee names that do not look like an organisation are not stored."""
import json, re, sqlite3, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.environ.get("DATA_SA_DIR", os.path.join(ROOT, "work", "data_sa"))
DB = os.environ.get("AU_XLINK_DB", os.path.join(ROOT, "work", "au_xlink.db"))
ENT = re.compile(r"\b(pty|ltd|limited|council|corporation|corp|inc|incorporated|authority|department|university|trust|board|government|commission|co-?op|cooperative|partnership|holdings|group|services|company|industries|council|minister|sa water|district|city of|club|association|school|college|hospital|nominees|energy|mining|resources|quarr)", re.I)
def norm(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    s = re.sub(r"\b(pty|ltd|limited|proprietary|the|trading|as|trustee|for|inc|co|company)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()
lga = json.load(open(f"{D}/lga/LGA_GDA2020.geojson", encoding="utf-8"))["features"]
polys = []  # (name, bbox, rings)
for f in lga:
    g = f["geometry"]; ps = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    for p in ps:
        xs = [x for x, y in p[0]]; ys = [y for x, y in p[0]]
        polys.append((f["properties"]["lga"], (min(xs), min(ys), max(xs), max(ys)), p))
def inring(x, y, r):
    c = False; j = len(r) - 1
    for i in range(len(r)):
        xi, yi = r[i][:2]; xj, yj = r[j][:2]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: c = not c
        j = i
    return c
def find_lga(x, y):
    for n, b, p in polys:
        if b[0] <= x <= b[2] and b[1] <= y <= b[3] and inring(x, y, p[0]) and not any(inring(x, y, h) for h in p[1:]): return n
def centroid(g):
    pts = g["coordinates"]
    while isinstance(pts[0], list) and isinstance(pts[0][0], list): pts = [p for s in pts for p in s]
    if isinstance(pts[0], (int, float)): return pts[0], pts[1]
    return sum(p[0] for p in pts)/len(pts), sum(p[1] for p in pts)/len(pts)
c = sqlite3.connect(DB)
c.executescript("""
drop table if exists sa_lga_stats; drop table if exists sa_epa_extra; drop table if exists sa_mines;
create table sa_lga_stats(lga TEXT PRIMARY KEY, lga_abbr TEXT, lga_type TEXT, epa_licences INT, epa_entities INT, mines INT, au_sa_epa_hits INT, source TEXT, license TEXT);
create table sa_epa_extra(epa_licence INT, activity TEXT, licensee_name TEXT, licensee_norm TEXT, is_entity INT, lga TEXT, lon REAL, lat REAL, source TEXT, license TEXT);
create table sa_mines(site_no INT PRIMARY KEY, project_name TEXT, project_status TEXT, project_type TEXT, development_status TEXT, commodities TEXT, operating_company TEXT, company_norm TEXT, asx_code TEXT, lga TEXT, lon REAL, lat REAL, source TEXT, license TEXT);
""")
SRC_EPA = "data.sa.gov.au/dataset/https-www-waterconnect-sa-gov-au-content-downloads-dewnr-topo-epa-activities-sag-shp-zip (EPA SA)"
SRC_MIN = "data.sa.gov.au/dataset/south-australian-major-mines-quarries (SARIG, DEM SA)"
LIC = "CC-BY 4.0 (CKAN cc-by)"
n_ent = n_priv = 0; rows = []
for f in json.load(open(f"{D}/epa_act.geojson", encoding="utf-8"))["features"]:
    p = f["properties"]; g = f.get("geometry")
    if not g: continue
    x, y = centroid(g); nm = p.get("LICENCE_NAME") or ""
    ent = 1 if ENT.search(nm) else 0
    if not ent: nm = ""; n_priv += 1   # likely a natural person or sole trader: name not stored
    rows.append((p.get("EPALICENCE"), p.get("ACTIVITY"), nm, norm(nm), ent, find_lga(x, y), x, y, SRC_EPA, LIC))
c.executemany("insert into sa_epa_extra values(?,?,?,?,?,?,?,?,?,?)", rows)
mr = []
for fn in ("major_mines___minerals", "major_quarries___extractives", "developing_projects___minerals"):
    for f in json.load(open(f"{D}/mines_{fn}.json", encoding="utf-8"))["features"]:
        p = f["properties"]; x, y = p["longitude"], p["latitude"]
        mr.append((p["site_no"], p["project_name"], p["project_status"], p["project_type"], p["development_status"], p["commodities"],
                   p["operating_company"], norm(p["operating_company"]), p.get("asx_code"), find_lga(x, y), x, y, SRC_MIN, LIC))
c.executemany("insert or replace into sa_mines values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", mr)
# Council area summary table
EXTRA = os.environ.get("SA_EPA_JSONL")  # optional second EPA list, one JSON object per line with company_name
epa_names = {norm(json.loads(l).get("company_name")) for l in open(EXTRA, encoding="utf-8")} if EXTRA else set()
epa_names.discard("")
for f in lga:
    p = f["properties"]; n = p["lga"]
    e = c.execute("select count(*),count(distinct licensee_norm) from sa_epa_extra where lga=? and is_entity=1", (n,)).fetchone()
    hits = len({r[0] for r in c.execute("select licensee_norm from sa_epa_extra where lga=? and is_entity=1", (n,))} & epa_names)
    c.execute("insert or replace into sa_lga_stats values(?,?,?,?,?,?,?,?,?)", (n, p["abbname"], p["lgatype"], e[0], e[1],
        c.execute("select count(*) from sa_mines where lga=?", (n,)).fetchone()[0], hits,
        "data.sa.gov.au/dataset/local-government-areas (DIT SA) + derived counts", "CC-BY 3.0 AU (LGA boundaries)"))
c.executescript("create index i_sx_lga on sa_epa_extra(lga); create index i_sx_nm on sa_epa_extra(licensee_norm); create index i_sx_lic on sa_epa_extra(epa_licence);"
 "create index i_sm_lga on sa_mines(lga); create index i_sm_nm on sa_mines(company_norm); create index i_sl_nm on sa_lga_stats(lga);")
c.commit()
print("lga", c.execute("select count(*) from sa_lga_stats").fetchone()[0], "epa", len(rows), "entity", len(rows)-n_priv, "private_blanked", n_priv, "mines", len(mr))
