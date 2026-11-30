"""Formatter que escreve cada registro de log como uma única linha JSON.

Os logs carregam só metadados: nunca o texto de entrada, o prompt, o resumo ou
segredos. Por isso só os campos de ``EXTRA_LOG_FIELDS`` são copiados de ``extra``.
"""

import json
import logging
import math
from datetime import UTC, datetime
from typing import Any

from app.core.request_id import request_id_var

# Metadados permitidos em ``extra``.
EXTRA_LOG_FIELDS: tuple[str, ...] = (
    "provider",
    "model",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "word_count",
    "max_words",
    "error_category",
    "upstream_status",
    "error_detail",
)


class JsonLogFormatter(logging.Formatter):
    """Formata um ``LogRecord`` como uma linha JSON, sem depender de ``Settings``."""

    def __init__(self, service: str, environment: str) -> None:
        super().__init__()
        self.service = service
        self.environment = environment

    def format(self, record: logging.LogRecord) -> str:
        moment = datetime.fromtimestamp(record.created, tz=UTC)
        line: dict[str, Any] = {
            "timestamp": moment.isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": self.service,
            "environment": self.environment,
            "request_id": request_id_var.get(),
        }

        for name in EXTRA_LOG_FIELDS:
            value = getattr(record, name, None)
            if value is None:
                continue
            # NaN e infinito não existem em JSON válido; omitimos o campo.
            if isinstance(value, float) and not math.isfinite(value):
                continue
            line[name] = value

        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)

        # ensure_ascii=True deixa a linha em ASCII puro (acentos viram \uXXXX).
        # default=str evita erro com tipos que o JSON não conhece.
        return json.dumps(line, ensure_ascii=True, default=str)
