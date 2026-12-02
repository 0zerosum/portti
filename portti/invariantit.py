"""Testifunktioiden laskenta ja invarianttitestien tarkistus."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from portti.git_diff import MuutettuTiedosto, nayta_tiedosto
from portti.policy import Invarianttitesti

TESTIFUNKTIO = re.compile(r"^\s*(?:async\s+)?def\s+test_\w*|\bit\(|\btest\(", re.MULTILINE)


@dataclass(frozen=True)
class InvarianttiTulos:
    polku: str
    ok: bool
    syy: str


@dataclass(frozen=True)
class TestiMaara:
    base: int
    head: int

    @property
    def laskee(self) -> bool:
        return self.head < self.base


def laske_testifunktiot(sisalto: str | None) -> int:
    if sisalto is None:
        return 0
    return len(TESTIFUNKTIO.findall(sisalto))


def testimaara_tiedostoille(repo: Path, base: str, head: str, polut: list[str]) -> TestiMaara:
    base_summa = sum(laske_testifunktiot(nayta_tiedosto(repo, base, polku)) for polku in polut)
    head_summa = sum(laske_testifunktiot(nayta_tiedosto(repo, head, polku)) for polku in polut)
    return TestiMaara(base_summa, head_summa)


def testimaara_muutoksille(
    repo: Path, base: str, head: str, testit: list[MuutettuTiedosto]
) -> TestiMaara:
    """Muutettujen testitiedostojen yhteismäärä; poistettu tai nimetty tiedosto lasketaan vanhasta polusta."""
    base_summa = 0
    head_summa = 0
    for tiedosto in testit:
        vanha = tiedosto.vanha_polku or tiedosto.polku
        base_summa += laske_testifunktiot(nayta_tiedosto(repo, base, vanha))
        head_summa += laske_testifunktiot(nayta_tiedosto(repo, head, tiedosto.polku))
    return TestiMaara(base_summa, head_summa)


def _polku_headissa(repo: Path, head: str, testi: Invarianttitesti) -> tuple[str, str] | None:
    """Ensimmäinen testin poluista, joka on headissa, ja sen sisältö. Nykyinen polku ennen aiempia."""
    for polku in testi.polut:
        sisalto = nayta_tiedosto(repo, head, polku)
        if sisalto is not None:
            return polku, sisalto
    return None


def _vertailukohta_basessa(repo: Path, base: str, testi: Invarianttitesti) -> tuple[str, int] | None:
    """Basessa olevista testin poluista se, jossa on eniten testifunktioita, ja määrä.

    Suurin määrä on fail-closed: jos basessa on tiedosto useammassa testin polussa, väärä valinta voi vain
    kiristää tulosta. Tasatilanteessa voittaa policyn järjestys.
    """
    ehdokkaat = [
        (polku, laske_testifunktiot(sisalto))
        for polku in testi.polut
        if (sisalto := nayta_tiedosto(repo, base, polku)) is not None
    ]
    if not ehdokkaat:
        return None
    return max(ehdokkaat, key=lambda ehdokas: ehdokas[1])


def _tarkista_testi(repo: Path, base: str, head: str, testi: Invarianttitesti) -> InvarianttiTulos:
    loydetty = _polku_headissa(repo, head, testi)
    if loydetty is None:
        return InvarianttiTulos(testi.polku, False, "puuttuu headista")
    head_polku, head_sisalto = loydetty
    base_polku, base_maara = _vertailukohta_basessa(repo, base, testi) or (head_polku, 0)
    maara = TestiMaara(base_maara, laske_testifunktiot(head_sisalto))
    syy = f"testifunktioita {maara.base} -> {maara.head}" if maara.laskee else f"testifunktioita {maara.head}"
    tarkenteet: list[str] = []
    if head_polku != testi.polku:
        tarkenteet.append(f"headissa aiemmassa polussa {head_polku}")
    if base_polku != head_polku:
        tarkenteet.append(f"basessa polussa {base_polku}")
    if tarkenteet:
        syy += f" ({', '.join(tarkenteet)})"
    return InvarianttiTulos(testi.polku, not maara.laskee, syy)


def tarkista_invariantit(
    repo: Path, base: str, head: str, invarianttitestit: tuple[Invarianttitesti, ...]
) -> list[InvarianttiTulos]:
    """Jokainen invarianttitesti on headissa nykyisessä tai aiemmassa polussaan eikä sen testimäärä laske.

    Head ja base ratkaistaan kumpikin erikseen, joten määrää verrataan myös siirron yli. Tuloksen `polku` on
    aina policyn nykyinen polku; syyteksti kertoo, jos testi löytyi muualta.
    """
    return [_tarkista_testi(repo, base, head, testi) for testi in invarianttitestit]
