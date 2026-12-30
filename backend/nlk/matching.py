"""Rapprochement annonce <-> cote : règles déterministes et explicables."""
import re
import unicodedata

# Mots qui signalent un objet incomplet, cassé ou un simple accessoire. Bloquants.
BLOCKERS = {
    "hs": "annoncé HS", "hors service": "hors service", "pour pieces": "vendu pour pièces",
    "for parts": "vendu pour pièces", "ne fonctionne pas": "ne fonctionne pas", "en panne": "en panne",
    "ne s allume": "ne s'allume pas", "a reparer": "à réparer", "defectueux": "défectueux",
    "boite vide": "boîte vide", "boite seule": "boîte seule", "emballage seul": "emballage seul",
    "empty box": "boîte vide", "bloque icloud": "bloqué iCloud", "verrouille": "verrouillé",
    "replique": "réplique", "imitation": "imitation", "contrefacon": "contrefaçon", "fake": "contrefaçon",
    "style de": "imitation possible",
}
WARNINGS = {
    "sans boite": "sans boîte", "sans chargeur": "sans chargeur", "incomplet": "incomplet",
    "ecran casse": "écran cassé", "fissure": "fissure", "rayure": "rayures", "rayures": "rayures",
    "lire description": "lire la description", "en l etat": "vendu en l'état", "non teste": "non testé",
    "precommande": "précommande : délai", "lot de": "vendu par lot",
}


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def has(text_norm: str, phrase: str) -> bool:
    p = norm(phrase)
    return bool(p) and f" {p} " in f" {text_norm} "


def matches(title: str, include: list[str], exclude: list[str]) -> bool:
    """Chaque groupe de `include` doit être présent (alternatives séparées par |), aucun mot de `exclude`."""
    t = norm(title)
    return (all(any(has(t, alt) for alt in group.split("|")) for group in include)
            and not any(has(t, x) for x in exclude))


SMALL = {"de", "du", "des", "la", "le", "les", "un", "une", "et", "en", "avec", "sans", "sur", "pour", "a", "au", "aux", "d", "l"}


def keywords(label: str) -> list[str]:
    """Mots obligatoires déduits d'un nom : « Zelda 2 sur Switch 2 » donne « zelda 2 » et « switch 2 »."""
    out: list[str] = []
    for w in norm(label).split():
        if w in SMALL:
            continue
        if w.isdigit() and len(w) < 3 and out:  # un petit nombre seul ne distingue rien : il suit le mot précédent
            out[-1] += f" {w}"
        else:
            out.append(w)
    return list(dict.fromkeys(out))[:20]


def flags(title: str) -> tuple[list[str], list[str]]:
    t = norm(title)
    return (sorted({v for k, v in BLOCKERS.items() if has(t, k)}),
            sorted({v for k, v in WARNINGS.items() if has(t, k)}))


def detect_condition(title: str, default: str = "inconnu") -> str:
    t = norm(title)
    if any(has(t, w) for w in ("occasion", "reconditionne", "refurbished", "seconde main", "used")):
        return "occasion"
    if any(has(t, w) for w in ("neuf", "sous blister", "scelle")):
        return "neuf"
    return default


def best_ref(title: str, condition: str, refs: list) -> dict | None:
    """La cote la plus précise (le plus de groupes de mots) compatible avec l'état de l'annonce."""
    ok = [r for r in refs if matches(title, r["include"], r["exclude"])
          and (r["condition"] == "tous" or condition in ("inconnu", r["condition"]))]
    return max(ok, key=lambda r: (len(r["include"]), r["condition"] == condition), default=None)
