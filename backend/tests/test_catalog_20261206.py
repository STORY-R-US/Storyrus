"""Approved storefront artwork and new Studio designs share the same references."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from app.services import book_design

ROOT = Path(__file__).parents[2]


def release():
    return json.loads((ROOT / "docs/catalog-approved-20261206.json").read_text("utf-8"))


def test_approved_release_matches_all_locales_and_current_studio_references():
    audit = release()
    assert audit["catalog_version"] == 9
    next_release = json.loads((ROOT / "docs/catalog-approved-20261215.json").read_text("utf-8"))
    updates = {asset["file"]: asset for asset in next_release["assets"]}
    latest = json.loads((ROOT / "docs/catalog-approved-20261217.json").read_text("utf-8"))
    updates.update({a.get("previous_file", a["file"]): a for a in latest["assets"]})
    assert len(audit["assets"]) == 886
    assert len({asset["key"] for asset in audit["assets"]}) == 886
    assert len({asset["index"] for asset in audit["assets"]}) == 89
    models = json.loads((ROOT / "apps/web/src/catalogModels.json").read_text("utf-8"))
    localized = json.loads((ROOT / "apps/web/src/localizedExamples.json").read_text("utf-8"))
    cover_formats = json.loads((ROOT / "apps/web/src/coverFormats.json").read_text("utf-8"))
    for asset in audit["assets"]:
        update = updates.get(asset["file"])
        if update:
            assert update["previous_sha256"] == asset["sha256"]
        current = update or asset
        data = (ROOT / "apps/web" / current["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == current["sha256"], asset["key"]
        key = f"catalog-{asset['style']}-{asset['index']}"
        if asset["lang"] == "pt":
            frozen = book_design.snapshot(key, version=9)
            assert frozen["reference_files"][asset["role"]] == asset["reference_file"]
            assert frozen["reference_sha256"][asset["role"]] == asset["sha256"]
            design = book_design.snapshot(key)
            assert book_design.reference(design, asset["role"]) == data
            assert design["reference_files"][asset["role"]] == current["reference_file"]
        source = models[key]["sources"][asset["role"]]
        locale = localized.get(source, {}).get(asset["lang"], source)
        # Legacy sources may resolve through the cover-normalization map in the UI.
        locale = cover_formats.get(locale, locale)
        assert "public/exemplos/" + locale == current["file"], asset["key"]


def test_v9_changes_only_approved_references_and_preserves_existing_v8_orders():
    old = book_design.definitions(8)
    current = book_design.definitions(9)
    # Cristobal was restored to its existing storefront URL in both styles.
    restored = {"catalog-realistic-4", "catalog-cartoon-4"}
    assert set(old["models"]) | restored == set(current["models"])
    assert old["unavailable"] == current["unavailable"]
    updated = {
        f"catalog-{asset['style']}-{asset['index']}"
        for asset in release()["assets"]
        if asset["lang"] == "pt"
    }
    for key, model in old["models"].items():
        if key not in updated:
            assert current["models"][key] == model
            continue
        assert {
            k: v
            for k, v in current["models"][key].items()
            if k not in {"sources", "reference_files"}
        } == {k: v for k, v in model.items() if k not in {"sources", "reference_files"}}
        frozen = book_design.snapshot(key, version=8)
        project = SimpleNamespace(
            style=model["style"], book_profile={"stage": "paid", "book_design": frozen}
        )
        assert book_design.select(project, key) == book_design.standard_interior(frozen)
        assert book_design.resolve(project.book_profile) == book_design.standard_interior(frozen)
        assert project.book_profile["book_design"] == frozen
