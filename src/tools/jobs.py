import os
import time
import json
from hashlib import sha256
from pathlib import Path

import httpx
from langchain_core.tools import tool


def public_url(value):
    """Remove tracking parameters before storing a link or using it as an ID."""
    return str(value or "").split("?", 1)[0].split("#", 1)[0].strip()


def clean_postings(rows):
    result = []
    for row in rows:
        if isinstance(row, dict):
            if "redirect_url" in row:
                row = dict(row, redirect_url=public_url(row["redirect_url"]))
            result.append(row)
    return result


@tool
def search_jobs(title: str, location: str, country: str, days: int) -> list[dict]:
    """Search Adzuna using a title, location, country code and maximum age in days."""
    params = dict(app_id=os.environ["ADZUNA_APP_ID"], app_key=os.environ["ADZUNA_APP_KEY"],
                  what=title, where=location, max_days_old=days, results_per_page=50)
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1"
    try:
        response = httpx.get(url, params=params, headers={"Accept": "application/json"},
                             timeout=15, follow_redirects=False)
        response.raise_for_status()
        rows = response.json()["results"]
        if not isinstance(rows, list):
            raise ValueError
        return clean_postings(rows)
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"Adzuna HTTP {exc.response.status_code}. No retry attempted.") from None
    except httpx.RequestError:
        raise RuntimeError("Adzuna connection failed. No retry attempted.") from None
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Invalid Adzuna response") from None


def cached_search(query, remaining, cache_dir):
    """Return rows, calls spent and provenance. Never send a request at zero budget."""
    path = None
    if cache_dir:
        key = json.dumps(query, sort_keys=True).encode()
        path = Path(cache_dir) / (sha256(key).hexdigest() + ".json")
        if path.exists():
            data = json.loads(path.read_text(encoding="utf8"))
            age = time.time() - data["timestamp"]
            if 0 <= age < 3600:
                return clean_postings(data["results"]), 0, f"Local Adzuna cache hit ({int(age)} seconds old)."
    if remaining <= 0:
        raise RuntimeError("No fresh cache entry for this query. No Adzuna call made.")
    rows = search_jobs.invoke(query)
    note = "One Adzuna request sent."
    if path:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(dict(timestamp=time.time(), results=rows)), encoding="utf8")
            note += " Saved to the local evaluation cache."
        except OSError:
            note += " Could not save the local cache."
    return rows, 1, note
