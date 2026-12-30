"""Report which datasets are stale and (optionally) reload them in order.

    uv run python -m scripts.refresh_all --check        # report only; exit 1 if anything is stale or missing
    uv run python -m scripts.refresh_all --run          # reload stale datasets that have a loader command
"""
import argparse
import subprocess
import sys

from app.db.database import SessionLocal
from app.services.data_freshness import freshness


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--run", action="store_true")
    a = ap.parse_args()
    with SessionLocal() as db:
        items = freshness(db)
    bad = [i for i in items if i["status"] != "fresh"]
    for i in items:
        print(f"{i['status']:7} {i['dataset']:42} as of {i['as_of'] or '-':10} ({i['age_days'] if i['age_days'] is not None else '-'} d, every {i['refresh_every_days']} d)")
    if a.check:
        sys.exit(1 if bad else 0)
    failed = False
    for i in bad:
        cmd = i["reload_with"]
        if not cmd.startswith("uv run") or "<" in cmd:
            print(f"skip {i['dataset']}: {cmd}")
            continue
        print(f"reloading {i['dataset']} ...", flush=True)
        for step in cmd.split("; then "):
            if subprocess.run(step.split(), check=False).returncode != 0:
                print(f"FAILED {i['dataset']}: {step}", flush=True)
                failed = True
                break
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
