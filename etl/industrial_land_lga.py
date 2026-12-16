"""Run from the repository: python etl/industrial_land_lga.py (needs shapely, pyproj, pandas).

Data.SA Industrial Land 2018 + P&D Code Zones × 74 SA LGA（與 au_data_sa.py 同一份 GDA2020 邊界）。
只讀輸入、只寫 LAND_LABOUR_DIR（預設 work/analysis/）。面積一律投影到 EPSG:9473（GDA2020 Australian Albers）。
"""
import csv, json, os, sqlite3
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import shape
from shapely.strtree import STRtree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work")
OUT = os.environ.get("LAND_LABOUR_DIR", os.path.join(WORK, "analysis"))
LGA = os.path.join(os.environ.get("DATA_SA_DIR", os.path.join(WORK, "data_sa")), "lga", "LGA_GDA2020.geojson")
IND = os.environ.get("INDUSTRIAL_LAND", os.path.join(WORK, "land", "IndustrialLand2018_GDA2020.geojson"))
ZON = os.environ.get("CODE_ZONES", os.path.join(WORK, "land", "PDCodeZones_GDA2020.geojson"))
BENCH = os.path.join(ROOT, "site", "data", "sa_lga_benchmark.csv")
LANDUSE = {"Occupied": "developed", "Vacant Land": "vacant", "Agricultural": "agricultural"}
# 現行 Code 分區中屬就業／產業用地者；Resource Extraction 另列
EMP_ZONES = {"Employment", "Strategic Employment", "Employment (Bulk Handling)", "Employment (Enterprise)", "Strategic Innovation"}

_T = Transformer.from_crs(7844, 9473, always_xy=True)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["features"]


def geom(feature):
    g = shapely.transform(shape(feature["geometry"]), _T.transform, interleaved=False)
    return g if g.is_valid else shapely.make_valid(g)


def build():
    lga = load(LGA)
    names = [f["properties"]["lga"] for f in lga]
    lgeom = [geom(f) for f in lga]
    tree = STRtree(lgeom)
    cols = ["developed_ha", "vacant_ha", "agricultural_other_ha",
            "ind_developed_ha", "ind_vacant_ha", "ind_agricultural_ha",
            "extractive_ha", "extractive_vacant_ha",
            "code_employment_zone_ha", "code_resource_extraction_ha",
            "vacant_in_code_employment_ha"]
    rows = {n: dict.fromkeys(cols, 0.0) for n in names}
    key = {"developed": "developed_ha", "vacant": "vacant_ha", "agricultural": "agricultural_other_ha"}

    zones = load(ZON)
    zg = {"emp": [], "res": []}
    for z in zones:
        nm = z["properties"]["name"]
        if nm in EMP_ZONES:
            zg["emp"].append(geom(z))
        elif nm == "Resource Extraction":
            zg["res"].append(geom(z))
    emp = shapely.union_all(zg["emp"])
    res = shapely.union_all(zg["res"])
    for name, g in zip(names, lgeom):
        rows[name]["code_employment_zone_ha"] = g.intersection(emp).area / 1e4
        rows[name]["code_resource_extraction_ha"] = g.intersection(res).area / 1e4

    check = dict(source_ha=0.0, assigned_ha=0.0, sites=0, sites_unassigned=0)
    site_geoms = []
    for f in load(IND):
        p, g = f["properties"], geom(f)
        site_geoms.append(g)
        lu = LANDUSE[p["landuse"]]  # 未知類別直接 KeyError
        check["source_ha"] += g.area / 1e4
        check["sites"] += 1
        hit = False
        for i in tree.query(g, predicate="intersects"):
            part = g.intersection(lgeom[i])
            ha = part.area / 1e4
            if ha <= 0:
                continue
            hit = True
            r = rows[names[i]]
            frac = part.area / g.area
            r[key[lu]] += ha
            check["assigned_ha"] += ha
            # 屬性面積（m²）＝地塊內位於工業分區的部分，依相交比例分攤
            ind = sum(p[k] or 0 for k in ("general", "light", "special", "home")) / 1e4 * frac
            r["ind_" + lu + "_ha"] += ind
            ext = (p["extractive"] or 0) / 1e4 * frac
            r["extractive_ha"] += ext
            if lu == "vacant":
                r["extractive_vacant_ha"] += ext
                r["vacant_in_code_employment_ha"] += part.intersection(emp).area / 1e4
        check["sites_unassigned"] += not hit
    check["site_union_ha"] = shapely.union_all(site_geoms).area / 1e4
    ut = shapely.union_all(lgeom).area
    check["lga_overlap_ha"] = (sum(g.area for g in lgeom) - ut) / 1e4

    df = pd.DataFrame.from_dict(rows, orient="index")
    df.index.name = "lga"
    df["total_ha"] = df[["developed_ha", "vacant_ha", "agricultural_other_ha"]].sum(axis=1)
    df["ind_total_ha"] = df[["ind_developed_ha", "ind_vacant_ha", "ind_agricultural_ha"]].sum(axis=1)
    # 分母為 0 的地區留空（未評估），不填 0
    df["vacancy_rate"] = df.vacant_ha / df.total_ha.where(df.total_ha > 0)
    df["ind_vacancy_rate"] = df.ind_vacant_ha / df.ind_total_ha.where(df.ind_total_ha > 0)
    return df, check


