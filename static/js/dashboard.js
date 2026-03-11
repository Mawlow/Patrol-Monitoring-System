(function () {
    const POLL_INTERVAL_MS = 5000;
    const RECENT_SECONDS = 300;
    const DEFAULT_CENTER = [10.3157, 123.8854];
    const DEFAULT_ZOOM = 13;
    let map = null;
    let markersLayer = null;
    let alertsPieChart = null;

    function createMarkerIcon() {
        var color = "#22c55e";
        var html = '<div style="width:18px;height:18px;border-radius:50%;background:' + color + ';border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,0.3);"></div>';
        return L.divIcon({ html: html, className: "patrol-marker", iconSize: [18, 18], iconAnchor: [9, 9] });
    }

    function initMap() {
        map = L.map("map").setView(DEFAULT_CENTER, DEFAULT_ZOOM);
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>', maxZoom: 19 }).addTo(map);
        markersLayer = L.layerGroup().addTo(map);
    }

    function formatTime(isoString) {
        if (!isoString) return "—";
        return new Date(isoString).toLocaleString(undefined, { dateStyle: "short", timeStyle: "medium" });
    }

    function googleMapsUrl(lat, lng) {
        return "https://www.google.com/maps?q=" + encodeURIComponent(lat + "," + lng);
    }

    function escapeHtml(text) {
        var div = document.createElement("div");
        div.textContent = text;
        return div.innerHTML;
    }

    function createPopupContent(alert) {
        var time = formatTime(alert.created_at);
        var gUrl = googleMapsUrl(alert.latitude, alert.longitude);
        return '<div class="space-y-2 popup-alert" data-alert-id="' + alert.id + '">' +
            '<div class="flex items-center gap-2"><span class="status-dot recent"></span><span class="font-semibold text-slate-800 dark:text-slate-100">' + escapeHtml(alert.device_id) + "</span></div>" +
            "<p class=\"text-sm text-slate-600 dark:text-slate-400\"><strong>Coordinates:</strong> " + alert.latitude.toFixed(5) + ", " + alert.longitude.toFixed(5) + "</p>" +
            "<p class=\"text-sm text-slate-600 dark:text-slate-400\"><strong>Time:</strong> " + escapeHtml(time) + "</p>" +
            '<div class="flex flex-wrap gap-2 mt-2">' +
            '<a href="' + escapeHtml(gUrl) + '" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-sm font-medium transition-colors">Open in Google Maps</a>' +
            '<button type="button" class="acknowledge-btn inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-green-600 hover:bg-green-700 text-white text-sm font-medium transition-colors" data-alert-id="' + alert.id + '">Acknowledge</button>' +
            "</div></div>";
    }

    function updateMap(alerts, recentDeviceIds) {
        if (!markersLayer) return;
        markersLayer.clearLayers();
        var seen = new Set();
        alerts.forEach(function (alert) {
            var key = alert.device_id + "_" + alert.id;
            if (seen.has(key)) return;
            seen.add(key);
            var marker = L.marker([alert.latitude, alert.longitude], { icon: createMarkerIcon() });
            var popup = L.popup({ maxWidth: 320 }).setContent(createPopupContent(alert));
            marker.bindPopup(popup);
            markersLayer.addLayer(marker);
        });
        markersLayer.eachLayer(function (layer) {
            if (layer.getPopup()) {
                layer.on("popupopen", function () {
                    var el = layer.getPopup().getElement();
                    if (el) {
                        var btn = el.querySelector(".acknowledge-btn");
                        if (btn) btn.onclick = function () { acknowledgeAlert(parseInt(btn.getAttribute("data-alert-id"), 10)); };
                    }
                });
            }
        });
    }

    function acknowledgeAlert(alertId) {
        fetch("/api/alerts/" + alertId + "/acknowledge", { method: "POST", credentials: "same-origin" })
            .then(function (res) {
                if (res.ok) fetchAlerts();
                else res.json().then(function (data) { if (data && data.error) alert(data.error); });
            })
            .catch(function () { alert("Failed to acknowledge"); });
    }

    function renderAlertsList(alerts, recentDeviceIds) {
        var container = document.getElementById("alerts-list");
        if (!container) return;
        if (!alerts.length) {
            container.innerHTML = "<p class=\"p-4 text-slate-500 dark:text-slate-400 text-sm\">No active alerts.</p>";
            return;
        }
        container.innerHTML = alerts.slice(0, 20).map(function (alert) {
            return '<div class="alert-item px-4 py-3 flex items-start gap-3 hover:bg-slate-50 dark:hover:bg-slate-700/50 transition-colors flex-wrap">' +
                '<span class="status-dot recent mt-1.5"></span>' +
                "<div class=\"min-w-0 flex-1\"><p class=\"font-medium text-slate-800 dark:text-slate-100 truncate\">" + escapeHtml(alert.device_id) + "</p><p class=\"text-sm text-slate-500 dark:text-slate-400\">" + escapeHtml(formatTime(alert.created_at)) + "</p></div>" +
                '<button type="button" class="acknowledge-btn ml-auto px-3 py-1.5 rounded-lg bg-green-600 hover:bg-green-700 text-white text-xs font-medium transition-colors flex-shrink-0" data-alert-id="' + alert.id + '">Acknowledge</button>' +
                "</div>";
        }).join("");
        container.querySelectorAll(".acknowledge-btn").forEach(function (btn) {
            btn.addEventListener("click", function () { acknowledgeAlert(parseInt(btn.getAttribute("data-alert-id"), 10)); });
        });
    }

    function updatePieChart(active, acknowledged) {
        var canvas = document.getElementById("alerts-pie-chart");
        if (!canvas || typeof Chart === "undefined") return;
        var a = active || 0, b = acknowledged || 0, total = a + b;
        if (!alertsPieChart) {
            alertsPieChart = new Chart(canvas.getContext("2d"), {
                type: "pie",
                data: {
                    labels: ["Active", "Acknowledged"],
                    datasets: [{ data: [a, b], backgroundColor: ["rgb(34, 197, 94)", "rgb(148, 163, 184)"], borderWidth: 0 }],
                },
                options: { responsive: true, maintainAspectRatio: true, aspectRatio: 1.2, plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (ctx) { var v = ctx.raw; var p = total ? Math.round((v / total) * 100) : 0; return ctx.label + ": " + v + " (" + p + "%)"; } } } } },
            });
        } else {
            alertsPieChart.data.datasets[0].data = [a, b];
            alertsPieChart.update("none");
        }
    }

    function updateStats(data) {
        var totalEl = document.getElementById("stat-total-alerts");
        var devicesEl = document.getElementById("stat-devices");
        var lastEl = document.getElementById("stat-last-update");
        var active = data.total_count ?? 0;
        var acknowledged = data.acknowledged_count ?? 0;
        if (totalEl) totalEl.textContent = active + acknowledged;
        if (devicesEl) devicesEl.textContent = (data.recent_device_ids && data.recent_device_ids.length) ?? "—";
        if (lastEl) lastEl.textContent = formatTime(new Date().toISOString());
        updatePieChart(active, acknowledged);
    }

    function fetchAlerts() {
        fetch("/api/alerts?limit=100&recent_seconds=" + RECENT_SECONDS, { credentials: "same-origin" })
            .then(function (res) {
                var ct = (res.headers.get("content-type") || "").toLowerCase();
                if (!res.ok || !ct.includes("application/json")) { window.location.href = "/login"; return; }
                return res.json();
            })
            .then(function (data) {
                if (!data) return;
                updateStats(data);
                renderAlertsList(data.alerts || [], data.recent_device_ids || []);
                updateMap(data.alerts || [], data.recent_device_ids || []);
            })
            .catch(function (err) {
                console.error("Failed to fetch alerts:", err);
                var listEl = document.getElementById("alerts-list");
                if (listEl) listEl.innerHTML = "<p class=\"p-4 text-red-500 text-sm\">Failed to load alerts.</p>";
            });
    }

    function init() {
        if (document.getElementById("map")) initMap();
        fetchAlerts();
        setInterval(fetchAlerts, POLL_INTERVAL_MS);
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
})();
