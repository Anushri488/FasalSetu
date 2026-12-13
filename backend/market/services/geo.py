"""Geocoding (Nominatim / OpenStreetMap) and road routing (OSRM).

Both are free, keyless services. Results are cached and every call has a
haversine fallback so the app keeps working when they are unreachable.
"""
from __future__ import annotations

import hashlib
import logging
import math
import threading
import time

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

ROAD_FACTOR = 1.3  # typical road-distance / straight-line ratio in rural India
AVG_SPEED_KMPH = 35  # loaded farm vehicle on mixed roads
_nominatim_lock = threading.Lock()
_last_nominatim_call = [0.0]


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bounding_box(lat, lon, radius_km):
    dlat = radius_km / 111.0
    dlon = radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.01))
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon


def _cache_key(prefix, *parts):
    return prefix + hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()


def geocode(query: str, limit: int = 5) -> list[dict]:
    """Search places in India. Returns [{name, lat, lon, type}]."""
    query = " ".join(query.split())
    if not query:
        return []
    key = _cache_key("geo:", query.lower(), limit)
    hit = cache.get(key)
    if hit is not None:
        return hit
    # Nominatim usage policy: max 1 request per second.
    with _nominatim_lock:
        wait = 1.05 - (time.monotonic() - _last_nominatim_call[0])
        if wait > 0:
            time.sleep(wait)
        try:
            resp = requests.get(
                f"{settings.NOMINATIM_BASE_URL}/search",
                params={"q": query, "format": "jsonv2", "countrycodes": "in", "limit": limit, "addressdetails": 1},
                headers={"User-Agent": settings.GEOCODER_USER_AGENT, "Accept-Language": "en"},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            log.warning("Geocoding failed for %r: %s", query, exc)
            return []
        finally:
            _last_nominatim_call[0] = time.monotonic()
    results = []
    for item in data:
        addr = item.get("address") or {}
        results.append(
            {
                "name": item.get("display_name", ""),
                "lat": float(item["lat"]),
                "lon": float(item["lon"]),
                "type": item.get("addresstype") or item.get("type", ""),
                "district": addr.get("state_district") or addr.get("county") or "",
                "state": addr.get("state", ""),
            }
        )
    cache.set(key, results, 60 * 60 * 24 * 7)
    return results


def _fallback(origin, dest):
    km = haversine_km(origin[0], origin[1], dest[0], dest[1]) * ROAD_FACTOR
    return {"distance_km": round(km, 1), "duration_min": round(km / AVG_SPEED_KMPH * 60), "source": "estimate"}


def road_distances(origin: tuple[float, float], destinations: list[tuple[float, float]]) -> list[dict]:
    """Road distance/time from origin to each destination via OSRM table API.

    Falls back to straight-line x ROAD_FACTOR when OSRM is unavailable.
    """
    if not destinations:
        return []
    out: list[dict | None] = [None] * len(destinations)
    todo = []
    for i, d in enumerate(destinations):
        hit = cache.get(_cache_key("osrm:", round(origin[0], 3), round(origin[1], 3), round(d[0], 4), round(d[1], 4)))
        if hit:
            out[i] = hit
        else:
            todo.append(i)

    CHUNK = 90  # public OSRM server caps coordinates per request
    for start in range(0, len(todo), CHUNK):
        idxs = todo[start : start + CHUNK]
        coords = [f"{origin[1]},{origin[0]}"] + [f"{destinations[i][1]},{destinations[i][0]}" for i in idxs]
        try:
            resp = requests.get(
                f"{settings.OSRM_BASE_URL}/table/v1/driving/{';'.join(coords)}",
                params={"sources": "0", "annotations": "distance,duration"},
                headers={"User-Agent": settings.GEOCODER_USER_AGENT},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            dists, durs = data["distances"][0], data["durations"][0]
            for j, i in enumerate(idxs, start=1):
                if dists[j] is None:
                    out[i] = _fallback(origin, destinations[i])
                    continue
                val = {"distance_km": round(dists[j] / 1000, 1), "duration_min": round(durs[j] / 60), "source": "osrm"}
                out[i] = val
                cache.set(
                    _cache_key("osrm:", round(origin[0], 3), round(origin[1], 3), round(destinations[i][0], 4), round(destinations[i][1], 4)),
                    val,
                    60 * 60 * 24 * 30,
                )
        except (requests.RequestException, ValueError, KeyError, IndexError) as exc:
            log.warning("OSRM table failed, using estimates: %s", exc)
            for i in idxs:
                out[i] = _fallback(origin, destinations[i])
    return out  # type: ignore[return-value]


def route(origin: tuple[float, float], dest: tuple[float, float]) -> dict:
    """Driving route with GeoJSON geometry and turn-by-turn steps."""
    key = _cache_key("route:", *[round(x, 4) for x in (*origin, *dest)])
    hit = cache.get(key)
    if hit:
        return hit
    try:
        resp = requests.get(
            f"{settings.OSRM_BASE_URL}/route/v1/driving/{origin[1]},{origin[0]};{dest[1]},{dest[0]}",
            params={"overview": "simplified", "geometries": "geojson", "steps": "true"},
            headers={"User-Agent": settings.GEOCODER_USER_AGENT},
            timeout=20,
        )
        resp.raise_for_status()
        r = resp.json()["routes"][0]
        steps = []
        for leg in r["legs"]:
            for s in leg["steps"]:
                m = s.get("maneuver", {})
                if s.get("distance", 0) < 30 and m.get("type") not in ("depart", "arrive"):
                    continue
                steps.append(
                    {
                        "instruction": _describe_step(m, s.get("name", "")),
                        "distance_km": round(s.get("distance", 0) / 1000, 2),
                    }
                )
        result = {
            "distance_km": round(r["distance"] / 1000, 1),
            "duration_min": round(r["duration"] / 60),
            "geometry": r["geometry"],
            "steps": steps,
            "source": "osrm",
        }
        cache.set(key, result, 60 * 60 * 24 * 7)
        return result
    except (requests.RequestException, ValueError, KeyError, IndexError) as exc:
        log.warning("OSRM route failed: %s", exc)
        fb = _fallback(origin, dest)
        return {**fb, "geometry": {"type": "LineString", "coordinates": [[origin[1], origin[0]], [dest[1], dest[0]]]}, "steps": []}


def _describe_step(m, road):
    kind, mod = m.get("type", ""), m.get("modifier", "")
    on = f" on {road}" if road else ""
    if kind == "depart":
        return f"Start{on}"
    if kind == "arrive":
        return "Arrive at mandi"
    if kind in ("roundabout", "rotary"):
        return f"Take exit {m.get('exit', '')} at roundabout{on}".replace("  ", " ")
    if mod:
        return f"{'Turn' if kind == 'turn' else kind.replace('_', ' ').capitalize()} {mod}{on}"
    return f"Continue{on}"
