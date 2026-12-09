// Location picker on the report form: tap the map or use the device's
// location to fill the hidden latitude/longitude fields.
(function () {
  var el = document.getElementById("pick-map");
  if (!el || !window.L) return;
  var t = window.SEMA_I18N || {};
  var latInput = document.getElementById("id_latitude");
  var lngInput = document.getElementById("id_longitude");
  var status = document.getElementById("pin-status");
  var clearBtn = document.getElementById("clear-pin");
  var bounds = L.latLngBounds([-1.45, 36.65], [-1.16, 37.11]);

  var map = L.map(el, { maxBounds: bounds.pad(0.2), scrollWheelZoom: false }).setView([-1.286, 36.817], 12);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors"
  }).addTo(map);

  var marker = null;

  function setPin(latlng, zoom) {
    if (!bounds.contains(latlng)) {
      status.textContent = t.outside || "";
      return;
    }
    if (!marker) {
      marker = L.marker(latlng, { draggable: true }).addTo(map);
      marker.on("dragend", function () { setPin(marker.getLatLng()); });
    } else {
      marker.setLatLng(latlng);
    }
    latInput.value = latlng.lat.toFixed(6);
    lngInput.value = latlng.lng.toFixed(6);
    status.textContent = t.pinned || "";
    clearBtn.hidden = false;
    if (zoom) map.setView(latlng, zoom);
  }

  map.on("click", function (e) { setPin(e.latlng); });

  clearBtn.addEventListener("click", function () {
    if (marker) { map.removeLayer(marker); marker = null; }
    latInput.value = ""; lngInput.value = "";
    status.textContent = ""; clearBtn.hidden = true;
  });

  document.getElementById("locate-me").addEventListener("click", function () {
    if (!navigator.geolocation) { status.textContent = t.locateFailed || ""; return; }
    status.textContent = t.locating || "";
    navigator.geolocation.getCurrentPosition(
      function (pos) { setPin(L.latLng(pos.coords.latitude, pos.coords.longitude), 17); },
      function () { status.textContent = t.locateFailed || ""; },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });

  // Restore a pin after a form error.
  if (latInput.value && lngInput.value) {
    setPin(L.latLng(parseFloat(latInput.value), parseFloat(lngInput.value)), 16);
  }
})();
