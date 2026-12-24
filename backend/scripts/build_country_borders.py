"""Build app/data/country_borders.json (ISO2 -> neighbouring ISO2 list) from the open mledoze/countries dataset.

    uv run python -m scripts.build_country_borders

Source: https://github.com/mledoze/countries (Open Database Licence, ODbL; (c) the contributors). Land borders only.
"""
import json
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/mledoze/countries/master/dist/countries.json"
OUT = Path(__file__).resolve().parents[1] / "app" / "data" / "country_borders.json"


def build(countries: list[dict]) -> dict[str, list[str]]:
    iso3_to_2 = {c["cca3"]: c["cca2"] for c in countries}
    raw = {c["cca2"]: {iso3_to_2[b] for b in c.get("borders", []) if b in iso3_to_2} for c in countries}
    # keep a border only when BOTH countries list it: the source has one-sided errors (Sri Lanka lists India)
    out = {a: sorted(b for b in ns if a in raw.get(b, set())) for a, ns in raw.items()}
    return {k: v for k, v in sorted(out.items()) if v}


def main() -> None:
    with urllib.request.urlopen(URL, timeout=120) as r:
        data = build(json.load(r))
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"{len(data)} countries with a land border written to {OUT}")


if __name__ == "__main__":
    main()
