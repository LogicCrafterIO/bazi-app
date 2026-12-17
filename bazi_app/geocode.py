"""Offline city lookup backed by the GeoNames cities15000 dataset."""
from collections import defaultdict
from functools import lru_cache
import unicodedata

from geonamescache import GeonamesCache


def _normalize(text):
    # Fold Latin accents for queries like "Sao Paulo" without removing marks
    # that are part of the spelling in other scripts.
    chars = []
    latin = False
    for char in unicodedata.normalize("NFKD", text.casefold()):
        if unicodedata.category(char).startswith("M"):
            if not latin:
                chars.append(char)
        else:
            latin = unicodedata.name(char, "").startswith("LATIN ")
            chars.append(char if char.isalnum() else " ")
    return " ".join(unicodedata.normalize("NFC", "".join(chars)).split())


@lru_cache(maxsize=1)
def _catalog():
    cache = GeonamesCache()
    countries = cache.get_countries()
    country_names = {
        _normalize(name): code
        for code, country in countries.items()
        for name in (country["name"], code, country["iso3"])
    }
    country_names.update({"uk": "GB", "u k": "GB", "u s": "US", "u s a": "US", "united states of america": "US"})
    names = defaultdict(list)
    for city in cache.get_cities().values():
        if not city["timezone"] or city["countrycode"] not in countries:
            continue
        primary = _normalize(city["name"])
        names[primary].append((True, city))
        for alias in {_normalize(name) for name in city["alternatenames"]} - {primary, ""}:
            names[alias].append((False, city))
    return names, countries, country_names


def lookup_city(query):
    """Return a city match, optionally narrowed by `City, Country` or ISO code."""
    city_text, comma, country_text = query.partition(",")
    city_key = _normalize(city_text)
    if not city_key:
        raise ValueError("Enter a city name.")

    names, countries, country_names = _catalog()
    country = None
    if comma:
        country = country_names.get(_normalize(country_text))
        if country is None:
            raise ValueError("Use City, Country (for example: Sydney, Australia).")

    candidates = names.get(city_key, ())
    if not comma and city_key in country_names and len(city_key) > 3:
        # Country-only queries must not resolve to an unrelated city or alias.
        code = country_names[city_key]
        if city_key == _normalize(countries[code]["name"]):
            candidates = [(primary, city) for primary, city in candidates if primary and city["countrycode"] == code]
            if not candidates:
                raise ValueError("Enter a city as well as the country (for example: Kuala Lumpur, Malaysia).")

    match = max(
        ((primary, city) for primary, city in candidates if country is None or city["countrycode"] == country),
        key=lambda result: (result[0], result[1]["population"], -result[1]["geonameid"]),
        default=None,
    )
    if match is None:
        return None
    city = match[1]
    country_name = countries[city["countrycode"]]["name"]
    return {
        "name": city["name"] if city["name"] == country_name else f"{city['name']}, {country_name}",
        "lat": city["latitude"],
        "lon": city["longitude"],
        "timezone": city["timezone"],
    }
