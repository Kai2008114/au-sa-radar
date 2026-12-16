"""Build public aggregate files from au_xlink.db (opened read-only).
Usage: python scripts/build.py
Inputs: AU_XLINK_DB, DATA_SA_DIR, NPI_CSV (defaults under work/ and raw/, see README). CROSSWALK_DB is optional.
Also reads LAND_LABOUR_DIR: the two tables written by etl/industrial_land_lga.py and etl/salm_lga.py.
Output: site/data/{public.json,sa_lga_benchmark.csv}, data/summary_metrics.json
No organisation or person names, registry numbers or coordinates are written anywhere."""
import csv, json, math, os, re, sqlite3, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work")
DB_PATH = os.environ.get("AU_XLINK_DB", os.path.join(WORK, "au_xlink.db"))
SRC = os.environ.get("DATA_SA_DIR", os.path.join(WORK, "data_sa"))
NPI_CSV = os.environ.get("NPI_CSV", os.path.join(ROOT, "raw", "npi_2014_15.csv"))
CROSSWALK_DB = os.environ.get("CROSSWALK_DB")  # optional entity-resolution table, not part of this repository
EXTRA = os.environ.get("LAND_LABOUR_DIR", os.path.join(WORK, "analysis"))
MIN_CELL = 5       # procurement-match counts below this are suppressed
MIN_NPI_FAC = 3    # emission totals shown only where at least this many facilities report

SEGMENTS = dict(line.split(" ", 1) for line in """10 Live plants and animals
11 Mineral, textile and inedible plant materials
12 Chemicals
13 Resins, rubber and elastomers
14 Paper materials and products
15 Fuels and lubricants
20 Mining and well drilling machinery
21 Farming and forestry machinery
22 Building and construction machinery
23 Industrial manufacturing machinery
24 Material handling and storage equipment
25 Vehicles and components
26 Power generation and distribution machinery
27 Tools and general machinery
30 Structures and building materials
31 Manufacturing components and supplies
32 Electronic components
39 Electrical systems and lighting
40 Distribution and conditioning systems
41 Laboratory and testing equipment
42 Medical equipment and supplies
43 IT, broadcasting and telecommunications
44 Office equipment and supplies
45 Printing, photographic and audio-visual equipment
46 Defence, law enforcement and safety equipment
47 Cleaning equipment and supplies
48 Service industry machinery
49 Sports and recreation equipment
50 Food and beverage products
51 Drugs and pharmaceuticals
52 Domestic appliances and electronics
53 Apparel, luggage and personal care
54 Timepieces and jewellery
55 Published products
56 Furniture and furnishings
60 Educational and musical supplies
70 Farming, forestry and wildlife services
71 Mining, oil and gas services
72 Building construction and maintenance services
73 Industrial production and manufacturing services
76 Industrial cleaning services
77 Environmental services
78 Transport, storage and mail services
80 Management and business professional services
81 Engineering, research and technology services
82 Editorial, design and graphic services
83 Public utilities and public sector services
84 Financial and insurance services
85 Healthcare services
86 Education and training services
90 Travel, food, lodging and entertainment services
91 Personal and domestic services
92 Defence, public order and security services
93 Politics and civic affairs services
94 Organisations and clubs
95 Land, buildings and structures""".split("\n"))


def ro(path):
    return sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)


