"""Validate the complete 46-book release and compatibility of saved orders."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from app.services import book_design

ROOT = Path(__file__).parents[2]
INDEXES = {*range(69, 114), 118}


def test_v10_gallery_matches_the_locales_and_studio():
    audit = json.loads((ROOT / "docs/catalog-approved-20261215.json").read_text("utf-8"))
    assert audit["catalog_version"] == book_design.CURRENT_CATALOG_VERSION == 10
    assert audit["previous_catalog_version"] == 9
    assets = audit["assets"]
    assert len(assets) == len({item["sha256"] for item in assets}) == 828
    assert {(a["index"], a["style"], a["lang"], a["role"]) for a in assets} == {
        (index, style, lang, role)
        for index in INDEXES
        for style in ("realistic", "cartoon")
        for lang in ("pt", "en", "es")
        for role in ("cover", "page", "holding")
    }
    web = ROOT / "apps/web"
    localized = json.loads((web / "src/localizedExamples.json").read_text("utf-8"))
    for asset in assets:
        key = f"catalog-{asset['style']}-{asset['index']}"
        model = book_design.definitions(10)["models"][key]
        role = asset["role"]
        source = model["sources"][role]
        assert "public/exemplos/" + localized[source][asset["lang"]] == asset["file"]
        data = (web / asset["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == asset["sha256"] != asset["previous_sha256"]
        if asset["lang"] == "pt":
            assert asset["reference_file"] == source == model["reference_files"][role]
            assert book_design.reference(model, role) == data


def test_v10_updates_only_the_selected_references_and_keeps_v9_orders():
    old, new = book_design.definitions(9), book_design.definitions(10)
    assert old["unavailable"] == new["unavailable"]
    assert old["models"].keys() == new["models"].keys()
    for key, model in old["models"].items():
        updated = new["models"][key]
        if model["catalog_index"] not in INDEXES:
            assert model == updated
            continue
        assert updated == {
            **model,
            "sources": updated["sources"],
            "reference_files": updated["reference_files"],
        }
        frozen = book_design.snapshot(key, version=9)
        current = book_design.snapshot(key)
        for role in ("cover", "page", "holding"):
            assert frozen["reference_sha256"][role] != current["reference_sha256"][role]
        project = SimpleNamespace(
            style=model["style"], book_profile={"stage": "paid", "book_design": frozen}
        )
        assert book_design.select(project, key) == book_design.standard_interior(frozen)
        assert book_design.resolve(project.book_profile) == book_design.standard_interior(frozen)
        assert project.book_profile["book_design"] == frozen
