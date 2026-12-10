"""Filtro dos títulos sugeridos pela IA (09/12/2026).

Pedido do André: os títulos sugeridos só reorganizavam as palavras do tema, alguns
terminavam soltos ("...com alegria e piquenique no dia") e não seguiam a regra da Ana
(nome da criança primeiro, títulos curtos e positivos). A IA escreve oito candidatos;
este filtro descarta os ruins e põe primeiro os que começam com o nome.
"""

from __future__ import annotations

import re
import unicodedata

MAX_CHARS = 60
MAX_WORDS = 9
# Quatro palavras seguidas do tema dentro do título = o título copiou a frase digitada.
THEME_COPY_RUN = 4

# Palavras que não podem fechar um título (artigo, preposição, conjunção).
DANGLING = {
    # pt
    "e",
    "de",
    "do",
    "da",
    "dos",
    "das",
    "no",
    "na",
    "nos",
    "nas",
    "em",
    "com",
    "para",
    "pra",
    "por",
    "pelo",
    "pela",
    "o",
    "a",
    "os",
    "as",
    "um",
    "uma",
    "que",
    "ao",
    "aos",
    "sem",
    "seu",
    "sua",
    "meu",
    "minha",
    "ou",
    "mas",
    "se",
    # es
    "y",
    "del",
    "el",
    "la",
    "los",
    "las",
    "en",
    "con",
    "al",
    "un",
    "una",
    "su",
    "mi",
    "o",
    # en
    "and",
    "of",
    "the",
    "an",
    "in",
    "on",
    "with",
    "for",
    "to",
    "at",
    "by",
    "my",
    "your",
    "or",
}

_QUOTES = "\"'“”‘’«»`"


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _plain(text))


def clean(title) -> str:
    """Tira aspas, espaços repetidos e pontuação final (exceto ! e ?)."""
    if not isinstance(title, str):
        return ""
    text = " ".join(title.split()).strip(_QUOTES + " ")
    text = re.sub(r"[.,;:–—-]+$", "", text).strip(_QUOTES + " ")
    return text


def copies_theme(title: str, theme: str, name: str = "") -> bool:
    skip = set(words(name))
    theme_words = [w for w in words(theme) if w not in skip]
    title_words = [w for w in words(title) if w not in skip]
    if len(theme_words) < THEME_COPY_RUN or len(title_words) < THEME_COPY_RUN:
        return False
    runs = {
        tuple(theme_words[i : i + THEME_COPY_RUN])
        for i in range(len(theme_words) - THEME_COPY_RUN + 1)
    }
    return any(
        tuple(title_words[i : i + THEME_COPY_RUN]) in runs
        for i in range(len(title_words) - THEME_COPY_RUN + 1)
    )


def problem(title: str, *, name: str = "", theme: str = "", current: str = "") -> str | None:
    """Motivo para descartar o título, ou None se ele serve."""
    if not title:
        return "empty"
    tokens = words(title)
    if not tokens:
        return "empty"
    if len(title) > MAX_CHARS or len(title.split()) > MAX_WORDS:
        return "too_long"
    if tokens[-1] in DANGLING:
        return "dangling_end"
    if current and _plain(title) == _plain(" ".join(current.split())):
        return "same_as_current"
    first = words(name)[:1]
    if first and first[0] not in tokens:
        return "missing_name"
    if theme and copies_theme(title, theme, name):
        return "copies_theme"
    return None


def starts_with_name(title: str, name: str) -> bool:
    first = words(name)[:1]
    return bool(first) and words(title)[:1] == first


def pick(candidates, *, name: str = "", theme: str = "", current: str = "", limit: int = 5):
    """Títulos que passaram no filtro, sem repetição; os que começam com o nome vêm antes."""
    seen: set[str] = set()
    kept: list[str] = []
    for raw in candidates or []:
        title = clean(raw)
        key = _plain(title)
        if not title or key in seen:
            continue
        if problem(title, name=name, theme=theme, current=current):
            continue
        seen.add(key)
        kept.append(title)
    kept.sort(key=lambda title: 0 if starts_with_name(title, name) else 1)
    return kept[:limit]
