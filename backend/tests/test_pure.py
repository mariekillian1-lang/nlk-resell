"""Finance, rapprochement, note, lecture des sources : sans réseau ni base."""
from datetime import date, timedelta
from decimal import Decimal as D
from email.message import EmailMessage
from pathlib import Path

import httpx
import pytest

from nlk import matching, scoring
from nlk.connectors import ebay, mail, rss
from nlk.connectors.base import ConnectorError, parse_price, public_host
from nlk.connectors.ebay import Ebay
from nlk.finance import CostParams, ebay_fees, estimate, real_net

TODAY = date(2026, 12, 29)
S = dict(min_profit=D(10), target_profit_min=D(20), target_profit_max=D(50), min_score=50, min_confidence="a_verifier",
         social_rate_pct=D("12.4"), fee_vat_pct=D(20), packaging_cost=D(1), ship_out_cost=D(6),
         ship_out_charged=D(6), unknown_ship_in=D(6))
CAT = dict(ebay_fee_pct=D(5), counterfeit_risk=False)


def test_ebay_fees():
    # 50 € x (5 % + 0,35 %) = 2,675 + 0,35 = 3,025 HT, soit 3,63 € TTC
    assert ebay_fees(D(50), D(5), D(20)) == D("3.63")
    assert ebay_fees(D(0), D(5), D(20)) == 0


def test_estimate_detail():
    e = estimate(D(45), D(15), D(4), D(5), CostParams())
    # CA 51 ; achat 19 ; frais (51x5,35 %+0,35)x1,2 = 3,69 ; envoi 6 ; emballage 1 ; cotisations 6,32
    assert (e.revenue, e.capital, e.platform_fees, e.social) == (D(51), D(19), D("3.69"), D("6.32"))
    assert e.net == D("14.99") and e.roi_pct == D("78.9") and e.margin_pct == D("29.4")
    assert e.net == e.revenue - e.capital - e.platform_fees - e.ship_out - e.packaging - e.social


def test_unknown_shipping_is_assumed_not_free():
    assert estimate(D(45), D(15), None, D(5), CostParams()).ship_in == D(6)
    assert estimate(D(45), D(15), D(0), D(5), CostParams()).ship_in == 0


def test_zero_cost_has_no_roi():
    assert estimate(D(45), D(0), D(0), D(5), CostParams()).roi_pct is None


def test_real_net():
    assert real_net(sale_price=D(45), sale_shipping=D(6), sale_fees=D("3.69"), ship_out=D("5.5"), packaging=D(1),
                    social=D("6.32"), paid_price=D(15), paid_shipping=D(4), other=None) == D("15.49")


@pytest.mark.parametrize("title,ok", [
    ("Console Sony PS5 Slim 1 To", True), ("PlayStation 5 édition standard", True),
    ("Manette PS5 DualSense", False), ("Jeu PS4", False), ("PS50 aspirateur", False)])
def test_matching(title, ok):
    assert matching.matches(title, ["ps5|playstation 5"], ["manette"]) is ok


def test_flags_whole_words():
    assert matching.flags("iPhone 12 HS pour pièces")[0] == ["annoncé HS", "vendu pour pièces"]
    assert matching.flags("Casque Bosch")[0] == []  # "hs" n'est pas cherché à l'intérieur des mots


def test_best_ref_prefers_specific():
    base = dict(exclude=[], condition="tous")
    refs = [dict(id=1, include=["ps5"], **base), dict(id=2, include=["ps5", "slim"], **base),
            dict(id=3, include=["ps5", "slim", "1to"], exclude=[], condition="neuf")]
    assert matching.best_ref("PS5 Slim 1To", "occasion", refs)["id"] == 2
    assert matching.best_ref("PS5 Slim 1To", "neuf", refs)["id"] == 3
    assert matching.best_ref("Xbox", "neuf", refs) is None


def sold(*vals, days=5, dts=None):
    return [dict(kind="vendu", price=D(str(v)), observed_on=TODAY - timedelta(days=days), days_to_sell=dts) for v in vals]


def listing(**k):
    return dict(title="Casque gaming X", price=D(15), shipping=D(4), currency="EUR", condition="occasion", active=True,
                seller_score=D("99.5"), seller_reviews=300, competitors=1) | k


def run(l, prices, **k):
    return scoring.analyse(l, k.pop("cat", CAT), prices, S | k.pop("s", {}), k.pop("available", D(80)), TODAY, **k)


