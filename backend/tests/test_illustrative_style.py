from types import SimpleNamespace

import pytest

from app.services import book_design, book_profile, editorial_profile, illustrative_style


@pytest.mark.parametrize(
    "title,name,expected",
    [
        ("Contar", "Mafalda", "MAFALDA\nContar"),
        ("Pequenos Passos com Jesus", "Gabriel", "GABRIEL\nPequenos Passos com Jesus"),
        ("A Viagem da Gota de Água", "Luna", "LUNA\nA Viagem da Gota de Água"),
        ("Ana Clara e as cores", "Ana Clara", "ANA CLARA e as cores"),
        ("Anatomia", "Ana", "ANA\nAnatomia"),
        ("É a vez de João", "João", "É a vez de JOÃO"),
        ("LUNA\nContar", "Luna", "LUNA\nContar"),
        ("Contar", "", "Contar"),
        ("", "Luna", ""),
    ],
)
def test_full_title_and_accented_name_are_preserved_without_duplication(title, name, expected):
    assert illustrative_style.personalized_title(title, name) == expected
    assert illustrative_style.personalized_title(expected, name) == expected


def test_only_new_projects_receive_the_approved_direction():
    body = SimpleNamespace(
        languages=["pt-BR"],
        language="pt-BR",
        title="Contar",
        child_name="Mafalda",
        gender="f",
        theme_description="Números",
        theme="learning",
        characters="",
    )
    profile = book_profile.initial_profile(body)
    assert profile["illustrative_style"] == illustrative_style.VERSION
    assert profile["title"] == "MAFALDA\nContar"
    assert illustrative_style.direction({}, "realistic", "cover") == ""


@pytest.mark.parametrize("style,model", [("realistic", "adventure"), ("cartoon", "cartoon")])
def test_new_direction_overrides_old_finish_without_mutating_frozen_catalog(style, model):
    design = book_design.snapshot(model)
    profile = {"editorial": editorial_profile.snapshot(), "book_design": design}
    old = editorial_profile.policy(profile)
    new = editorial_profile.policy({**profile, "illustrative_style": illustrative_style.VERSION})
    assert "NO LOGO" in new["visual"]["artDirection"]
    assert "3–6 meaningful theme objects" in new["visual"]["artDirection"]
    assert "same scene" in new["visual"]["artDirection"]
    assert new["typography"]["titleColor"] == "#061A45"
    assert editorial_profile.policy(profile) == old
    assert book_design.resolve(profile) == book_design.standard_interior(design)


def test_reading_exterior_remains_photographic_and_quiet_pages_remain_readable():
    profile = {"illustrative_style": illustrative_style.VERSION}
    reading = illustrative_style.direction(profile, "cartoon", "holding")
    assert "EXACT approved localized cover" in reading
    assert "not to the real room" in reading
    quiet = illustrative_style.direction(profile, "realistic", "reading_page")
    assert "no mascot or scene behind the passage" in quiet
