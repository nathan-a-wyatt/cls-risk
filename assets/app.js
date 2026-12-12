/* CLS risk site — shared front-end code (Leaflet maps, tables, charts). */
(function () {
  const C = {
    divColors: { low: "#1a9641", mod: "#fdae61", vhigh: "#d7191c", na: "#bdbdbd" },
    onsetColors: { none: "#f0f0f0", low: "#a6d96a", moderate: "#fdae61", high: "#d7191c", "no data": "#bdbdbd" },
    cumBreaks: [0, 1, 3, 6, 11, 21], cumColors: ["#f7fbff", "#c6dbef", "#9ecae1", "#6baed6", "#3182bd", "#08519c"],
  };
  const cache = {};
  async function getJSON(u) { if (!cache[u]) cache[u] = fetch(u, { cache: "no-cache" }).then(r => r.json()); return cache[u]; }
  const meta = () => getJSON("data/site/meta.json");
  const season = (s) => getJSON("data/site/season-" + s + ".json");
  const fmt = (v, nd = 1) => (v === null || v === undefined) ? "–" : (+v).toFixed(nd);
  function divClass(v) { if (v === null || v === undefined) return "na"; return v >= 7 ? "vhigh" : v >= 4 ? "mod" : "low"; }
  const divLabel = { low: "Low (0–3)", mod: "Moderate–high (4–6)", vhigh: "Very high (7+)", na: "No data / before Jun 15" };
  function onsetClass(v, cl) { if (v === null || v === undefined) return "no data"; if (v >= cl.high) return "high"; if (v >= cl.moderate) return "moderate"; if (v >= cl.low) return "low"; return "none"; }
  function cumColor(v) { if (v === null || v === undefined) return "#bdbdbd"; let i = 0; C.cumBreaks.forEach((b, j) => { if (v >= b) i = j; }); return C.cumColors[i]; }
  function longDate(d) { return new Date(d + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" }); }

  function makeMap(id) {
    const m = L.map(id, { scrollWheelZoom: false }).setView([47.2, -97.8], 6);
    L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
      attribution: '&copy; OpenStreetMap contributors &copy; CARTO | Data: NDAWN', maxZoom: 12 }).addTo(m);
    m._clsLayer = L.layerGroup().addTo(m);
    return m;
  }
  function plot(map, pts) {
    map._clsLayer.clearLayers();
    pts.forEach(p => L.circleMarker([p.lat, p.lon], { radius: 6, weight: 1, color: "#333", fillColor: p.color, fillOpacity: .9 })
      .bindPopup(p.html).addTo(map._clsLayer));
  }
  function legend(el, items) { el.innerHTML = items.map(([c, t]) => '<span><span class="sw" style="background:' + c + '"></span>' + t + "</span>").join(""); }

  function stationPopup(S, M, di, si, v) {
    const st = S.stations[si], o = S.onset[v];
    return "<b>" + st.name + "</b> (" + st.state + ")<br>" + longDate(S.dates[di]) +
      "<hr style='margin:3px 0'><b>NDAWN DIV</b>: day " + fmt(S.div.div[di][si], 0) + ", 2-day " + fmt(S.div.div2[di][si], 0) + ", season " + fmt(S.div.divs[di][si], 0) +
      "<br><b>Onset (" + v + ")</b>: index " + fmt(o.idx[di][si]) + (o.fav[di][si] ? " — favorable day" : "") +
      "<br>Longest wet run >50°F: " + fmt(o.run[di][si], 0) + " h" + (o.tmean[di][si] !== null ? " at " + fmt(o.tmean[di][si]) + "°F" : "") +
      "<br>Rain: " + fmt(S.rain[di][si], 2) + " in<br>Favorable days: " + fmt(o.fav7[di][si], 0) + " in last 7 d, " + fmt(o.cum[di][si], 0) + " since season start";
  }

  function drawMaps(st, S, M, di, v, layer) {
    const cl = M.classes[v];
    plot(st.mDiv, S.stations.map((s, si) => ({ lat: s.lat, lon: s.lon, color: C.divColors[divClass(S.div.div2[di][si])], html: stationPopup(S, M, di, si, v) })));
    const o = S.onset[v];
    plot(st.mOn, S.stations.map((s, si) => {
      let color;
      if (layer === "cum") color = cumColor(o.cum[di][si]); else if (layer === "fav7") color = cumColor(o.fav7[di][si]);
      else color = C.onsetColors[onsetClass(o.idx[di][si], cl)];
      return { lat: s.lat, lon: s.lon, color, html: stationPopup(S, M, di, si, v) };
    }));
    legend(document.getElementById("legend-div"), Object.keys(divLabel).map(k => [C.divColors[k], divLabel[k]]));
    const lo = document.getElementById("legend-onset");
    if (layer === "idx") legend(lo, [[C.onsetColors.none, "Not favorable (0)"], [C.onsetColors.low, "Low (" + cl.low + "–" + cl.moderate + ")"],
      [C.onsetColors.moderate, "Moderate (" + cl.moderate + "–" + cl.high + ")"], [C.onsetColors.high, "High (" + cl.high + "+)"], [C.onsetColors["no data"], "No data"]]);
    else legend(lo, C.cumBreaks.map((b, i) => [C.cumColors[i], i < C.cumBreaks.length - 1 ? (b + "–" + (C.cumBreaks[i + 1] - 1) + " d") : (b + "+ d")]).concat([["#bdbdbd", "No data"]]));
  }

  function drawTable(S, M, di, v) {
    const tb = document.getElementById("station-table"); if (!tb) return;
    const q = (document.getElementById("tbl-filter").value || "").toLowerCase();
    const stf = document.getElementById("tbl-state").value;
    const o = S.onset[v], cl = M.classes[v];
    let rows = S.stations.map((s, si) => ({
      name: s.name, state: s.state, div: S.div.div[di][si], div2: S.div.div2[di][si], divs: S.div.divs[di][si],
      idx: o.idx[di][si], cls: onsetClass(o.idx[di][si], cl), run: o.run[di][si], tmean: o.tmean[di][si],
      rain: S.rain[di][si], fav7: o.fav7[di][si], cum: o.cum[di][si]
    })).filter(r => (!stf || r.state === stf) && (!q || r.name.toLowerCase().includes(q)));
    const sk = tb.dataset.sort || "name", dir = +(tb.dataset.dir || 1);
    rows.sort((a, b) => { const x = a[sk], y = b[sk]; if (x === y) return 0; if (x === null || x === undefined) return 1; if (y === null || y === undefined) return -1; return (x > y ? 1 : -1) * dir; });
    const cols = [["name", "Station"], ["state", "State"], ["div", "DIV (day)"], ["div2", "DIV 2-day"], ["divs", "DIV season"],
      ["idx", "Onset index"], ["cls", "Onset risk"], ["run", "Wet run (h)"], ["tmean", "Wet-run temp (°F)"], ["rain", "Rain (in)"], ["fav7", "Fav. days 7 d"], ["cum", "Fav. days season"]];
    const cell = (r, k) => {
      if (k === "div2") return '<span class="pill" style="background:' + C.divColors[divClass(r.div2)] + '">' + fmt(r.div2, 0) + "</span>";
      if (k === "cls") return '<span class="pill" style="background:' + C.onsetColors[r.cls] + '">' + r.cls + "</span>";
      if (["div", "divs", "run", "fav7", "cum"].includes(k)) return fmt(r[k], 0);
      if (k === "rain") return fmt(r[k], 2);
      if (k === "idx" || k === "tmean") return fmt(r[k]);
      return r[k];
    };
    tb.innerHTML = "<thead><tr>" + cols.map(([k, t]) => '<th data-k="' + k + '">' + t + (k === sk ? (dir > 0 ? " ▲" : " ▼") : "") + "</th>").join("") + "</tr></thead><tbody>" +
      rows.map(r => "<tr>" + cols.map(([k]) => "<td>" + cell(r, k) + "</td>").join("") + "</tr>").join("") + "</tbody>";
    tb.querySelectorAll("th").forEach(th => th.onclick = () => { const k = th.dataset.k; tb.dataset.dir = (tb.dataset.sort === k ? -dir : 1); tb.dataset.sort = k; drawTable(S, M, di, v); });
  }

  function fillVariants(sel, M) { sel.innerHTML = M.variants.map(x => '<option value="' + x.key + '">' + x.label + "</option>").join(""); sel.value = M.default_variant; }

  function banner(M, S) {
    const el = document.getElementById("season-banner"); if (!el) return;
    const last = S.dates[S.dates.length - 1], now = new Date();
    const age = (now - new Date(last + "T12:00:00")) / 864e5, mo = now.getMonth() + 1;
    if (mo < 5 || mo > 9 || age > 3) {
      el.className = "cls-banner";
      el.innerHTML = "<b>Out of season.</b> Daily updates run during the growing season (May 1 – Sep 30). The maps show the most recent available data: <b>" + longDate(last) + "</b> (" + S.season + " season). Use the date selector or the <a href='historical.html'>Historical</a> page to review the season.";
    }
  }

  async function initHome() {
    const M = await meta(); const sSel = document.getElementById("sel-season"), dSel = document.getElementById("sel-date"),
      vSel = document.getElementById("sel-variant"), lSel = document.getElementById("sel-layer");
    sSel.innerHTML = M.seasons.map(s => "<option>" + s + "</option>").join("");
    fillVariants(vSel, M);
    const st = { mDiv: makeMap("map-div"), mOn: makeMap("map-onset") };
    st.mDiv.on("moveend", () => { if (!st.sync) { st.sync = 1; st.mOn.setView(st.mDiv.getCenter(), st.mDiv.getZoom()); st.sync = 0; } });
    st.mOn.on("moveend", () => { if (!st.sync) { st.sync = 1; st.mDiv.setView(st.mOn.getCenter(), st.mOn.getZoom()); st.sync = 0; } });
    let S;
    const redraw = () => { const di = +dSel.value; drawMaps(st, S, M, di, vSel.value, lSel.value); drawTable(S, M, di, vSel.value);
      document.getElementById("date-label").textContent = longDate(S.dates[di]); };
    const loadSeason = async (first) => {
      S = await season(sSel.value);
      dSel.innerHTML = S.dates.map((d, i) => '<option value="' + i + '">' + d + "</option>").join("");
      dSel.value = S.dates.length - 1; if (first) banner(M, S); redraw();
    };
    sSel.onchange = () => loadSeason(false); [dSel, vSel, lSel].forEach(e => e.onchange = redraw);
    document.getElementById("tbl-filter").oninput = redraw; document.getElementById("tbl-state").onchange = redraw;
    document.getElementById("generated").textContent = M.generated;
    await loadSeason(true);
  }

  async function initHistorical() {
    const M = await meta(); const sSel = document.getElementById("sel-season"), rng = document.getElementById("rng-date"),
      vSel = document.getElementById("sel-variant"), lSel = document.getElementById("sel-layer"), stSel = document.getElementById("sel-station");
    sSel.innerHTML = M.seasons.map(s => "<option>" + s + "</option>").join(""); fillVariants(vSel, M);
    const st = { mDiv: makeMap("map-div"), mOn: makeMap("map-onset") }; let S, chart;
    const redraw = () => { const di = +rng.value; drawMaps(st, S, M, di, vSel.value, lSel.value); document.getElementById("date-label").textContent = longDate(S.dates[di]); };
    const drawChart = () => {
      const si = +stSel.value, cols = ["#1b9e77", "#7570b3", "#e7298a", "#66a61e", "#e6ab02"];
      const ds = [{ type: "bar", label: "NDAWN DIV (daily)", data: S.div.div.map(r => r[si]), backgroundColor: "rgba(120,120,120,.45)", yAxisID: "y" }];
      M.variants.forEach((v, i) => { if (!S.onset[v.key]) return;
        ds.push({ type: "line", label: "Onset index – " + v.label, data: S.onset[v.key].idx.map(r => r[si]), borderColor: cols[i % 5], backgroundColor: cols[i % 5], pointRadius: 1.5, borderWidth: 1.5, yAxisID: "y" });
        ds.push({ type: "line", label: "Cum. favorable days – " + v.label, data: S.onset[v.key].cum.map(r => r[si]), borderColor: cols[i % 5], borderDash: [5, 4], pointRadius: 0, borderWidth: 2, yAxisID: "y2" }); });
      if (chart) chart.destroy();
      chart = new Chart(document.getElementById("ts-chart"), { data: { labels: S.dates, datasets: ds }, options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        scales: { y: { title: { display: true, text: "Daily value (DIV 0–7, onset index 0–10)" }, min: 0, max: 10 }, y2: { position: "right", title: { display: true, text: "Cumulative favorable days" }, grid: { drawOnChartArea: false }, min: 0 } } } });
    };
    const summary = () => {
      const tb = document.getElementById("summary-table"); const vs = M.variants.filter(v => S.onset[v.key]);
      const first = (arr, si, test) => { for (let i = 0; i < S.dates.length; i++) if (test(arr[i][si])) return S.dates[i].slice(5); return "–"; };
      tb.innerHTML = "<thead><tr><th>Station</th><th>State</th>" + vs.map(v => "<th>First favorable day<br>" + v.label + "</th>").join("") + vs.map(v => "<th>Favorable days<br>" + v.label + "</th>").join("") +
        "<th>First NDAWN 2-day DIV ≥4</th><th>First 2-day DIV ≥7</th><th>Season DIV</th></tr></thead><tbody>" +
        S.stations.map((s, si) => "<tr><td>" + s.name + "</td><td>" + s.state + "</td>" + vs.map(v => "<td>" + first(S.onset[v.key].fav, si, x => x === 1) + "</td>").join("") +
          vs.map(v => "<td>" + fmt(S.onset[v.key].cum[S.dates.length - 1][si], 0) + "</td>").join("") +
          "<td>" + first(S.div.div2, si, x => x !== null && x >= 4) + "</td><td>" + first(S.div.div2, si, x => x !== null && x >= 7) + "</td><td>" + fmt(S.div.divs[S.dates.length - 1][si], 0) + "</td></tr>").join("") + "</tbody>";
      document.getElementById("dl-links").innerHTML = "Download the " + S.season + " archive: <a href='data/archive/" + S.season + "/onset_" + S.season + ".csv'>onset model (all variants)</a> · <a href='data/archive/" + S.season + "/ndawn_div_" + S.season + ".csv'>NDAWN DIV</a> · <a href='data/archive/" + S.season + "/model_params_used.yml'>parameters used</a>";
    };
    const loadSeason = async () => {
      S = await season(sSel.value); rng.max = S.dates.length - 1; rng.value = S.dates.length - 1;
      const prev = stSel.value; stSel.innerHTML = S.stations.map((s, i) => '<option value="' + i + '">' + s.name + " (" + s.state + ")</option>").join("");
      const dflt = S.stations.findIndex(s => /^Fargo/.test(s.name)); stSel.value = prev && +prev < S.stations.length ? prev : (dflt >= 0 ? dflt : 0);
      redraw(); drawChart(); summary();
    };
    sSel.onchange = loadSeason; rng.oninput = redraw; vSel.onchange = redraw; lSel.onchange = redraw; stSel.onchange = drawChart;
    await loadSeason();
  }

  async function initParams() {
    const M = await meta(); const el = document.getElementById("param-table"); if (!el) return;
    const rows = [];
    const walk = (o, pre) => Object.entries(o).forEach(([k, v]) => { if (v && typeof v === "object" && !Array.isArray(v)) walk(v, pre + k + "."); else rows.push(pre + k); });
    walk(M.params[M.variants[0].key], "");
    const get = (o, path) => path.split(".").reduce((a, k) => a && a[k], o);
    el.innerHTML = "<thead><tr><th>Parameter</th>" + M.variants.map(v => "<th>" + v.label + "</th>").join("") + "</tr></thead><tbody>" +
      rows.map(r => { const vals = M.variants.map(v => get(M.params[v.key], r)); const diff = vals.some(x => JSON.stringify(x) !== JSON.stringify(vals[0]));
        return "<tr" + (diff ? " style='background:#fff7e6'" : "") + "><td>" + r + "</td>" + vals.map(x => "<td>" + JSON.stringify(x) + "</td>").join("") + "</tr>"; }).join("") + "</tbody>";
    document.getElementById("variant-list").innerHTML = M.variants.map(v => "<li><b>" + v.label + "</b> (<code>" + v.key + "</code>): " + v.description + "</li>").join("");
  }

  window.CLS = { initHome, initHistorical, initParams };
  document.addEventListener("DOMContentLoaded", () => {
    const p = document.body.querySelector("[data-cls-page]"); if (!p) return;
    ({ home: initHome, historical: initHistorical, params: initParams })[p.dataset.clsPage]().catch(e => { console.error(e); const b = document.getElementById("season-banner"); if (b) { b.className = "cls-banner"; b.textContent = "Could not load data: " + e; } });
  });
})();
