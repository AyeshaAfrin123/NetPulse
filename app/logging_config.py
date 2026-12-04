"""Application logging configuration."""

import logging


_HANDLER_MARKER = "_netpulse_logging_handler"


def configure_logging() -> None:
    """Set an INFO default and add the application handler only once."""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    if any(getattr(handler, _HANDLER_MARKER, False) for handler in root_logger.handlers):
        return

    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    setattr(handler, _HANDLER_MARKER, True)
    root_logger.addHandler(handler)
