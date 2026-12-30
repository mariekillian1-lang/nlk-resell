"""Valorisation d'une cote, niveau de confiance, note sur 100 et décision d'alerte.

Principe : une donnée absente n'est jamais remplacée par une supposition favorable. Elle vaut peu de points
et s'affiche comme inconnue.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from statistics import median, pstdev

from .finance import CostParams, estimate, fr, money
from .matching import flags

D = Decimal
LEVELS = ["insuffisant", "a_verifier", "fiable", "tres_fiable"]
WINDOW = 180  # jours : au-delà, un prix relevé ne compte plus


@dataclass
class Valuation:
    sold: int = 0               # ventes relevées sur 180 jours
    sold_90: int = 0
    asking: int = 0
    resale: Decimal | None = None
    low: Decimal | None = None
    high: Decimal | None = None
    spread: float | None = None  # écart-type / moyenne
    last_days: int | None = None
    days_to_sell: int | None = None


def valuate(prices: list, today: date) -> Valuation:
    recent = [p for p in prices if 0 <= (today - p["observed_on"]).days <= WINDOW]
    sold = [p for p in recent if p["kind"] == "vendu"]
    v = Valuation(sold=len(sold), asking=len(recent) - len(sold))
    if sold:
        vals = sorted(float(p["price"]) for p in sold)
        v.sold_90 = sum((today - p["observed_on"]).days <= 90 for p in sold)
        v.resale = money(median(vals))
        v.low = money(vals[(len(vals) - 1) // 4])  # quart inférieur : le scénario prudent
        v.high = money(vals[-1])
        v.spread = round(pstdev(vals) / (sum(vals) / len(vals)), 3) if len(vals) > 1 else None
        v.last_days = min((today - p["observed_on"]).days for p in sold)
        d = [p["days_to_sell"] for p in sold if p["days_to_sell"] is not None]
        v.days_to_sell = round(median(d)) if d else None
    return v


def confidence(v: Valuation, listing: dict, structured: bool, vendor_known: bool = True) -> str:
    if v.sold < 2:
        return "insuffisant"
    level = 1
    known = listing["condition"] != "inconnu"
    if v.sold >= 4 and v.last_days <= 60 and v.spread <= 0.35 and known:
        level = 2
    if v.sold >= 8 and v.last_days <= 30 and v.spread <= 0.20 and known and listing["shipping"] is not None \
            and vendor_known:
        level = 3
    if v.spread > 0.6:
        return "insuffisant"  # les prix relevés ne décrivent manifestement pas le même objet
    return LEVELS[level if structured else 1]


@dataclass
class Analysis:
    est: dict | None
    est_low: dict | None
    score: int
    parts: list = field(default_factory=list)
    confidence: str = "insuffisant"
    qualified: bool = False
    reasons: list = field(default_factory=list)   # pourquoi ce n'est pas alerté
    risks: list = field(default_factory=list)
    hypotheses: list = field(default_factory=list)
    explanation: str = ""
    valuation: dict = field(default_factory=dict)


def sales(n: int) -> str:
    return f"{n} vente{'s' if n > 1 else ''} relevée{'s' if n > 1 else ''}"


def _profit_points(net: Decimal, s) -> float:
    lo, hi = float(s["target_profit_min"]), float(s["target_profit_max"])
    n = float(net)
    if n <= 0:
        return 0
    return 20 * n / lo if lo and n < lo else (30 if hi <= lo else min(30, 20 + 10 * (n - lo) / (hi - lo)))


def analyse(listing: dict, category: dict, prices: list, settings: dict, available: Decimal, today: date,
            structured: bool = True, shop: bool = False, by_hand: bool = False) -> Analysis:
    """`available` : capital disponible pour un achat, réserve et engagements déjà déduits.

    `by_hand` : objet choisi par l'utilisateur. Le score minimum ne filtre que les alertes automatiques.
    """
    v = valuate(prices, today)
    p = CostParams.from_settings(settings)
    conf = confidence(v, listing, structured, shop or listing.get("seller_score") is not None)
    blockers, warns = flags(listing["title"])
    risks = [{"niveau": "bloquant", "texte": f"Annonce : {b}"} for b in blockers]
    risks += [{"niveau": "attention", "texte": f"Annonce : {w}"} for w in warns]
    if listing["currency"] != "EUR":
        risks.append({"niveau": "bloquant", "texte": f"Prix en {listing['currency']} : conversion non gérée"})
    if v.resale is None:
        return Analysis(None, None, 0, confidence="insuffisant", risks=risks, valuation=_val(v),
                        reasons=["Aucune vente relevée sur 180 jours pour cet objet"],
                        explanation="Revente impossible à estimer : ajoutez des prix auxquels cet objet s'est vendu.")

    e = estimate(v.resale, listing["price"], listing["shipping"], category["ebay_fee_pct"], p)
    low = estimate(v.low, listing["price"], listing["shipping"], category["ebay_fee_pct"], p)

    hyp = [f"Revente = médiane de {sales(v.sold)} sur 180 jours ; scénario prudent à {v.low} €",
           f"Vente sur eBay.fr en compte professionnel : {category['ebay_fee_pct']} % + 0,35 % + 0,35 €, "
           f"TVA {p.fee_vat_pct} % incluse",
           f"Cotisations sociales de {p.social_rate_pct} % sur le chiffre d'affaires, port compris",
           f"Envoi facturé {p.ship_out_charged} €, coûte {p.ship_out_cost} € ; emballage {p.packaging} €"]
    if listing["shipping"] is None:
        hyp.append(f"Port d'achat inconnu : {p.unknown_ship_in} € supposés")
        risks.append({"niveau": "attention", "texte": "Frais de livraison d'achat inconnus"})
    if listing["condition"] == "inconnu":
        risks.append({"niveau": "attention", "texte": "État du produit non précisé"})
    if not structured:
        risks.append({"niveau": "attention", "texte": "Prix et disponibilité à vérifier sur le site du vendeur"})

    if listing["price"] < v.low * D("0.3"):
        risks.append({"niveau": "attention", "texte": "Prix anormalement bas : accessoire, erreur ou arnaque possible"})
        conf = LEVELS[min(LEVELS.index(conf), 1)]

    ss, sr = listing.get("seller_score"), listing.get("seller_reviews")
    if shop:
        seller, sn = 5, "boutique en ligne"
    elif ss is None:
        seller, sn = 2, "inconnu"
        risks.append({"niveau": "attention", "texte": "Fiabilité du vendeur inconnue"})
    else:
        seller = 8 if ss >= 98 and (sr or 0) >= 50 else 6 if ss >= 95 else 3 if ss >= 90 else 0
        sn = f"{ss} % d'avis positifs ({sr if sr is not None else '?'} avis)"
        if ss < 90 or (sr or 0) < 5:
            risks.append({"niveau": "bloquant" if ss < 85 and sr else "attention", "texte": f"Vendeur : {sn}"})
    if category["counterfeit_risk"]:
        risks.append({"niveau": "attention", "texte": "Catégorie exposée à la contrefaçon : exigez une preuve d'achat"})

    comp = listing.get("competitors")
    comp_pts = 3 if comp is None else 10 if comp <= 2 else 7 if comp <= 5 else 4 if comp <= 15 else 1
    ds = v.days_to_sell
    speed = 1 if ds is None else 4 if ds <= 14 else 3 if ds <= 30 else 2 if ds <= 60 else 1
    ratio = e.capital / available if available > 0 else D(9)
    cap = next((pts for lim, pts in ((D("0.25"), 4), (D("0.5"), 3), (D("0.75"), 2), (D(1), 1)) if ratio <= lim), 0)
    parts = [
        ("Rentabilité", _profit_points(e.net, settings), 30, f"{e.net} € nets estimés"),
        ("Demande", min(v.sold_90, 10) * 2, 20, f"{sales(v.sold_90)} sur 90 jours"),
        ("Fiabilité des données", {"insuffisant": 0, "a_verifier": 6, "fiable": 11, "tres_fiable": 15}[conf], 15,
         conf),
        ("Concurrence", comp_pts, 10, "inconnue" if comp is None else f"{comp} offre(s) comparable(s) vue(s)"),
        ("Vendeur", seller, 8, sn),
        ("Contrefaçon", 5 if not category["counterfeit_risk"] else 3 if shop else 1, 5,
         "catégorie exposée" if category["counterfeit_risk"] else "risque faible"),
        ("État", {"neuf": 4, "occasion": 3, "inconnu": 1}[listing["condition"]], 4, listing["condition"]),
        ("Vitesse de revente", speed, 4, "inconnue" if ds is None else f"environ {ds} jours"),
        ("Capital requis", cap, 4, f"{e.capital} € sur {max(available, D(0))} € disponibles"),
    ]
    score = round(sum(x[1] for x in parts))

    reasons = [r["texte"] for r in risks if r["niveau"] == "bloquant"]
    if e.net < settings["min_profit"]:
        reasons.append(f"Bénéfice net estimé de {e.net} €, sous le minimum de {settings['min_profit']} €")
    if low.net < 0:
        reasons.append(f"Perte de {-low.net} € dans le scénario prudent")
    if LEVELS.index(conf) < LEVELS.index(settings["min_confidence"]):
        reasons.append("Données trop incertaines")
    if score < settings["min_score"] and not by_hand:
        reasons.append(f"Score {score}/100, sous le minimum de {settings['min_score']}")
    if e.capital > available:
        reasons.append(f"Coût de {e.capital} € supérieur au budget disponible de {max(available, D(0))} €")
    if not listing.get("active", True):
        reasons.append("Offre expirée")

    gap = money((v.resale - listing["price"]) / v.resale * 100)
    text = (f"Affiché à {listing['price']} €, soit {gap:.0f} % sous la valeur de revente médiane de {v.resale} € "
            f"({sales(v.sold)}). Après tous les frais, il resterait environ {e.net} €, "
            f"et {low.net} € si la revente se fait au prix bas.") if gap > 0 else (
            f"Affiché à {listing['price']} €, au-dessus ou au niveau de la valeur de revente ({v.resale} €).")
    return Analysis(e.dict(), low.dict(), score,
                    [dict(zip(("critere", "points", "max", "detail"), (a, round(b, 1), c, fr(d)), strict=True)) for a, b, c, d in parts],
                    conf, not reasons, [fr(r) for r in reasons], [r | {"texte": fr(r["texte"])} for r in risks],
                    [fr(h) for h in hyp], fr(text), _val(v))


def _val(v: Valuation) -> dict:
    return {k: (float(x) if isinstance(x, Decimal) else x) for k, x in v.__dict__.items()}
