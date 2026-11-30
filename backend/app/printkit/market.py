"""Países de venda do impresso: Brasil (BRL) e Chile (CLP, desde 30/11/2026)."""

from __future__ import annotations

from typing import Any

BR = "BR"
CL = "CL"
COUNTRIES = (BR, CL)

_CURRENCY = {BR: "BRL", CL: "CLP"}
_NAMES = {BR: "Brasil", CL: "Chile"}

# Regiões do Chile pelo código ISO 3166-2:CL (cabem no campo `state`, de 2 letras).
CL_REGIONS = frozenset(
    {
        "AP",  # Arica y Parinacota
        "TA",  # Tarapacá
        "AN",  # Antofagasta
        "AT",  # Atacama
        "CO",  # Coquimbo
        "VS",  # Valparaíso
        "RM",  # Metropolitana de Santiago
        "LI",  # Libertador General Bernardo O'Higgins
        "ML",  # Maule
        "NB",  # Ñuble
        "BI",  # Biobío
        "AR",  # La Araucanía
        "LR",  # Los Ríos
        "LL",  # Los Lagos
        "AI",  # Aysén
        "MA",  # Magallanes
    }
)


def normalize_country(value: str | None) -> str:
    """Só BR e CL existem. Qualquer outro valor (ou vazio) fica no Brasil."""
    code = (value or "").strip().upper()
    return code if code in COUNTRIES else BR


def currency_for(country: str | None) -> str:
    return _CURRENCY[normalize_country(country)]


def country_name(country: str | None) -> str:
    return _NAMES[normalize_country(country)]


def default_country(project: Any) -> str:
    """País de um pedido novo: conta do Chile ou livro em espanhol abre no Chile."""
    account = getattr(project, "user", None)
    if normalize_country(getattr(account, "country", None)) == CL:
        return CL
    language = (getattr(project, "language", None) or "").strip().lower()
    if language.startswith("es"):
        return CL
    return BR