def test_no_sales_means_no_estimate():
    for prices in ([], [dict(kind="affiche", price=D(90), observed_on=TODAY, days_to_sell=None)], sold(60, 60, days=300)):
        a = run(listing(), prices)
        assert a.est is None and not a.qualified and a.confidence == "insuffisant" and a.score == 0


def test_single_sale_is_insufficient():
    a = run(listing(), sold(90))
    assert a.confidence == "insuffisant" and not a.qualified


def test_good_deal_qualifies():
    a = run(listing(price=D(20)), sold(58, 60, 60, 61, 62, 60, 59, 60, dts=8))
    assert a.qualified, a.reasons
    assert a.confidence == "tres_fiable" and a.score >= 75
    assert sum(p["points"] for p in a.parts) == pytest.approx(a.score, abs=0.6)
    assert sum(p["max"] for p in a.parts) == 100


@pytest.mark.parametrize("change,kw,why", [
    (dict(price=D(50)), {}, "minimum"), (dict(price=D(30), shipping=D(6)), dict(available=D(20)), "budget"),
    (dict(title="Casque gaming X HS"), {}, "HS"), (dict(currency="USD"), {}, "USD"),
    (dict(active=False), {}, "expirée"), (dict(seller_score=D(70), seller_reviews=40), {}, "Vendeur")])
def test_blocked(change, kw, why):
    a = run(listing(**change), sold(60, 60, 61, 60), **kw)
    assert not a.qualified and any(why in r for r in a.reasons), a.reasons


def test_wild_prices_are_rejected():
    assert run(listing(), sold(10, 200, 15, 300)).confidence == "insuffisant"


def test_unstructured_source_never_reliable():
    assert run(listing(), sold(*[60] * 9), structured=False).confidence == "a_verifier"


def test_too_cheap_is_suspicious():
    a = run(listing(price=D(5)), sold(*[60] * 9))
    assert a.confidence == "a_verifier" and any("anormalement bas" in r["texte"] for r in a.risks)


def test_unknown_stays_unknown():
    a = run(listing(seller_score=None, competitors=None, condition="inconnu"), sold(60, 60, 60, 60))
    d = {p["critere"]: p["detail"] for p in a.parts}
    assert d["Vendeur"] == "inconnu" and d["Concurrence"] == "inconnue" and d["Vitesse de revente"] == "inconnue"


@pytest.mark.parametrize("txt,val", [
    ("281,25€", "281.25"), ("1 299,99 €", "1299.99"), ("1.299 €", "1299.00"), ("193€", "193.00"),
    ("0,59€", "0.59"), ("EUR", None), ("pas de prix", None), ("12,5 €", "12.5")])
def test_parse_price(txt, val):
    assert parse_price(txt) == (D(val) if val else None)


def test_rss_real_sample():
    out = rss.parse((Path(__file__).parent / "dealabs.xml").read_bytes(), "dealabs.com")
    assert len(out) == 3  # le quatrième élément n'a pas de prix : ignoré, pas inventé
    assert out[0].price == D("281.25") and out[0].marketplace == "Ruroc via dealabs.com"
    assert all(f.url.startswith("https://") for f in out)


def test_rss_rejects_bombs():
    with pytest.raises(ConnectorError):
        rss.parse(b'<!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><rss>&b;</rss>', "x")


def mail_msg(sender="alerte@leboncoin.fr", dkim="dkim=pass header.i=@leboncoin.fr;", host="www.leboncoin.fr"):
    m = EmailMessage()
    m["From"], m["Subject"] = f"leboncoin <{sender}>", "Nouvelle annonce"
    if dkim:
        m["Authentication-Results"] = f"mx.google.com; {dkim} spf=pass"
    m.set_content("texte")
    m.add_alternative(f"""<style>a{{x:1 €}}</style><a href="https://{host}/ad/consoles/2712345678?x=1">
        <img src="https://img.leboncoin.fr/a.jpg"></a><a href="https://{host}/ad/consoles/2712345678?x=1">
        <b>Nintendo Switch OLED</b><span>140 €</span></a><a href="https://{host}/aide">Aide</a>""", subtype="html")
    return m.as_bytes()


