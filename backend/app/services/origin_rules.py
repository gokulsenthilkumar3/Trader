"""Work out regional value content and tariff-code change for a product, against the rule the user reads in their agreement."""
from __future__ import annotations


def assess(fob_value: float, non_originating: list[dict], hs_code: str, min_value_content_pct: float | None,
           tariff_shift: str | None, tolerance_pct: float) -> dict:
    """non_originating: [{hs_code, value_usd}]. tariff_shift: chapter | heading | subheading."""
    foreign = sum(m["value_usd"] for m in non_originating)
    rvc = round(100 * (fob_value - foreign) / fob_value, 2)
    digits = {"chapter": 2, "heading": 4, "subheading": 6}
    unshifted = [m for m in non_originating if tariff_shift and m["hs_code"][:digits[tariff_shift]] == hs_code[:digits[tariff_shift]]]
    unshifted_pct = round(100 * sum(m["value_usd"] for m in unshifted) / fob_value, 2)
    checks = []
    if not non_originating:
        checks.append({"rule": "Wholly obtained or made only from originating materials", "passed": True,
                       "detail": "No non-originating materials were entered."})
    if min_value_content_pct is not None:
        checks.append({"rule": f"Value content of at least {min_value_content_pct:g}%", "passed": rvc >= min_value_content_pct,
                       "detail": f"(FOB value - non-originating materials) / FOB value = {rvc:g}%"})
    if tariff_shift:
        ok = not unshifted or unshifted_pct <= tolerance_pct
        names = ", ".join(sorted({m["hs_code"] for m in unshifted}))
        checks.append({"rule": f"Change of tariff {tariff_shift}", "passed": ok,
                       "detail": "Every non-originating material changes code." if not unshifted else
                       f"{names} stays in the same {tariff_shift}: {unshifted_pct:g}% of FOB value against a {tolerance_pct:g}% tolerance."})
    return {"value_content_pct": rvc, "non_originating_usd": round(foreign, 2), "checks": checks,
            "all_passed": all(c["passed"] for c in checks) if checks else None,
            "note": "This applies the rule you entered. Look up the product-specific rule in your agreement; minimal-processing, direct-transport "
                    "and proof-of-origin conditions are not checked here."}
