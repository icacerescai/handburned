import re
from string import Formatter

import pytest

from cdapp.burning import Note, Problem, Stage
from cdapp.folder import Trouble
from cdapp.theme import Look
from cdapp.watch import Kind
from cdapp.words import WORDS


def holes(text):
    return {name for _, name, _, _ in Formatter().parse(text) if name}


@pytest.mark.parametrize("key", WORDS)
def test_both_languages_say_the_same(key):
    english, spanish = WORDS[key]
    assert english.strip() and spanish.strip()
    assert holes(english) == holes(spanish)


def test_every_outcome_has_a_sentence_and_an_explanation():
    keys = [f"folder.{each.value}" for each in Trouble]
    keys += [f"problem.{each.value}" for each in Problem]
    assert [kind for kind in Kind if f"seen.{kind.value}" not in WORDS] == []
    own_words = (Stage.FAILED, Stage.BURNING, Stage.PREPARING)
    keys += [f"burn.{each.value}" for each in Stage if each not in own_words]
    assert [note for note in Note if f"note.{note.value}" not in WORDS] == []
    assert [k for key in keys for k in (key, f"{key}.hint") if k not in WORDS] == []


LOOK = Look()


def luminance(color):
    parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize(
    ("text", "ground"),
    [
        (LOOK.ink, LOOK.paper),
        (LOOK.quiet, LOOK.paper),
        (LOOK.warn, LOOK.paper),
        (LOOK.ink, LOOK.field),
        (LOOK.quiet, LOOK.line),
        (LOOK.accent, LOOK.paper),
    ],
)
def test_text_has_enough_contrast(text, ground):
    light, dark = sorted((luminance(text), luminance(ground)), reverse=True)
    assert (light + 0.05) / (dark + 0.05) >= 4.5


@pytest.mark.parametrize("key", WORDS)
def test_spanish_speaks_to_vos(key):
    tu = r"\b(tú|contigo|puedes|quieres|tienes|eliges|suelta|abre|pon|haz|sácal[oa]|ponlo|pulsa)\b"
    assert not re.search(tu, WORDS[key][1], re.I)
