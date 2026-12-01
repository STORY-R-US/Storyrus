"""Import the approved 522-image manifest without altering frozen catalog references."""

import hashlib
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services import illustrative_style  # noqa: E402

SOURCE = Path(sys.argv[1]).resolve()
PREFIX = "educational-illustrative-20261201"
ART = ROOT / "backend/app/assets/composition_examples"
WEB = ROOT / "apps/web"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def export(job):
    index, key, asset = job
    style, role, lang = key.split("-")
    source = SOURCE / asset["path"]
    assert asset["state"] == "visually_reviewed", source
    assert hashlib.sha256(source.read_bytes()).hexdigest() == asset["sha256"], source
    relative = f"public/exemplos/{PREFIX}/{index}/{style}/{role}-{lang}.webp"
    target = WEB / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as original:
        original = original.convert("RGB")
        assert original.size == ((1774, 887) if role == "page" else (1254, 1254))
        original.save(target, "WEBP", lossless=True, method=3)
        with Image.open(target) as result:
            assert ImageChops.difference(original, result.convert("RGB")).getbbox() is None
    if lang == "pt":
        shutil.copyfile(target, ART / "catalog_models" / f"{style}-{index}-{role}-20261201.webp")
    return {"file": relative, "source_sha256": asset["sha256"],
            "webp_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "size": asset["size"]}


batch = read(SOURCE / "batch.json")
assert [b["index"] for b in batch["books"]] == list(range(119, 148))
jobs = [(b["index"], key, asset) for b in batch["books"] for key, asset in b["assets"].items()]
assert len(jobs) == 522
assets = []
with ThreadPoolExecutor(max_workers=4) as pool:
    for asset in pool.map(export, jobs):
        assets.append(asset)
        if len(assets) % 18 == 0:
            print(f"Exported and pixel-verified {len(assets)}/522", flush=True)

definitions = read(ART / "book-designs-v7.json")
definitions["version"] = 8
models = read(WEB / "src/catalogModels.json")
localized = read(WEB / "src/localizedExamples.json")
for book in batch["books"]:
    index = book["index"]
    for style in ("realistic", "cartoon"):
        key = f"catalog-{style}-{index}"
        model = definitions["models"][key]
        sources = {role: f"catalog_models/{style}-{index}-{role}-20261201.webp"
                   for role in ("cover", "page", "holding")}
        model["sources"] = sources
        model["reference_files"] = sources.copy()
        # Theme titles stay complete. Studio personalizes them with the actual child's name.
        model["title_templates"] = {"pt-BR" if lang == "pt" else lang: title.split("\n", 1)[1]
                                    for lang, title in book["titles"].items()}
        model["illustrative_style"] = illustrative_style.VERSION
        model["finish"] = illustrative_style.direction(
            {"illustrative_style": illustrative_style.VERSION}, style, "cover")
        model["cover"]["scene_direction"] = (
            "Follow the approved reference composition, rounded navy complete title and "
            "warm thematic setting. Preserve actual project identities; adapt 3–6 meaningful "
            "objects and an optional cute fictional mascot to the requested theme. Keep faces "
            "and actions clear of lettering. No logo, blank title band or unrelated sample cast.")
        model["interior"]["description"] = (
            "Two equally sized square pages form one 2:1 spread. Distinct sequential actions "
            "share the approved cast, wardrobe, thematic objects and warm illustrative world. "
            "Compact rounded navy narrative in quiet scenery, clear of faces and gutter. "
            "Keep the same actions and scene across PT, EN and ES, changing only text.")
        model["visual"].update(background="warm_rich_thematic_setting_with_meaningful_props",
                               color="luminous_theme_colors_and_natural_skin")
        if style == "realistic":
            model["visual"]["finish"] = "lifelike_humans_light_illustrative_finish"
        models[key]["sources"] = sources.copy()
        for role, reference in sources.items():
            locales = {lang: f"{PREFIX}/{index}/{style}/{role}-{lang}.webp" for lang in ("pt", "en", "es")}
            localized[reference] = locales
            localized[locales["pt"]] = locales

write(ART / "book-designs-v8.json", definitions)
write(WEB / "src/catalogModels.json", models)
write(WEB / "src/localizedExamples.json", localized)
write(ROOT / "docs/catalog-illustrative-20261201.json", {
    "catalog_version": 8, "direction": batch["direction"],
    "approval": "User authorized integration and publication on 2026-12-01",
    "books": [{"index": b["index"], "name": b["name"], "titles": b["titles"]} for b in batch["books"]],
    "assets": assets,
})
print("Imported all 522 approved assets; legacy versions and references preserved.")
