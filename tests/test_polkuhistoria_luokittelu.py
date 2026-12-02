"""Aiemmat polut luokittelussa ja tapausajossa: vanha commit-pari saa saman tuloksen kuin ennen siirtoa."""

from pathlib import Path

from portti.luokittelu import luokittele
from portti.policy import Policy, lataa_policy
from portti.tapaukset import Tapaus, aja_tapaukset
from portti.verdict import laske_verdict
from tests.apu_git import SynteettinenRepo, luo_testitiedosto, perusrepo

VANHA = "tests/test_kanta.py"
UUSI = "tests/yksikko/varasto/test_kanta.py"
ENNEN_SIIRTOA = f"invarianttitestit: ['{VANHA}']\n"
ILMAN_AIEMPIA = f"invarianttitestit: ['{UUSI}']\n"
AIEMMILLA = f"invarianttitestit:\n  - polku: {UUSI}\n    aiemmat: ['{VANHA}']\n"


def lataa(tmp_path: Path, sisalto: str) -> Policy:
    tiedosto = tmp_path / "repo-policy.yml"
    tiedosto.write_text(sisalto, encoding="utf-8")
    return lataa_policy(tiedosto)


def vanha_pari(tmp_path: Path) -> tuple[SynteettinenRepo, Tapaus]:
    """Dokumenttimuutos ajalta ennen siirtoa, ja sen jälkeen päähaarassa tehty siirto."""
    repo, base = perusrepo(tmp_path / "repo")
    repo.kirjoita("docs/ohje.md", "ohje\nlisays\n")
    head = repo.commit("dokumentaatio")
    repo.nimea(VANHA, UUSI)
    repo.commit("testi uuteen kansioon")
    return repo, Tapaus("dokumentaatio ennen siirtoa", base, head, "VAPAA", "T0")


def test_vanha_tapaus_saa_saman_tuloksen_kuin_ennen_siirtoa(tmp_path: Path) -> None:
    repo, tapaus = vanha_pari(tmp_path)
    for policy in (lataa(tmp_path, ENNEN_SIIRTOA), lataa(tmp_path, AIEMMILLA)):
        [tulos] = aja_tapaukset(repo.juuri, [tapaus], policy)
        assert tulos.ok and (tulos.verdict, tulos.tier) == ("VAPAA", "T0")


def test_vanha_tapaus_ilman_aiempia_polkuja_on_kova(tmp_path: Path) -> None:
    repo, tapaus = vanha_pari(tmp_path)
    [tulos] = aja_tapaukset(repo.juuri, [tapaus], lataa(tmp_path, ILMAN_AIEMPIA))
    assert not tulos.ok and tulos.verdict == "KOVA"


def test_muutos_aiemmassa_polussa_lasketaan_kuten_invarianttitestin_muutos(tmp_path: Path) -> None:
    """Aiempi polku ei ole tavallinen testi: sen muutos on substantiivinen eikä T0, kuten ennen siirtoa."""
    repo, base = perusrepo(tmp_path / "repo")
    repo.kirjoita(VANHA, luo_testitiedosto(3))
    head = repo.commit("testi lisää")
    ennen = luokittele(repo.juuri, base, head, lataa(tmp_path, ENNEN_SIIRTOA))
    aiemmilla = luokittele(repo.juuri, base, head, lataa(tmp_path, AIEMMILLA))
    ilman = luokittele(repo.juuri, base, head, lataa(tmp_path, ILMAN_AIEMPIA))
    assert (ennen.tier, ennen.substantiiviset) == ("T1a", [VANHA])
    assert (aiemmilla.tier, aiemmilla.substantiiviset) == (ennen.tier, ennen.substantiiviset)
    assert ilman.tier == "T0" and ilman.substantiiviset == []


def test_siirto_pr_tayttaa_invariantin_ja_pudotus_siirrossa_on_kova(tmp_path: Path) -> None:
    policy = lataa(tmp_path, AIEMMILLA)
    repo, base = perusrepo(tmp_path / "repo")
    repo.nimea(VANHA, UUSI)
    siirto = repo.commit("testi uuteen kansioon")
    assert all(tulos.ok for tulos in luokittele(repo.juuri, base, siirto, policy).invariantit)
    repo.kirjoita(UUSI, luo_testitiedosto(1))
    pudotus = luokittele(repo.juuri, base, repo.commit("testi putoaa"), policy)
    assert [tulos.ok for tulos in pudotus.invariantit] == [False]
    assert laske_verdict(pudotus).verdict == "KOVA"
