"""Proporção por idade e pose natural (09/12/2026)."""

from types import SimpleNamespace

from app.services import book_profile


def test_child_gets_head_ratio_and_height_next_to_adult():
    rule = book_profile.proportion_rule(SimpleNamespace(child_name="Matteo", child_age=5))
    assert "Matteo is 5 years old: the head is about 1/5 of the standing height" in rule
    assert "64% of the adult's height, around the adult's lower chest" in rule
    assert "never enlarge a head" in rule.lower()
    assert "NATURAL POSE" in rule
    assert "kneels, crouches or sits" in rule


def test_adult_and_unknown_age():
    adult = book_profile.proportion_rule(SimpleNamespace(child_name="Regina", child_age=40))
    assert "Regina is an adult" in adult
    unknown = book_profile.proportion_rule(SimpleNamespace(child_name="Lia", child_age=None))
    assert "as seen in the original photos" in unknown


def test_review_names_the_expected_proportion():
    review = book_profile.proportion_review(SimpleNamespace(child_name="Lia", child_age=2))
    assert "Lia is 2: head about 1/4.5 of the height" in review
    assert "bobblehead" in review
    assert "mannequin" in review
