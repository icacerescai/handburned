"""Invented records, so the program can be tried without any music."""

from pathlib import Path

from .disc import Disc, Source, Track

NAMES = [
    ("Persianas", 214), ("El último 43", 187), ("Mercado de noche", 251), ("Sal en la radio", 228),
    ("Nadie cierra la puerta", 305), ("Patio interior", 162), ("Cinta azul", 243),
    ("Dos monedas", 199), ("La vecina del quinto", 276), ("Lluvia sobre zinc", 331),
    ("Ventilador", 208), ("Volver a pie", 384),
]  # fmt: skip
EXTRA = [
    ("Persianas (ensayo)", 226), ("Cinta azul (en vivo)", 291), ("Ventilador (demo)", 190),
    ("Mercado de noche (en vivo)", 468), ("Lluvia sobre zinc (larga)", 852),
]  # fmt: skip


def sample(too_long: bool = False) -> Disc:
    artist = "Los Faroles"
    songs = NAMES + EXTRA if too_long else NAMES
    title = "Mercado de noche" + (" (edición completa)" if too_long else "")
    source = Source("flac", 44100, 2, 16)
    return Disc(title, artist, [Track(Path(name), s, name, artist, source) for name, s in songs])
