"""Approved artwork enters new models without changing existing orders."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import book_design, illustrative_style

ROOT = Path(__file__).parents[2]


def test_v8_changes_only_29_educational_books_in_both_styles():
    old = book_design.definitions(7)
    new = book_design.definitions(8)
    assert old["unavailable"] == new["unavailable"]
    assert set(old["models"]) == set(new["models"])
    assert {key for key in old["models"] if old["models"][key] != new["models"][key]} == {
        f"catalog-{style}-{index}"
        for index in range(119, 148)
        for style in ("realistic", "cartoon")
    }


@pytest.mark.parametrize("style", ["realistic", "cartoon"])
@pytest.mark.parametrize("index", range(119, 148))
def test_old_educational_orders_keep_their_approved_model(style, index):
    key = f"catalog-{style}-{index}"
    old = book_design.snapshot(key, version=7)
    project = SimpleNamespace(style=style, book_profile={"book_design": old, "stage": "paid"})
    assert book_design.select(project, key) == book_design.standard_interior(old)
    assert book_design.resolve(project.book_profile) == book_design.standard_interior(old)
    assert project.book_profile["book_design"] == old
    new = book_design.snapshot(key, version=8)
    assert new["version"] == 8
    assert new["illustrative_style"] == illustrative_style.VERSION
    assert new["typography"]["titleColor"] == "#061A45"
    assert all(
        new["reference_sha256"][role] != old["reference_sha256"][role]
        for role in ("cover", "page", "holding")
    )


@pytest.mark.parametrize("language", ["pt-BR", "en", "es"])
def test_initial_personalized_title_keeps_three_distinct_complete_translations(language):
    key = "catalog-realistic-119"
    model = book_design.snapshot(key)
    project = SimpleNamespace(
        child_name="Ana Clara",
        style="realistic",
        language=language,
        book_profile={
            "stage": "ficha",
            "illustrative_style": illustrative_style.VERSION,
            "title": illustrative_style.personalized_title(
                model["title_templates"][language], "Ana Clara"
            ),
        },
    )
    book_design.select(project, key)
    for lang, original in model["title_templates"].items():
        assert project.book_profile["supplied_locales"][lang]["title"] == "ANA CLARA\n" + original
    assert len({v["title"] for v in project.book_profile["supplied_locales"].values()}) == 3


def test_522_educational_exports_and_studio_references_match_reviewed_releases():
    audit = json.loads((ROOT / "docs/catalog-illustrative-20261201.json").read_text("utf-8"))
    release = json.loads((ROOT / "docs/catalog-approved-20261206.json").read_text("utf-8"))
    updates = {asset["file"]: asset for asset in release["assets"]}
    latest = json.loads((ROOT / "docs/catalog-approved-20261217.json").read_text("utf-8"))
    revisions = {asset["file"]: asset for asset in latest["assets"]}
    assert len(audit["assets"]) == 522
    assert len({a["webp_sha256"] for a in audit["assets"]}) == 522
    for asset in audit["assets"]:
        data = (ROOT / "apps/web" / asset["file"]).read_bytes()
        expected = updates.get(asset["file"], {}).get("sha256", asset["webp_sha256"])
        if asset["file"] in revisions:
            revision = revisions[asset["file"]]
            assert revision["previous_sha256"] == expected
            expected = revision["sha256"]
        assert hashlib.sha256(data).hexdigest() == expected
        if asset["file"].endswith("-pt.webp"):
            index, style, filename = asset["file"].split("/")[-3:]
            role = filename.split("-")[0]
            model = book_design.snapshot(f"catalog-{style}-{index}")
            assert book_design.reference(model, role) == data
