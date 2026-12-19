"""An invented mix for the car, so the program can be tried without any music."""

from pathlib import Path

from .disc import Disc, Source, Track

SECONDS = [214, 187, 251, 228, 305, 162, 243, 199, 276, 331, 208, 384]
NAMES = {
    "es": [
        ("Persianas", "Los Faroles de Zinc"), ("El último 43", "Vidrio y Sal"),
        ("Ruta 1", "Los Faroles de Zinc"), ("Sal en la radio", "Cuarto Piso B"),
        ("Nadie cierra la puerta", "La Vereda de Papel"), ("Patio interior", "Lámpara Chica"),
        ("Cinta azul", "Vidrio y Sal"), ("Dos monedas", "Tren de las Seis"),
        ("La vecina del quinto", "Cuarto Piso B"), ("Lluvia sobre zinc", "Los Faroles de Zinc"),
        ("Ventilador", "Lámpara Chica"), ("Volver a pie", "La Vereda de Papel"),
    ],
    "en": [
        ("Window Blinds", "Zinc Streetlamps"), ("The Last 43", "Glass and Salt"),
        ("Route 1", "Zinc Streetlamps"), ("Salt on the Radio", "Fourth Floor B"),
        ("Nobody Shuts the Door", "Paper Sidewalk"), ("Courtyard", "Small Lamp"),
        ("Blue Tape", "Glass and Salt"), ("Two Coins", "Six O'Clock Train"),
        ("The Neighbour on Five", "Fourth Floor B"), ("Rain on Zinc", "Zinc Streetlamps"),
        ("Ceiling Fan", "Small Lamp"), ("Walking Home", "Paper Sidewalk"),
    ],
}  # fmt: skip
# Another take of some songs: which one, how it is called, and its seconds.
EXTRA = [
    (0, {"es": "ensayo", "en": "rehearsal"}, 226), (6, {"es": "en vivo", "en": "live"}, 291),
    (10, {"es": "demo", "en": "demo"}, 190), (2, {"es": "en vivo", "en": "live"}, 468),
    (9, {"es": "larga", "en": "long"}, 852),
]  # fmt: skip
TITLE = {"es": "Mix Auto", "en": "Car Mix"}
ALL_OF_IT = {"es": "edición completa", "en": "full edition"}
MANY = {"es": "Varios artistas", "en": "Various artists"}


def sample(too_long: bool = False, language: str = "es") -> Disc:
    names = NAMES[language]
    songs = [(*song, seconds) for song, seconds in zip(names, SECONDS, strict=True)]
    title = TITLE[language]
    if too_long:
        title += f" ({ALL_OF_IT[language]})"
        for place, take, seconds in EXTRA:
            name, artist = names[place]
            songs.append((f"{name} ({take[language]})", artist, seconds))
    source = Source("flac", 44100, 2, 16)
    tracks = [Track(Path(name), s, name, artist, source) for name, artist, s in songs]
    return Disc(title, MANY[language], tracks)
