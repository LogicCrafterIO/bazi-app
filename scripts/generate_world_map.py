#!/usr/bin/env python3
"""Build the self-hosted picker asset (Python 3.10+).

Reproduce from the repository root with the pinned offline city dataset:
    uv run --no-project --with geonamescache==3.0.2 python scripts/generate_world_map.py
Or install geonamescache==3.0.2 in an environment and run the script there.

Made with Natural Earth, 1:110m Admin 0 Countries, release v5.1.2 (public domain):
https://www.naturalearthdata.com/about/terms-of-use/
https://github.com/nvkelso/natural-earth-vector/releases/tag/v5.1.2
Only the pinned country GeoJSON is downloaded at build time.

City data: GeoNames (CC BY 4.0), via geonamescache's bundled cities15000 and
countryInfo datasets. Filtered and rounded here for use in a world map picker.
https://www.geonames.org/export/ · https://creativecommons.org/licenses/by/4.0/
https://pypi.org/project/geonamescache/3.0.2/
"""

import json
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from unicodedata import normalize
from urllib.request import urlopen

from geonamescache import GeonamesCache


COUNTRIES_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "v5.1.2/geojson/ne_110m_admin_0_countries.geojson"
)
COUNTRIES_SHA256 = "6866c877d39cba9c357620878839b336d569f8c662d3cfab4cb1dbe2d39c977f"
GEONAMESCACHE_VERSION = "3.0.2"
MIN_CITY_POPULATION = 175_000  # Leaves room for capitals within the 350 KB budget.
OUTPUT = Path(__file__).resolve().parents[1] / "bazi_app/static/world-map.json"


def download_countries():
    with urlopen(COUNTRIES_URL, timeout=30) as response:
        data = response.read()
    if sha256(data).hexdigest() != COUNTRIES_SHA256:
        raise ValueError("Natural Earth GeoJSON did not match the pinned release checksum")
    return json.loads(data)["features"]


def svg_number(value):
    return f"{value:.2f}".rstrip("0").rstrip(".") if value else "0"


def ring_path(ring):
    # Each closed GeoJSON ring is already cut at the antimeridian. Preserve
    # separate SVG subpaths, including holes, with lon/-lat in -180 -90 360 180.
    points = []
    for lon, lat in ring:
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError(f"Out-of-bounds Natural Earth coordinate: {lon}, {lat}")
        point = round(lon, 2), round(-lat, 2)
        if not points or points[-1] != point:
            points.append(point)
    if points[0] == points[-1]:
        points.pop()  # SVG's Z closes the ring.
    if len(set(points)) < 3:
        return ""  # Subpixel sliver (e.g. a tiny North Korea border fragment).

    commands = []
    for index, (lon, y) in enumerate(points):
        prev_lon, prev_y = points[index - 1]
        if abs(lon - prev_lon) > 180:
            # Antarctica has a legitimate edge along the bottom of the viewBox.
            # Subdivide it; reject any unexpected uncut crossing elsewhere.
            if y != 90 or prev_y != 90:
                raise ValueError(f"Uncut antimeridian edge: {points[index - 1]}, {(lon, y)}")
            commands.append(("M" if not commands else "L") + "0,90")
        commands.append(("M" if not commands else "L") + f"{svg_number(lon)},{svg_number(y)}")
    return "".join(commands) + "Z"


def country_path(geometry):
    if geometry["type"] == "Polygon":
        polygons = [geometry["coordinates"]]
    elif geometry["type"] == "MultiPolygon":
        polygons = geometry["coordinates"]
    else:
        raise ValueError(f"Unexpected Natural Earth geometry: {geometry['type']}")
    return "".join(ring_path(ring) for polygon in polygons for ring in polygon)


def name_key(name):
    return "".join(c for c in normalize("NFKD", name.casefold()) if c.isalnum())


def select_cities(cache):
    capitals = {code: name_key(country["capital"]) for code, country in cache.get_countries().items()}
    best_capitals = {}
    selected = {}
    for city in cache.get_cities().values():
        code = city["countrycode"]
        if code not in capitals or not city["name"] or not city["timezone"]:
            continue
        if not (-90 <= city["latitude"] <= 90 and -180 <= city["longitude"] <= 180):
            continue
        city_id = city["geonameid"]
        population = city["population"]
        if population >= MIN_CITY_POPULATION:
            selected[city_id] = city

        capital = capitals[code]
        if not capital:
            continue
        primary = name_key(city["name"]) == capital
        if primary or any(name_key(alias) == capital for alias in city["alternatenames"]):
            # Prefer a primary-name match to an alias, then the largest city.
            rank = (primary, population, -city_id)
            if code not in best_capitals or rank > best_capitals[code][0]:
                best_capitals[code] = rank, city

    for _, city in best_capitals.values():
        selected[city["geonameid"]] = city
    required = {1735161, 2147714, 1816670, 5128581, 1283240}  # KL, Sydney, Beijing, NYC, Kathmandu.
    if not required <= selected.keys():
        raise ValueError(f"Expected GeoNames IDs missing: {sorted(required - selected.keys())}")
    ordered = sorted(selected.values(), key=lambda c: (c["name"].casefold(), c["countrycode"], c["geonameid"]))
    rows = [
        [c["name"], c["countrycode"], round(c["latitude"], 4), round(c["longitude"], 4), c["timezone"]]
        for c in ordered
    ]
    return rows, len(best_capitals)


def main():
    if version("geonamescache") != GEONAMESCACHE_VERSION:
        raise SystemExit(f"Install geonamescache=={GEONAMESCACHE_VERSION} to reproduce this asset.")
    paths = [country_path(feature["geometry"]) for feature in download_countries()]
    cities, capital_count = select_cities(GeonamesCache(min_city_population=15_000))
    data = json.dumps({"paths": paths, "cities": cities}, ensure_ascii=False, separators=(",", ":"))
    OUTPUT.write_bytes((data + "\n").encode("utf-8"))
    print(f"{OUTPUT.name}: {len(paths)} country paths, {len(cities)} cities "
          f"({capital_count} matched capitals), {OUTPUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
