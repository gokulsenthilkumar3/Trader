from collections import defaultdict
import threading

from sqlalchemy.orm import Session

from app.db.models import DocumentVault, IngestionJob, Quotation, RFQ, TradeOrder, WebhookDelivery
from app.services.cache_service import cache_service


class MetricsRegistry:
    """Thread-safe lightweight OpenMetrics / Prometheus counter & latency collector."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._req_counts: dict[tuple[str, str, int], int] = defaultdict(int)
        self._req_duration_ms_sum: dict[tuple[str, str], float] = defaultdict(float)

    def record_request(self, method: str, path: str, status_code: int, duration_ms: float) -> None:
        with self._lock:
            self._req_counts[(method, path, status_code)] += 1
            self._req_duration_ms_sum[(method, path)] += duration_ms

    def render_prometheus(self, db: Session) -> str:
        cache_stats = cache_service.status()
        orders_total = db.query(TradeOrder).count()
        rfqs_open = db.query(RFQ).filter(RFQ.status == "open").count()
        quotes_total = db.query(Quotation).count()
        docs_total = db.query(DocumentVault).count()
        jobs_total = db.query(IngestionJob).count()
        webhooks_total = db.query(WebhookDelivery).count()

        lines = [
            "# HELP tradebridge_http_requests_total Total HTTP requests handled by TradeBridge API.",
            "# TYPE tradebridge_http_requests_total counter",
        ]
        with self._lock:
            for (method, path, code), count in sorted(self._req_counts.items()):
                lines.append(
                    f'tradebridge_http_requests_total{{method="{method}",path="{path}",status="{code}"}} {count}'
                )
            lines.extend(
                [
                    "# HELP tradebridge_http_request_duration_ms_sum Cumulative HTTP latency in ms.",
                    "# TYPE tradebridge_http_request_duration_ms_sum counter",
                ]
            )
            for (method, path), total_ms in sorted(self._req_duration_ms_sum.items()):
                lines.append(
                    f'tradebridge_http_request_duration_ms_sum{{method="{method}",path="{path}"}} {total_ms:.2f}'
                )

        lines.extend(
            [
                "# HELP tradebridge_cache_hits_total Total response cache hits.",
                "# TYPE tradebridge_cache_hits_total counter",
                f"tradebridge_cache_hits_total {cache_stats['hits']}",
                "# HELP tradebridge_cache_misses_total Total response cache misses.",
                "# TYPE tradebridge_cache_misses_total counter",
                f"tradebridge_cache_misses_total {cache_stats['misses']}",
                "# HELP tradebridge_orders_total Total purchase orders in database.",
                "# TYPE tradebridge_orders_total gauge",
                f"tradebridge_orders_total {orders_total}",
                "# HELP tradebridge_rfqs_open Total open RFQs in marketplace.",
                "# TYPE tradebridge_rfqs_open gauge",
                f"tradebridge_rfqs_open {rfqs_open}",
                "# HELP tradebridge_quotations_total Total quotations submitted.",
                "# TYPE tradebridge_quotations_total gauge",
                f"tradebridge_quotations_total {quotes_total}",
                "# HELP tradebridge_documents_vault_total Stored private trade vault documents.",
                "# TYPE tradebridge_documents_vault_total gauge",
                f"tradebridge_documents_vault_total {docs_total}",
                "# HELP tradebridge_ingestion_jobs_total Background ingestion jobs tracked.",
                "# TYPE tradebridge_ingestion_jobs_total gauge",
                f"tradebridge_ingestion_jobs_total {jobs_total}",
                "# HELP tradebridge_webhook_deliveries_total Signed webhook dispatch events.",
                "# TYPE tradebridge_webhook_deliveries_total gauge",
                f"tradebridge_webhook_deliveries_total {webhooks_total}",
            ]
        )
        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()
