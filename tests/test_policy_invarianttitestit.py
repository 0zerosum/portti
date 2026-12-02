"""Policyn invarianttitestit-lista: polku merkkijonona tai mapping, jossa on polku ja aiemmat. Polut keksittyjä."""

from pathlib import Path

import pytest

from portti.policy import Invarianttitesti, Policy, lataa_policy
from portti.policy_skeema import PolicyVirhe

UUSI = "tests/yksikko/varasto/test_kanta.py"
VANHA = "tests/test_kanta.py"


def lataa(tmp_path: Path, sisalto: str) -> Policy:
    tiedosto = tmp_path / "repo-policy.yml"
    tiedosto.write_text(sisalto, encoding="utf-8")
    return lataa_policy(tiedosto)


def test_merkkijonomuoto_toimii_kuten_ennen(tmp_path: Path) -> None:
    policy = lataa(tmp_path, f"invarianttitestit: ['{VANHA}', 'tests/test_ydin.py']\n")
    assert policy.invarianttitestit == (Invarianttitesti(VANHA), Invarianttitesti("tests/test_ydin.py"))
    assert policy.invarianttipolut == {VANHA, "tests/test_ydin.py"}


def test_mapping_jossa_polku_ja_aiemmat(tmp_path: Path) -> None:
    policy = lataa(
        tmp_path,
        "invarianttitestit:\n"
        f"  - polku: {UUSI}\n"
        f"    aiemmat: [tests/varasto/test_kanta.py, {VANHA}]\n"
        "  - tests/test_ydin.py\n",
    )
    assert policy.invarianttitestit == (
        Invarianttitesti(UUSI, ("tests/varasto/test_kanta.py", VANHA)),
        Invarianttitesti("tests/test_ydin.py"),
    )
    assert policy.invarianttipolut == {UUSI, "tests/varasto/test_kanta.py", VANHA, "tests/test_ydin.py"}


def test_mapping_ilman_aiempia_vastaa_merkkijonoa(tmp_path: Path) -> None:
    policy = lataa(tmp_path, f"invarianttitestit:\n  - polku: {UUSI}\n")
    assert policy.invarianttitestit == (Invarianttitesti(UUSI),)


def test_laajenna_hyvaksyy_molemmat_muodot(tmp_path: Path) -> None:
    policy = lataa(
        tmp_path,
        f"laajenna_invarianttitestit:\n  - {{polku: {UUSI}, aiemmat: [{VANHA}]}}\n  - tests/test_ydin.py\n",
    )
    assert policy.invarianttitestit == (Invarianttitesti(UUSI, (VANHA,)), Invarianttitesti("tests/test_ydin.py"))


@pytest.mark.parametrize(
    ("alkio", "virhe"),
    [
        (f"{{polku: {UUSI}, vanhat: [{VANHA}]}}", r"invarianttitestit\[0\]\.vanhat: tuntematon avain"),
        (f"{{aiemmat: [{VANHA}]}}", r"invarianttitestit\[0\]: avain polku puuttuu"),
        (f"{{polku: [{UUSI}]}}", r"invarianttitestit\[0\]\.polku: odotettiin str"),
        (f"{{polku: {UUSI}, aiemmat: {VANHA}}}", r"invarianttitestit\[0\]\.aiemmat: odotettiin listaa"),
        (f"{{polku: {UUSI}, aiemmat: [7]}}", r"invarianttitestit\[0\]\.aiemmat\[0\]: odotettiin str"),
        (f"{{polku: {UUSI}, laajenna_aiemmat: [{VANHA}]}}", r"laajenna_aiemmat: tuntematon avain"),
        ("7", r"invarianttitestit\[0\]: odotettiin polkua tai mappingia"),
        (f"[{UUSI}]", r"invarianttitestit\[0\]: odotettiin polkua tai mappingia"),
    ],
)
def test_vaaranmuotoinen_alkio_on_latausvirhe(tmp_path: Path, alkio: str, virhe: str) -> None:
    with pytest.raises(PolicyVirhe, match=virhe):
        lataa(tmp_path, f"invarianttitestit:\n  - {alkio}\n")


@pytest.mark.parametrize("aiempi", ["./tests/test_kanta.py", "tests//test_kanta.py", "/tests/test_kanta.py", ""])
def test_aiempi_polku_muussa_kuin_normaalimuodossa_on_latausvirhe(tmp_path: Path, aiempi: str) -> None:
    with pytest.raises(PolicyVirhe, match="ei voi osua mihinkään tiedostoon"):
        lataa(tmp_path, f"invarianttitestit:\n  - {{polku: {UUSI}, aiemmat: ['{aiempi}']}}\n")


@pytest.mark.parametrize(
    ("lista", "virhe"),
    [
        (f"[{{polku: {UUSI}, aiemmat: [{UUSI}]}}]", "on invarianttitestin nykyinen polku"),
        (f"[{{polku: {UUSI}, aiemmat: [{VANHA}]}}, {VANHA}]", "on invarianttitestin nykyinen polku"),
        (f"[{{polku: {UUSI}, aiemmat: [{VANHA}, {VANHA}]}}]", "on listattu kahdesti"),
        (
            f"[{{polku: {UUSI}, aiemmat: [{VANHA}]}}, {{polku: tests/test_ydin.py, aiemmat: [{VANHA}]}}]",
            "on listattu kahdesti",
        ),
    ],
)
def test_aiempi_polku_kuuluu_vain_yhdelle_testille(tmp_path: Path, lista: str, virhe: str) -> None:
    with pytest.raises(PolicyVirhe, match="invarianttitestit: aiemmat polut") as tiedot:
        lataa(tmp_path, f"invarianttitestit: {lista}\n")
    assert virhe in str(tiedot.value)
