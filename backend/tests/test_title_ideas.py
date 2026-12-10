"""Filtro dos títulos sugeridos pela IA (09/12/2026)."""

from app.services import title_ideas


def test_problem_flags_long_loose_copied_and_nameless_titles():
    theme = "Aniversário de 5 anos com piquenique no parque"
    assert title_ideas.problem("Lia e o Piquenique dos Cinco Anos", name="Lia", theme=theme) is None
    assert (
        title_ideas.problem("Lia comemora 5 anos com alegria e piquenique no dia", name="Lia")
        == "too_long"
    )
    assert title_ideas.problem("Lia Faz Cinco Anos com", name="Lia") == "dangling_end"
    assert title_ideas.problem("O Piquenique Mais Doce", name="Lia") == "missing_name"
    assert (
        title_ideas.problem("Lia: 5 anos com piquenique no parque", name="Lia", theme=theme)
        == "copies_theme"
    )
    assert title_ideas.problem("Lia e o Céu", name="Lia", current="lia e o céu") == (
        "same_as_current"
    )


def test_name_check_ignores_accents_and_uses_first_name():
    assert title_ideas.problem("Luísa Aprendendo as Emoções", name="Luisa Maria") is None
    assert title_ideas.starts_with_name("Ana e o Lápis Mágico", "Ana Clara")


def test_pick_cleans_dedupes_and_puts_name_first():
    picked = title_ideas.pick(
        [
            "“Um Dia com a Lia”",
            "Lia e o Mar.",
            "lia e o mar",
            "Lia, Pequena Exploradora",
        ],
        name="Lia",
    )
    assert picked == ["Lia e o Mar", "Lia, Pequena Exploradora", "Um Dia com a Lia"]
