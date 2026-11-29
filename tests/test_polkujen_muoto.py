"""Policyn polkujen kirjoitusasu: muoto, joka ei voi osua gitin polkuun, on latausvirhe. Polut keksittyjä."""

from pathlib import Path

import pytest

from portti.policy import lataa_policy
from portti.policy_skeema import PolicyVirhe
from portti.polkumallit import vastaa


def lataa(tmp_path: Path, sisalto: str) -> None:
    tiedosto = tmp_path / "repo-policy.yml"
    tiedosto.write_text(sisalto, encoding="utf-8")
    lataa_policy(tiedosto)


def deny_policy(malli: str) -> str:
    return f"deny:\n  pehmea:\n    laskenta:\n      polut: ['{malli}']\n      perustelu: 'keksitty'\n"


@pytest.mark.parametrize("malli", ["./palvelin/**", "palvelin//**", "palvelin/./laskenta/**", "../palvelin/**"])
def test_deny_malli_joka_ei_voi_osua_on_latausvirhe(tmp_path: Path, malli: str) -> None:
    assert not vastaa("palvelin/laskenta/ydin.py", malli), "malli olisi hiljaa tehoton"
    with pytest.raises(PolicyVirhe, match="ei voi osua mihinkään tiedostoon") as virhe:
        lataa(tmp_path, deny_policy(malli))
    assert "deny.pehmea.laskenta.polut" in str(virhe.value) and malli in str(virhe.value)


@pytest.mark.parametrize("malli", ["palvelin/**", "/palvelin/**", "palvelin/laskenta/", "*.tf", "**/ydin.py"])
def test_tavalliset_mallit_kelpaavat(tmp_path: Path, malli: str) -> None:
    lataa(tmp_path, deny_policy(malli))


@pytest.mark.parametrize(
    "polku",
    ["./tests/test_ydin.py", "tests//test_ydin.py", "tests/./test_ydin.py", "/tests/test_ydin.py",
     "tests/../tests/test_ydin.py", "tests/test_ydin.py/", ""],
)
def test_invarianttitestin_polku_muussa_kuin_normaalimuodossa_on_latausvirhe(tmp_path: Path, polku: str) -> None:
    with pytest.raises(PolicyVirhe, match="invarianttitestit"):
        lataa(tmp_path, f"invarianttitestit: ['{polku}']\n")


def test_invarianttitestin_tavallinen_polku_kelpaa(tmp_path: Path) -> None:
    lataa(tmp_path, "invarianttitestit: ['tests/test_ydin.py', 'tests/:test_alku.py']\n")


@pytest.mark.parametrize("avain", ["testit", "kielletyt_uudet_polut", "generoidut", "lukkotiedostot"])
def test_muutkin_mallilistat_tarkistetaan(tmp_path: Path, avain: str) -> None:
    with pytest.raises(PolicyVirhe, match=avain):
        lataa(tmp_path, f"{avain}: ['./tests/**']\n")


@pytest.mark.parametrize("lista", ["polut", "paitsi"])
def test_allow_ja_ei_laskennassa_tarkistetaan(tmp_path: Path, lista: str) -> None:
    for avain in ("allow", "ei_laskennassa"):
        with pytest.raises(PolicyVirhe, match=f"{avain}.{lista}"):
            lataa(tmp_path, f"{avain}:\n  laajenna_{lista}: ['./docs/**']\n")
