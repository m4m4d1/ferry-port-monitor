// Ferry & Port Queue Monitor dashboard. Talks to the API; when there is no API
// (the GitHub Pages demo) it reads the same responses from data/demo.json.
(function () {
  "use strict";
  var root = document.documentElement;
  var demo = null;
  var selected = null;
  var chart = null;
  var portsCache = [];
  var TZ = { WIB: "Asia/Jakarta", WITA: "Asia/Makassar" };
  var portTz = {};

  // ---- language ---------------------------------------------------------
  try {
    var saved = localStorage.getItem("lang") || ((navigator.language || "").slice(0, 2) === "id" ? "id" : "en");
    root.dataset.lang = saved;
  } catch (e) {}
  document.querySelector(".lang").addEventListener("click", function () {
    root.dataset.lang = root.dataset.lang === "en" ? "id" : "en";
    try { localStorage.setItem("lang", root.dataset.lang); } catch (e) {}
    if (selected) select(selected);  // chart labels follow the language
  });

  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function t(en, id) { return '<span class="t-en">' + esc(en) + '</span><span class="t-id">' + esc(id) + "</span>"; }
  function lbl(o) { return o ? t(o.en, o.id) : "–"; }
  function fmt(v, digits) { return v == null ? "–" : Number(v).toFixed(digits == null ? 1 : digits); }
  function num(v) { return v == null ? "–" : Number(v).toLocaleString("en-US"); }
  function css(name) { return getComputedStyle(root).getPropertyValue(name).trim(); }
  function hours(h) {
    if (h == null) return "–";
    if (h < 1) return Math.round(h * 60) + (root.dataset.lang === "id" ? " mnt" : " min");
    return fmt(h, 1) + (root.dataset.lang === "id" ? " jam" : " h");
  }
  // Clock time at a port, in its own time zone (WIB or WITA).
  function clock(s, port, withDay) {
    var tz = portTz[port] || "WIB";
    var opts = { hour: "2-digit", minute: "2-digit", timeZone: TZ[tz] };
    if (withDay) opts.weekday = "short";
    return new Date(s).toLocaleString(root.dataset.lang === "id" ? "id-ID" : "en-GB", opts) + " " + tz;
  }

  // ---- data -------------------------------------------------------------
  async function api(path) {
    if (!demo) {
      try {
        var res = await fetch("api/" + path);
        if (res.ok && (res.headers.get("content-type") || "").indexOf("json") !== -1) return res.json();
      } catch (e) {}
      var file = await fetch("data/demo.json");
      demo = await file.json();
      document.body.classList.add("is-demo");
    }
    return demo.api[path];
  }

  var CATS = [["car", "Cars", "Mobil"], ["truck", "Trucks & buses", "Truk & bus"], ["motorcycle", "Motorcycles", "Sepeda motor"]];
  var DEP_STATUS = {
    departed: ["Sailed", "Berangkat"], cancelled: ["Held (weather)", "Ditunda (cuaca)"],
    scheduled: ["Scheduled", "Terjadwal"], at_risk: ["At risk (weather)", "Terancam (cuaca)"]
  };
  var VESSEL_STATE = {
    sailing: ["sailing", "berlayar"], berthed: ["at", "sandar di"], held: ["held at", "tertahan di"], unknown: ["no data", "tanpa data"]
  };

  // ---- rendering --------------------------------------------------------
  function statusTag(r) {
    return r ? '<span class="status s-' + r.status + '">' + lbl(r.status_label) + "</span>" : "–";
  }

  function renderKpis(s) {
    var worst = portsCache.find(function (p) { return s.longest_wait && p.id === s.longest_wait.port_id; });
    var items = [
      ["var(--accent)", num(s.vehicles_queued), "Vehicles queuing", "Kendaraan antre"],
      [s.longest_wait && s.longest_wait.hours >= 3 ? "var(--congested)" : "var(--busy)",
        hours(s.longest_wait && s.longest_wait.hours), "Longest wait" + (worst ? " · " + worst.name : ""),
        "Tunggu terlama" + (worst ? " · " + worst.name : "")],
      ["var(--normal)", s.departures_24h + (s.cancelled_24h ? " (+" + s.cancelled_24h + ")" : ""), "Sailings 24 h (held)", "Pelayaran 24 jam (ditunda)"],
      ["var(--car)", fmt(s.load_factor_24h, 0) + "%", "Deck load factor (24 h)", "Keterisian dek (24 jam)"],
      [s.routes_suspended ? "var(--suspended)" : "var(--normal)", s.routes_suspended + "/" + s.routes, "Crossings suspended", "Lintasan ditunda"],
      ["var(--muted)", s.alerts_active + " · " + s.alerts_24h, "Alerts active · 24 h", "Peringatan aktif · 24 jam"]
    ];
    document.getElementById("kpis").innerHTML = items.map(function (k) {
      return '<div class="kpi" style="--c:' + k[0] + '"><b>' + esc(k[1]) + "</b><span>" + t(k[2], k[3]) + "</span></div>";
    }).join("");
    var peak = document.getElementById("peak");
    peak.classList.toggle("on", s.peak && s.peak.multiplier > 1);
    peak.innerHTML = s.peak ? t(s.peak.en, s.peak.id) + " ×" + s.peak.multiplier : "";
  }

  function renderTable(items) {
    document.getElementById("port-rows").innerHTML = items.map(function (p) {
      var r = p.latest || {};
      return '<tr data-id="' + esc(p.id) + '"' + (p.id === selected ? ' class="selected"' : "") + ">" +
        "<td><b>" + esc(p.name) + '</b> <span class="muted small">→ ' + esc(p.destination.name) + "</span></td>" +
        "<td>" + statusTag(p.latest) + '</td><td class="num">' + num(r.queue_car) + '</td><td class="num">' + num(r.queue_truck) +
        '</td><td class="num">' + num(r.queue_motorcycle) + '</td><td class="num' + (r.wait_hours >= 3 ? " bad" : "") + '"><b>' + hours(r.wait_hours) +
        '</b></td><td class="num">' + fmt(r.wave, 1) + " m</td></tr>";
    }).join("");
  }

  async function renderDetail(p) {
    var r = p.latest || {};
    document.getElementById("d-name").textContent = p.name + " → " + p.destination.name;
    document.getElementById("d-where").innerHTML = esc(p.city + ", " + p.province) + " · " + esc(p.strait) + " · " +
      t("a departure every ", "keberangkatan tiap ") + p.headway_minutes + t(" min, crossing ", " menit, penyeberangan ") + hours(p.crossing_hours);
    document.getElementById("d-status").innerHTML = statusTag(r);
    document.getElementById("d-wait").textContent = r.wait_hours == null ? "–" : hours(r.wait_hours);
    document.getElementById("d-banner").innerHTML = r.suspended ?
      '<div class="banner"><b>' + t("Sailing suspended", "Pelayaran ditunda") + "</b> · " + t("waves ", "gelombang ") + fmt(r.wave, 1) + " m, " +
      t("wind ", "angin ") + fmt(r.wind, 0) + t(" kn. The wait shown is the time needed once ferries sail again.",
        " knot. Waktu tunggu yang ditampilkan berlaku setelah kapal kembali berlayar.") + "</div>" : "";
    var params = CATS.map(function (c) {
      var over = r.waits && r.waits[c[0]] >= 3;
      return '<div class="param' + (over ? " over" : "") + '"><span><i class="cat c-' + c[0] + '"></i>' + t(c[1], c[2]) + "</span><b>" +
        num(r["queue_" + c[0]]) + "</b> <small>" + t("wait ", "tunggu ") + hours(r.waits && r.waits[c[0]]) + "</small></div>";
    });
    params.push('<div class="param"><span>' + t("Waves", "Gelombang") + "</span><b>" + fmt(r.wave, 1) + "</b> <small>m</small></div>");
    params.push('<div class="param"><span>' + t("Wind", "Angin") + "</span><b>" + fmt(r.wind, 0) + "</b> <small>" + t("knots", "knot") + "</small></div>");
    params.push('<div class="param"><span>' + t("Arrived · boarded", "Datang · naik") + "</span><b>" + num(r.arrived) + " · " + num(r.boarded) +
      "</b> <small>" + t("last 15 min", "15 menit terakhir") + "</small></div>");
    document.getElementById("d-params").innerHTML = params.join("");

    var detail = await api("ports/" + p.id) || p;
    document.getElementById("d-next").innerHTML = '<b class="small">' + t("Next:", "Berikutnya:") + "</b>" +
      (detail.next_departures || []).slice(0, 4).map(function (d) {
        return '<span class="s-' + d.status + '">' + esc(clock(d.scheduled, d.from_port)) + " · " + esc(d.vessel) + "</span>";
      }).join("");

    var history = await api("ports/" + p.id + "/history?hours=72") || [];
    var lang = root.dataset.lang;
    var labels = history.map(function (h) { return clock(h.timestamp, p.id, true); });
    var datasets = CATS.map(function (c) {
      return { type: "line", label: lang === "id" ? c[2] : c[1], data: history.map(function (h) { return h["queue_" + c[0]]; }),
        borderColor: css("--" + c[0]), backgroundColor: css("--" + c[0]) + "55", fill: true, stack: "q",
        pointRadius: 0, borderWidth: 1.5, tension: 0.25, yAxisID: "y" };
    });
    datasets.push({ type: "line", label: lang === "id" ? "Gelombang (m)" : "Waves (m)", data: history.map(function (h) { return h.wave; }),
      borderColor: css("--wave"), borderDash: [4, 3], pointRadius: 0, borderWidth: 1.5, yAxisID: "y1" });
    if (chart) chart.destroy();
    chart = new window.Chart(document.getElementById("d-chart"), {
      data: { labels: labels, datasets: datasets },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { labels: { boxWidth: 12, color: css("--muted") } } },
        scales: {
          x: { ticks: { maxTicksLimit: 6, color: css("--muted") }, grid: { display: false } },
          y: { stacked: true, beginAtZero: true, title: { display: true, text: lang === "id" ? "kendaraan antre" : "vehicles queuing" },
            ticks: { color: css("--muted") }, grid: { color: css("--line") } },
          y1: { position: "right", min: 0, suggestedMax: 3, title: { display: true, text: "m" }, ticks: { color: css("--muted") }, grid: { display: false } }
        }
      }
    });
  }

  function renderBoard(deps) {
    var rows = (deps.upcoming || []).map(function (d) { return [d, true]; })
      .concat((deps.recent || []).map(function (d) { return [d, false]; }));
    document.getElementById("board-rows").innerHTML = rows.slice(0, 120).map(function (x) {
      var d = x[0], st = DEP_STATUS[d.status] || [d.status, d.status];
      var load = d.load_factor == null ? '<span class="muted">–</span>' :
        '<span class="loadbar"><i style="--lvl:' + d.load_factor + '%"></i></span>' + fmt(d.load_factor, 0) + "%";
      return "<tr" + (x[1] ? ' class="upcoming"' : "") + "><td>" + esc(clock(d.scheduled, d.from_port)) + "</td><td>" +
        esc(d.from_name) + " → " + esc(d.to_name) + "</td><td>" + esc(d.vessel) + '</td><td><span class="status s-' + d.status + '">' +
        t(st[0], st[1]) + "</span></td><td>" + load + "</td></tr>";
    }).join("");
  }

  function renderRoutes(routes) {
    var names = {};
    portsCache.forEach(function (p) { names[p.id] = p.name; });
    document.getElementById("routes").innerHTML = routes.map(function (r) {
      var vessels = r.vessels.map(function (v) {
        var s = VESSEL_STATE[v.state] || VESSEL_STATE.unknown;
        var where = v.state === "sailing" ? names[v.from] + " → " + names[v.to] : names[v.at] || "";
        return '<span class="s-' + v.state + '" title="' + esc(v.name) + '">' + esc(v.name.replace("KMP ", "")) + ' · <span class="muted">' +
          t(s[0], s[1]) + " " + esc(where) + "</span></span>";
      }).join("");
      return '<div class="route-card s-' + r.weather + '"><h3>' + esc(r.names.join(" – ")) + ' <span class="status s-' + r.weather + '">' +
        lbl(r.weather_label) + '</span></h3><div class="facts">' + esc(r.strait) + " · " + t("waves ", "gelombang ") + fmt(r.wave, 1) + " m · " +
        t("wind ", "angin ") + fmt(r.wind, 0) + " kn · " + r.departed + t(" sailings", " pelayaran") +
        (r.cancelled ? ", " + r.cancelled + t(" held", " ditunda") : "") + " · " + t("load ", "muatan ") + fmt(r.load_factor, 0) + "% · " +
        num(r.vehicles_carried) + t(" vehicles", " kendaraan") + '</div><div class="vessels">' + vessels + "</div></div>";
    }).join("");
  }

  // ---- wiring -----------------------------------------------------------
  function select(id) {
    var p = portsCache.find(function (x) { return x.id === id; });
    if (!p) return;
    selected = id;
    document.querySelectorAll("#port-rows tr").forEach(function (tr) { tr.classList.toggle("selected", tr.dataset.id === id); });
    renderDetail(p);
    document.dispatchEvent(new CustomEvent("fp:selected", { detail: p }));
  }

  document.getElementById("port-rows").addEventListener("click", function (e) {
    var tr = e.target.closest("tr");
    if (tr) select(tr.dataset.id);
  });
  document.addEventListener("fp:select", function (e) { select(e.detail); });

  async function refresh() {
    var results = await Promise.all([api("ports"), api("summary"), api("departures?hours=12"), api("routes")]);
    portsCache = results[0] || [];
    portsCache.forEach(function (p) { portTz[p.id] = p.tz; });
    renderKpis(results[1]);
    renderTable(portsCache);
    renderBoard(results[2] || {});
    renderRoutes(results[3] || []);
    var latest = portsCache.map(function (p) { return p.latest && p.latest.timestamp; }).filter(Boolean).sort().pop();
    document.getElementById("updated").textContent = latest ? new Date(latest).toLocaleString() : "–";
    if (!selected && results[1].longest_wait) selected = results[1].longest_wait.port_id;
    select(selected);
    document.dispatchEvent(new CustomEvent("fp:data", { detail: { ports: portsCache, routes: results[3] || [], api: api } }));
  }

  refresh();
  setInterval(function () { if (!demo) refresh(); }, 60000);
})();
