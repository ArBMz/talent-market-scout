"""Private local Adzuna snapshots for explicit historical replay."""
import csv
import json
import re
import time
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .jobs import clean_postings

RUNS = Path(__file__).resolve().parents[2] / "runs"
CACHE = RUNS / ".adzuna"
REFERENCE = RUNS / "evaluation-3ce97268c6" / "reference.csv"
# The first local evaluation predates storing query metadata in cache files.
ORIGINAL = dict(title="HR Manager", location="Bangalore", country="in", days=14)
ORIGINAL_ID = sha256(json.dumps(ORIGINAL, sort_keys=True).encode()).hexdigest()


def save_snapshot(query, rows):
    CACHE.mkdir(exist_ok=True, parents=True)
    path = CACHE / (uuid4().hex + ".json")
    path.write_text(json.dumps(dict(query=query, timestamp=time.time(), results=clean_postings(rows))), encoding="utf8")


def cache_files():
    """Limit listing and cleanup to this app's regular cache files."""
    if CACHE.resolve() != CACHE or not CACHE.is_dir():
        return
    for path in CACHE.glob("*.json"):
        if (re.fullmatch(r"[a-f0-9]{32}(?:[a-f0-9]{32})?", path.stem)
                and not path.is_symlink() and path.is_file()):
            yield path


def snapshots():
    for path in cache_files():
        try:
            data = json.loads(path.read_text(encoding="utf8"))
            q = ORIGINAL if path.stem == ORIGINAL_ID else data["query"]
            stamp = datetime.fromtimestamp(data["timestamp"], timezone.utc)
            name = f"{q['title']} · {q['location']} · {q['days']} days · {stamp:%d %b %Y %H:%M UTC}"
            if not isinstance(data["results"], list):
                continue
            yield dict(id=path.stem, name=name, query=q, timestamp=data["timestamp"],
                       reference=path.stem == ORIGINAL_ID and REFERENCE.is_file(), rows=clean_postings(data["results"]))
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            continue


def catalog():
    return sorted(({k:v for k,v in item.items() if k != "rows"} for item in snapshots()),
                  key=lambda item:item["timestamp"], reverse=True)


def reference_votes(rows):
    """Only for explicit offline replay. No labels enter model inference."""
    with REFERENCE.open(encoding="utf-8-sig", newline="") as stream:
        labels = {r["id"]:r for r in csv.DictReader(stream)}
    if set(labels) != {r["id"] for r in rows}:
        raise ValueError("Reference IDs differ from snapshot")
    groups = set()
    results = []
    for row in rows:
        label = labels[row["id"]]
        verdict = label["label"]
        group = label["possible_repost_group"]
        if group and verdict == "match":
            if group in groups:
                verdict = "repost"
            groups.add(group)
        results.append(dict(id=row["id"], final=verdict))
    return results


def reference_skills(row):
    terms = ("employee relations", "recruitment", "payroll", "hris", "onboarding",
             "performance management", "talent acquisition", "workforce planning",
             "compliance", "talent management", "employee engagement", "business partnering")
    return [term for term in terms if re.search(r"\b" + term + r"\b", row["description"], re.I)]


def clear_cache():
    files = list(cache_files())
    if not files:
        print("No saved Adzuna searches.")
        return
    print(f"{len(files)} cache files in {CACHE}. Deleting them removes historical replay.")
    if input("Type DELETE to confirm, or press Enter to keep them: ") != "DELETE":
        print("No files removed.")
        return
    for path in files:
        if path.resolve().parent != CACHE or path.is_symlink():
            raise ValueError("Cache path changed. Cleanup stopped.")
        path.unlink()
    print(f"Removed {len(files)} cache files. Saved reports and evaluation labels remain.")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Manage local Adzuna snapshots")
    parser.add_argument("--clear-cache", action="store_true", required=True)
    parser.parse_args()
    clear_cache()
