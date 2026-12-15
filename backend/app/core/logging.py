import json
import logging
from datetime import UTC, datetime

FIELDS = ("request_id", "method", "path", "status", "duration_ms", "error_type", "provider")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
                **{field: getattr(record, field) for field in FIELDS if hasattr(record, field)},
            }
        )


class DevelopmentFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        context = " ".join(
            f"{field}={getattr(record, field)}" for field in FIELDS if hasattr(record, field)
        )
        return f"{super().format(record)} {context}".rstrip()


def configure_logging(level: str, structured: bool) -> None:
    logger = logging.getLogger("app")
    handler = logging.StreamHandler()
    handler.setFormatter(
        JsonFormatter()
        if structured
        else DevelopmentFormatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False
    # HTTPX request logs contain URL query parameters, including TTS provider credentials.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
