"""Tabela de preço e conversão usage -> USD.

Valores default vêm de Settings (env). Sem rede: só aritmética local.
"""

from __future__ import annotations

from typing import Any

from app.config import settings


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# USD por 1M de tokens, da página de preços da OpenAI (conferida em 09/12/2026).
# Antes o painel contava US$ 0,04 fixo por imagem; com qualidade "high" e as fotos de
# referência entrando como tokens de imagem, o custo real de cada imagem é várias
# vezes maior. Modelo fora da tabela usa os preços das variáveis PRICE_OPENAI_IMAGE_*.
IMAGE_TOKEN_PRICES: dict[str, dict[str, float]] = {
    "gpt-image-2.6-sunburst": {
        "text_in": 5.0,
        "text_cached": 1.25,
        "image_in": 8.0,
        "image_cached": 2.0,
        "image_out": 30.0,
    },
    "gpt-image-2.6-flare": {
        "text_in": 5.0,
        "text_cached": 1.25,
        "image_in": 8.0,
        "image_cached": 2.0,
        "image_out": 30.0,
    },
    "gpt-image-2": {
        "text_in": 2.5,
        "text_cached": 0.625,
        "image_in": 4.0,
        "image_cached": 1.0,
        "image_out": 15.0,
    },
    "gpt-image-1": {
        "text_in": 5.0,
        "text_cached": 1.25,
        "image_in": 10.0,
        "image_cached": 2.5,
        "image_out": 40.0,
    },
    "gpt-image-1-mini": {
        "text_in": 2.0,
        "text_cached": 0.2,
        "image_in": 2.5,
        "image_cached": 0.25,
        "image_out": 8.0,
    },
}

# Texto (inclui as revisões com imagem, que entram como tokens de entrada).
TEXT_TOKEN_PRICES: dict[str, dict[str, float]] = {
    "gpt-4.1": {"in": 2.0, "cached": 0.5, "out": 8.0},
    "gpt-4.1-mini": {"in": 0.4, "cached": 0.1, "out": 1.6},
    "gpt-4o": {"in": 2.5, "cached": 1.25, "out": 10.0},
    "gpt-5.4": {"in": 2.5, "cached": 0.25, "out": 15.0},
    "gpt-5.5": {"in": 5.0, "cached": 0.5, "out": 30.0},
}


def _model_prices(table: dict[str, dict[str, float]], model: str | None) -> dict | None:
    name = (model or "").strip().lower()
    if not name:
        return None
    if name in table:
        return table[name]
    # Snapshot com data (ex.: gpt-4.1-2025-04-14): usa o nome mais longo que bate.
    for key in sorted(table, key=len, reverse=True):
        if name.startswith(key + "-"):
            return table[key]
    return None


def _image_prices(model: str | None) -> dict[str, float]:
    return _model_prices(IMAGE_TOKEN_PRICES, model) or {
        "text_in": float(settings.price_openai_image_text_input_per_mtok),
        "text_cached": float(settings.price_openai_image_text_input_per_mtok) / 4,
        "image_in": float(settings.price_openai_image_input_per_mtok),
        "image_cached": float(settings.price_openai_image_input_per_mtok) / 4,
        "image_out": float(settings.price_openai_image_output_per_mtok),
    }


