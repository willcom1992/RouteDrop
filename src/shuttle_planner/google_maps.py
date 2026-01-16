from __future__ import annotations

import hashlib
from typing import Any

import googlemaps

from shuttle_planner.cache import SqliteTtlCache
from shuttle_planner.models import LatLng


def _hash_key(prefix: str, data: Any) -> str:
    h = hashlib.sha256(repr(data).encode("utf-8")).hexdigest()
    return f"{prefix}:{h}"


def geocode_location(gmaps: googlemaps.Client, cache: SqliteTtlCache, address: str) -> LatLng:
    key = _hash_key("geocode", {"address": address})
    cached = cache.get_json(key)
    if cached:
        return LatLng.model_validate(cached)

    results = gmaps.geocode(address)
    if not results:
        raise ValueError(f"Geocoding failed: {address}")

    loc = results[0]["geometry"]["location"]
    value = {"lat": float(loc["lat"]), "lng": float(loc["lng"])}
    cache.set_json(key, value)
    return LatLng.model_validate(value)


def build_time_matrix_minutes(
    gmaps: googlemaps.Client,
    cache: SqliteTtlCache,
    locations: list[LatLng],
) -> list[list[int]]:
    n = len(locations)
    if n == 0:
        return []

    # cache key depends on all locations
    key = _hash_key(
        "distancematrix",
        {"locs": [(round(x.lat, 6), round(x.lng, 6)) for x in locations], "unit": "minutes"},
    )
    cached = cache.get_json(key)
    if cached:
        return cached

    # Distance Matrix API charges per element; it also limits 100 elements/request.
    # We'll chunk origins so that len(origins_chunk) * n <= 100.
    max_origins = max(1, 100 // n)

    matrix: list[list[int]] = [[0 for _ in range(n)] for _ in range(n)]

    for origin_start in range(0, n, max_origins):
        origin_end = min(n, origin_start + max_origins)
        origins = [(locations[i].lat, locations[i].lng) for i in range(origin_start, origin_end)]
        destinations = [(x.lat, x.lng) for x in locations]

        resp = gmaps.distance_matrix(
            origins=origins,
            destinations=destinations,
            mode="driving",
            units="metric",
            departure_time=None,
        )

        rows = resp.get("rows", [])
        if len(rows) != (origin_end - origin_start):
            raise RuntimeError("Unexpected Distance Matrix response")

        for oi, row in enumerate(rows):
            elements = row.get("elements", [])
            if len(elements) != n:
                raise RuntimeError("Unexpected Distance Matrix response")
            for dj, el in enumerate(elements):
                status = el.get("status")
                if status != "OK":
                    raise RuntimeError(f"Distance Matrix element error: {status}")
                seconds = int(el["duration"]["value"])
                minutes = int((seconds + 59) // 60)  # ceil to minutes for safety
                matrix[origin_start + oi][dj] = minutes

    cache.set_json(key, matrix)
    return matrix
