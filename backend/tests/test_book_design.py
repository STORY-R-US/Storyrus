import copy
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import book_design


@pytest.mark.parametrize("model", ["family", "adventure", "cartoon"])
def test_design_freezes_one_complete_catalog_trio(model):
    design = book_design.snapshot(model)
    assert set(design["reference_sha256"]) == {"cover", "page", "holding"}
    assert book_design.resolve({"book_design": design}) == book_design.standard_interior(design)
    changed = copy.deepcopy(design)
    changed["cover"]["region"][0] += 0.01
    with pytest.raises(HTTPException) as error:
        book_design.resolve({"book_design": changed})
    assert error.value.status_code == 409


def test_auto_keeps_the_selected_book_when_theme_changes():
    design = book_design.snapshot("family")
    project = SimpleNamespace(
        book_profile={"book_design": design}, style="realistic", theme="Aventura espacial"
    )
    assert book_design.select(project, "auto") == book_design.standard_interior(design)
    with pytest.raises(HTTPException) as error:
        book_design.select(project, "cartoon")
    assert error.value.status_code == 400


@pytest.mark.parametrize("theme", ["André no computador", "Amor em família", "Aventura espacial"])
def test_new_realistic_books_use_the_meu_pai_heroi_standard_for_every_theme(theme):
    project = SimpleNamespace(book_profile={}, style="realistic", theme=theme)
    selected = book_design.select(project, "auto")
    assert selected["id"] == "adventure"
    assert selected["version"] == 3
    assert selected["visual"]["finish"] == "premium_photographic_editorial_realism"
    # Regra de 03/12/2026: texto no alto e centralizado em todas as páginas (livros-modelo).
    assert book_design.preview_interior(selected)["alignment"] == "center"
    assert book_design.preview_interior(selected)["mode"] == "two_scenes"


@pytest.mark.parametrize("version", [1, 2])
def test_existing_frozen_adventure_design_still_resolves_without_migration(version):
    original = book_design.snapshot("adventure", version=version)
    assert book_design.resolve({"book_design": original}) == book_design.standard_interior(original)
    assert original != book_design.snapshot("adventure")
    project = SimpleNamespace(
        book_profile={"book_design": original}, style="realistic", theme="new"
    )
    assert book_design.select(project, "auto") == book_design.standard_interior(original)


def test_new_quality_policy_uses_realistic_light_and_local_navy_typography():
    from app.services import editorial_profile

    design = book_design.snapshot("adventure")
    profile = {"editorial": editorial_profile.snapshot(), "book_design": design}
    policy = editorial_profile.policy(profile)
    assert policy["typography"]["titleColor"] == "#061A45"
    assert policy["typography"]["color"] == "#071337"
    assert policy["typography"]["titleFontFile"] == "Nunito-Black.ttf"
    assert "photographic editorial realism" in policy["visual"]["artDirection"]
    prompt = book_design.prompt(design, "preview_page", "André desenha uma flor")
    assert "André desenha uma flor" in prompt
    assert "left-aligned" in prompt
    assert "never copy the example father" in prompt


@pytest.mark.parametrize(
    "title", ["Meu Pai, Meu Herói!", "My Dad, My Hero!", "¡Mi Papá, Mi Héroe!"]
)
def test_reference_titles_fit_safe_margins_before_any_generation(title):
    import io

    from PIL import Image

    from app.services import editorial_profile
    from app.workers import editorial_render

    raw = io.BytesIO()
    Image.new("RGB", (1024, 1024), "skyblue").save(raw, "PNG")
    profile = {
        "editorial": editorial_profile.snapshot(),
        "book_design": book_design.snapshot("adventure"),
    }
    _, layout = editorial_render.text(raw.getvalue(), title, profile, title=True)
    assert layout["text"] == title
    assert layout["weight"] == 900
    assert layout["ink_region_with_margin"][1] >= 0.04


@pytest.mark.parametrize("model", ["family", "cartoon", "adventure"])
def test_all_sixteen_literal_passages_appear_once_in_catalog_layout(model):
    design = book_design.snapshot(model)
    passages = [f"Verso literal número {i:02d}." for i in range(1, 17)]
    result = [book_design.pair_content(design, n, passages) for n in range(1, 17)]
    combined = "\n".join(text for _, text, _ in result)
    for passage in passages:
        assert combined.count(passage) == 1
    if model != "adventure":
        assert sum(role == "illustration" and not text for role, text, _ in result) == 8
        assert result[0][0] == ("reading" if model == "family" else "illustration")