def compare(df):
    b = pd.read_csv(BENCH)
    b["matched_suppliers"] = pd.to_numeric(b.matched_suppliers, errors="coerce")  # "<5" → NaN
    b["suppliers_suppressed"] = b.matched_suppliers.isna()
    m = df.join(b.set_index("lga")[["epa_licences", "mine_sites", "matched_suppliers", "suppliers_suppressed", "area_km2"]], how="left")
    assert m.epa_licences.notna().all(), "LGA 名稱對不上 benchmark"
    m["stratum"] = "no industrial land surveyed"
    has = m.total_ha > 0
    med = m.loc[has, "total_ha"].median()
    m.loc[has & (m.total_ha < med), "stratum"] = "surveyed, below median area"
    m.loc[has & (m.total_ha >= med), "stratum"] = "surveyed, median area or more"
    strata = m.groupby("stratum").agg(lgas=("total_ha", "size"), total_ha=("total_ha", "sum"), vacant_ha=("vacant_ha", "sum"),
                                      epa_licences=("epa_licences", "sum"), mine_sites=("mine_sites", "sum"))
    s = m[has]
    corr = {f"{a}~{c}": round(float(s[a].rank().corr(s[c].rank())), 3)
            for a in ("total_ha", "developed_ha", "vacant_ha", "vacancy_rate")
            for c in ("epa_licences", "mine_sites")}
    return m, strata, dict(spearman_surveyed_lgas=corr, n=int(has.sum()))


def main():
    os.makedirs(OUT, exist_ok=True)
    df, check = build()
    m, strata, corr = compare(df)
    m.round(3).to_csv(os.path.join(OUT, "sa_lga_industrial_land.csv"), encoding="utf-8")
    strata.round(2).to_csv(os.path.join(OUT, "sa_lga_strata.csv"), encoding="utf-8")
    sums = {c: round(float(df[c].sum()), 2) for c in df.columns if c.endswith("_ha")}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(dict(check=check, totals=sums, correlation=corr, lgas=len(df),
                       lgas_with_surveyed_land=int((df.total_ha > 0).sum())), f, indent=1)
    print(open(os.path.join(OUT, "summary.json"), encoding="utf-8").read())
    print(strata.round(1).to_string())
    print(df[df.total_ha > 0].sort_values("vacant_ha", ascending=False).head(12)[
        ["total_ha", "developed_ha", "vacant_ha", "agricultural_other_ha", "vacancy_rate", "ind_vacant_ha", "ind_total_ha"]].round(2).to_string())


if __name__ == "__main__":
    main()
