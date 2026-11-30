"""Tabela do impresso, dos extras digitais e da compra só digital.

Desde 24/11/2026 o 20×20 tem um valor por capa: dura R$ 259 e flexível R$ 229.
Desde 30/11/2026 o Chile tem tabela própria em CLP (pesos inteiros, sem centavos):
os valores `*_cents` de um pedido do Chile são pesos, a unidade mínima do CLP.
"""

from __future__ import annotations

from typing import Any

from app.config import settings
from app.printkit.market import BR, CL, normalize_country

# Livro de prova da vitrine. O Stripe recusa cobrança em BRL abaixo de R$ 0,50.
TEST_BOOK_THEME = "livro_teste"
TEST_BOOK_CENTS = 50
# No Chile o mínimo do Stripe é o equivalente a US$ 0,50; CLP 990 fica acima com folga.
TEST_BOOK_CLP = 990

PRINT = "print"
DIGITAL = "digital"


def _test_book(country: str) -> int:
    return TEST_BOOK_CLP if country == CL else TEST_BOOK_CENTS


def book_price_cents(
    book_size: str | None,
    theme: str | None = None,
    cover_type: str | None = None,
    country: str | None = BR,
) -> int:
    if book_size not in {"P", "M"}:
        raise ValueError(book_size or "")
    market = normalize_country(country)
    if theme == TEST_BOOK_THEME:
        return _test_book(market)
    if market == CL:
        # Chile: só o 20×20, com um valor por capa. Sem capa, vale a dura (a maior).
        if cover_type == "soft":
            return int(settings.cl_print_price_soft)
        return int(settings.cl_print_price_hard)
    if book_size == "P":
        return int(settings.print_price_p_cents)
    # Sem capa escolhida, vale o valor da capa dura (o maior), nunca abaixo do real.
    if cover_type == "soft":
        return int(settings.print_price_soft_cents)
    return int(settings.print_price_hard_cents)


def cover_prices(theme: str | None = None, country: str | None = BR) -> dict:
    """Valor do 20×20 em cada capa, para o checkout mostrar os dois."""
    return {
        "hard": book_price_cents("M", theme, "hard", country),
        "soft": book_price_cents("M", theme, "soft", country),
    }


def purchase_choice(project: Any) -> dict:
    """O que a família escolheu comprar. Sem escolha salva: só o impresso."""
    raw = ((getattr(project, "purchase_flow", None) or {}).get("purchase")) or {}
    fulfillment = raw.get("fulfillment") if raw.get("fulfillment") in {PRINT, DIGITAL} else PRINT
    ebook = bool(raw.get("ebook"))
    video = bool(raw.get("video"))
    if fulfillment == DIGITAL and not (ebook or video):
        ebook = True
    return {"fulfillment": fulfillment, "ebook": ebook, "video": video}


def is_digital(project: Any) -> bool:
    return purchase_choice(project)["fulfillment"] == DIGITAL


def ebook_delivered(project: Any) -> bool:
    """PDF liberado para a família.

    Pedidos pagos antes dos extras não têm escolha salva e continuam com o PDF,
    como prometido na compra.
    """
    if not ((getattr(project, "purchase_flow", None) or {}).get("purchase")):
        return True
    return purchase_choice(project)["ebook"]


def _tier(ebook: bool, video: bool, single_ebook: int, single_video: int, bundle: int) -> int:
    if ebook and video:
        return int(bundle)
    if ebook:
        return int(single_ebook)
    if video:
        return int(single_video)
    return 0


def extras_price_cents(
    ebook: bool, video: bool, theme: str | None = None, country: str | None = BR
) -> int:
    if theme == TEST_BOOK_THEME:
        return 0
    if normalize_country(country) == CL:
        return _tier(
            ebook,
            video,
            settings.cl_price_extra_ebook,
            settings.cl_price_extra_video,
            settings.cl_price_extra_bundle,
        )
    return _tier(
        ebook,
        video,
        settings.price_extra_ebook_cents,
        settings.price_extra_video_cents,
        settings.price_extra_bundle_cents,
    )


def digital_price_cents(
    ebook: bool, video: bool, theme: str | None = None, country: str | None = BR
) -> int:
    if not (ebook or video):
        raise ValueError("Escolha o e-book, a história animada ou os dois.")
    market = normalize_country(country)
    if theme == TEST_BOOK_THEME:
        return _test_book(market)
    if market == CL:
        return _tier(
            ebook,
            video,
            settings.cl_price_digital_ebook,
            settings.cl_price_digital_video,
            settings.cl_price_digital_bundle,
        )
    return _tier(
        ebook,
        video,
        settings.price_digital_ebook_cents,
        settings.price_digital_video_cents,
        settings.price_digital_bundle_cents,
    )


def price_table(theme: str | None = None, country: str | None = BR) -> dict:
    """Valores mostrados no checkout, sempre vindos do servidor, na moeda do país."""
    return {
        "book": cover_prices(theme, country),
        "extra": {
            "ebook": extras_price_cents(True, False, theme, country),
            "video": extras_price_cents(False, True, theme, country),
            "bundle": extras_price_cents(True, True, theme, country),
        },
        "digital": {
            "ebook": digital_price_cents(True, False, theme, country),
            "video": digital_price_cents(False, True, theme, country),
            "bundle": digital_price_cents(True, True, theme, country),
        },
    }
