(function () {
    const POLL_INTERVAL_MS = 3000;
    /** Poll device positions more often so the map follows movement smoothly (requires sender WiFi tracking). */
    const TRACK_POLL_INTERVAL_MS = 1200;
    const TRAIL_VERTEX_MIN_M = 6;
    const TRAIL_MAX_POINTS = 120;
    const MOVE_DETECT_MIN_M = 3;
    const RECENT_SECONDS = 300;
    var previousAlertIds = new Set();
    var toastTimeoutIds = [];
    // Map focused on Cebu City, Philippines (fallback when there are no alerts)
    const DEFAULT_CENTER = [10.3157, 123.8854];
    const DEFAULT_ZOOM = 13;
    let map = null;
    let markersLayer = null;
    let trackingLayer = null;
    /** Respondent base marker + polylines to emergencies (driving route when OSRM succeeds). */
    let respondentRoutesLayer = null;
    var routeRequestGeneration = 0;
    let alertsPieChart = null;
    /** Latest patroller positions from API (for "Center on device" button). */
    var latestTracks = [];
    /** device_id -> [{ la, lo }, ...] for green trail (browser session). */
    var trailsByDevice = {};
    /** device_id -> last poll position for motion detection between dashboard polls. */
    var trackPollPrev = {};

    function createMarkerIcon() {
        var color = "#ef4444";
        var html = '<div style="width:18px;height:18px;border-radius:50%;background:' + color + ';border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,0.3);"></div>';
        return L.divIcon({ html: html, className: "patrol-marker", iconSize: [18, 18], iconAnchor: [9, 9] });
    }

    function haversineM(lat1, lon1, lat2, lon2) {
        var R = 6371000;
        var r1 = lat1 * 0.017453292519943295;
        var r2 = lat2 * 0.017453292519943295;
        var d1 = (lat2 - lat1) * 0.017453292519943295;
        var d2 = (lon2 - lon1) * 0.017453292519943295;
        var s = Math.sin(d1 / 2) * Math.sin(d1 / 2) + Math.cos(r1) * Math.cos(r2) * Math.sin(d2 / 2) * Math.sin(d2 / 2);
        return 2 * R * Math.asin(Math.min(1, Math.sqrt(s)));
    }

    function createTrackingIcon(isMoving) {
        var pulseClass = isMoving ? " patrol-track-marker-moving" : "";
        var html = '<div class="patrol-track-dot' + pulseClass + '" style="width:16px;height:16px;border-radius:50%;background:#22c55e;border:2px solid #fff;box-shadow:0 0 0 3px rgba(34,197,94,0.35),0 1px 3px rgba(0,0,0,0.3);"></div>';
        return L.divIcon({ html: html, className: "patrol-marker", iconSize: [16, 16], iconAnchor: [8, 8] });
    }

    function createRespondentIcon() {
        var html = '<div style="width:20px;height:20px;border-radius:50%;background:#ea580c;border:2px solid #fff;box-shadow:0 0 0 3px rgba(234,88,12,0.4),0 1px 3px rgba(0,0,0,0.3);"></div>';
        return L.divIcon({ html: html, className: "patrol-marker", iconSize: [20, 20], iconAnchor: [10, 10] });
    }

    function initMap() {
        map = L.map("map").setView(DEFAULT_CENTER, DEFAULT_ZOOM);
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>', maxZoom: 19 }).addTo(map);
        trackingLayer = L.layerGroup().addTo(map);
        respondentRoutesLayer = L.layerGroup().addTo(map);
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

    function createPopupContent(alert, respondent) {
        var time = formatTime(alert.created_at);
        var gUrl = googleMapsUrl(alert.latitude, alert.longitude);
        var dirUrl = "";
        if (respondent) {
            var rla = Number(respondent.latitude), rlo = Number(respondent.longitude);
            if (isFinite(rla) && isFinite(rlo)) {
                dirUrl = "https://www.google.com/maps/dir/?api=1&origin=" + encodeURIComponent(rla + "," + rlo) + "&destination=" + encodeURIComponent(alert.latitude + "," + alert.longitude);
            }
        }
        var routeBlock = "";
        if (dirUrl) {
            routeBlock = '<p class="text-xs text-slate-500 dark:text-slate-400 mt-1">Emergency location. Orange line on the map: route from respondent base.</p>' +
                '<a href="' + escapeHtml(dirUrl) + '" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-orange-600 hover:bg-orange-700 text-white text-sm font-medium transition-colors">Directions from respondent</a>';
        }
        return '<div class="space-y-2 popup-alert" data-alert-id="' + alert.id + '">' +
            '<div class="flex items-center gap-2"><span class="status-dot recent"></span><span class="font-semibold text-slate-800 dark:text-slate-100">' + escapeHtml(alert.device_id) + "</span></div>" +
            "<p class=\"text-sm text-slate-600 dark:text-slate-400\"><strong>Emergency location:</strong> " + alert.latitude.toFixed(5) + ", " + alert.longitude.toFixed(5) + "</p>" +
            "<p class=\"text-sm text-slate-600 dark:text-slate-400\"><strong>Time:</strong> " + escapeHtml(time) + "</p>" +
            routeBlock +
            '<div class="flex flex-wrap gap-2 mt-2">' +
            '<a href="' + escapeHtml(gUrl) + '" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-sm font-medium transition-colors">Open in Google Maps</a>' +
            '<button type="button" class="acknowledge-btn inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-green-600 hover:bg-green-700 text-white text-sm font-medium transition-colors" data-alert-id="' + alert.id + '">Acknowledge</button>' +
            "</div></div>";
    }

    function updateRespondentAndRoutes(respondent, alerts) {
        if (!respondentRoutesLayer || !map) return;
        respondentRoutesLayer.clearLayers();
        routeRequestGeneration += 1;
        var gen = routeRequestGeneration;
        var rla = respondent && Number(respondent.latitude);
        var rlo = respondent && Number(respondent.longitude);
        if (!respondent || !isFinite(rla) || !isFinite(rlo)) return;
        var respMarker = L.marker([rla, rlo], { icon: createRespondentIcon(), zIndexOffset: 50 });
        var respPopup = '<div class="space-y-1">' +
            '<p class="font-semibold text-slate-800 dark:text-slate-100">Respondent base</p>' +
            '<p class="text-sm text-slate-600 dark:text-slate-400">' + rla.toFixed(5) + ", " + rlo.toFixed(5) + "</p>" +
            '<p class="text-xs text-slate-500 dark:text-slate-400">Set in Settings. Driving routes on the map lead from here to each emergency when routing is available.</p>' +
            '<a href="' + escapeHtml(googleMapsUrl(rla, rlo)) + '" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-amber-500 hover:bg-amber-600 text-white text-xs font-medium transition-colors mt-1">Google Maps</a>' +
            "</div>";
        respMarker.bindPopup(L.popup({ maxWidth: 300 }).setContent(respPopup));
        respondentRoutesLayer.addLayer(respMarker);
        (alerts || []).forEach(function (alert) {
            var tla = Number(alert.latitude), tlo = Number(alert.longitude);
            if (!isFinite(tla) || !isFinite(tlo)) return;
            var straight = [[rla, rlo], [tla, tlo]];
            var fallbackLine = L.polyline(straight, { color: "#ea580c", weight: 3, opacity: 0.45, dashArray: "10 8" });
            respondentRoutesLayer.addLayer(fallbackLine);
            var osrm = "https://router.project-osrm.org/route/v1/driving/" + rlo + "," + rla + ";" + tlo + "," + tla + "?overview=full&geometries=geojson";
            fetch(osrm)
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (gen !== routeRequestGeneration) return;
                    if (!data || data.code !== "Ok" || !data.routes || !data.routes[0] || !data.routes[0].geometry) return;
                    try {
                        respondentRoutesLayer.removeLayer(fallbackLine);
                    } catch (e) {}
                    var raw = data.routes[0].geometry.coordinates;
                    var latLngs = raw.map(function (c) { return [c[1], c[0]]; });
                    respondentRoutesLayer.addLayer(L.polyline(latLngs, { color: "#ea580c", weight: 5, opacity: 0.9 }));
                })
                .catch(function () {});
        });
    }

    function updateMap(alerts, recentDeviceIds, respondent) {
        if (!markersLayer || !map) return;
        markersLayer.clearLayers();
        var seen = new Set();
        (alerts || []).forEach(function (alert) {
            var key = alert.device_id + "_" + alert.id;
            if (seen.has(key)) return;
            seen.add(key);
            var marker = L.marker([alert.latitude, alert.longitude], { icon: createMarkerIcon() });
            var popup = L.popup({ maxWidth: 340 }).setContent(createPopupContent(alert, respondent));
            marker.bindPopup(popup);
            markersLayer.addLayer(marker);
        });
        // Map bounds: see fitMapBounds() after tracking layer updates too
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

    function clearAllAlerts() {
        if (!confirm("Remove all alerts from the dashboard? This cannot be undone.")) return;
        fetch("/api/alerts/clear", { method: "POST", credentials: "same-origin" })
            .then(function (res) {
                if (res.ok) {
                    fetchAlerts();
                } else {
                    res.json().then(function (data) { if (data && data.error) alert(data.error); });
                }
            })
            .catch(function () { alert("Failed to clear alerts"); });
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

    function showNewAlertToast(deviceId) {
        var container = document.getElementById("alert-toast-container");
        if (!container) return;
        var msg = deviceId ? "New alert from " + escapeHtml(deviceId) + " (button pressed)" : "New alert received";
        var el = document.createElement("div");
        el.className = "alert-toast pointer-events-auto px-4 py-3 rounded-lg shadow-lg border border-green-200 dark:border-green-800 bg-green-50 dark:bg-green-900/30 text-green-800 dark:text-green-200 text-sm font-medium";
        el.setAttribute("role", "alert");
        el.textContent = msg;
        container.appendChild(el);
        var tid = setTimeout(function () {
            el.remove();
            toastTimeoutIds = toastTimeoutIds.filter(function (id) { return id !== tid; });
        }, 5000);
        toastTimeoutIds.push(tid);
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
        fetch("/api/alerts?limit=100&recent_seconds=" + RECENT_SECONDS + "&track_stale_seconds=900", { credentials: "same-origin" })
            .then(function (res) {
                var ct = (res.headers.get("content-type") || "").toLowerCase();
                if (!res.ok || !ct.includes("application/json")) { window.location.href = "/login"; return; }
                return res.json();
            })
            .then(function (data) {
                if (!data) return;
                var alerts = data.alerts || [];
                var currentIds = new Set(alerts.map(function (a) { return a.id; }));
                var newIds = [];
                currentIds.forEach(function (id) {
                    if (!previousAlertIds.has(id)) newIds.push(id);
                });
                if (newIds.length > 0 && previousAlertIds.size > 0) {
                    var newest = alerts.find(function (a) { return a.id === Math.max.apply(null, Array.from(newIds)); });
                    showNewAlertToast(newest ? newest.device_id : null);
                }
                previousAlertIds = currentIds;
                updateStats(data);
                renderAlertsList(alerts, data.recent_device_ids || []);
                updateMap(alerts, data.recent_device_ids || [], data.respondent || null);
                updateRespondentAndRoutes(data.respondent || null, alerts);
                updateTrackingMarkers(data.tracks || []);
                // Auto-fit only for emergency alerts — patroller map pan is manual (Center on device)
                fitMapBoundsAlertsOnly(alerts, data.respondent || null);
            })
            .catch(function (err) {
                console.error("Failed to fetch alerts:", err);
                var listEl = document.getElementById("alerts-list");
                if (listEl) listEl.innerHTML = "<p class=\"p-4 text-red-500 text-sm\">Failed to load alerts.</p>";
            });
    }

    function fitMapBoundsAlertsOnly(alerts, respondent) {
        if (!map) return;
        var pts = [];
        (alerts || []).forEach(function (a) {
            var la = Number(a.latitude), lo = Number(a.longitude);
            if (isFinite(la) && isFinite(lo)) pts.push([la, lo]);
        });
        if (respondent) {
            var rla = Number(respondent.latitude), rlo = Number(respondent.longitude);
            if (isFinite(rla) && isFinite(rlo)) pts.push([rla, rlo]);
        }
        if (pts.length === 0) return;
        var b = L.latLngBounds(pts);
        if (b.isValid()) map.fitBounds(b, { maxZoom: 16, padding: [40, 40] });
    }

    function updateCenterDeviceButtonState() {
        var btn = document.getElementById("center-device-btn");
        if (!btn) return;
        var has = (latestTracks || []).some(function (t) {
            return isFinite(Number(t.latitude)) && isFinite(Number(t.longitude));
        });
        // Keep clickable even without tracks so users get the alert instead of a dead control.
        btn.disabled = false;
        btn.setAttribute("aria-disabled", has ? "false" : "true");
        btn.classList.toggle("opacity-50", !has);
        btn.classList.toggle("hover:bg-emerald-700", has);
        btn.title = has
            ? "Pan the map to the patroller’s last reported GPS position (WiFi tracking)"
            : "No live patroller position yet. The device must send GPS over WiFi (tracking). Click to see this message.";
    }

    function centerMapOnDevice() {
        if (!map) return;
        var pts = [];
        (latestTracks || []).forEach(function (t) {
            var la = Number(t.latitude), lo = Number(t.longitude);
            if (isFinite(la) && isFinite(lo)) pts.push([la, lo]);
        });
        if (pts.length === 0) {
            alert("No live patroller position yet. The device must send GPS over WiFi (tracking). Check sender config and GPS fix.");
            return;
        }
        if (pts.length === 1) {
            map.setView(pts[0], 16, { animate: true });
        } else {
            var b = L.latLngBounds(pts);
            if (b.isValid()) map.fitBounds(b, { maxZoom: 16, padding: [40, 40], animate: true });
        }
    }

    function pushTrailPoint(deviceId, la, lo) {
        var arr = trailsByDevice[deviceId] || [];
        if (arr.length === 0) {
            arr.push({ la: la, lo: lo });
        } else {
            var last = arr[arr.length - 1];
            var d = haversineM(last.la, last.lo, la, lo);
            if (d >= TRAIL_VERTEX_MIN_M) {
                arr.push({ la: la, lo: lo });
                while (arr.length > TRAIL_MAX_POINTS) arr.shift();
            } else {
                arr[arr.length - 1] = { la: la, lo: lo };
            }
        }
        trailsByDevice[deviceId] = arr;
    }

    function isDeviceMovingThisPoll(t, la, lo) {
        var seen = new Date(t.last_seen).getTime();
        if (!isFinite(seen) || Date.now() - seen > 22000) return false;
        var prev = trackPollPrev[t.device_id];
        trackPollPrev[t.device_id] = { la: la, lo: lo };
        if (!prev || !isFinite(prev.la) || !isFinite(prev.lo)) return false;
        return haversineM(prev.la, prev.lo, la, lo) >= MOVE_DETECT_MIN_M;
    }

    function updateTrackingMarkers(tracks) {
        latestTracks = tracks || [];
        updateCenterDeviceButtonState();
        if (!trackingLayer || !map) return;
        trackingLayer.clearLayers();
        var ids = new Set();
        (latestTracks).forEach(function (t) { ids.add(t.device_id); });
        Object.keys(trailsByDevice).forEach(function (id) {
            if (!ids.has(id)) delete trailsByDevice[id];
        });
        Object.keys(trackPollPrev).forEach(function (id) {
            if (!ids.has(id)) delete trackPollPrev[id];
        });
        (latestTracks).forEach(function (t) {
            var la = Number(t.latitude);
            var lo = Number(t.longitude);
            if (!isFinite(la) || !isFinite(lo)) return;
            var moving = isDeviceMovingThisPoll(t, la, lo);
            pushTrailPoint(t.device_id, la, lo);
            var trail = trailsByDevice[t.device_id] || [];
            if (trail.length >= 2) {
                var latlngs = trail.map(function (p) { return [p.la, p.lo]; });
                trackingLayer.addLayer(L.polyline(latlngs, {
                    color: "#15803d",
                    weight: 5,
                    opacity: 0.55,
                    lineCap: "round",
                    lineJoin: "round",
                }));
            }
            var lastSeen = formatTime(t.last_seen);
            var gUrl = googleMapsUrl(la, lo);
            var statusLine = moving
                ? '<p class="text-xs font-medium text-emerald-600 dark:text-emerald-400">● Moving (live tracking)</p>'
                : '<p class="text-xs text-slate-500 dark:text-slate-400">○ Live position (WiFi)</p>';
            var popup = '<div class="space-y-1">' +
                '<div class="flex items-center gap-2"><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#22c55e;"></span><span class="font-semibold text-slate-800 dark:text-slate-100">' + escapeHtml(t.device_id) + '</span></div>' +
                statusLine +
                '<p class="text-sm text-slate-600 dark:text-slate-400">' + la.toFixed(5) + ', ' + lo.toFixed(5) + '</p>' +
                '<p class="text-sm text-slate-600 dark:text-slate-400">Last update: ' + escapeHtml(lastSeen) + '</p>' +
                '<p class="text-xs text-slate-500 dark:text-slate-400">Green trail builds as the patrol device moves (session only).</p>' +
                '<a href="' + escapeHtml(gUrl) + '" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-amber-500 hover:bg-amber-600 text-white text-xs font-medium transition-colors mt-1">Google Maps</a>' +
                '</div>';
            var marker = L.marker([la, lo], { icon: createTrackingIcon(moving), zIndexOffset: 400 });
            marker.bindPopup(L.popup({ maxWidth: 300 }).setContent(popup));
            trackingLayer.addLayer(marker);
        });
    }

    function fetchTracks() {
        fetch("/api/tracks?stale_seconds=900", { credentials: "same-origin" })
            .then(function (res) {
                if (!res.ok) {
                    if (res.status === 401) console.warn("Tracks: not logged in");
                    return null;
                }
                return res.json();
            })
            .then(function (data) {
                if (data) {
                    updateTrackingMarkers(data.tracks || []);
                }
            })
            .catch(function (e) { console.warn("Tracks fetch failed", e); });
    }

    function updateReceiverStatus(data) {
        var dot = document.getElementById("receiver-dot");
        var label = document.getElementById("receiver-label");
        var ipEl = document.getElementById("receiver-ip");
        if (!dot || !label) return;
        if (data.connected) {
            dot.className = "inline-block w-3 h-3 rounded-full bg-green-500";
            dot.setAttribute("aria-label", "Connected");
            label.textContent = "Connected";
        } else {
            dot.className = "inline-block w-3 h-3 rounded-full bg-slate-400";
            dot.setAttribute("aria-label", "Not connected");
            label.textContent = data.receiver_ip ? "Not connected" : "Not configured";
        }
        if (ipEl) {
            ipEl.textContent = data.receiver_ip ? "IP: " + data.receiver_ip : "Set receiver IP in Settings";
        }
    }

    function fetchReceiverStatus() {
        fetch("/api/receiver-status", { credentials: "same-origin" })
            .then(function (res) {
                if (!res.ok) return null;
                return res.json();
            })
            .then(function (data) {
                if (data) updateReceiverStatus(data);
            })
            .catch(function () {});
    }

    function init() {
        if (document.getElementById("map")) initMap();
        var centerDevBtn = document.getElementById("center-device-btn");
        if (centerDevBtn) centerDevBtn.addEventListener("click", centerMapOnDevice);
        var clearBtn = document.getElementById("clear-all-alerts-btn");
        if (clearBtn) clearBtn.addEventListener("click", clearAllAlerts);
        fetchAlerts();
        fetchReceiverStatus();
        fetchTracks();
        setInterval(fetchAlerts, POLL_INTERVAL_MS);
        setInterval(fetchReceiverStatus, POLL_INTERVAL_MS);
        setInterval(fetchTracks, TRACK_POLL_INTERVAL_MS);
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
})();
