"""Every replaced image belongs to one reviewed book, language and stage."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from app.services import book_design

ROOT = Path(__file__).parents[2]
WEB = ROOT / "apps/web"


def release():
    return json.loads((ROOT / "docs/catalog-approved-20261217.json").read_text("utf-8"))


def test_v11_approved_gallery_and_studio():
    audit = release()
    assert audit["catalog_version"] == book_design.CURRENT_CATALOG_VERSION == 11
    assert audit["previous_catalog_version"] == 10
    assets = audit["assets"]
    assert len(assets) == len({item["sha256"] for item in assets}) == 767
    assert len({a["file"] for a in assets}) == 767
    assert len({a["index"] for a in assets}) == 53
    assert len({(a["index"], a["style"], a["lang"], a["role"]) for a in assets}) == len(assets)
    models = json.loads((WEB / "src/catalogModels.json").read_text("utf-8"))
    localized = json.loads((WEB / "src/localizedExamples.json").read_text("utf-8"))
    formats = json.loads((WEB / "src/coverFormats.json").read_text("utf-8"))
    for asset in assets:
        key = f"catalog-{asset['style']}-{asset['index']}"
        model = book_design.definitions(11)["models"][key]
        role, lang = asset["role"], asset["lang"]
        assert lang in ("pt", "en", "es")
        source = model["sources"][role]
        assert source == models[key]["sources"][role]
        file = localized.get(source, {}).get(lang, source)
        assert "public/exemplos/" + formats.get(file, file) == asset["file"]
        data = (WEB / asset["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == asset["sha256"] != asset["previous_sha256"]
        assert data[8:16] == b"WEBPVP8 "
        width = int.from_bytes(data[26:28], "little")
        height = int.from_bytes(data[28:30], "little")
        assert [width, height] == asset["dimensions"]
        assert width == height and width >= 768
        if "previous_file" in asset:
            old = (WEB / asset["previous_file"]).read_bytes()
            assert hashlib.sha256(old).hexdigest() == asset["previous_sha256"]
        if lang == "pt":
            assert asset["reference_file"] == source == model["reference_files"][role]
            assert book_design.reference(model, role) == data


def test_v11_changes_only_selected_references_and_retains_v10_orders():
    old, new = book_design.definitions(10), book_design.definitions(11)
    assert old["unavailable"] == new["unavailable"]
    assert old["models"].keys() == new["models"].keys()
    replacements = {
        (f"catalog-{a['style']}-{a['index']}", a["role"]): a["reference_file"]
        for a in release()["assets"]
        if a["lang"] == "pt"
    }
    for key, model in old["models"].items():
        expected = {**model}
        for field in ("sources", "reference_files"):
            expected[field] = {
                role: replacements.get((key, role), source) for role, source in model[field].items()
            }
        assert new["models"][key] == expected
        if expected == model:
            continue
        frozen = book_design.snapshot(key, version=10)
        project = SimpleNamespace(
            style=model["style"], book_profile={"stage": "paid", "book_design": frozen}
        )
        assert book_design.select(project, key) == book_design.standard_interior(frozen)
        assert book_design.resolve(project.book_profile) == book_design.standard_interior(frozen)
        assert project.book_profile["book_design"] == frozen
