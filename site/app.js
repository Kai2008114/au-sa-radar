"use strict";
const $ = s => document.querySelector(s);
const fmt = v => v === null || v === undefined ? "–" : typeof v === "number" ? v.toLocaleString("en-AU") : v;
const COLS = [
  ["epa_licences", "EPA licences"], ["epa_licences_per_1000km2", "Licences per 1,000 km²"], ["epa_activities", "Licensed activities"],
  ["licensee_organisations", "Licensee organisations"], ["matched_suppliers", "Matched suppliers"],
  ["mine_sites", "Mine sites"], ["mines_operating", "Operating"], ["development_projects", "Development projects"],
  ["npi_facilities_2014_15", "NPI facilities"], ["npi_pm10_air_t", "PM10 to air (t)"], ["npi_nox_air_t", "NOx to air (t)"],
  ["erp_2025", "Estimated residents 2025"], ["epa_licences_per_10k_residents", "Licences per 10,000 residents"],
  ["austender_notices_est", "Contract notices (estimate by supplier postcode)"], ["austender_notices_per_10k_residents", "Estimated notices per 10,000 residents"]
];

const SHORT = ["Licences", "Per 1,000 km²", "Activities", "Licensees", "Matched", "Mines", "Operating", "Dev. projects", "NPI sites", "PM10 (t)", "NOx (t)", "Residents 2025", "Lic. per 10k", "Notices (est.)", "Notices per 10k"];

