"""Conferência de rima leve dos versos (português e espanhol).

Regra do André (05/12/2026): o texto tem leve rima e tom educativo. Em cada página de 4
versos, o 2º e o 4º rimam: rima consoante (mesmos sons a partir da vogal tônica) ou toante
(mesmas vogais a partir da tônica). A conferência acha a vogal tônica pela acentuação
gráfica e pelas regras de paroxítona de cada língua. Inglês não é conferido aqui.
"""

from __future__ import annotations

import re

_STRONG = set("aeo")
_ACCENTED = {
    "á": "a",
    "é": "e",
    "í": "i",
    "ó": "o",
    "ú": "u",
    "â": "a",
    "ê": "e",
    "ô": "o",
    "ã": "a",
    "õ": "o",
    "à": "a",
}
_VOWELS = set("aeiouáéíóúâêôãõàü")
_WORD = re.compile(r"[a-záéíóúâêôãõàüñç]+")


def checked_language(language: str | None) -> str | None:
    """'es' ou 'pt' quando a língua é conferida; None para as outras."""
    code = (language or "").lower()
    if code.startswith("es"):
        return "es"
    if code.startswith("pt"):
        return "pt"
    return None


def last_word(line: str) -> str:
    words = _WORD.findall((line or "").lower())
    return words[-1] if words else ""


def _nuclei(word: str, lang: str) -> tuple[list[tuple[int, int]], str]:
    """Núcleos vocálicos (início, fim) da palavra, separando os hiatos."""
    marked = re.sub(r"(?<=[qg])u(?=[eiéí])", "_", word)  # u mudo de que/qui/gue/gui
    if lang == "es" and marked.endswith("y") and len(marked) > 1 and marked[-2] in _VOWELS:
        marked = marked[:-1] + "i"  # rey, hoy: o y final soa como vogal
    out = []
    i = 0
    while i < len(marked):
        if marked[i] not in _VOWELS:
            i += 1
            continue
        j = i + 1
        while j < len(marked) and marked[j] in _VOWELS:
            a, b = marked[j - 1], marked[j]
            if (a in _STRONG or a in "áéó") and (b in _STRONG or b in "áéó"):
                break  # duas vogais fortes: hiato
            if a in "íú" or b in "íú":
                break  # vogal fraca acentuada: hiato
            j += 1
        out.append((i, j))
        i = j
    return out, marked


def _stressed(word: str, lang: str) -> tuple[int | None, list[tuple[int, int]], str]:
    nuclei, marked = _nuclei(word, lang)
    if not nuclei:
        return None, nuclei, marked
    for index, (a, b) in enumerate(nuclei):
        if any(char in _ACCENTED for char in marked[a:b]):
            return index, nuclei, marked
    if lang == "es":
        paroxytone = marked[-1] in _VOWELS or marked[-1] in "ns"
    else:
        paroxytone = bool(re.search(r"(a|e|o|as|es|os|am|em|ens)$", marked))
    index = len(nuclei) - 2 if paroxytone and len(nuclei) > 1 else len(nuclei) - 1
    return index, nuclei, marked


def _plain(text: str) -> str:
    return "".join(_ACCENTED.get(char, char) for char in text).replace("_", "").replace("ü", "u")


def _rhyme_parts(word: str, lang: str) -> tuple[str, str]:
    """(final consoante, final toante) a partir da vogal tônica."""
    index, nuclei, marked = _stressed(word, lang)
    if index is None:
        return "", ""
    a, b = nuclei[index]
    segment = marked[a:b]
    strong = [i for i, char in enumerate(segment) if char in _ACCENTED or char in _STRONG]
    start = a + (strong[0] if strong else 0)
    tail = _plain(marked[start:])
    if lang == "es":
        sound = tail.replace("v", "b").replace("z", "s").replace("h", "")
        sound = re.sub(r"c(?=[ei])", "s", sound).replace("ll", "y")
    else:
        sound = tail.replace("ç", "s").replace("h", "")
        sound = re.sub(r"c(?=[ei])", "s", sound)
    last = ""
    after = [_plain(marked[x:y]) for x, y in nuclei[index + 1 :]]
    if after:
        strong_last = [char for char in after[-1] if char in "aeo"]
        last = strong_last[-1] if strong_last else after[-1][-1]
    return sound, _plain(marked[start]) + last


def rhymes(first: str, second: str, language: str | None) -> bool | None:
    """True/False para pt e es; None quando a língua não é conferida."""
    lang = checked_language(language)
    if lang is None:
        return None
    a, b = last_word(first), last_word(second)
    if not a or not b or a == b:
        return False  # a mesma palavra no fim não é rima
    sound_a, vowels_a = _rhyme_parts(a, lang)
    sound_b, vowels_b = _rhyme_parts(b, lang)
    return bool(sound_a and sound_a == sound_b) or bool(vowels_a and vowels_a == vowels_b)


def page_rhymes(passage: str, language: str | None) -> bool | None:
    """Página de 4 versos: o 2º e o 4º rimam. Outros formatos não são conferidos aqui."""
    lines = [line.strip() for line in (passage or "").splitlines() if line.strip()]
    if len(lines) != 4:
        return None
    return rhymes(lines[1], lines[3], language)


def unrhymed_pages(passages: list[str], language: str | None, fixed: set[int]) -> list[int]:
    """Páginas (1..N) de 4 versos cujo 2º e 4º versos não rimam, fora as fixas."""
    if checked_language(language) is None:
        return []
    return [
        number
        for number, passage in enumerate(passages, 1)
        if number not in fixed and page_rhymes(passage, language) is False
    ]
