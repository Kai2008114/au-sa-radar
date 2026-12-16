# SA Industrial Environment and Procurement Radar: methodology

Aggregates only (council area, activity class, procurement segment). No personal or organisation names, business registry numbers or coordinates.

## Fields in sa_lga_benchmark.csv
| Field | Definition |
|---|---|
| lga, lga_type | Council area or unincorporated area from the Data.SA boundary file (GDA2020) |
| area_km2 | Land area computed from the boundary polygons (spherical approximation) |
| epa_licences | Distinct EPA SA licences with an activity located in the area. A licence active in two areas counts in both |
| epa_licences_per_1000km2 | epa_licences / area_km2 x 1000 |
| epa_activities | EPA licensed activity records located in the area |
| licensee_organisations | Distinct organisation licensee names (names that look like a natural person are excluded) |
| matched_suppliers, matched_pct | Licensee organisation names equal, after normalisation, to an AusTender supplier name. Unverified name match. Values from 1 to 4 are shown as <5; zero is shown as 0 |
| mine_sites, mines_operating, development_projects | SARIG sites; "operating" by development status; "development projects" are records with project status Mining Projects |
| npi_facilities_2014_15 | Facilities in the Data.SA NPI subset, 2014/15 |
| npi_pm10_air_t, npi_nox_air_t | Total reported emissions to air, tonnes, 2014/15. Blank where fewer than 3 facilities report |

| land_surveyed_2018 | Whether the 2018 industrial land survey has any site in the area |
| land_total_ha, land_developed_ha, land_vacant_ha, land_agricultural_ha, land_vacant_pct | Data.SA Industrial Land, survey year 2018, intersected with the area boundaries (GDA2020 / Australian Albers). Whole sites, including extractive land and parts outside industrial zones. Developed = surveyed as occupied. Blank where not surveyed |
| employment_zone_ha_2026 | Planning and Design Code zones (15 December 2026): Employment, Strategic Employment, Employment (Bulk Handling), Employment (Enterprise), Strategic Innovation. Zoned area, not vacant or serviced land |
| unemployment_rate_pct_jun2026, labour_force_jun2026 | Small Area Labour Markets, June quarter 2026, smoothed. Four unincorporated areas are only published as one total and are blank |
| erp_2025 | ABS estimated resident population, 30 June 2025. Blank for the four unincorporated areas, which ABS publishes as one total |
| epa_licences_per_10k_residents | epa_licences / erp_2025 x 10,000 |
| austender_notices_est | Estimate of AusTender notices (same window as below) to SA suppliers, allocated by supplier registered postcode. Each postcode is split between council areas by 2021 Census population (SA1 representative points). Values from 1 to 4 are shown as <5. Postcodes without a mapped area, such as post office box postcodes, are not allocated |
| austender_notices_per_10k_residents | Unrounded estimate / erp_2025 x 10,000. Blank where the estimate is 0 or <5 |

Rates per 10,000 residents standardise for population size only and imply no causal relationship.

## Procurement
AusTender OCDS contract notices by publication date. Supplier details are withheld where the supplier name does not look like an organisation; those notices have no supplier state, so South Australian figures are a lower bound. Values are contract values as published, not payments.
Business Register and ASIC matching is exact on the supplier identifier.

## Sources and licences
Data.SA local government areas, AusTender OCDS, Australian Business Register bulk extract and ASIC company register: CC BY 3.0 AU (https://creativecommons.org/licenses/by/3.0/au/). Data.SA EPA licensed activities, SARIG mines and NPI SA subset: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Data.SA Industrial Land and Planning and Design Code zones: CC BY 3.0 AU. Small Area Labour Markets (Commonwealth of Australia, DEWR): CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Australian Bureau of Statistics, Regional population 2025 and Census 2021: CC BY 4.0. Adapted from source data (filtered, matched and aggregated).

## Limits
The land survey dates from 2018. Counts are not a measure of environmental harm or compliance. The NPI subset is historical. The area layers are snapshots at the time of retrieval.

Contact: research@taiwancapex.com