def test_mail_alert():
    out = mail.parse_message(mail_msg(), ["leboncoin.fr"])
    assert [(f.title, f.price, f.external_id) for f in out] == [("Nintendo Switch OLED", D(140), "leboncoin.fr:2712345678")]


@pytest.mark.parametrize("kw", [dict(sender="x@evil-leboncoin.fr"), dict(dkim=""), dict(dkim="dkim=pass header.i=@evil.com;"),
                                dict(dkim="dkim=fail header.i=@leboncoin.fr;"), dict(host="leboncoin.fr.evil.com")])
def test_mail_spoofing_is_ignored(kw):
    assert mail.parse_message(mail_msg(**kw), ["leboncoin.fr"]) == []


@pytest.mark.parametrize("url", ["http://example.com", "https://127.0.0.1", "https://localhost", "https://169.254.169.254/x",
                                 "https://user@example.com", "https://example.com:8443", "https://[::1]/"])
async def test_ssrf_refused(url):
    with pytest.raises(ConnectorError):
        await public_host(url)


def ebay_client(handler):
    ebay._tokens.clear()
    return Ebay({"ebay_client_id": "a-PRD-1", "ebay_client_secret": "s"},
                httpx.AsyncClient(transport=httpx.MockTransport(handler)))


ITEM = {"itemId": "v1|123|0", "title": "Casque X", "itemWebUrl": "https://www.ebay.fr/itm/123", "conditionId": "3000",
        "price": {"value": "15.00", "currency": "EUR"}, "seller": {"username": "bob", "feedbackPercentage": "99.1",
        "feedbackScore": 210}, "shippingOptions": [{"shippingCost": {"value": "4.50", "currency": "EUR"}}]}


async def test_ebay_search_and_check():
    seen = []

    def h(req):
        seen.append(req)
        if req.url.path.endswith("/oauth2/token"):
            return httpx.Response(200, json={"access_token": "T", "expires_in": 7200})
        if "/item/" in req.url.path:
            return httpx.Response(200, json=ITEM | {"estimatedAvailabilities": [{"estimatedAvailabilityStatus": "OUT_OF_STOCK"}]})
        return httpx.Response(200, json={"itemSummaries": [ITEM, {"itemId": "x", "title": "sans prix"}]})
    e = ebay_client(h)
    out = await e.search("casque x", {"condition": "occasion"}, D(30))
    assert len(out) == 1 and out[0].shipping == D("4.50") and out[0].condition == "occasion"
    q = seen[1].url.params
    assert "price:[1..30]" in q["filter"] and "conditions:{USED}" in q["filter"]
    assert seen[1].headers["x-ebay-c-marketplace-id"] == "EBAY_FR"
    assert (await e.check({"external_id": "v1|123|0"}, {})).active is False
    assert sum(r.url.path.endswith("/token") for r in seen) == 1  # jeton réutilisé


async def test_ebay_unapproved_is_explicit():
    def h(req):
        return httpx.Response(200, json={"access_token": "T", "expires_in": 7200}) if "token" in req.url.path \
            else httpx.Response(403, json={})
    with pytest.raises(ConnectorError, match="autorisation"):
        await ebay_client(h).search("x", {}, None)


def test_unknown_seller_is_not_very_reliable():
    assert run(listing(seller_score=None, price=D(20)), sold(*[60] * 9)).confidence == "fiable"
    assert run(listing(seller_score=None, price=D(20)), sold(*[60] * 9), shop=True).confidence == "tres_fiable"


def test_texts_use_french_decimals():
    a = run(listing(price=D("22.50")), sold(60, 60, 60, 60))
    assert "22,50 €" in a.explanation and "12,4 %" in " ".join(a.hypotheses)


def test_master_key_formats(monkeypatch):
    from cryptography.fernet import Fernet
    from nlk import security
    from nlk.config import config
    native = Fernet.generate_key().decode()
    for key in (native, "a+/b" * 10 + "abc=", "x" * 32):
        monkeypatch.setattr(config(), "master_key", key)
        assert security.fernet().decrypt(security.fernet().encrypt(b"ok")) == b"ok"
    monkeypatch.setattr(config(), "master_key", native)
    assert Fernet(native.encode()).decrypt(security.fernet().encrypt(b"ok")) == b"ok"  # clés existantes inchangées
    for bad in ("", "motdepasse"):
        monkeypatch.setattr(config(), "master_key", bad)
        with pytest.raises(RuntimeError):
            security.fernet()
