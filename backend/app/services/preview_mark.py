"""Cópia marcada das prévias. O arquivo original permanece limpo para o livro pago."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app import storage
from app.workers import book_render

logger = logging.getLogger(__name__)

PREVIEW_ROLES = frozenset({"01_CAPA", "02_LIVRO_ABERTO", "03_LEITURA"})


def display_key(db: Session, asset) -> str:
    meta = asset.meta or {}
    if meta.get("role") not in PREVIEW_ROLES:
        return asset.storage_key
    # A marca sai no idioma da prévia; as marcas antigas (sem a palavra gravada) são "PRÉVIA".
    word = book_render.preview_word(meta.get("language"))
    cached = meta.get("watermark_key")
    if isinstance(cached, str) and cached and meta.get("watermark_word", "PRÉVIA") == word:
        return cached
    try:
        marked = book_render.preview_watermark(
            storage.get_bytes(asset.storage_key), meta.get("language")
        )
    except Exception:
        logger.exception("marca da previa falhou")
        return asset.storage_key
    key = storage.new_key(asset.project_id, "preview-mark", "png")
    storage.put_bytes(key, marked, "image/png")
    updated = dict(meta)
    updated["watermark_key"] = key
    updated["watermark_word"] = word
    asset.meta = updated
    flag_modified(asset, "meta")
    db.commit()
    return key
