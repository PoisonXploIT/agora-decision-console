"""agora_adapters - backends de decision de AGORA.

- ``base`` : base comun (capabilities, decide, normalizacion por tipo).
- ``mock`` : MockAdapter determinista sin red.
- ``laya`` : LayaAdapter por HTTP a laya-serve (127.0.0.1:8787).
"""
from .base import AdapterError, BackendAdapter
from .laya import LayaAdapter
from .mock import MockAdapter

__all__ = [
    "AdapterError",
    "BackendAdapter",
    "LayaAdapter",
    "MockAdapter",
]
