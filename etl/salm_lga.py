"""JSA/DEWR SALM（smoothed LGA）最新一季對齊 74 個 SA LGA。用法：python -I salm_lga.py"""
import json, os, re
import openpyxl
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work")
XLSX = os.environ.get("SALM_XLSX", os.path.join(WORK, "jsa", "salm_smoothed_lga_asgs2025_jun2026.xlsx"))
LGA = os.path.join(os.environ.get("DATA_SA_DIR", os.path.join(WORK, "data_sa")), "lga", "LGA_GDA2020.geojson")
OUT = os.path.join(os.environ.get("LAND_LABOUR_DIR", os.path.join(WORK, "analysis")), "sa_lga_salm.csv")
SHEETS = {"unemployment_rate_pct": "Smoothed LGA unemployment rates", "unemployed": "Smoothed LGA unemployment",
          "labour_force": "Smoothed LGA labour force"}


def key(name):
    s = re.sub(r"\(.*?\)", " ", name.upper()).replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9]+", " ", s).strip()
    s = re.sub(r"^(THE )", "", s)
    return s.replace(" AND ", " ")


# 邊界檔 abbname → SALM 名稱（只列拼法不同者）
# SOUTHERN LIMESTONE COAST↔Grant 為消去法推定（兩邊唯一剩下的 council），引用前可再核
ALIAS = {"APY": "Anangu Pitjantjatjara Yankunytjatjara", "MT": "Maralinga Tjarutja",
         "LOWER EYRE PENINSULA": "Lower Eyre", "SOUTHERN LIMESTONE COAST": "Grant"}


def build():
    wb = openpyxl.load_workbook(XLSX, read_only=True, data_only=True)
    data, quarter = {}, None
    for col, sheet in SHEETS.items():
        rows = wb[sheet].iter_rows(min_row=4, values_only=True)
        head = next(rows)
        last = max(i for i, v in enumerate(head) if v is not None)
        quarter = head[last].strftime("%Y-%m")
        for r in rows:
            if r[0] and str(r[1]).startswith("4"):
                d = data.setdefault(int(r[1]), {"salm_name": r[0]})
                d[col] = None if r[last] in ("-", None) else float(r[last])
    by_key = {key(d["salm_name"]): (code, d) for code, d in data.items()}
    with open(LGA, encoding="utf-8") as f:
        lgas = [ft["properties"] for ft in json.load(f)["features"]]
    out, used = [], set()
    for p in lgas:
        k = key(ALIAS.get(p["abbname"], p["abbname"]))
        code, d = by_key.get(k, (None, {}))
        if code:
            assert code not in used, p["lga"]
            used.add(code)
        out.append(dict(lga=p["lga"], abbname=p["abbname"], lga_code_2025=code, quarter=quarter,
                        salm_name=d.get("salm_name"), **{c: d.get(c) for c in SHEETS}))
    df = pd.DataFrame(out)
    df["lga_code_2025"] = df.lga_code_2025.astype("Int64")
    return df, sorted(d["salm_name"] for c, d in data.items() if c not in used), len(data)


if __name__ == "__main__":
    df, unused, n = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df.to_csv(OUT, index=False, encoding="utf-8")
    m = df.dropna(subset=["lga_code_2025"])
    print("quarter", df.quarter.iat[0], "salm_sa_rows", n, "matched", len(m))
    print("unmatched boundary:", df[df.lga_code_2025.isna()].abbname.tolist())
    print("unmatched salm:", unused)
