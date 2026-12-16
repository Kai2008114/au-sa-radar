import csv, io, json, os, re, sqlite3, sys, unittest

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "scripts"))
import build as B

FILES = [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(R, "site")) for f in fs]
FILES += [os.path.join(R, "data", "summary_metrics.json")]
TEXT = {f: open(f, encoding="utf-8").read() for f in FILES}
D = json.loads(TEXT[os.path.join(R, "site", "data", "public.json")])
M = {k: v["value"] for k, v in D["metrics"].items()}


class Privacy(unittest.TestCase):
    def test_no_registry_numbers(self):
        for f, t in TEXT.items():
            self.assertEqual(re.findall(r"(?<!\d)(?:\d[ ]?){8}\d(?:(?:[ ]?\d){2})?(?![ ]?\d)", t), [], f)

    def test_no_company_suffix(self):
        for f, t in TEXT.items():
            self.assertIsNone(re.search(r"\b(pty|ltd|limited)\b", t, re.I), f)

    @unittest.skipUnless(os.path.exists(B.DB_PATH) and os.path.exists(B.NPI_CSV), "needs the locally built database and NPI file")
    def test_no_source_names(self):
        names = set()
        au = B.ro(B.DB_PATH)
        for sql in ("select licensee_name from sa_epa_extra", "select operating_company from sa_mines",
                    "select project_name from sa_mines", "select supplier_name from austender_awards"):
            names |= {r[0].lower().strip() for r in au.execute(sql) if r[0]}
        with open(B.NPI_CSV, encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f):
                names |= {r["registered_business_name"].lower().strip(), r["facility_name"].lower().strip()}
        areas = " | ".join(r["lga"].lower() for r in D["lgas"])
        names = {n for n in names if len(n) >= 12 and " " in n and n not in areas}
        blob = "\n".join(TEXT.values()).lower()
        # generic phrases that are also registered names, and the two publishers/recipients we cite
        allow = {"department of finance", "open contracting partnership", "local government",
                 "department of employment and workplace relations", "australian bureau of statistics"}
        hits = sorted(n for n in names - allow if re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(n), blob))
        self.assertEqual(hits, [])

    def test_cell_zero_vs_suppressed(self):
        self.assertEqual([B.cell(n) for n in (0, 1, 4, 5, 12)], [0, "<5", "<5", 5, 12])
        for r in D["lgas"]:
            if r["licensee_organisations"] == 0:
                self.assertEqual(r["matched_suppliers"], 0, r["lga"])
                self.assertIsNone(r["matched_pct"])
        self.assertTrue(any(r["matched_suppliers"] == 0 for r in D["lgas"]))

    def test_scope_sentence_matches_metrics(self):
        t = TEXT[os.path.join(R, "site", "index.html")]
        s = "{:,} licences covering {:,} licensed activities; {:,} distinct organisations".format(
            M["epa_licences"], M["epa_activity_rows"], M["epa_organisations"])
        self.assertEqual(t.count(s), 2)

    def test_small_cells(self):
        for r in D["lgas"] + D["activities"]:
            m = r["matched_suppliers"]
            self.assertTrue(m == 0 or m == "<5" and r["matched_pct"] is None or isinstance(m, int) and m >= 5)
        for r in D["lgas"]:
            if r["npi_facilities_2014_15"] < 3:
                self.assertIsNone(r["npi_pm10_air_t"]); self.assertIsNone(r["npi_nox_air_t"])


class Totals(unittest.TestCase):
    def test_lga_sums(self):
        s = lambda k: sum(r[k] for r in D["lgas"])
        self.assertEqual(len(D["lgas"]), M["lga_count"])
        self.assertEqual(s("mine_sites"), M["mine_sites"])
        self.assertEqual(s("mines_operating"), M["mines_operating"])
        self.assertEqual(s("development_projects"), M["development_projects"])
        self.assertEqual(s("npi_facilities_2014_15"), M["npi_facilities_located"])
        self.assertGreaterEqual(s("epa_licences"), M["epa_licences_located"])

    def test_segment_and_filter_sums(self):
        self.assertEqual(sum(r["contracts"] for r in D["segments"]), M["sa_contracts"])
        self.assertAlmostEqual(sum(r["value_aud_m"] for r in D["segments"]), M["sa_value_aud_m"], delta=0.05 * len(D["segments"]))
        self.assertEqual(M["epa_rows_organisation"] + M["epa_rows_name_withheld"], M["epa_activity_rows"])

    def test_bounds_and_csv(self):
        for k, m in D["metrics"].items():
            if isinstance(m["value"], int) and not k.endswith("_pct"):
                self.assertLessEqual(m["value"], m["denominator"], k)
        rows = list(csv.DictReader(io.StringIO(TEXT[os.path.join(R, "site", "data", "sa_lga_benchmark.csv")])))
        self.assertEqual([r["lga"] for r in rows], [r["lga"] for r in D["lgas"]])
        self.assertEqual(sum(int(r["mine_sites"]) for r in rows), M["mine_sites"])

    def test_land_and_labour(self):
        for r in D["lgas"]:
            keys = ("land_total_ha", "land_developed_ha", "land_vacant_ha", "land_agricultural_ha")
            if not r["land_surveyed_2018"]:
                self.assertEqual([r[k] for k in keys + ("land_vacant_pct",)], [None] * 5, r["lga"])
                continue
            self.assertAlmostEqual(sum(r[k] for k in keys[1:]), r["land_total_ha"], delta=0.2)
            self.assertTrue(0 <= r["land_vacant_pct"] <= 100, r["lga"])
        s = sum(r["land_total_ha"] or 0 for r in D["lgas"])
        self.assertAlmostEqual(s, M["land_total_ha"], delta=5)
        self.assertEqual(sum(r["labour_force_jun2026"] is None for r in D["lgas"]), 4)

    def test_population_rates(self):
        rows = [r for r in D["lgas"] if r["erp_2025"]]
        self.assertEqual(len(rows), M["erp_lgas"])
        self.assertEqual(len(rows), 70)
        self.assertEqual(sum(r["erp_2025"] for r in rows), M["erp_residents"])
        for r in D["lgas"]:
            n, rate = r["austender_notices_est"], r["austender_notices_per_10k_residents"]
            if not r["erp_2025"]:
                self.assertEqual([r["epa_licences_per_10k_residents"], n, rate], [None] * 3, r["lga"])
                continue
            self.assertAlmostEqual(r["epa_licences_per_10k_residents"], 1e4 * r["epa_licences"] / r["erp_2025"], delta=0.051)
            if isinstance(n, int) and n:
                self.assertAlmostEqual(rate, 1e4 * n / r["erp_2025"], delta=1e4 * 0.5 / r["erp_2025"] + 0.051, msg=r["lga"])
            else:
                self.assertTrue(n in (0, "<5"), r["lga"])
                self.assertIsNone(rate, r["lga"])
        self.assertLessEqual(M["sa_contracts_allocated"], M["sa_contracts"])
        self.assertGreater(M["sa_contracts_allocated"], 0.95 * M["sa_contracts"])

    def test_concordance_shares(self):
        tot = {}
        with open(os.path.join(R, "data", "sa_poa_lga.csv"), encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                tot[r["postcode"]] = tot.get(r["postcode"], 0) + float(r["share"])
        for k, v in tot.items():
            self.assertAlmostEqual(v, 1, delta=0.001, msg=k)


if __name__ == "__main__":
    unittest.main()
