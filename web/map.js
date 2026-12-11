// Port and crossing map, and the alerts panel. Listens to the dashboard's events from app.js.
(function () {
  "use strict";
  var COLORS = { normal: "--normal", busy: "--busy", congested: "--congested", suspended: "--suspended" };
  var LABELS = {
    normal: ["Normal", "Normal"], busy: ["Busy (wait 1 h+)", "Padat (tunggu 1 jam+)"],
    congested: ["Congested (wait 3 h+ or long queue)", "Macet (tunggu 3 jam+ atau antrean panjang)"],
    suspended: ["Sailing suspended", "Pelayaran ditunda"]
  };
  var KINDS = {
    long_queue: ["Long queue", "Antrean panjang"], long_wait: ["Long wait", "Tunggu lama"], suspended: ["Sailing suspended", "Pelayaran ditunda"]
  };
  var map = null;
  var markers = {};
  var lines = {};

  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function t(en, id) { return '<span class="t-en">' + esc(en) + '</span><span class="t-id">' + esc(id) + "</span>"; }
  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function color(status) { return css(COLORS[status] || "--muted"); }
  function hours(h) { return h == null ? "–" : h < 1 ? Math.round(h * 60) + " min" : h.toFixed(1) + " h"; }

  function drawMap(ports, routes) {
    if (!window.L) return;
    var byId = {};
    ports.forEach(function (p) { byId[p.id] = p; });
    if (!map) {
      map = window.L.map("map", { scrollWheelZoom: false }).setView([-6.5, 113], 5);
      window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 13, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
      }).addTo(map);
      map.fitBounds(ports.map(function (p) { return [p.lat, p.lon]; }), { padding: [30, 30] });
      document.getElementById("legend").innerHTML = Object.keys(LABELS).map(function (k) {
        return '<span class="status s-' + k + '">' + t(LABELS[k][0], LABELS[k][1]) + "</span>";
      }).join("") + '<span class="muted">' + t("dashed line = crossing on hold", "garis putus-putus = lintasan ditunda") + "</span>";
    }
    routes.forEach(function (r) {
      var a = byId[r.ports[0]], b = byId[r.ports[1]];
      var held = r.weather === "suspended";
      var style = { color: held ? color("suspended") : r.weather === "caution" ? color("busy") : css("--accent"),
        weight: 4, opacity: 0.85, dashArray: held ? "8 8" : null };
      var tip = "<b>" + esc(r.names.join(" – ")) + "</b><br>" + esc(r.strait) + " · " + t(r.weather_label.en, r.weather_label.id) +
        "<br>" + t("Waves ", "Gelombang ") + (r.wave == null ? "–" : r.wave.toFixed(1)) + " m · " + t("wind ", "angin ") +
        (r.wind == null ? "–" : Math.round(r.wind)) + " kn";
      if (lines[r.id]) lines[r.id].setStyle(style).setPopupContent(tip);
      else lines[r.id] = window.L.polyline([[a.lat, a.lon], [b.lat, b.lon]], style).bindPopup(tip).addTo(map);
    });
    ports.forEach(function (p) {
      var r = p.latest;
      var c = color(r ? r.status : null);
      var radius = r ? Math.max(7, Math.min(22, 6 + Math.sqrt(r.vehicles) / 2)) : 7;
      var popup = "<b>" + esc(p.name) + "</b> → " + esc(p.destination.name) + "<br>" + esc(p.city + ", " + p.province) +
        (r ? "<br>" + t(r.status_label.en, r.status_label.id) + " · " + r.vehicles + t(" vehicles", " kendaraan") +
          "<br>" + t("Estimated wait ", "Perkiraan tunggu ") + "<b>" + hours(r.wait_hours) + "</b>" : "");
      if (markers[p.id]) {
        markers[p.id].setStyle({ color: c, fillColor: c }).setRadius(radius).setPopupContent(popup);
      } else {
        markers[p.id] = window.L.circleMarker([p.lat, p.lon], { radius: radius, color: c, fillColor: c, fillOpacity: 0.75, weight: 2 })
          .bindPopup(popup).addTo(map)
          .on("click", function () { document.dispatchEvent(new CustomEvent("fp:select", { detail: p.id })); });
      }
    });
  }

  function drawAlerts(alerts) {
    var active = alerts.filter(function (a) { return a.active; }).length;
    document.getElementById("alert-count").innerHTML = active + t(" active · ", " aktif · ") + alerts.length + t(" total", " total");
    var list = document.getElementById("alerts");
    if (!alerts.length) {
      list.innerHTML = '<li class="empty">' + t("No long queues, long waits or weather holds in the last 24 hours.",
        "Tidak ada antrean panjang, tunggu lama, atau penundaan cuaca dalam 24 jam terakhir.") + "</li>";
      return;
    }
    list.innerHTML = alerts.slice(0, 80).map(function (a) {
      var what = a.kind === "long_queue" ? t("Up to ", "Hingga ") + a.vehicles + t(" vehicles waiting (limit ", " kendaraan antre (batas ") + a.limit + ")" :
        a.kind === "long_wait" ? t("Estimated wait up to ", "Perkiraan tunggu hingga ") + hours(a.wait_hours) :
        esc(a.route) + ": " + t("waves up to ", "gelombang hingga ") + a.wave.toFixed(1) + " m, " + t("wind ", "angin ") + Math.round(a.wind) + " kn";
      var cls = a.kind === "suspended" ? "s-suspended" : "s-congested";
      return '<li data-id="' + esc(a.port_id) + '"' + (a.active ? "" : ' style="opacity:.7"') + '><span class="when">' +
        esc(new Date(a.start).toLocaleString()) + (a.end ? " → " + esc(new Date(a.end).toLocaleTimeString()) : " · " + t("ongoing", "berlangsung")) + "</span>" +
        "<span><b>" + esc(a.kind === "suspended" ? a.route : a.port) + '</b> <span class="status ' + cls + '">' + t(KINDS[a.kind][0], KINDS[a.kind][1]) +
        '</span></span><span class="what">' + what + "</span></li>";
    }).join("");
  }

  document.getElementById("alerts").addEventListener("click", function (e) {
    var li = e.target.closest("li[data-id]");
    if (li) document.dispatchEvent(new CustomEvent("fp:select", { detail: li.dataset.id }));
  });

  document.addEventListener("fp:data", async function (e) {
    drawMap(e.detail.ports, e.detail.routes);
    drawAlerts(await e.detail.api("alerts?hours=24") || []);
  });

  document.addEventListener("fp:selected", function (e) {
    var m = markers[e.detail.id];
    if (m && map) { map.panTo(m.getLatLng()); m.openPopup(); }
  });
})();
