"""Préparation des annonces de revente. Modèle de texte gratuit par défaut, Claude en option."""
import json

import httpx

from .connectors.registry import PLATFORMS
from .security import get_secrets

MODEL = "claude-haiku-5-5"
LIMITS = {"ebay": 80, "leboncoin": 100, "vinted": 100, "amazon": 200}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["title", "description", "keywords"],
          "properties": {"title": {"type": "string"}, "description": {"type": "string"},
                         "keywords": {"type": "array", "items": {"type": "string"}}}}


def missing_info(item: dict, ref: dict | None, photos: int) -> list[str]:
    checks = [(photos, "Photos de l'objet réel"), (item["received_state"], "État constaté à la réception"),
              (ref and ref["brand"], "Marque"), (ref and ref["model"], "Référence du modèle"),
              (item["notes"], "Accessoires fournis et défauts (champ Notes)")]
    return [label for ok, label in checks if not ok]


def template(item: dict, ref: dict | None, platform: str) -> dict:
    brand, model = (ref["brand"], ref["model"]) if ref else (None, None)
    name = " ".join(x for x in (brand, model) if x) or (ref["label"] if ref else item["title"])
    state = item["received_state"]
    title = (f"{name} - {state}" if state else name)[:LIMITS.get(platform, 100)]
    lines = [name, ""]
    if state:
        lines.append(f"État : {state}")
    if item["notes"]:
        lines += ["", item["notes"]]
    lines += ["", "Les photos montrent l'objet exact que vous recevrez.", "Envoi soigné avec suivi."]
    words = dict.fromkeys(w for w in f"{name} {item['category']}".lower().replace("-", " ").split() if len(w) > 2)
    return {"title": title, "description": "\n".join(lines), "keywords": list(words)[:12], "engine": "modele"}


async def with_claude(item: dict, ref: dict | None, platform: str) -> dict:
    """N'envoie que VOS informations sur l'objet : jamais le texte de l'annonce d'achat ni de données eBay."""
    key = (await get_secrets("anthropic_api_key")).get("anthropic_api_key")
    if not key:
        raise RuntimeError("Clé Anthropic absente")
    facts = {"produit": ref["label"] if ref else item["title"], "marque": ref and ref["brand"],
             "modele": ref and ref["model"], "etat": item["received_state"], "notes": item["notes"],
             "plateforme": platform, "titre_max": LIMITS.get(platform, 100)}
    async with httpx.AsyncClient(timeout=60) as h:
        r = await h.post("https://api.anthropic.com/v1/messages",
                         headers={"x-api-key": key, "anthropic-version": "2026-10-21"},
                         json={"model": MODEL, "max_tokens": 4000,
                               "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
                               "messages": [{"role": "user", "content":
                                   "Rédige en français une annonce de vente honnête et concise à partir de ces seuls "
                                   "faits. N'ajoute aucune caractéristique, accessoire ou garantie absent des faits. "
                                   "Si une valeur est nulle, n'en parle pas.\n" + json.dumps(facts, ensure_ascii=False)}]})
    if r.status_code != 200:
        raise RuntimeError(f"Claude a répondu HTTP {r.status_code}")
    j = r.json()
    if j.get("stop_reason") != "end_turn":
        raise RuntimeError("Réponse de Claude incomplète")
    d = json.loads(next(b["text"] for b in j["content"] if b["type"] == "text"))
    d["title"] = d["title"][:LIMITS.get(platform, 100)]
    return d | {"engine": MODEL}


def platforms(vinted_pro: bool) -> list[dict]:
    return [{"key": p["key"], "label": p["label"].split(" (")[0], "url": p["sell_url"]} for p in PLATFORMS
            if p.get("sell_url") and (vinted_pro or not p.get("resale_blocked"))]
