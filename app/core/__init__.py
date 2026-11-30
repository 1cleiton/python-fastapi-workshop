"""Infraestrutura compartilhada: configuração, logging e middleware."""

from app.core.config import Settings, get_settings

__all__ = ["Settings", "get_settings"]
