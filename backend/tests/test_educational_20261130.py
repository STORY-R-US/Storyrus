"""Approved educational catalog: complete models, lossless art and order compatibility."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app.services import book_design

ROOT = Path(__file__).parents[2]
INDEXES = range(119, 148)


def test_v7_only_adds_educational_models_and_preserves_existing_orders():
    old = book_design.definitions(6)
    new = book_design.definitions(7)
    assert new["unavailable"] == old["unavailable"]
    assert set(new["models"]) - set(old["models"]) == {
        f"catalog-{style}-{index}" for style in ("realistic", "cartoon") for index in INDEXES
    }
    for key, value in old["models"].items():
        assert new["models"][key] == value
    for key in ("catalog-realistic-21", "catalog-cartoon-69"):
        frozen = book_design.snapshot(key, version=6)
        project = SimpleNamespace(
            style=frozen["style"],
            book_profile={"book_design": frozen, "cover_calibration": {"sha256": "approved"}},
        )
        assert book_design.select(project, key) == book_design.standard_interior(frozen)
        assert book_design.resolve(project.book_profile) == book_design.standard_interior(frozen)
        assert project.book_profile["cover_calibration"] == {"sha256": "approved"}


@pytest.mark.parametrize("index", INDEXES)
def test_educational_models_have_matching_titles_and_distinct_square_references(index):
    realistic = book_design.snapshot(f"catalog-realistic-{index}", version=7)
    cartoon = book_design.snapshot(f"catalog-cartoon-{index}", version=7)
    assert realistic["title_templates"] == cartoon["title_templates"]
    assert realistic["typography"] == cartoon["typography"]
    assert realistic["example_name"] == cartoon["example_name"]
    assert cartoon["visual"]["finish"] == "amor_de_bisavo_cartoon"
    for model in (realistic, cartoon):
        assert model["version"] == 7
        assert book_design.resolve({"book_design": model}) == book_design.standard_interior(model)
        assert len(set(model["reference_sha256"].values())) == 3
        for role, file in model["reference_files"].items():
            with Image.open(book_design.ROOT / file) as im:
                assert im.size == ((1774, 887) if role == "page" else (1254, 1254))


def test_all_522_web_assets_match_the_approved_export_checksums():
    audit = json.loads((ROOT / "docs/catalog-educational-20261130.json").read_text("utf-8"))
    assert len(audit["assets"]) == 522
    assert len({asset["webp_sha256"] for asset in audit["assets"]}) == 522
    for asset in audit["assets"]:
        file = ROOT / "apps/web" / asset["file"]
        assert hashlib.sha256(file.read_bytes()).hexdigest() == asset["webp_sha256"]
