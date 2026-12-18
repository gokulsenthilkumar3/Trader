import httpx

from app.core.config import settings


async def fetch_live_external_status() -> dict:
    """Probe public trade APIs (WITS UNCTAD TRAINS, WTO, UN Comtrade public preview) non-destructively."""
    if not settings.enable_live_external_fetch:
        return {"live_fetch_enabled": False, "providers": {}}

    providers = {
        "world_bank_wits_trains": {
            "url": "https://wits.worldbank.org/API/V1/SDMX/V21/datasource/TRN/reporter/IND/partner/000/product/850152/year/2022/datatype/reported?format=JSON",
            "license": "Free & unlimited with WITS registration",
        },
        "wto_api_portal": {
            "url": "https://apiportal.wto.org/",
            "license": "100% free public API key (~10 req/s)",
        },
        "un_comtrade_public_preview": {
            "url": "https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=699&cmdCode=850152&period=2023",
            "license": "500 records/call preview (Internal Use); commercial SaaS requires Pro 2 ($12k/yr)",
        },
    }

    results: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=settings.external_http_timeout_sec) as client:
        for key, meta in providers.items():
            try:
                resp = await client.get(meta["url"])
                results[key] = {
                    "reachable": resp.status_code < 500,
                    "http_status": resp.status_code,
                    "license": meta["license"],
                }
            except Exception as exc:  # pragma: no cover - network dependent
                results[key] = {
                    "reachable": False,
                    "error": str(exc),
                    "license": meta["license"],
                }
    return {"live_fetch_enabled": True, "providers": results}
