import asyncio
import json
import logging

from app.services.cache_service import cache_service
from app.services.job_queue import QUEUE_KEY, execute_ingestion_job

logger = logging.getLogger("tradebridge.worker")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


async def run_worker_loop() -> None:
    """Long-running Redis BLPOP worker for asynchronous trade/tariff ingestion jobs."""
    logger.info("TradeBridge background worker started (queue=%s)", QUEUE_KEY)
    while True:
        client = cache_service._get_redis_client()
        if client is None:
            logger.warning("Redis unavailable; worker sleeping 5s before retry")
            await asyncio.sleep(5)
            continue
        try:
            item = client.blpop(QUEUE_KEY, timeout=5)
            if not item:
                await asyncio.sleep(0.1)
                continue
            _, raw_payload = item
            data = json.loads(raw_payload)
            job_id = str(data.get("job_id") or "")
            if job_id:
                logger.info("Processing ingestion job %s (%s)", job_id, data.get("hs_code"))
                res = await execute_ingestion_job(
                    job_id,
                    force_refresh=bool(data.get("force_refresh", False)),
                )
                logger.info("Finished job %s -> %s", job_id, res.get("status"))
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.exception("Worker error processing queued job: %s", exc)
            await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(run_worker_loop())
