"""Load Australian official open data into au_xlink.db.
Commands: init | austender <from> <to> (YYYY-MM-DD) | abr <zip...> | asic <zip|csv>
Natural persons are not stored: ABR individuals and sole traders (IND) are skipped, AusTender supplier names and
identifiers that do not look like an organisation are blanked, and contact points are never read.
Usage: python etl/au_xlink_build.py <command>
"""
import csv, io, json, os, re, sqlite3, sys, time, zipfile, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.environ.get("AU_XLINK_DB", os.path.join(ROOT, "work", "au_xlink.db"))
UA = "au-sa-radar/1.0 (public open data, low rate)"
ENTITY = re.compile(r"\b(pty|ltd|limited|inc|corp|corporation|trust|trustee|partnership|company|co|group|holdings?|services?|solutions?|engineering|australia|pte|llc|university|council|proprietary|pl|plc|gmbh|association|authority|department|commonwealth|state|government|institute|foundation|hospital|health|school|college|agency|office|commission|board|australian|industries|enterprises|technologies|systems|consulting|constructions?)\b", re.I)

SCHEMA = """
CREATE TABLE IF NOT EXISTS abr_entities(abn TEXT PRIMARY KEY, acn TEXT, name TEXT, entity_type TEXT, entity_type_text TEXT,
 status TEXT, state TEXT, postcode TEXT, gst_status TEXT, gst_from TEXT, abn_from TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS asic_companies(acn TEXT PRIMARY KEY, name TEXT, type TEXT, class TEXT, subclass TEXT, status TEXT,
 reg_date TEXT, abn TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS austender_awards(contract_id TEXT PRIMARY KEY, ocid TEXT, date_signed TEXT, published TEXT,
 supplier_abn TEXT, supplier_name TEXT, supplier_state TEXT, supplier_postcode TEXT, buyer_abn TEXT, buyer_name TEXT,
 amount_aud REAL, unspsc TEXT, method TEXT, title TEXT);
CREATE INDEX IF NOT EXISTS i_abr_abn ON abr_entities(abn);
CREATE INDEX IF NOT EXISTS i_abr_acn ON abr_entities(acn);
CREATE INDEX IF NOT EXISTS i_abr_state ON abr_entities(state);
CREATE INDEX IF NOT EXISTS i_asic_acn ON asic_companies(acn);
CREATE INDEX IF NOT EXISTS i_asic_abn ON asic_companies(abn);
CREATE INDEX IF NOT EXISTS i_asic_state ON asic_companies(state);
CREATE INDEX IF NOT EXISTS i_aw_sabn ON austender_awards(supplier_abn);
CREATE INDEX IF NOT EXISTS i_aw_state ON austender_awards(supplier_state);
CREATE INDEX IF NOT EXISTS i_aw_date ON austender_awards(date_signed);
"""

def conn():
    os.makedirs(os.path.dirname(os.path.abspath(DB)), exist_ok=True)
    c = sqlite3.connect(DB); c.executescript(SCHEMA); return c

def http_json(url, retries=5):
    for i in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            time.sleep(2 ** i)
    return None

def austender(frm, to):
    c = conn(); n = 0; pages = 0; sup_sup = 0; fail = []
    d0 = datetime.strptime(frm, "%Y-%m-%d"); d1 = datetime.strptime(to, "%Y-%m-%d")
    while d0 < d1:
        d2 = min(d0 + timedelta(days=7), d1)
        url = f"https://api.tenders.gov.au/ocds/findByDates/contractPublished/{d0:%Y-%m-%d}T00:00:00Z/{d2:%Y-%m-%d}T00:00:00Z"
        while url:
            d = http_json(url); pages += 1
            if d is None:
                fail.append(url[:120]); break
            for r in d.get("releases", []):
                parties = {p["id"]: p for p in r.get("parties", [])}
                buy = next((p for p in parties.values() if "procuringEntity" in p.get("roles", [])), {})
                sup = next((p for p in parties.values() if "supplier" in p.get("roles", [])), {})
                ab = lambda p: next((i["id"] for i in p.get("additionalIdentifiers", []) if i.get("scheme") == "AU-ABN"), None)
                sname = sup.get("name") or ""; sabn = ab(sup)
                if not ENTITY.search(sname):  # not an organisation: de-identify
                    sup_sup += 1; sname = None; sabn = None
                addr = sup.get("address") or {}
                for ct in r.get("contracts", []):
                    try: amt = float((ct.get("value") or {}).get("amount"))
                    except (TypeError, ValueError): amt = None
                    it = (ct.get("items") or [{}])[0].get("classification", {}).get("id")
                    c.execute("INSERT OR REPLACE INTO austender_awards VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (ct.get("id"), r.get("ocid"), ct.get("dateSigned"), r.get("date"), sabn, sname,
                         addr.get("region") if sname else None, addr.get("postalCode") if sname else None,
                         ab(buy), buy.get("name"), amt, it, (r.get("tender") or {}).get("procurementMethod"),
                         (ct.get("description") or "")[:200])); n += 1
            url = (d.get("links") or {}).get("next")
            if n % 2000 < 100: c.commit()
        c.commit(); d0 = d2
    c.commit()
    print(json.dumps({"austender_rows_written": n, "pages": pages, "suppressed_nonentity": sup_sup, "failed": fail}))

