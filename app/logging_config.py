"""Application logging configuration."""

import logging

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger


_HANDLER_MARKER = "_netpulse_structlog_handler"
_SENSITIVE_FIELDS = frozenset({
    "password", "hashed_password", "token", "access_token",
    "api_key", "authorization", "secret",
})


def redact_sensitive_fields(
    _logger: WrappedLogger, _method_name: str, event_dict: EventDict
) -> EventDict:
    for key in event_dict:
        if key.casefold() in _SENSITIVE_FIELDS:
            event_dict[key] = "***"
    return event_dict


def _shared_processors() -> list[Processor]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", key="timestamp"),
    ]


def configure_logging() -> None:
    """Configure one JSON handler for application log events."""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.INFO)
    app_logger.propagate = False

    if not any(
        getattr(handler, _HANDLER_MARKER, False) for handler in app_logger.handlers
    ):
        formatter = structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=_shared_processors(),
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                redact_sensitive_fields,
                structlog.processors.JSONRenderer(),
            ],
        )
        handler = logging.StreamHandler()
        handler.setFormatter(formatter)
        setattr(handler, _HANDLER_MARKER, True)
        app_logger.addHandler(handler)

    structlog.configure(
        processors=[
            *_shared_processors(),
            redact_sensitive_fields,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
    )