def norm(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    s = re.sub(r"\b(pty|ltd|limited|proprietary|the|trading|as|trustee|for|inc|co|company)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def inring(x, y, r):
    c, j = False, len(r) - 1
    for i in range(len(r)):
        xi, yi = r[i][:2]; xj, yj = r[j][:2]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def ring_km2(r):
    """Spherical polygon ring area (km2)."""
    t = 0.0
    for (x1, y1, *_), (x2, y2, *_) in zip(r, r[1:] + r[:1]):
        t += math.radians(x2 - x1) * (2 + math.sin(math.radians(y1)) + math.sin(math.radians(y2)))
    return abs(t) * 6371.0088 ** 2 / 2


def load_lga():
    polys, area = [], collections.defaultdict(float)
    with open(os.path.join(SRC, "lga", "LGA_GDA2020.geojson"), encoding="utf-8") as f:
        for ft in json.load(f)["features"]:
            g, n = ft["geometry"], ft["properties"]["lga"]
            for p in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
                xs, ys = [c[0] for c in p[0]], [c[1] for c in p[0]]
                polys.append((n, (min(xs), min(ys), max(xs), max(ys)), p))
                area[n] += ring_km2(p[0]) - sum(ring_km2(h) for h in p[1:])
    return polys, area


def find_lga(polys, x, y):
    for n, b, p in polys:
        if b[0] <= x <= b[2] and b[1] <= y <= b[3] and inring(x, y, p[0]) and not any(inring(x, y, h) for h in p[1:]):
            return n


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def cell(n):
    return n if n == 0 or n >= MIN_CELL else "<%d" % MIN_CELL


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def build():
    db = ro(DB_PATH)
    q = lambda s, *p: db.execute(s, p).fetchall()
    polys, area = load_lga()

    # ---- AusTender
    aw = q("select supplier_abn,supplier_name,supplier_state,amount_aud,unspsc,method,published from austender_awards")
    n_aw = len(aw)
    window = (min(a[6] for a in aw)[:10], max(a[6] for a in aw)[:10])
    suppressed = sum(1 for a in aw if a[1] is None)
    all_abn = {a[0] for a in aw if a[0]}
    sa = [a for a in aw if a[2] == "SA"]
    sa_abn = {a[0] for a in sa if a[0]}
    total_aud = sum(a[3] or 0 for a in aw)
    sa_aud = sum(a[3] or 0 for a in sa)
    supplier_names = {norm(a[1]) for a in aw if a[1]} - {""}
    sa_supplier_names = {norm(a[1]) for a in sa if a[1]} - {""}

    seg = collections.defaultdict(lambda: [0, 0.0, set()])
    for a in sa:
        code = (a[4] or "")[:2]
        s = seg[code if code in SEGMENTS else "??"]
        s[0] += 1; s[1] += a[3] or 0; s[2].add(a[0] or "")
    segments, other = [], [0, 0.0, 0]
    for code, (c, amt, sup) in seg.items():
        k = len(sup - {""})
        if code == "??" or k < MIN_CELL:
            other[0] += c; other[1] += amt; other[2] += 1
        else:
            segments.append(dict(segment=SEGMENTS[code], contracts=c, value_aud_m=round(amt / 1e6, 1), suppliers=k))
    segments.sort(key=lambda r: -r["contracts"])
    if other[0]:
        segments.append(dict(segment="All other segments (fewer than %d suppliers each)" % MIN_CELL,
                             contracts=other[0], value_aud_m=round(other[1] / 1e6, 1), suppliers=None))

    # ---- deterministic registry resolution (ABN exact match)
    def present(table, col, keys):
        keys, hit = list(keys), set()
        for i in range(0, len(keys), 500):
            part = keys[i:i + 500]
            hit |= {r[0] for r in q("select %s from %s where %s in (%s)" % (col, table, col, ",".join("?" * len(part))), *part)}
        return hit
    sa_abr = present("abr_entities", "abn", sa_abn)
    sa_asic = present("asic_companies", "acn", {x[2:] for x in sa_abn})
    sa_asic_abn = {x for x in sa_abn if x[2:] in sa_asic}

    # ---- EPA
    epa = q("select epa_licence,activity,licensee_norm,is_entity,lga from sa_epa_extra")
    licences = {e[0] for e in epa}
    ent_rows = [e for e in epa if e[3]]
    ent_names = {e[2] for e in ent_rows if e[2]}
    matched = ent_names & supplier_names

    by_act = collections.defaultdict(lambda: [set(), set()])
    by_lga_lic, by_lga_names = collections.defaultdict(set), collections.defaultdict(set)
    by_lga_act = collections.Counter(e[4] for e in epa if e[4])
    for lic, act, name, is_ent, lga in epa:
        act = "Hydrocarbon and Chemical" if act == "Hydrocarbon and Chemica" else (act or "Not stated")
        by_act[act][0].add(lic)
        if is_ent and name:
            by_act[act][1].add(name)
        if lga:
            by_lga_lic[lga].add(lic)
            if is_ent and name:
                by_lga_names[lga].add(name)
    activities = []
    for act, (lic, names) in sorted(by_act.items(), key=lambda kv: -len(kv[1][0])):
        m = len(names & supplier_names)
        activities.append(dict(activity=act, licences=len(lic), licensee_organisations=len(names),
                               matched_suppliers=cell(m), matched_pct=pct(m, len(names)) if names and cell(m) == m else None))

    # ---- mines
    mines = collections.defaultdict(lambda: collections.Counter())
    for lga, status, dev in q("select lga,project_status,development_status from sa_mines"):
        mines[lga]["all"] += 1
        if status == "Mining Projects":
            mines[lga]["projects"] += 1
        if dev == "Operating":
            mines[lga]["operating"] += 1
    n_mines = q("select count(*) from sa_mines")[0][0]
    n_projects = q("select count(*) from sa_mines where project_status='Mining Projects'")[0][0]
    n_operating = q("select count(*) from sa_mines where development_status='Operating'")[0][0]

    # ---- NPI 2014/15 (SA subset). Business and facility names are never read into outputs.
    fac, npi_rows, npi_year = {}, 0, set()
    with open(NPI_CSV, encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            npi_rows += 1
            npi_year.add(r["report_year"])
            d = fac.setdefault(r["facility_id"], dict(x=num(r["longitude"]), y=num(r["latitude"]), pm10=0.0, nox=0.0))
            sub = r["substance_name"].lower()
            if sub.endswith("(pm10)"):
                d["pm10"] += num(r["air_total_emission_kg"])
            elif sub.startswith("oxides of nitrogen"):
                d["nox"] += num(r["air_total_emission_kg"])
    npi_lga = collections.defaultdict(lambda: [0, 0.0, 0.0])
    npi_located = 0
    for d in fac.values():
        n = find_lga(polys, d["x"], d["y"])
        if n:
            npi_located += 1
            s = npi_lga[n]; s[0] += 1; s[1] += d["pm10"]; s[2] += d["nox"]

    # ---- industrial land (2018) and labour (SALM)
    def table_by_lga(name):
        with open(os.path.join(EXTRA, name), encoding="utf-8", newline="") as f:
            return {r["lga"]: r for r in csv.DictReader(f)}
    land, salm = table_by_lga("sa_lga_industrial_land.csv"), table_by_lga("sa_lga_salm.csv")
    quarter = {r["quarter"] for r in salm.values()}
    assert quarter == {"2026-06"}, quarter  # 換季時一併改頁面與 methodology 的日期字樣

    # ---- 2025 population (ABS ERP) and supplier postcode -> council area (population weighted)
    def read_data(name):
        with open(os.path.join(ROOT, "data", name), encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    pop = {r["lga"]: r for r in read_data("sa_lga_pop_industry.csv")}
    code_lga = {r["lga_code"]: n for n, r in pop.items() if r["lga_code"]}
    poa = collections.defaultdict(list)
    for r in read_data("sa_poa_lga.csv"):
        poa[r["postcode"]].append((r["lga_code"], float(r["share"])))
    notices, allocated = collections.defaultdict(float), 0.0
    for (pc,) in q("select supplier_postcode from austender_awards where supplier_state='SA'"):
        for code, share in poa.get(pc, []):
            if code in code_lga:
                notices[code_lga[code]] += share
                allocated += share

    # ---- LGA table
    lgas = []
    for name, lgatype in q("select lga,lga_type from sa_lga_stats order by lga"):
        lic, orgs = len(by_lga_lic[name]), by_lga_names[name]
        m = len(orgs & supplier_names)
        nf, pm, nox = npi_lga[name]
        km2 = area[name]
        lgas.append(dict(
            lga=name, lga_type=lgatype or "UNINCORPORATED", area_km2=round(km2),
            epa_licences=lic, epa_activities=by_lga_act[name], epa_licences_per_1000km2=round(1000 * lic / km2, 2),
            licensee_organisations=len(orgs), matched_suppliers=cell(m),
            matched_pct=pct(m, len(orgs)) if orgs and cell(m) == m else None,
            mine_sites=mines[name]["all"], mines_operating=mines[name]["operating"], development_projects=mines[name]["projects"],
            npi_facilities_2014_15=nf,
            npi_pm10_air_t=round(pm / 1000, 1) if nf >= MIN_NPI_FAC else None,
            npi_nox_air_t=round(nox / 1000, 1) if nf >= MIN_NPI_FAC else None))
        erp = int(pop[name]["erp_2025"]) if pop[name]["erp_2025"] else None
        est = round(notices[name]) if erp else None
        est = None if est is None else cell(est)
        lgas[-1].update(
            erp_2025=erp, epa_licences_per_10k_residents=round(1e4 * lic / erp, 1) if erp else None,
            austender_notices_est=est,
            austender_notices_per_10k_residents=round(1e4 * notices[name] / erp, 1) if isinstance(est, int) and est else None)
        a, w = land[name], salm[name]
        total = float(a["total_ha"])
        surveyed = total > 0
        ha = lambda k: round(float(a[k]), 1) if surveyed else None  # 未調查不填 0
        lgas[-1].update(
            land_surveyed_2018=surveyed, land_total_ha=ha("total_ha"), land_developed_ha=ha("developed_ha"),
            land_vacant_ha=ha("vacant_ha"), land_agricultural_ha=ha("agricultural_other_ha"),
            land_vacant_pct=round(100 * float(a["vacant_ha"]) / total, 1) if surveyed else None,
            employment_zone_ha_2026=round(float(a["code_employment_zone_ha"]), 1),
            unemployment_rate_pct_jun2026=num(w["unemployment_rate_pct"]) if w["unemployment_rate_pct"] else None,
            labour_force_jun2026=int(float(w["labour_force"])) if w["labour_force"] else None)

    def mt(value, den, label):
        return dict(value=value, denominator=den, denominator_label=label)

    lic_in_lga = set().union(*by_lga_lic.values())
    metrics = {
        "lga_count": mt(len(lgas), len(lgas), "SA local government areas and unincorporated areas in the boundary file"),
        "lgas_with_licence": mt(sum(1 for r in lgas if r["epa_licences"]), len(lgas), "areas"),
        "epa_licences": mt(len(licences), len(licences), "distinct EPA SA licences"),
        "epa_licences_located": mt(len(lic_in_lga), len(licences), "distinct licences"),
        "epa_activity_rows": mt(len(epa), len(epa), "licensed activity records"),
        "epa_rows_organisation": mt(len(ent_rows), len(epa), "licensed activity records"),
        "epa_rows_name_withheld": mt(len(epa) - len(ent_rows), len(epa), "licensed activity records"),
        "epa_organisations": mt(len(ent_names), len(ent_names), "distinct organisation licensee names"),
        "epa_orgs_matched_any_supplier": mt(len(matched), len(ent_names), "distinct organisation licensee names"),
        "epa_orgs_matched_sa_supplier": mt(len(ent_names & sa_supplier_names), len(ent_names), "distinct organisation licensee names"),
        "mine_sites": mt(n_mines, n_mines, "mine, quarry and project sites"),
        "mines_operating": mt(n_operating, n_mines, "sites"),
        "development_projects": mt(n_projects, n_mines, "sites"),
        "austender_contracts": mt(n_aw, n_aw, "contract notices published in the window"),
        "austender_window": mt("%s to %s" % window, n_aw, "contract notices"),
        "austender_value_aud_b": mt(round(total_aud / 1e9, 2), n_aw, "contract notices"),
        "austender_name_withheld": mt(suppressed, n_aw, "contract notices"),
        "sa_contracts": mt(len(sa), n_aw, "contract notices"),
        "sa_contracts_pct": mt(pct(len(sa), n_aw), n_aw, "contract notices"),
        "sa_value_aud_m": mt(round(sa_aud / 1e6, 1), round(total_aud / 1e6, 1), "AUD million, all notices"),
        "sa_suppliers": mt(len(sa_abn), len(all_abn), "distinct supplier registry identifiers, all states"),
        "sa_suppliers_in_abr": mt(len(sa_abr), len(sa_abn), "distinct SA supplier identifiers"),
        "sa_suppliers_in_abr_pct": mt(pct(len(sa_abr), len(sa_abn)), len(sa_abn), "distinct SA supplier identifiers"),
        "sa_suppliers_in_asic": mt(len(sa_asic_abn), len(sa_abn), "distinct SA supplier identifiers"),
        "sa_suppliers_in_asic_pct": mt(pct(len(sa_asic_abn), len(sa_abn)), len(sa_abn), "distinct SA supplier identifiers"),
        "npi_rows": mt(npi_rows, npi_rows, "facility-substance rows, 2014/15"),
        "npi_facilities": mt(len(fac), len(fac), "reporting facilities, 2014/15"),
        "npi_facilities_located": mt(npi_located, len(fac), "reporting facilities"),
    }
    assert npi_year == {"2014/2015"}, npi_year
    if CROSSWALK_DB:
        rows = ro(CROSSWALK_DB).execute("select source_key from crosswalk_links where source_system='au_xlink.austender_supplier' and match_method='exact_id'")
        metrics["crosswalk_supplier_links"] = mt(len({r[0] for r in rows} & all_abn), len(all_abn), "distinct supplier identifiers, all states")
    surveyed = [r for r in lgas if r["land_surveyed_2018"]]
    tot = lambda k: round(sum(float(r[k]) for r in land.values()))
    metrics.update(
        land_lgas_surveyed=mt(len(surveyed), len(lgas), "areas"),
        land_total_ha=mt(tot("total_ha"), tot("total_ha"), "hectares of surveyed land inside the areas"),
        land_vacant_ha=mt(tot("vacant_ha"), tot("total_ha"), "hectares of surveyed land"),
        land_developed_ha=mt(tot("developed_ha"), tot("total_ha"), "hectares of surveyed land"),
        salm_lgas=mt(sum(r["labour_force_jun2026"] is not None for r in lgas), len(lgas), "areas"))

    with_erp = [r for r in lgas if r["erp_2025"]]
    residents = sum(r["erp_2025"] for r in with_erp)
    metrics.update(
        erp_lgas=mt(len(with_erp), len(lgas), "areas"),
        erp_residents=mt(residents, residents, "estimated residents, 2025, in areas with their own figure"),
        sa_contracts_allocated=mt(round(allocated), len(sa), "contract notices to SA suppliers"))

    public = dict(metrics=metrics, lgas=lgas, activities=activities, segments=segments,
                  thresholds=dict(min_cell=MIN_CELL, min_npi_facilities=MIN_NPI_FAC))
    write(public)
    return public


def dump(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write(public):
    dump(os.path.join(ROOT, "site", "data", "public.json"), json.dumps(public, ensure_ascii=False, separators=(",", ":")))
    dump(os.path.join(ROOT, "data", "summary_metrics.json"), json.dumps(public["metrics"], indent=1))
    with open(os.path.join(ROOT, "site", "data", "sa_lga_benchmark.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(public["lgas"][0]))
        w.writeheader(); w.writerows(public["lgas"])

if __name__ == "__main__":
    print(json.dumps({k: (m["value"], m["denominator"]) for k, m in build()["metrics"].items()}, indent=1))