def abr(zips):
    c = conn(); n = kept = skipped_ind = 0; t = time.time()
    for zp in zips:
        with zipfile.ZipFile(zp) as z:
            for nm in z.namelist():
                if not nm.lower().endswith(".xml"): continue
                with z.open(nm) as f:
                    for ev, el in ET.iterparse(f, events=("end",)):
                        if el.tag != "ABR": continue
                        n += 1
                        et = el.findtext("EntityType/EntityTypeInd") or ""
                        if et == "IND":
                            skipped_ind += 1; el.clear(); continue
                        a = el.find("ABN"); g = el.find("GST"); asn = el.find("ASICNumber")
                        name = el.findtext("MainEntity/NonIndividualName/NonIndividualNameText")
                        if not name: el.clear(); continue
                        ad = el.find("MainEntity/BusinessAddress/AddressDetails")
                        c.execute("INSERT OR REPLACE INTO abr_entities VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                            (a.text if a is not None else None, asn.text if asn is not None and asn.text and asn.text.strip() else None,
                             name, et, el.findtext("EntityType/EntityTypeText"), a.get("status") if a is not None else None,
                             ad.findtext("State") if ad is not None else None, ad.findtext("Postcode") if ad is not None else None,
                             g.get("status") if g is not None else None, g.get("GSTStatusFromDate") if g is not None else None,
                             a.get("ABNStatusFromDate") if a is not None else None, el.get("recordLastUpdatedDate")))
                        kept += 1; el.clear()
                        if kept % 50000 == 0: c.commit()
    c.commit()
    print(json.dumps({"abr_scanned": n, "abr_kept": kept, "skipped_individual": skipped_ind, "sec": round(time.time() - t)}))

def asic(path):
    c = conn(); n = 0
    def rows():
        if path.lower().endswith(".zip"):
            z = zipfile.ZipFile(path); nm = next(x for x in z.namelist() if x.lower().endswith(".csv"))
            f = io.TextIOWrapper(z.open(nm), encoding="utf-8-sig", errors="replace")
        else: f = open(path, encoding="utf-8-sig", errors="replace", newline="")
        head = f.readline(); f.seek(0) if not path.lower().endswith(".zip") else None
        delim = "\t" if head.count("\t") > head.count(",") else ","
        if path.lower().endswith(".zip"):
            f = io.TextIOWrapper(zipfile.ZipFile(path).open(nm), encoding="utf-8-sig", errors="replace")
        for r in csv.DictReader(f, delimiter=delim):
            yield {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
    for r in rows():
        acn = re.sub(r"\D", "", r.get("acn", ""))
        if not acn: continue
        c.execute("INSERT OR REPLACE INTO asic_companies VALUES(?,?,?,?,?,?,?,?,?)",
            (acn, r.get("company name"), r.get("type"), r.get("class"), r.get("sub class"), r.get("status"),
             r.get("date of registration"), re.sub(r"\D", "", r.get("abn", "")) or None, None)); n += 1
        if n % 100000 == 0: c.commit()
    c.commit(); print(json.dumps({"asic_rows": n}))

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "init": conn()
    elif a[0] == "austender": austender(a[1], a[2])
    elif a[0] == "abr": abr(a[1:])
    elif a[0] == "asic": asic(a[1])