def openai_image_cost(usage: dict | None = None, model: str | None = None) -> float:
    """Custo de uma imagem GPT Image pelos tokens que a OpenAI informou.

    Sem `usage` (resposta antiga ou de teste), vale o preço fixo PRICE_OPENAI_IMAGE_USD.
    """
    usage = usage if isinstance(usage, dict) else {}
    total_in = _f(usage.get("input_tokens"))
    out = _f(usage.get("output_tokens"))
    if not total_in and not out:
        return round(settings.price_openai_image_usd, 6)
    prices = _image_prices(model)
    details = usage.get("input_tokens_details") or {}
    details = details if isinstance(details, dict) else {}
    text_in = details.get("text_tokens")
    image_in = details.get("image_tokens")
    if text_in is None and image_in is None:
        # Sem detalhe: conta tudo como token de imagem (o mais caro), para não subestimar.
        text_in, image_in = 0.0, total_in
    text_in, image_in = _f(text_in), _f(image_in)
    cached = min(_f(details.get("cached_tokens")), text_in + image_in)
    cached_image = min(cached, image_in)
    cached_text = cached - cached_image
    total = (
        (text_in - cached_text) * prices["text_in"]
        + cached_text * prices["text_cached"]
        + (image_in - cached_image) * prices["image_in"]
        + cached_image * prices["image_cached"]
        + out * prices["image_out"]
    ) / 1_000_000
    return round(total, 6)


def _unit_image_usd() -> float:
    return float(settings.price_openai_image_usd)


def image_cost(usage: dict | None = None, model: str | None = None) -> float:
    """Compat: custo de imagem GPT Image pelos tokens (ou fixo sem usage)."""
    return openai_image_cost(usage, model)


def text_cost(usage: dict | None = None, model: str | None = None) -> float:
    """Custo do texto OpenAI a partir de `prompt_tokens` e `completion_tokens`.

    Com o modelo na tabela, usa o preço dele (e o desconto do cache); senão, as
    variáveis PRICE_OPENAI_TEXT_*.
    """
    usage = usage or {}
    inp = _f(usage.get("prompt_tokens", usage.get("input_tokens", usage.get("inputTokens"))))
    out = _f(usage.get("completion_tokens", usage.get("output_tokens", usage.get("outputTokens"))))
    if not inp and not out:
        return 0.0
    prices = _model_prices(TEXT_TOKEN_PRICES, model) or {
        "in": float(settings.price_openai_text_input_per_mtok),
        "cached": float(settings.price_openai_text_input_per_mtok),
        "out": float(settings.price_openai_text_output_per_mtok),
    }
    details = usage.get("prompt_tokens_details") or usage.get("input_tokens_details") or {}
    cached = min(_f(details.get("cached_tokens")) if isinstance(details, dict) else 0.0, inp)
    total = (
        (inp - cached) / 1_000_000 * prices["in"]
        + cached / 1_000_000 * prices["cached"]
        + out / 1_000_000 * prices["out"]
    )
    return round(total, 6)


def video_cost(duration_s: float | None) -> float:
    """Custo Kling: segundos faturáveis × preço por segundo."""
    seconds = max(_f(duration_s), 0.0)
    return round(seconds * settings.price_kling_per_second_usd, 6)


def add_usd(*values: float | None) -> float:
    """Soma custos parciais (None = 0)."""
    return round(sum(_f(v) for v in values), 6)


def estimate_job_usd(job_type: str | Any) -> float:
    """Estimativa local (sem rede) do burn USD de um job, para teto diario.

    Conservadora o bastante para bloquear antes do vendor; nao e cobranca.
    Avatar/cena incluem 1 geracao + 1 refine tipico.
    """
    raw = getattr(job_type, "value", job_type)
    t = str(raw or "").upper()
    img = _unit_image_usd()

    if t in ("AVATAR", "REALISTIC", "EXTRA_CHARACTER"):
        return round(img * 2.0, 6)
    if t == "STORYBOARD":
        return round(img * 2.0, 6)
    if t == "STORY":
        # Texto curto: ~ordem de alguns centavos.
        return 0.05
    if t == "EBOOK":
        pages = max(int(settings.ebook_pages or 1), 1)
        factor = 2.0 if (settings.ebook_face_match and settings.ebook_refine_scene) else 1.25
        return round(pages * img * factor, 6)
    if t == "VIDEO":
        return video_cost(settings.default_video_duration_s)
    if t == "NARRATED_VIDEO":
        return round(video_cost(settings.default_video_duration_s) + 0.05, 6)
    return round(img, 6)
