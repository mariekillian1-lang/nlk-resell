"""Moteur financier. Fonctions pures, tout en Decimal : aucun arrondi flottant sur l'argent."""
import re
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal

D = Decimal
CENT = D("0.01")
EBAY_FIXED = D("0.35")      # EUR HT par commande
EBAY_REGULATORY = D("0.35")  # % HT du montant total


def fr(text: str) -> str:
    """Virgule décimale dans les montants et pourcentages affichés : « 22.00 € » devient « 22,00 € »."""
    return re.sub(r"(\d)\.(\d+)(?=\s?[€%])", r"\1,\2", text)


def money(v) -> Decimal:
    return D(str(v)).quantize(CENT, ROUND_HALF_UP)


@dataclass(frozen=True)
class CostParams:
    """Hypothèses de calcul, toutes modifiables dans les paramètres."""
    social_rate_pct: Decimal = D("12.40")  # cotisations micro-entreprise, sur le chiffre d'affaires
    fee_vat_pct: Decimal = D("20")         # TVA sur commissions, non récupérable en franchise de TVA
    packaging: Decimal = D("1")
    ship_out_cost: Decimal = D("6")
    ship_out_charged: Decimal = D("6")
    unknown_ship_in: Decimal = D("6")

    @classmethod
    def from_settings(cls, s) -> "CostParams":
        return cls(s["social_rate_pct"], s["fee_vat_pct"], s["packaging_cost"], s["ship_out_cost"],
                   s["ship_out_charged"], s["unknown_ship_in"])


@dataclass(frozen=True)
class Estimate:
    resale: Decimal
    revenue: Decimal        # chiffre d'affaires = vente + port facturé. Ce n'est PAS le bénéfice.
    buy_price: Decimal
    ship_in: Decimal
    platform_fees: Decimal
    ship_out: Decimal
    packaging: Decimal
    social: Decimal
    other: Decimal
    net: Decimal
    capital: Decimal        # argent immobilisé à l'achat
    roi_pct: Decimal | None
    margin_pct: Decimal | None

    def dict(self) -> dict:
        return {k: (float(v) if v is not None else None) for k, v in asdict(self).items()}


def ebay_fees(revenue: Decimal, category_pct: Decimal, vat_pct: Decimal) -> Decimal:
    """Commission eBay.fr vendeur professionnel (page d'aide 4122), TVA comprise.

    Les paliers réduits au-delà de 500/990 EUR sont ignorés : le frais est alors surestimé, donc prudent.
    """
    if revenue <= 0:
        return D(0)
    ht = revenue * (category_pct + EBAY_REGULATORY) / 100 + EBAY_FIXED
    return money(ht * (1 + vat_pct / 100))


def pct(part: Decimal, whole: Decimal) -> Decimal | None:
    return (part / whole * 100).quantize(D("0.1"), ROUND_HALF_UP) if whole > 0 else None


def estimate(resale: Decimal, buy_price: Decimal, ship_in: Decimal | None, fee_pct: Decimal,
             p: CostParams, other: Decimal = D(0)) -> Estimate:
    resale, buy_price, other = money(resale), money(buy_price), money(other)
    ship = money(p.unknown_ship_in if ship_in is None else ship_in)
    revenue = money(resale + p.ship_out_charged)
    fees = ebay_fees(revenue, fee_pct, p.fee_vat_pct)
    social = money(revenue * p.social_rate_pct / 100)
    capital = buy_price + ship + other
    net = money(revenue - capital - fees - p.ship_out_cost - p.packaging - social)
    return Estimate(resale, revenue, buy_price, ship, fees, money(p.ship_out_cost), money(p.packaging), social,
                    other, net, capital, pct(net, capital), pct(net, revenue))


def resale_for(goal: Decimal, buy_price: Decimal, ship_in: Decimal | None, fee_pct: Decimal, p: CostParams,
               other: Decimal = D(0)) -> Decimal | None:
    """Plus petit prix de revente qui laisse au moins `goal` de bénéfice net. None si aucun n'y suffit."""
    lo, hi = 0, 100_000_000  # en centimes
    if estimate(D(hi) / 100, buy_price, ship_in, fee_pct, p, other).net < goal:
        return None
    while lo < hi:
        mid = (lo + hi) // 2
        if estimate(D(mid) / 100, buy_price, ship_in, fee_pct, p, other).net >= goal:
            hi = mid
        else:
            lo = mid + 1
    return D(lo) / 100


def buy_max(resale: Decimal, low: Decimal, goal: Decimal, fee_pct: Decimal, p: CostParams) -> Decimal:
    """Budget d'achat maximum, livraison comprise : `goal` de bénéfice au prix médian et aucune perte au prix bas."""
    free = lambda r: estimate(r, D(0), D(0), fee_pct, p).net  # noqa: E731
    return max(D(0), min(free(resale) - goal, free(low)))


def real_net(*, sale_price, sale_shipping, sale_fees, ship_out, packaging, social, paid_price, paid_shipping,
             other) -> Decimal:
    """Bénéfice réel après vente, à partir des montants réellement payés."""
    vals = [sale_price, sale_shipping, sale_fees, ship_out, packaging, social, paid_price, paid_shipping, other]
    a, b, *costs = [D(str(v or 0)) for v in vals]
    return money(a + b - sum(costs))
