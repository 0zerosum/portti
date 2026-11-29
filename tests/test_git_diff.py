"""Diffin luku synteettisestä repostaa: lisäys, muutos, poisto, uudelleennimeäminen, binaari."""

import subprocess
from pathlib import Path

import pytest

from portti.git_diff import NimiVirhe, lue_diff, nayta_tiedosto, polun_laji, ratkaise_sha
from tests.apu_git import luo_testitiedosto, perusrepo, rivit


def test_lisays_muutos_poisto_ja_rename(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    repo.kirjoita("palvelin/sovellus/laskenta/uusi.py", rivit(5))
    repo.kirjoita("palvelin/sovellus/laskenta/ydin.py", rivit(30) + "lisays\n")
    repo.poista("docs/ohje.md")
    repo.nimea("palvelin/sovellus/varasto/kanta.py", "palvelin/sovellus/varasto/tietokanta.py")
    head = repo.commit()
    tiedostot = {tiedosto.polku: tiedosto for tiedosto in lue_diff(repo.juuri, base, head)}
    assert tiedostot["palvelin/sovellus/laskenta/uusi.py"].tila == "A"
    assert tiedostot["palvelin/sovellus/laskenta/uusi.py"].lisatty == 5
    assert tiedostot["palvelin/sovellus/laskenta/ydin.py"].tila == "M"
    assert tiedostot["palvelin/sovellus/laskenta/ydin.py"].rivit == 1
    assert tiedostot["docs/ohje.md"].tila == "D"
    nimetty = tiedostot["palvelin/sovellus/varasto/tietokanta.py"]
    assert nimetty.tila == "R"
    assert nimetty.vanha_polku == "palvelin/sovellus/varasto/kanta.py"
    assert nimetty.rivit == 0
    assert "palvelin/sovellus/varasto/kanta.py" not in tiedostot


def test_binaari_merkitaan(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    (repo.juuri / "kuva.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x01\x02")
    head = repo.commit()
    [tiedosto] = lue_diff(repo.juuri, base, head)
    assert tiedosto.binaari and tiedosto.rivit == 0 and tiedosto.tila == "A"


def test_kolmen_pisteen_alue_ohittaa_basen_omat_muutokset(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    repo.kirjoita("kayttoliittyma/nakymat/etusivu.ts", rivit(31))
    head = repo.commit()
    repo.git("checkout", "-q", "main")
    repo.kirjoita("README.md", "# muuttunut mainissa\n")
    main_uusi = repo.commit("main etenee")
    polut = [tiedosto.polku for tiedosto in lue_diff(repo.juuri, main_uusi, head)]
    assert polut == ["kayttoliittyma/nakymat/etusivu.ts"]


def test_nayta_tiedosto_ja_ratkaise_sha(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    assert nayta_tiedosto(repo.juuri, base, "README.md") == "# Keksitty projekti\n"
    assert nayta_tiedosto(repo.juuri, base, "ei/ole.py") is None
    assert nayta_tiedosto(repo.juuri, base, "./README.md") == "# Keksitty projekti\n"
    assert nayta_tiedosto(repo.juuri, base, "palvelin") is None, "kansio ei ole tiedosto"
    assert nayta_tiedosto(repo.juuri, base, "/keksitty/polku/repon/ulkopuolella.yml") is None
    with pytest.raises(subprocess.CalledProcessError):
        nayta_tiedosto(repo.juuri, "f" * 40, "README.md")
    assert ratkaise_sha(repo.juuri, "main") == base


def test_nayta_tiedosto_lukee_erikoiset_nimet(tmp_path: Path) -> None:
    """Kaksoispiste nimen alussa ja rivinvaihto nimessä eivät tee tiedostosta puuttuvaa."""
    repo, _ = perusrepo(tmp_path)
    for nimi in (":policy.yml", "tests/:test_alku.py", "nimi\nrivilla.md", "väli lyönti/ääkkönen.md"):
        repo.kirjoita(nimi, "sisalto\n")
    head = repo.commit()
    for nimi in (":policy.yml", "tests/:test_alku.py", "nimi\nrivilla.md", "väli lyönti/ääkkönen.md"):
        assert nayta_tiedosto(repo.juuri, head, nimi) == "sisalto\n", nimi


def test_polun_laji_erottaa_puuttuvan_tiedoston_kansion_ja_tuntemattoman_revision(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    assert polun_laji(repo.juuri, base, "README.md") == "blob"
    assert polun_laji(repo.juuri, base, "./README.md") == "blob"
    assert polun_laji(repo.juuri, base, "ei/ole.py") is None
    for kansio in ("palvelin", "palvelin/", "."):
        assert polun_laji(repo.juuri, base, kansio) == "tree", kansio
    with pytest.raises(subprocess.CalledProcessError):
        polun_laji(repo.juuri, base, "")
    for viite in ("f" * 40, "-q", "--all", ""):
        with pytest.raises(subprocess.CalledProcessError):
            polun_laji(repo.juuri, viite, "README.md")


def test_polun_laji_luetaan_repon_juuresta_vaikka_ajetaan_alikansiosta(tmp_path: Path) -> None:
    """Sisältö luetaan aina repon juuresta (`<viite>:<polku>`), joten lajinkin on tultava sieltä."""
    repo, base = perusrepo(tmp_path)
    alikansio = repo.juuri / "palvelin"
    assert polun_laji(alikansio, base, "README.md") == "blob"
    assert polun_laji(alikansio, base, "palvelin/sovellus") == "tree"
    assert polun_laji(alikansio, base, "sovellus") is None
    assert nayta_tiedosto(alikansio, base, "README.md") == "# Keksitty projekti\n"


def test_tiedostonimi_joka_ei_ole_utf8_pysayttaa_diffin_luvun(tmp_path: Path) -> None:
    """Korvausmerkillä purettu nimi ei löytyisi gitistä, ja poistettu testitiedosto laskettaisiin tyhjäksi."""
    repo, _ = perusrepo(tmp_path)
    nimi = b"tests/test_\xff.py"
    repo.lisaa_tavupolku(nimi, luo_testitiedosto(5))
    base = repo.commit_indeksi("testitiedosto, jonka nimi ei ole UTF-8:aa")
    repo.poista_tavupolku(nimi)
    head = repo.commit_indeksi("testitiedoston poisto")
    with pytest.raises(NimiVirhe, match="ei ole UTF-8:aa"):
        lue_diff(repo.juuri, base, head)
    assert lue_diff(repo.juuri, head, head) == []
