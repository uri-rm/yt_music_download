import logging
import os
import sys
import traceback


class SecretRedactionFilter(logging.Filter):
    """Redacts configured Google secrets from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        secrets = (
            os.getenv("GOOGLE_CLIENT_SECRET"),
            os.getenv("GOOGLE_REFRESH_TOKEN"),
        )
        message = record.getMessage()
        for secret in secrets:
            if secret:
                message = message.replace(secret, "***")
        record.msg = message
        record.args = ()
        if record.exc_info:
            exc_text = "".join(traceback.format_exception(*record.exc_info))
            for secret in secrets:
                if secret:
                    exc_text = exc_text.replace(secret, "***")
            record.exc_text = exc_text
            record.exc_info = None
        if record.stack_info:
            stack_text = record.stack_info
            for secret in secrets:
                if secret:
                    stack_text = stack_text.replace(secret, "***")
            record.stack_info = stack_text
        return True


def setup_logging(level: str = "INFO") -> logging.Logger:
    normalized = (level or "INFO").upper()
    numeric_level = getattr(logging, normalized, logging.INFO)
    if not isinstance(numeric_level, int):
        numeric_level = logging.INFO

    root = logging.getLogger()
    root.setLevel(numeric_level)

    secret_filter = SecretRedactionFilter()
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(numeric_level)
        root.addHandler(handler)

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    for handler in root.handlers:
        handler.setLevel(numeric_level)
        handler.setFormatter(formatter)
        if not any(isinstance(existing, SecretRedactionFilter) for existing in handler.filters):
            handler.addFilter(secret_filter)

    noisy_levels = logging.NOTSET if normalized == "DEBUG" else logging.WARNING
    for name in (
        "httpx",
        "httpcore",
        "googleapiclient.discovery_cache",
        "urllib3",
    ):
        logging.getLogger(name).setLevel(noisy_levels)

    return root
