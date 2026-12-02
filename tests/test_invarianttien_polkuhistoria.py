"""Invarianttitestin aiemmat polut: testi löytyy nykyisestä tai aiemmasta polustaan. Kaikki sisältö keksittyä."""

from pathlib import Path

from portti.invariantit import InvarianttiTulos, tarkista_invariantit
from portti.policy import Invarianttitesti
from tests.apu_git import SynteettinenRepo, luo_testitiedosto, perusrepo

VANHA = "tests/test_kanta.py"
UUSI = "tests/yksikko/varasto/test_kanta.py"
SIIRRETTY = Invarianttitesti(UUSI, (VANHA,))


def tarkista(repo: SynteettinenRepo, base: str, head: str, testi: Invarianttitesti = SIIRRETTY) -> InvarianttiTulos:
    [tulos] = tarkista_invariantit(repo.juuri, base, head, (testi,))
    return tulos


def siirra(repo: SynteettinenRepo, maara: int = 2) -> str:
    repo.poista(VANHA)
    repo.kirjoita(UUSI, luo_testitiedosto(maara))
    return repo.commit("testi uuteen kansioon")


def test_vain_nykyinen_polku_molemmissa(tmp_path: Path) -> None:
    repo, _ = perusrepo(tmp_path)
    base = siirra(repo)
    repo.kirjoita(UUSI, luo_testitiedosto(3))
    tulos = tarkista(repo, base, repo.commit())
    assert tulos == InvarianttiTulos(UUSI, True, "testifunktioita 3")


def test_vain_aiempi_polku_molemmissa(tmp_path: Path) -> None:
    """Vanha commit-pari ajalta ennen siirtoa: uutta polkua ei ole kummassakaan."""
    repo, base = perusrepo(tmp_path)
    repo.kirjoita("docs/ohje.md", "ohje\nlisays\n")
    tulos = tarkista(repo, base, repo.commit())
    assert tulos == InvarianttiTulos(UUSI, True, f"testifunktioita 2 (headissa aiemmassa polussa {VANHA})")


def test_ilman_aiempia_polkuja_vanha_commit_puuttuu_headista(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    repo.kirjoita("docs/ohje.md", "ohje\nlisays\n")
    tulos = tarkista(repo, base, repo.commit(), Invarianttitesti(UUSI))
    assert tulos == InvarianttiTulos(UUSI, False, "puuttuu headista")


def test_siirto_basen_ja_headin_valilla(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    tulos = tarkista(repo, base, siirra(repo))
    assert tulos == InvarianttiTulos(UUSI, True, f"testifunktioita 2 (basessa polussa {VANHA})")


def test_testimaara_laskee_siirron_yli(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    tulos = tarkista(repo, base, siirra(repo, maara=1))
    assert tulos == InvarianttiTulos(UUSI, False, f"testifunktioita 2 -> 1 (basessa polussa {VANHA})")


def test_testimaara_laskee_aiemmassa_polussa(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    repo.kirjoita(VANHA, luo_testitiedosto(1))
    tulos = tarkista(repo, base, repo.commit())
    assert tulos == InvarianttiTulos(UUSI, False, f"testifunktioita 2 -> 1 (headissa aiemmassa polussa {VANHA})")


def test_ei_kumpaakaan_polkua_headissa(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    repo.poista(VANHA)
    tulos = tarkista(repo, base, repo.commit())
    assert tulos == InvarianttiTulos(UUSI, False, "puuttuu headista")


def test_haara_ajalta_ennen_siirtoa_basen_ollessa_siirron_jalkeen(tmp_path: Path) -> None:
    """Head ei sisällä siirtoa, base sisältää: testi löytyy headista vanhalla nimellä, vertailu polkujen välillä."""
    repo, alku = perusrepo(tmp_path)
    base = siirra(repo)
    repo.haara("vanha-haara", alku)
    repo.kirjoita("docs/ohje.md", "ohje\nlisays\n")
    tulos = tarkista(repo, base, repo.commit())
    assert tulos == InvarianttiTulos(
        UUSI, True, f"testifunktioita 2 (headissa aiemmassa polussa {VANHA}, basessa polussa {UUSI})"
    )


def test_headissa_molemmat_polut_nykyinen_voittaa(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    repo.kirjoita(UUSI, luo_testitiedosto(5))
    tulos = tarkista(repo, base, repo.commit())
    assert tulos == InvarianttiTulos(UUSI, True, f"testifunktioita 5 (basessa polussa {VANHA})")


def test_basessa_molemmat_polut_suurin_maara_on_vertailukohta(tmp_path: Path) -> None:
    """Fail-closed: tynkä nykyisessä polussa ei piilota aiemman polun testien poistoa."""
    repo, _ = perusrepo(tmp_path)
    repo.kirjoita(UUSI, luo_testitiedosto(1))
    base = repo.commit("tynkä uuteen polkuun")
    repo.poista(VANHA)
    tulos = tarkista(repo, base, repo.commit())
    assert tulos == InvarianttiTulos(UUSI, False, f"testifunktioita 2 -> 1 (basessa polussa {VANHA})")


def test_useampi_aiempi_polku_uusin_ensin(tmp_path: Path) -> None:
    valipolku = "tests/varasto/test_kanta.py"
    testi = Invarianttitesti(UUSI, (valipolku, VANHA))
    repo, base = perusrepo(tmp_path)
    repo.nimea(VANHA, valipolku)
    tulos = tarkista(repo, base, repo.commit(), testi)
    assert tulos == InvarianttiTulos(
        UUSI, True, f"testifunktioita 2 (headissa aiemmassa polussa {valipolku}, basessa polussa {VANHA})"
    )


def test_tulosten_jarjestys_on_policyn_jarjestys(tmp_path: Path) -> None:
    repo, base = perusrepo(tmp_path)
    head = siirra(repo)
    tulokset = tarkista_invariantit(repo.juuri, base, head, (Invarianttitesti("tests/test_ydin.py"), SIIRRETTY))
    assert [(tulos.polku, tulos.ok) for tulos in tulokset] == [("tests/test_ydin.py", True), (UUSI, True)]
