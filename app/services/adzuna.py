"""Adzuna live job-search integration with in-memory caching and graceful fallback."""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

_ADZUNA_CACHE: dict[str, tuple[float, list[dict]]] = {}
_CACHE_TTL_SECONDS = 3600


def search_live_jobs(query: str = "software developer", country: str = "gb", limit: int = 6) -> list[dict]:
    """Fetch live job listings from Adzuna API. Returns [] if unconfigured or on error."""
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        return []

    clean_q = (query or "software developer").strip()[:80]
    cache_key = f"{country}:{clean_q.lower()}:{limit}"
    cached = _ADZUNA_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    params = urllib.parse.urlencode(
        {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": max(1, min(10, limit)),
            "what": clean_q,
        }
    )
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?{params}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})

    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = []
        for item in data.get("results") or []:
            results.append(
                {
                    "title": item.get("title") or "Untitled Role",
                    "company": (item.get("company") or {}).get("display_name") or "Company",
                    "location": (item.get("location") or {}).get("display_name") or "Remote / Various",
                    "url": item.get("redirect_url") or "#",
                    "salary_min": item.get("salary_min"),
                    "salary_max": item.get("salary_max"),
                    "description": (item.get("description") or "")[:180],
                }
            )
        _ADZUNA_CACHE[cache_key] = (time.time(), results)
        return results
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
        return []
