"""ABS 2025 ERP, Census 2021 G54 industry shares, and a population-weighted postcode to council area concordance.
Usage: python scripts/pop_industry.py  (needs shapely; run after etl/salm_lga.py)
Inputs: the three ABS files in ABS_DIR (default work/abs/) and sa_lga_salm.csv in LAND_LABOUR_DIR.
Output: data/sa_lga_pop_industry.csv, data/sa_poa_lga.csv (read by build.py)"""
import collections, csv, io, os, sqlite3, tempfile, zipfile
from shapely import wkb
from shapely.strtree import STRtree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ABS = os.environ.get("ABS_DIR", os.path.join(ROOT, "work", "abs"))
EXTRA = os.environ.get("LAND_LABOUR_DIR", os.path.join(ROOT, "work", "analysis"))
OUT = os.path.join(ROOT, "data")
IND = dict(mining="P_Mining_Tot", manufacturing="P_Manufact_Tot", construction="P_Constru_Tot",
           transport_warehousing="P_Trans_post_wrehsg_Tot")


def save(name, header, rows):
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header); w.writerows(rows)


def industry():
    with open(os.path.join(EXTRA, "sa_lga_salm.csv"), encoding="utf-8", newline="") as f:
        lgas = [(r["lga"], r["lga_code_2025"]) for r in csv.DictReader(f)]
    with open(os.path.join(ABS, "ABS_ANNUAL_ERP_LGA2025.csv"), encoding="utf-8-sig", newline="") as f:
        erp = {r["LGA_2025"]: int(r["OBS_VALUE"]) for r in csv.DictReader(f)
               if r["LGA_2025"].startswith("4") and r["TIME_PERIOD"] == "2025" and r["SEX_ABS"] == "3" and r["AGE"] == "TOT"}
    assert sum(v for k, v in erp.items() if k != "4") == erp["4"]  # code "4" is the state total
    g54 = collections.defaultdict(dict)
    with zipfile.ZipFile(os.path.join(ABS, "datapacks_2021_GCP_LGA_for_SA_short-header.zip")) as z:
        for n in z.namelist():
            if "G54" in n:
                for r in csv.DictReader(io.TextIOWrapper(z.open(n), "utf-8-sig")):
                    g54[r.pop("LGA_CODE_2021")[3:]].update(r)
    rows = []
    for name, code in lgas:
        c = g54.get(code) if code else None
        tot = int(c["P_Tot_Tot"]) if c else 0
        rows.append([name, code, erp.get(code, "") if code else "", tot or ""] +
                    [round(100 * int(c[v]) / tot, 1) if tot else "" for v in IND.values()])
    save("sa_lga_pop_industry.csv", ["lga", "lga_code", "erp_2025", "employed_2021"] + [k + "_pct" for k in IND], rows)


def concordance(tmp):
    with zipfile.ZipFile(os.path.join(ABS, "Geopackage_2021_G01_SA_GDA2020.zip")) as z:
        member = next(n for n in z.namelist() if n.endswith(".gpkg"))
        path = z.extract(member, tmp)
    db = sqlite3.connect(path)

    def layer(table, col):
        for code, blob, pop in db.execute('select %s,geom,Tot_P_P from "%s"' % (col, table)):
            if blob:  # GeoPackage geometry: 8-byte header, optional envelope, then WKB
                env = (0, 32, 48, 48, 64)[(blob[3] >> 1) & 7]
                yield code, wkb.loads(blob[8 + env:]), pop

    def locator(table, col):
        codes, geoms = zip(*[(c, g) for c, g, _ in layer(table, col)])
        tree = STRtree(geoms)
        return lambda pt: next((codes[i] for i in tree.query(pt, predicate="intersects")), None)

    poa_of, lga_of = locator("G01_POA_2021_SA", "POA_CODE_2021"), locator("G01_LGA_2021_SA", "LGA_CODE_2021")
    pair = collections.Counter()
    for _, g, pop in layer("G01_SA1_2021_SA", "SA1_CODE_2021"):
        pt = g.representative_point()
        p, l = poa_of(pt), lga_of(pt)
        if p and l and pop:
            pair[p[3:], l[3:]] += pop
    db.close()
    tot = collections.Counter()
    for (p, _), n in pair.items():
        tot[p] += n
    save("sa_poa_lga.csv", ["postcode", "lga_code", "share"],
         [(p, l, round(n / tot[p], 6)) for (p, l), n in sorted(pair.items())])


if __name__ == "__main__":
    industry()
    with tempfile.TemporaryDirectory() as tmp:
        concordance(tmp)
