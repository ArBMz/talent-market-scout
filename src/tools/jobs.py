import os
import time
import httpx
from langchain_core.tools import tool


@tool
def search_jobs(title: str, location: str, country: str, days: int) -> list[dict]:
    """Search Adzuna using a title, location, country code and maximum age in days."""
    params = dict(app_id=os.environ["ADZUNA_APP_ID"], app_key=os.environ["ADZUNA_APP_KEY"],
                  what=title, where=location, max_days_old=days, results_per_page=50)
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1"
    for attempt in range(3):
        try:
            response = httpx.get(url, params=params, timeout=15)
            response.raise_for_status()
            rows = response.json()["results"]
            if not isinstance(rows, list):
                raise ValueError
            return [r for r in rows if isinstance(r, dict)]
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status < 500 and status != 429:
                raise RuntimeError(f"Adzuna HTTP {status}") from None
        except httpx.RequestError:
            pass
        except (ValueError, KeyError, TypeError):
            raise RuntimeError("Invalid Adzuna response") from None
        if attempt < 2:
            time.sleep(2 ** attempt)
    raise RuntimeError("Adzuna unavailable or rate limited")
