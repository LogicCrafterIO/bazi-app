/* Self-hosted birthplace map. No geocoder or external tiles are used. */
(() => {
  const dialog = document.getElementById("location-picker");
  const map = document.getElementById("birth-map");
  const land = document.getElementById("map-land");
  const dots = document.getElementById("map-cities");
  const search = document.getElementById("map-city-search");
  const results = document.getElementById("map-city-results");
  const status = document.getElementById("map-status");
  const svgNS = "http://www.w3.org/2000/svg";
  const countries = new Intl.DisplayNames(["en"], { type: "region" });
  const world = [-180, -90, 360, 180];
  const limit = 12;
  let view = [...world];
  let dataPromise, catalog, visibleCities, applyLocation;

  const normalize = (s) => s.normalize("NFC").toLowerCase().normalize("NFD")
    .replace(/(\p{Script=Latin})\p{M}+/gu, "$1");

  function loadMap() {
    if (!dataPromise) {
      dataPromise = fetch(dialog.dataset.mapUrl).then((response) => {
        if (!response.ok) throw new Error("Map unavailable");
        return response.json();
      }).then(({ paths, cities }) => {
        catalog = cities.map(([name, code, lat, lon, timezone]) => {
          const label = `${name}, ${countries.of(code)} (${code})`;
          return { name, lat, lon, timezone, label, key: normalize(label) };
        });
        land.replaceChildren(...paths.map((d) => {
          const path = document.createElementNS(svgNS, "path");
          path.setAttribute("d", d);
          return path;
        }));
      }).catch((error) => {
        dataPromise = undefined;
        catalog = undefined;
        throw error;
      });
    }
    return dataPromise;
  }

  function choose(location) {
    applyLocation(location);
    dialog.close();
  }

  function matches() {
    const query = normalize(search.value.trim());
    if (!query) return catalog;
    const words = query.split(/[\s,]+/).filter(Boolean);
    const found = catalog.filter(({ key }) => words.every((word) => key.includes(word)));
    return found.sort((a, b) => Number(normalize(b.name).startsWith(query)) - Number(normalize(a.name).startsWith(query)));
  }

  function render() {
    if (!catalog) return;
    const [x, y, width, height] = view;
    const found = matches();
    visibleCities = found.filter(({ lon, lat }) => lon >= x && lon <= x + width && -lat >= y && -lat <= y + height);
    // Keep the world view legible; zoom in or filter to show more city dots.
    const cellSize = width / 58;
    const occupied = new Set();
    const markers = [];
    for (const [i, city] of visibleCities.entries()) {
      const { lon, lat, label } = city;
      const cell = `${Math.floor((lon - x) / cellSize)},${Math.floor((-lat - y) / cellSize)}`;
      if (occupied.has(cell)) continue;
      occupied.add(cell);
      const dot = document.createElementNS(svgNS, "circle");
      dot.setAttribute("cx", lon);
      dot.setAttribute("cy", -lat);
      dot.setAttribute("r", width / 200);
      dot.dataset.index = i;
      const title = document.createElementNS(svgNS, "title");
      title.textContent = label;
      dot.append(title);
      markers.push(dot);
    }
    dots.replaceChildren(...markers);
    const filtering = Boolean(search.value.trim());
    const choices = filtering ? found : visibleCities;
    results.replaceChildren(...choices.slice(0, limit).map((city) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-secondary";
      button.textContent = city.label;
      button.addEventListener("click", () => choose(city));
      return button;
    }));
    status.textContent = choices.length
      ? `${Math.min(choices.length, limit)} of ${choices.length} cities shown in the list${filtering ? "" : " for this view"}.`
      : "No matching cities. Clear the filter, pan the map, or click the map to set longitude.";
  }

  function setView(x, y, width) {
    const height = width / 2;
    view = [Math.max(-180, Math.min(180 - width, x)), Math.max(-90, Math.min(90 - height, y)), width, height];
    map.setAttribute("viewBox", view.join(" "));
    render();
  }

  search.addEventListener("input", render);
  dialog.querySelector(".location-toolbar").addEventListener("click", (event) => {
    const action = event.target.dataset.mapView;
    if (!action) return;
    const [x, y, width, height] = view;
    switch (action) {
      case "in":
      case "out": {
        const next = Math.max(2, Math.min(360, width * (action === "in" ? 0.5 : 2)));
        setView(x + (width - next) / 2, y + (height - next / 2) / 2, next);
        break;
      }
      case "left": setView(x - width / 3, y, width); break;
      case "right": setView(x + width / 3, y, width); break;
      case "up": setView(x, y - height / 3, width); break;
      case "down": setView(x, y + height / 3, width); break;
      case "reset": setView(...world); break;
    }
  });

  map.addEventListener("click", (event) => {
    if (!catalog) return;
    const dot = event.target.closest("[data-index]");
    if (dot) return choose(visibleCities[Number(dot.dataset.index)]);
    const transform = map.getScreenCTM();
    if (!transform) return;
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(transform.inverse());
    const [x, y, width, height] = view;
    if (point.x < x || point.x > x + width || point.y < y || point.y > y + height) return;
    const lon = Number(point.x.toFixed(4));
    const lat = Number((-point.y).toFixed(4));
    choose({ lon, label: `Map point (${lat}°, ${lon}°)` });
  });

  window.openBirthplaceMap = (onChoose) => {
    applyLocation = onChoose;
    search.value = "";
    setView(...world);
    dialog.showModal();
    if (!catalog) {
      status.textContent = "Loading map…";
      search.disabled = true;
      loadMap().then(() => {
        search.disabled = false;
        render();
      }).catch(() => {
        status.textContent = "Could not load the map. Reopen to retry, or enter longitude and UTC offset manually.";
      });
    }
  };
})();
