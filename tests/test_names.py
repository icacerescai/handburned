import pytest

from cdapp.names import from_files, from_folder, from_tag


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        (["01 - artist - song_final"], [("Song", "Artist")]),
        (["01 - Ana - Uno", "02 - Ana - Dos"], [("Uno", "Ana"), ("Dos", "Ana")]),
        (["Ana - Río - 01 - Uno", "Ana - Río - 02 - Dos"], [("Uno", "Ana"), ("Dos", "Ana")]),
        (["Ana - Uno", "Beto - Dos"], [("Uno", "Ana"), ("Dos", "Beto")]),
        (["01_la_gran_final", "02_otra_vez"], [("La gran final", ""), ("Otra vez", "")]),
        (["99 Luftballons", "Nena"], [("99 Luftballons", ""), ("Nena", "")]),
        (["1 Uno", "2 Dos", "10 Diez"], [("Uno", ""), ("Dos", ""), ("Diez", "")]),
        (["1-01 Uno", "2-01 Dos"], [("Uno", ""), ("Dos", "")]),
        (["1999", "2000"], [("1999", ""), ("2000", "")]),
        (["Ana - 1999"], [("1999", "Ana")]),
        (["Song (Official Video) [320 kbps]"], [("Song", "")]),
        (["Song (Live) (1)"], [("Song (Live)", "")]),
        (["Song - Copy"], [("Song", "")]),
        (["Uno - En vivo", "Dos"], [("Uno - En vivo", ""), ("Dos", "")]),
        (["song_final_v2"], [("Song", "")]),
        (["ABC", "McCartney"], [("ABC", ""), ("McCartney", "")]),
        (["___"], [("___", "")]),
    ],
)
def test_titles_from_file_names(files, expected):
    assert from_files(files, [""] * len(files)) == expected


def test_the_artist_in_the_tags_is_taken_out_of_the_title():
    assert from_files(["Ana - Uno", "Dos - En vivo"], ["Ana", "Ana"]) == [
        ("Uno", "Ana"),
        ("Dos - En vivo", "Ana"),
    ]


@pytest.mark.parametrize(
    ("folder", "expected"),
    [
        ("Ana - Río (2003) [FLAC]", ("Ana", "Río")),
        ("Ana - 2003 - Río", ("Ana", "Río")),
        ("mis_canciones", ("", "Mis canciones")),
        ("1999", ("", "1999")),
        ("[2003]", ("", "[2003]")),
    ],
)
def test_disc_names_from_folders(folder, expected):
    assert from_folder(folder) == expected


def test_tags_that_say_nothing_are_ignored():
    for tag in (None, " ", "Track 01", "Pista 3", "Unknown Artist", "Artista desconocido"):
        assert from_tag(tag) == ""
    assert from_tag("  Unknown   Pleasures ") == "Unknown Pleasures"
