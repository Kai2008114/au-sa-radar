# au-sa-radar

South Australian environment licences, mines, pollutant reporting and Commonwealth procurement, aggregated by council area and licensed activity class.

- Live site: https://au-sa-radar.pages.dev/
- Owner: TaiwanCapex / Daedalus Research, contact research@taiwancapex.com, https://taiwancapex.com/
- Licence: code MIT (`LICENSE`); statistical outputs CC BY 4.0, upstream terms preserved (`DATA-LICENSE.md`)

## Run and build

Python 3.10 or later (`pytest` for the tests). The site build uses the standard library only; the industrial land, labour and population steps also need `shapely`, `pyproj`, `pandas` and `openpyxl`.

View the published site:

    python -m http.server 8000 --directory site

Rebuild from the official sources. Downloaded files and the database stay in `work/` and `raw/`, which are
ignored by git because they contain organisation names.

1. Save these Data.SA files (dataset links are in `DATA-LICENSE.md` and on the site's source table):

       work/data_sa/lga/LGA_GDA2020.geojson
       work/data_sa/epa_act.geojson
       work/data_sa/mines_major_mines___minerals.json
       work/data_sa/mines_major_quarries___extractives.json
       work/data_sa/mines_developing_projects___minerals.json
       raw/npi_2014_15.csv

   and these for industrial land and labour:

       work/land/IndustrialLand2018_GDA2020.geojson
       work/land/PDCodeZones_GDA2020.geojson
       work/jsa/salm_smoothed_lga_asgs2025_jun2026.xlsx

   and these from the Australian Bureau of Statistics (population, and the postcode to council area weights):

       work/abs/ABS_ANNUAL_ERP_LGA2025.csv
       work/abs/datapacks_2021_GCP_LGA_for_SA_short-header.zip
       work/abs/Geopackage_2021_G01_SA_GDA2020.zip

2. Download the ABR bulk extract and the ASIC company register from data.gov.au.
3. Load, then build and test:

       python etl/au_xlink_build.py austender <from> <to>
       python etl/au_xlink_build.py abr <abr1.zip> <abr2.zip>
       python etl/au_xlink_build.py asic <company.zip>
       python etl/au_data_sa.py
       python etl/industrial_land_lga.py
       python etl/salm_lga.py
       python scripts/pop_industry.py
       python scripts/build.py
       python -m pytest -q tests

The `austender_window` value in `data/summary_metrics.json` shows the dates used for the published figures.
Sources are updated by their publishers, so a later rebuild can give different numbers. The file names in step 1
are the ones the scripts expect; a fresh download of every source has not been re-tested end to end.

Without the database, `python -m pytest -q tests` still checks the published files; one test is skipped.

## Data and downloads

- CSV, council area benchmark: https://au-sa-radar.pages.dev/data/sa_lga_benchmark.csv
- JSON, all published figures: https://au-sa-radar.pages.dev/data/public.json
- Field definitions: https://au-sa-radar.pages.dev/methodology.md
- Kaggle dataset: https://www.kaggle.com/datasets/taiwancapex/au-sa-industrial-procurement-radar
- Kaggle notebook (re-computes the published metrics): https://www.kaggle.com/code/taiwancapex/au-sa-industrial-procurement-radar-verify

## Digital Public Goods Standard: self-assessment

This is the project's own assessment. It has not been reviewed or certified by the Digital Public Goods Alliance.

| Indicator | How this project addresses it |
|---|---|
| 1. SDG relevance | SDG 9 (industry and infrastructure: where licensed industry and mining sit); SDG 12 (responsible consumption and waste: licensed activities and pollutant reporting); SDG 16 (transparent institutions: Commonwealth procurement). |
| 2. Open licensing | MIT for code (OSI approved); CC BY 4.0 for outputs; upstream licences listed in `DATA-LICENSE.md`. |
| 3. Clear ownership | Page design, code and derived aggregates: TaiwanCapex / Daedalus Research. Source data: its publishers. |
| 4. Platform independence | Static HTML, CSS and JavaScript plus Python scripts and JSON/CSV files. No closed library or service is required; any static web server can host it (Cloudflare Pages is the current host). |
| 5. Documentation | This README (build steps) and `site/methodology.md` (data dictionary, sources, limits). |
| 6. Data extraction | CSV and JSON downloads in non-proprietary formats, no login. |
| 7. Privacy and applicable laws | Aggregates only, no personal data. Upstream open data licences are followed. Privacy policy of the publisher: https://taiwancapex.com/privacy |
| 8. Standards and best practices | HTML5, CSS, JSON, CSV, UTF-8; OCDS (Open Contracting Data Standard) for procurement input; automated privacy and total-consistency tests in `tests/`. |
| 9. Do no harm by design | See below. |

## Privacy and do no harm

- **No identifiers:** the published files contain no personal data, business registry numbers (Taiwan tax ID, ABN, ACN) or street addresses.
- **Small cells:** procurement-match counts from 1 to 4 are shown as `<5`; NPI emission totals are blank where fewer than 3 facilities report.
- **No accusation:** figures are descriptive statistics. They are not a finding that any area, sector or organisation broke a law, caused harm or is high risk.
- **No user content:** no accounts, uploads, comments or user-to-user features, so there is nothing to moderate and no channel for harassment.
- **Corrections:** report errors or concerns to research@taiwancapex.com.
