"""Yksi PR-kommentti per PR ja tila: tunnistemerkki, päivitetään paikallaan, ei kerry."""

from __future__ import annotations

import json
from typing import Any

from portti.github_api import GitHubApi

TUNNISTE_ALKU = "<!-- portti-kommentti v1"
TYONKULUN_KOMMENTOIJA = "github-actions[bot]"
KONEDATA_ALKU = "<!-- portti "
KONEDATA_LOPPU = " -->"


def tunniste(tila: str) -> str:
    """Shadow-kommentti säilyttää vanhan tunnisteen; muut tilat saavat oman."""
    if tila == "shadow":
        return f"{TUNNISTE_ALKU} -->"
    return f"{TUNNISTE_ALKU} {tila} -->"


def konedata(evidence: dict[str, Any]) -> dict[str, Any]:
    """Shadow-raportin lukema tiivistelmä: deterministinen ja säilyy PR:n mukana."""
    kategoriat = sorted({f"{osuma['taso']}:{osuma['kategoria']}" for osuma in evidence["luokitus"]["deny_osumat"]})
    return {
        "verdict": evidence["verdict"],
        "tier": evidence["luokitus"]["tier"],
        "head_sha": evidence["head_sha"],
        "moottorin_versio": evidence["moottorin_versio"],
        "tila": evidence.get("tila", "shadow"),
        "policy_lahde": evidence.get("policy_lahde", "head"),
        "deny_kategoriat": kategoriat,
        "portaat": list(evidence["hyvaksyttavissa_portaalla"]),
        "puute": bool(evidence["luokitus"].get("puutteet")),
    }


def lue_konedata(kommentin_teksti: str) -> dict[str, Any] | None:
    """Palauttaa kommenttiin upotetun konedatan tai None, jos kommentti ei ole portin.

    Kommentti, jossa on portin tunniste mutta jonka konedata ei jäsenny, ei ole portin kirjoittama: se ohitetaan,
    jotta yksi vieras kommentti ei kaada raporttia.
    """
    if not kommentin_teksti.startswith(TUNNISTE_ALKU):
        return None
    for rivi in kommentin_teksti.splitlines():
        if rivi.startswith(KONEDATA_ALKU) and rivi.endswith(KONEDATA_LOPPU):
            try:
                tulos = json.loads(rivi[len(KONEDATA_ALKU):-len(KONEDATA_LOPPU)])
            except json.JSONDecodeError:
                return None
            return tulos if isinstance(tulos, dict) else None
    return None


def _deny_rivit(luokitus: dict[str, Any]) -> list[str]:
    osumat = luokitus["deny_osumat"]
    if not osumat:
        return ["- ei osumia"]
    return [f"- {osuma['taso']} · {osuma['kategoria']}: `{osuma['polku']}`" for osuma in osumat]


def _portti_rivit(portit: list[dict[str, Any]]) -> list[str]:
    return [f"- {'✓' if portti['ok'] else '✗'} {portti['nimi']}: {portti['syy']}" for portti in portit]


def _otsikko(evidence: dict[str, Any]) -> str:
    return f"## Portti: **{evidence['verdict']}** ({evidence.get('tila', 'shadow')})"


def renderoi(evidence: dict[str, Any], artefakti_url: str | None) -> str:
    luokitus = evidence["luokitus"]
    koskettu = ", ".join(luokitus["alueet"]) or "–"
    portaat = ", ".join(evidence["hyvaksyttavissa_portaalla"]) or "–"
    evidence_linkki = f"[evidence-artefakti]({artefakti_url})" if artefakti_url else "evidence-artefakti puuttuu"
    rivit = [
        tunniste(evidence.get("tila", "shadow")),
        KONEDATA_ALKU + json.dumps(konedata(evidence), sort_keys=True, ensure_ascii=False) + KONEDATA_LOPPU,
        _otsikko(evidence),
        "",
        "| | |",
        "|---|---|",
        f"| Tier | {luokitus['tier']} |",
        f"| Rivit / tiedostot / alueet | {luokitus['rivit']} / {luokitus['tiedostoja']} / {len(luokitus['alueet'])} |",
        f"| Koskettu | {koskettu} |",
        f"| Hyväksyttävissä portaalla | {portaat} |",
        f"| Policy | {evidence.get('policy_lahde', 'head')} |",
        "",
        "**Deny-osumat**",
        *_deny_rivit(luokitus),
        "",
        "**Portit**",
        *_portti_rivit(evidence["portit"]),
        "",
        f"{evidence_linkki} · moottori {evidence['moottorin_versio']} · head `{evidence['head_sha'][:12]}`",
    ]
    return "\n".join(rivit) + "\n"


def tarkista_kommentoija(arvo: str) -> str:
    """Komentorivin --kommentoija: tyhjä tunnus ei täsmää mihinkään kommenttiin, ja kommentteja kertyisi joka ajossa."""
    if not arvo.strip():
        raise ValueError("kommentoija ei saa olla tyhjä")
    return arvo


def kommentin_kirjoittaja(kommentti: dict[str, Any]) -> str:
    """Kirjoittajan tunnus GitHubin API:n kommenttioliosta; tyhjä, jos tietoa ei ole."""
    kayttaja = kommentti.get("user")
    return str(kayttaja.get("login", "")) if isinstance(kayttaja, dict) else ""


def kirjoita_tai_paivita(api: GitHubApi, repo: str, pr_numero: int, teksti: str, kirjoittaja: str | None = None) -> str:
    """Luo portin kommentin tai päivittää saman tilan olemassa olevan. Palauttaa tehdyn toimen.

    Kun `kirjoittaja` on annettu, päivitetään vain sen kirjoittamaa kommenttia: toisen käyttäjän kommentti,
    jossa on sama tunniste, ohitetaan ja oma kommentti luodaan sen rinnalle.
    """
    oma_tunniste = teksti.splitlines()[0]
    omat = [kommentti for kommentti in api.hae_kommentit(repo, pr_numero)
            if str(kommentti.get("body", "")).splitlines()[:1] == [oma_tunniste]
            and (kirjoittaja is None or kommentin_kirjoittaja(kommentti) == kirjoittaja)]
    if not omat:
        api.luo_kommentti(repo, pr_numero, teksti)
        return "luotu"
    ensimmainen = omat[0]
    if ensimmainen.get("body") == teksti:
        return "ennallaan"
    api.paivita_kommentti(repo, int(ensimmainen["id"]), teksti)
    return "päivitetty"
