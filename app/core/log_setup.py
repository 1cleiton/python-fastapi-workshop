"""Instala o formatter JSON nos loggers, para toda linha de log sair em JSON."""

import logging
import sys

from app.core.config import Settings
from app.core.log_formatter import JsonLogFormatter

# Marca do handler criado aqui: permite substituí-lo em vez de acumular.
_HANDLER_MARK = "_summary_api_json_handler"

UVICORN_LOGGERS: tuple[str, ...] = ("uvicorn", "uvicorn.error", "uvicorn.access")

# Registram cada requisição em INFO; em WARNING deixam só os problemas.
NOISY_HTTP_LOGGERS: tuple[str, ...] = ("httpx", "httpcore")


def _remove_json_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            logger.removeHandler(handler)


def setup_logging(settings: Settings) -> None:
    """Aplica ``settings.log_level`` e instala o formatter JSON nos loggers.

    Pode ser chamada várias vezes: o handler anterior é substituído.
    """
    level = logging.getLevelNamesMapping()[settings.log_level]

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter(settings.service_name, settings.environment))
    setattr(handler, _HANDLER_MARK, True)

    root = logging.getLogger()
    _remove_json_handlers(root)
    root.addHandler(handler)
    root.setLevel(level)

    # Troca os handlers do uvicorn pelo nosso. propagate=False evita que o
    # registro suba ao root e saia duas vezes.
    for name in UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = [handler]
        uvicorn_logger.propagate = False
        uvicorn_logger.setLevel(level)

    for name in NOISY_HTTP_LOGGERS:
        logging.getLogger(name).setLevel(max(level, logging.WARNING))
