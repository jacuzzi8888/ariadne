"""ANSI-colour logger factory for Ariadne agents."""

import logging
import sys


# ANSI colour codes
_COLOURS = {
    "DEBUG": "\033[36m",     # cyan
    "INFO": "\033[32m",      # green
    "WARNING": "\033[33m",   # yellow
    "ERROR": "\033[31m",     # red
    "CRITICAL": "\033[41m",  # red background
}
_RESET = "\033[0m"


class _ColourFormatter(logging.Formatter):
    """Adds ANSI colour codes based on log level."""

    def format(self, record):
        colour = _COLOURS.get(record.levelname, _RESET)
        record.levelname = f"{colour}{record.levelname}{_RESET}"
        return super().format(record)


def configure_logging(package_name: str) -> logging.Logger:
    """Configure and return a coloured logger for the given package."""
    logger = logging.getLogger(package_name)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(
            _ColourFormatter(
                "%(asctime)s %(levelname)s %(name)s  %(message)s",
                datefmt="%H:%M:%S",
            )
        )
        logger.addHandler(handler)

    return logger
