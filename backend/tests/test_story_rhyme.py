"""Conferência de rima leve (versos 2 e 4), pedida pelo André em 05/12/2026."""

import pytest

from app.services.story_rhyme import page_rhymes, rhymes, unrhymed_pages


@pytest.mark.parametrize(
    "first,second",
    [
        ("para que se pueda pegar.", "—¡Bien! Ahora a esperar."),  # consoante
        ("otro plato para Tata", "Son tres: ¡no falta nada!"),  # toante a-a
        ("¡la punta ya no se mueve!", "—dice Tata, y sonríe Meme."),  # toante e-e
        ("tibia, para compartir.", "¡para Meme, Tata y para mí!"),  # aguda em i
        ("y seco todo despacito.", "—dice Tata—. ¡Quedó sequito!"),
        ("quiero tocarla otra vez.", "y cantamos los tres."),
        ("y nos damos un abrazo.", "Ayudar fue mi regalo."),
    ],
)
def test_spanish_light_rhymes_are_found(first, second):
    assert rhymes(first, second, "es") is True


@pytest.mark.parametrize(
    "first,second",
    [
        ("y cuento: uno, dos, tres,", "—¡Bien! Ahora toca esperar."),
        ("¡la puntita quedó firme!", "—dice Tata, y yo sonrío."),
        ("uno para Tata y otro mío.", "¡No me olvido de ninguno!"),
        ("y seco el agua despacio.", "¡Y listo! —me dice Tata."),
        ("¡Ay, la estrella!", "Otra vez la estrella."),  # a mesma palavra não vale
    ],
)
def test_spanish_pages_without_rhyme_are_found(first, second):
    assert rhymes(first, second, "es") is False


@pytest.mark.parametrize(
    "first,second,expected",
    [
        ("e pega o regador com a mão", "e molha a terra do chão", True),
        ("a abelha pousa na flor", "e voa cheia de amor", True),
        ("o vovô chuta a bola", "e ela volta para a sola", True),
        ("e vai até o jardim", "a festa chegou ao fim", True),
        ("e vai até o jardim", "e a flor está triste", False),
        ("e olha a terra molhada", "e ela fica animada", True),
    ],
)
def test_portuguese_rhymes(first, second, expected):
    assert rhymes(first, second, "pt-BR") is expected


def test_only_four_line_pages_in_portuguese_or_spanish_are_checked():
    page = "Lia acorda cedo\ne abre a janela.\nO sol entra no quarto\ne brilha na panela."
    assert page_rhymes(page, "pt-BR") is True
    assert page_rhymes("Lia acorda.\nO sol brilha.", "pt-BR") is None
    assert page_rhymes(page, "en") is None
    assert rhymes("the sun", "is fun", "en") is None


def test_unrhymed_pages_skip_the_dedication_and_the_approved_preview():
    good = (
        "Sostengo fuerte la punta\npara que se pueda pegar.\nCuento hasta cinco.\n—Ahora a esperar."
    )
    bad = "Toco la estrella despacio:\n¡la puntita quedó firme!\n—La arregló tu paciencia\n—dice Tata, y yo sonrío."
    pages = ["Para Matteo, con cariño.", bad, bad, good, bad, good]
    assert unrhymed_pages(pages, "es", fixed={1, 2, 3}) == [5]
    assert unrhymed_pages(pages, "es", fixed=set()) == [2, 3, 5]
    assert unrhymed_pages(pages, "en", fixed=set()) == []
