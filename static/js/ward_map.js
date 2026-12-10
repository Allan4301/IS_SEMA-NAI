// Public ward map: plots reports from the GeoJSON endpoint.
(function () {
  var el = document.getElementById("ward-map");
  if (!el || !window.L) return;
  var colours = {
    received: "#6B7780",
    assigned: "#2A5DB0",
    in_progress: "#E0A100",
    resolved: "#0A7D4B",
    closed: "#3D4449"
  };
  var map = L.map(el, { scrollWheelZoom: false }).setView([-1.286, 36.817], 12);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors"
  }).addTo(map);

  fetch(el.dataset.src, { headers: { Accept: "application/json" } })
    .then(function (r) { return r.json(); })
    .then(function (data) {
      var layer = L.geoJSON(data, {
        pointToLayer: function (feature, latlng) {
          return L.circleMarker(latlng, {
            radius: 8, weight: 2, color: "#1A1D1F",
            fillColor: colours[feature.properties.status] || "#6B7780", fillOpacity: 0.95
          });
        },
        onEachFeature: function (feature, marker) {
          var p = feature.properties;
          var box = document.createElement("div");
          var link = document.createElement("a");
          link.href = p.url; link.textContent = p.reference;
          var line = document.createElement("p");
          line.textContent = p.category + ", " + p.status_label;
          box.appendChild(link); box.appendChild(line);
          marker.bindPopup(box);
        }
      }).addTo(map);
      if (data.features.length) map.fitBounds(layer.getBounds().pad(0.3), { maxZoom: 16 });
    })
    .catch(function () { /* Map stays centred on Nairobi if data fails to load. */ });
})();
