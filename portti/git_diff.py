"""Diffin luku gitistä: numstat ja name-status, uudelleennimeämiset mukaan."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass(frozen=True)
class MuutettuTiedosto:
    polku: str
    tila: str
    vanha_polku: str | None
    lisatty: int
    poistettu: int
    binaari: bool

    @property
    def rivit(self) -> int:
        return self.lisatty + self.poistettu

    @property
    def on_uusi_polku(self) -> bool:
        return self.tila in ("A", "R", "C")


class NimiVirhe(ValueError):
    """Diffissä on tiedostonimi, jota ei voi purkaa UTF-8:na."""


def _aja_git_tavuina(repo: Path, *argumentit: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *argumentit], check=True, capture_output=True).stdout


def aja_git(repo: Path, *argumentit: str) -> str:
    return _aja_git_tavuina(repo, *argumentit).decode("utf-8", errors="replace")


def _aja_diff(repo: Path, *argumentit: str) -> str:
    """Diffin polut tarkasti: korvausmerkillä purettu nimi ei löytyisi gitistä, ja tiedosto laskettaisiin tyhjäksi."""
    try:
        return _aja_git_tavuina(repo, "diff", *argumentit).decode("utf-8")
    except UnicodeDecodeError as virhe:
        raise NimiVirhe(
            "diffissä on tiedostonimi, joka ei ole UTF-8:aa: moottori ei voi lukea tiedoston sisältöä, "
            "joten muutosta ei arvioida"
        ) from virhe


def ratkaise_sha(repo: Path, viite: str) -> str:
    return aja_git(repo, "rev-parse", "--verify", f"{viite}^{{commit}}").strip()


def nayta_tiedosto(repo: Path, viite: str, polku: str) -> str | None:
    """Tiedoston sisältö revisiossa. None vain, kun revisio löytyy eikä polussa ole tiedostoa.

    Puuttuva tiedosto ja tuntematon revisio eivät saa näyttää samalta: puuttuva policy tarkoittaa
    oletuspolicyä. Revisio varmistetaan siksi ensin, ja tuntematon revisio nostaa virheen
    (subprocess.CalledProcessError). Kansio, alimoduuli ja polku, jota revisiossa ei voi olla, antavat None.
    """
    aja_git(repo, "rev-parse", "--verify", "--quiet", f"{viite}^{{tree}}")
    tulos = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "blob", f"{viite}:{polku}"],
        capture_output=True,
    )
    if tulos.returncode != 0:
        return None
    return tulos.stdout.decode("utf-8", errors="replace")


def polun_laji(repo: Path, viite: str, polku: str) -> str | None:
    """Mitä revision puussa on polussa: "blob", "tree" tai "commit" (alimoduuli); None, jos ei mitään.

    Lukee vain puut, joten tulos ei riipu siitä, voiko itse tiedoston lukea: näin puuttuva tiedosto
    erottuu tiedostosta, jonka luku epäonnistuu. Tuntematon revisio, rikkinäinen puu ja tyhjä polku
    nostavat virheen (subprocess.CalledProcessError). Polku luetaan repon juuresta kuten tiedoston sisältökin,
    ei työhakemistosta. Polku, joka listaa kansion sisällön (kansio loppuvinoviivalla, piste), on "tree".
    """
    listaus = aja_git(
        repo, "--literal-pathspecs", "ls-tree", "--full-tree", "-z", f"{viite}^{{tree}}", "--", polku
    )
    rivit = [rivi for rivi in listaus.split("\0") if rivi]
    if not rivit:
        return None
    for rivi in rivit:
        tiedot, _, nimi = rivi.partition("\t")
        if PurePosixPath(nimi) == PurePosixPath(polku):
            return tiedot.split(" ")[1]
    return "tree"


def _jasenna_tilat(teksti: str) -> dict[str, tuple[str, str | None]]:
    """name-status -z: polku -> (tila, vanha polku)."""
    tilat: dict[str, tuple[str, str | None]] = {}
    osat = teksti.split("\0")
    indeksi = 0
    while indeksi < len(osat) and osat[indeksi]:
        tila = osat[indeksi][0]
        if tila in ("R", "C"):
            tilat[osat[indeksi + 2]] = (tila, osat[indeksi + 1])
            indeksi += 3
        else:
            tilat[osat[indeksi + 1]] = (tila, None)
            indeksi += 2
    return tilat


def _luku(kentta: str) -> tuple[int, bool]:
    if kentta == "-":
        return 0, True
    return int(kentta), False


def _jasenna_numstat(teksti: str) -> list[tuple[str, int, int, bool]]:
    """numstat -z: lista (polku, lisätty, poistettu, binaari)."""
    rivit: list[tuple[str, int, int, bool]] = []
    osat = teksti.split("\0")
    indeksi = 0
    while indeksi < len(osat) and osat[indeksi]:
        lisatty_kentta, poistettu_kentta, polku = osat[indeksi].split("\t", 2)
        lisatty, binaari_a = _luku(lisatty_kentta)
        poistettu, binaari_b = _luku(poistettu_kentta)
        if polku == "":
            polku = osat[indeksi + 2]
            indeksi += 3
        else:
            indeksi += 1
        rivit.append((polku, lisatty, poistettu, binaari_a or binaari_b))
    return rivit


def lue_diff(repo: Path, base: str, head: str) -> list[MuutettuTiedosto]:
    """Muutetut tiedostot välillä merge-base(base, head)..head. Nimi, joka ei ole UTF-8:aa, nostaa NimiVirheen."""
    alue = f"{base}...{head}"
    tilat = _jasenna_tilat(_aja_diff(repo, "--name-status", "-M", "-z", alue))
    tiedostot: list[MuutettuTiedosto] = []
    for polku, lisatty, poistettu, binaari in _jasenna_numstat(_aja_diff(repo, "--numstat", "-M", "-z", alue)):
        tila, vanha = tilat.get(polku, ("M", None))
        tiedostot.append(MuutettuTiedosto(polku, tila, vanha, lisatty, poistettu, binaari))
    return sorted(tiedostot, key=lambda tiedosto: tiedosto.polku)