function chart(lgas) {
  const rows = [...lgas].sort((a, b) => b.epa_activities - a.epa_activities).slice(0, 15);
  const box = $("#chart"), w = box.clientWidth - 24; // minus #chart padding
  if (w <= 0) return; // 分頁隱藏時寬度為 0
  const small = w < 600, lw = small ? 0 : 290, rh = small ? 44 : 30, max = Math.max(...rows.map(r => Math.max(r.epa_activities, r.npi_facilities_2014_15)));
  const el = (tag, attrs, text) => {
    const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const svg = el("svg", { width: w, height: rows.length * rh + 4, role: "img", "aria-labelledby": "h-chart" });
  rows.forEach((r, i) => {
    const y = i * rh + 2, top = small ? y + 16 : y + 3, g = el("g", {});
    g.append(el("title", {}, `${r.lga}: ${fmt(r.epa_activities)} licensed activities, ${fmt(r.npi_facilities_2014_15)} NPI facilities (2014/15)`));
    g.append(el("text", small ? { x: 0, y: y + 12 } : { x: lw - 8, y: y + 18, "text-anchor": "end" }, r.lga));
    [[r.epa_activities, "b1"], [r.npi_facilities_2014_15, "b2"]].forEach(([v, c], k) => {
      const len = (w - lw - 44) * v / max, by = top + k * 12;
      g.append(el("rect", { x: lw, y: by, width: len, height: 10, class: c }), el("text", { x: lw + len + 5, y: by + 9, class: "v" }, fmt(v)));
    });
    svg.append(g);
  });
  box.replaceChildren(svg);
}

function table(sel, head, rows) {
  const tr = (cells, tag) => {
    const r = document.createElement("tr");
    cells.forEach((c, i) => {
      const e = document.createElement(tag);
      e.textContent = fmt(c);
      if (i && (typeof c !== "string" || c.startsWith("<"))) e.className = "n";
      r.appendChild(e);
    });
    return r;
  };
  $(sel + " thead").replaceChildren(tr(head, "th"));
  $(sel + " tbody").replaceChildren(...rows.map(r => tr(r, "td")));
}

function cards(sel, list) {
  $(sel).replaceChildren(...list.map(([v, l]) => {
    const d = document.createElement("div"); d.className = "card";
    const a = document.createElement("div"); a.className = "v"; a.textContent = v;
    const b = document.createElement("div"); b.className = "l"; b.textContent = l;
    d.append(a, b); return d;
  }));
}

const LAND = [
  ["land_total_ha", "Surveyed land 2018 (ha)"], ["land_developed_ha", "Developed (ha)"], ["land_vacant_ha", "Vacant (ha)"],
  ["land_agricultural_ha", "Agricultural (ha)"], ["land_vacant_pct", "Vacant %"], ["employment_zone_ha_2026", "Employment zoning 2026 (ha)"],
  ["unemployment_rate_pct_jun2026", "Unemployment % (Jun 2026)"], ["labour_force_jun2026", "Labour force (Jun 2026)"]
];

function landTable(lgas) {
  const key = $("#lsort").value, needle = $("#lq").value.trim().toLowerCase();
  const rows = lgas.filter(r => r.lga.toLowerCase().includes(needle)).sort((a, b) =>
    (a[key] === null) - (b[key] === null) || b[key] - a[key] || a.lga.localeCompare(b.lga));
  table("#land", ["Council area", ...LAND.map(c => c[1])], rows.map(r => [r.lga, ...LAND.map(([k]) =>
    r[k] === null && k.startsWith("land_") ? "Not surveyed" : r[k])]));
  document.querySelectorAll("#land tbody tr").forEach(tr => [...tr.children].forEach((td, i) => {
    if (i) { td.dataset.label = LAND[i - 1][1]; td.className = "n"; }
  }));
  $("#lcount").textContent = `${rows.length} of ${lgas.length} areas`;
}

fetch("data/public.json").then(r => r.json()).then(d => {
  const m = d.metrics, v = k => fmt(m[k].value), den = k => fmt(m[k].denominator);
  document.querySelectorAll(".mc").forEach(e => e.textContent = d.thresholds.min_cell);
  document.querySelectorAll(".mn").forEach(e => e.textContent = d.thresholds.min_npi_facilities);
  cards("#cards-a", [
    [v("epa_licences"), `EPA licences; ${v("epa_licences_located")} of ${den("epa_licences_located")} placed in an area`],
    [v("lgas_with_licence"), `of ${den("lgas_with_licence")} areas have at least one licence`],
    [v("mine_sites"), `mine, quarry and project sites; ${v("mines_operating")} operating, ${v("development_projects")} development projects`],
    [v("npi_facilities"), `NPI reporting facilities (2014/15); ${v("npi_facilities_located")} of ${den("npi_facilities_located")} placed`]
  ]);
  cards("#cards-b", [
    [v("sa_contracts"), `contract notices to SA suppliers, of ${den("sa_contracts")} (${v("sa_contracts_pct")}%), ${v("austender_window")}`],
    [`A$${v("sa_value_aud_m")}m`, `SA supplier contract value, of A$${den("sa_value_aud_m")}m`],
    [`${v("sa_suppliers_in_abr_pct")}%`, `${v("sa_suppliers_in_abr")} of ${den("sa_suppliers_in_abr")} SA supplier identifiers found in the Business Register`],
    [`${v("sa_suppliers_in_asic_pct")}%`, `${v("sa_suppliers_in_asic")} of ${den("sa_suppliers_in_asic")} found in the ASIC company register`],
    [v("epa_orgs_matched_any_supplier"), `of ${den("epa_orgs_matched_any_supplier")} EPA licensee organisations name-match a Commonwealth supplier (${v("epa_orgs_matched_sa_supplier")} match an SA-located one)`]
  ]);
  cards("#cards-c", [
    [v("land_vacant_ha"), `hectares vacant of ${den("land_vacant_ha")} surveyed (2018)`],
    [v("land_developed_ha"), `hectares developed of ${den("land_developed_ha")} surveyed (2018)`],
    [v("land_lgas_surveyed"), `of ${den("land_lgas_surveyed")} areas have surveyed land`],
    [v("salm_lgas"), `of ${den("salm_lgas")} areas have June 2026 labour figures`]
  ]);
  $("#lsort").replaceChildren(...LAND.map(([k, l]) => new Option(l, k, false, k === "land_vacant_ha")));
  $("#lsort").onchange = $("#lq").oninput = () => landTable(d.lgas);
  landTable(d.lgas);
  $("#filter-note").textContent =
    `Non-organisation filter: supplier details are withheld for ${v("austender_name_withheld")} of ${den("austender_name_withheld")} contract notices, which therefore carry no state (SA figures are a lower bound). ` +
    `EPA licensee names are withheld for ${v("epa_rows_name_withheld")} of ${den("epa_rows_name_withheld")} activity records.`;

  const opts = (sel, list, cur) => $(sel).replaceChildren(...list.map(([val, text]) => new Option(text, val, false, val === cur)));
  const names = d.lgas.map(r => [r.lga, r.lga]);
  const top = [...d.lgas].sort((a, b) => b.epa_licences - a.epa_licences);
  opts("#c1", names, top[0].lga); opts("#c2", names, top[1].lga);
  opts("#sort", COLS, COLS[0][0]);

  const compare = () => {
    const a = d.lgas.find(r => r.lga === $("#c1").value), b = d.lgas.find(r => r.lga === $("#c2").value);
    table("#cmp", ["Indicator", a.lga, b.lga], [["area_km2", "Land area (km²)"], ...COLS].map(([k, l]) => [l, a[k], b[k]]));
  };
  let key = COLS[0][0], dir = -1;
  const val = x => typeof x === "number" ? x : x === "<5" ? 2.5 : null;
  const rank = () => {
    const needle = $("#q").value.trim().toLowerCase();
    const rows = d.lgas.filter(r => r.lga.toLowerCase().includes(needle)).sort((a, b) => {
      if (key === "lga") return dir * a.lga.localeCompare(b.lga);
      const x = val(a[key]), y = val(b[key]);
      if (x === null || y === null) return (x === null) - (y === null) || a.lga.localeCompare(b.lga);
      return dir * (x - y) || a.lga.localeCompare(b.lga);
    });
    table("#rank", ["Council area", ...SHORT], rows.map(r => [r.lga, ...COLS.map(c => r[c[0]])]));
    const keys = ["lga", ...COLS.map(c => c[0])], full = ["Council area", ...COLS.map(c => c[1])];
    document.querySelectorAll("#rank thead th").forEach((th, i) => {
      const btn = document.createElement("button");
      btn.type = "button"; btn.textContent = th.textContent; btn.title = full[i];
      btn.onclick = () => {
        dir = key === keys[i] ? -dir : keys[i] === "lga" ? 1 : -1;
        key = keys[i];
        if (key !== "lga") $("#sort").value = key;
        rank();
        document.querySelectorAll("#rank thead button")[i].focus();
      };
      th.replaceChildren(btn);
      if (key === keys[i]) th.setAttribute("aria-sort", dir > 0 ? "ascending" : "descending");
    });
    document.querySelectorAll("#rank tbody tr").forEach(tr => [...tr.children].forEach((td, i) => td.dataset.label = full[i]));
    $("#count").textContent = `${rows.length} of ${d.lgas.length} areas`;
  };
  $("#c1").onchange = $("#c2").onchange = compare;
  $("#sort").onchange = () => { key = $("#sort").value; dir = -1; rank(); };
  $("#q").oninput = rank;
  compare(); rank();
  new ResizeObserver(() => chart(d.lgas)).observe($("#chart"));

  table("#act", ["EPA activity class", "Licences", "Licensee organisations", "Matched suppliers", "Matched %"],
    d.activities.map(r => [r.activity, r.licences, r.licensee_organisations, r.matched_suppliers, r.matched_pct]));
  table("#seg", ["Procurement segment (UNSPSC)", "Contract notices", "Value (A$m)", "Distinct suppliers"],
    d.segments.map(r => [r.segment, r.contracts, r.value_aud_m, r.suppliers]));
  $("#seg-note").textContent = `Contract notices sum to ${v("sa_contracts")}; values are rounded to A$0.1m.`;

  const tabs = [...document.querySelectorAll('[role="tab"]')];
  tabs.forEach(t => t.onclick = () => tabs.forEach(o => {
    const on = o === t;
    o.setAttribute("aria-selected", on);
    document.getElementById(o.getAttribute("aria-controls")).hidden = !on;
  }));
});