@pytest.mark.parametrize("model", ["catalog-realistic-9", "catalog-realistic-6", "cartoon"])
def test_every_page_keeps_text_and_illustration_together_at_the_top(model):
    """Regra de 03/12/2026: nada de página só de texto + página só de imagem."""
    raw = book_design.snapshot(model)
    assert raw["interior"]["mode"] in {"text_left", "text_right"}
    design = book_design.resolve({"book_design": raw})
    assert design["interior"]["mode"] == "two_scenes"
    assert design["interior"]["region"] == book_design.STANDARD_INTERIOR["region"]
    assert design["interior"]["alignment"] == "center"
    assert design["interior"]["catalog_mode"] == raw["interior"]["mode"]
    assert book_design.preview_interior(design)["mode"] == "two_scenes"
    assert "PAGE LAYOUT OVERRIDE" in book_design.prompt(design, "page", "Lia monta a árvore")
    assert "PAGE LAYOUT OVERRIDE" not in book_design.prompt(design, "cover", "Lia")
    # O snapshot gravado continua o do catálogo: retomar o pedido não troca o padrão
    # nem apaga a calibração da capa aprovada.
    project = SimpleNamespace(
        book_profile={"book_design": raw, "cover_calibration": {"sha256": "ok"}},
        style=raw["style"],
        theme="Natal",
    )
    book_design.select(project, model)
    assert project.book_profile["book_design"] == raw
    assert project.book_profile["cover_calibration"] == {"sha256": "ok"}
    tampered = copy.deepcopy(raw)
    tampered["interior"]["region"][0] += 0.01
    with pytest.raises(HTTPException):
        book_design.resolve({"book_design": tampered})


def test_catalog_pairs_are_no_longer_split_in_the_book_pipeline():
    from app.services import editorial_profile

    raw = book_design.snapshot("catalog-realistic-9")
    profile = {"editorial": editorial_profile.snapshot(), "book_design": raw}
    policy = editorial_profile.policy(profile)
    assert policy["referenceComposition"]["bodyRegion"] == book_design.STANDARD_INTERIOR["region"]
    assert policy["typography"]["bodyAlignment"] == "center"


def _image(data):
    import io

    from PIL import Image

    with Image.open(io.BytesIO(data)) as image:
        return image.convert("RGB")


@pytest.mark.parametrize(
    "model,side",
    [
        ("catalog-realistic-30", "right"),  # duas cenas
        ("catalog-realistic-9", "right"),  # texto à esquerda: a ilustração é a direita
        ("catalog-realistic-6", "left"),  # texto à direita: a ilustração é a esquerda
        ("catalog-cartoon-8", "right"),
        ("catalog-cartoon-7", "left"),
        ("family", "right"),
    ],
)
def test_flat_page_reference_is_one_page_never_the_open_book_photo(model, side):
    """04/12/2026: a página 2 do Abuelo saiu como livro aberto sobre a mesa, copiado da
    foto de referência do catálogo. Página plana recebe só UMA página, sem capa e vinco."""
    from PIL import ImageChops

    design = book_design.standard_interior(book_design.snapshot(model))
    spread = _image(book_design.reference(design, "page"))
    if model in ("catalog-realistic-6", "catalog-cartoon-7", "catalog-cartoon-8"):
        assert spread.width == spread.height
        page_size = round(spread.width * 0.46)
        x, y = (spread.width - 2 * page_size) // 2, (spread.height - page_size) // 2
        spread = spread.crop((x, y, x + 2 * page_size, y + page_size))
    assert spread.width >= book_design.SPREAD_ASPECT * spread.height
    page = _image(book_design.page_reference(design))
    assert page.width < spread.width / 2  # nada do vinco nem da outra página
    assert 0.75 < page.width / page.height < 1.25
    half = spread.width / 2
    crop = book_design.PAGE_CROP
    left = half + crop["gutter"] * half if side == "right" else crop["outer"] * half
    expected = spread.crop(
        (
            round(left),
            round(crop["top"] * spread.height),
            round(left) + page.width,
            round(crop["top"] * spread.height) + page.height,
        )
    )
    assert ImageChops.difference(page, expected).getbbox() is None
    assert book_design.page_reference(design) == book_design.page_reference(design)


@pytest.mark.parametrize("model", ["adventure", "cartoon", "catalog-cartoon-100"])
def test_square_page_reference_is_sent_unchanged(model):
    design = book_design.snapshot(model)
    assert book_design.page_reference(design) == book_design.reference(design, "page")
