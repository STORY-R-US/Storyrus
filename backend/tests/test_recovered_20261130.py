"""Recovered previews add six designs while preserving frozen customer books."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app.services import book_design

ROOT = Path(__file__).parents[2]


def test_v8_only_adds_six_models_and_preserves_old_project_snapshots():
    old = book_design.definitions(7)
    new = book_design.definitions(8)
    assert new["unavailable"] == old["unavailable"]
    assert set(new["models"]) - set(old["models"]) == {
        f"catalog-{style}-{index}"
        for style in ("realistic", "cartoon")
        for index in (148, 149, 150)
    }
    for key, model in old["models"].items():
        assert new["models"][key] == model
    for key in ("catalog-realistic-21", "catalog-cartoon-119"):
        frozen = book_design.snapshot(key, version=7)
        project = SimpleNamespace(style=frozen["style"], book_profile={"book_design": frozen})
        assert book_design.select(project, key) == frozen
        assert book_design.resolve(project.book_profile) == frozen


@pytest.mark.parametrize("index", (148, 149, 150))
def test_recovered_models_share_titles_and_have_complete_distinct_references(index):
    realistic = book_design.snapshot(f"catalog-realistic-{index}")
    cartoon = book_design.snapshot(f"catalog-cartoon-{index}")
    assert realistic["title_templates"] == cartoon["title_templates"]
    assert realistic["typography"] == cartoon["typography"]
    assert cartoon["visual"]["finish"] == "amor_de_bisavo_cartoon"
    for model in (realistic, cartoon):
        assert model["version"] == 8
        assert book_design.resolve({"book_design": model}) == model
        assert len(set(model["reference_sha256"].values())) == 3
        for role, file in model["reference_files"].items():
            with Image.open(book_design.ROOT / file) as im:
                assert abs(im.width / im.height - (2 if role == "page" else 1)) < 0.01
    if index == 148:
        assert cartoon["example_names"]["es"] == "Cristóbal"


def test_all_54_exported_images_match_reviewed_checksums():
    audit = json.loads((ROOT / "docs/catalog-recovered-20261130.json").read_text("utf-8"))
    assert len(audit["assets"]) == 54
    assert len({a["webp_sha256"] for a in audit["assets"]}) == 54
    for asset in audit["assets"]:
        path = ROOT / "apps/web" / asset["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == asset["webp_sha256"]
