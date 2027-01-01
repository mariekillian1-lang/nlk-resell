"""Catalogue des plateformes, avec leur état réel et ce qu'elles autorisent (sources vérifiées le 29/12/2026)."""
import httpx

from ..security import get_secrets
from .base import UA, Connector
from .ebay import Ebay
from .mail import Mail
from .rss import Rss
from .shopify import Shopify

CONNECTORS: dict[str, type[Connector]] = {c.key: c for c in (Ebay, Shopify, Rss, Mail)}

FIELDS = {
    "ebay": [("ebay_client_id", "App ID (Client ID)"), ("ebay_client_secret", "Cert ID (Client Secret)")],
    "email": [("imap_host", "Serveur IMAP (ex. imap.gmail.com)"), ("imap_user", "Adresse e-mail"),
              ("imap_password", "Mot de passe d'application")],
}

PLATFORMS = [
    dict(key="shopify", label="Boutiques Shopify", role="Achat", search=True, prices=True, publish=False,
         access="Catalogue UCP public ouvert aux agents, sans clé. Toutes les boutiques ne l'activent pas. "
                "La page Affaires interroge aussi, quand vous l'ouvrez, le catalogue mondial des boutiques.",
         rules="Lecture du catalogue uniquement. L'achat se fait par vous, sur le site de la boutique.",
         url="https://shopify.dev/docs/agents/catalog/storefront-catalog"),
    dict(key="rss", label="Dealabs et flux RSS", role="Achat", search=True, prices=True, publish=False,
         access="Flux RSS public, sans clé. Prix indicatif, disponibilité à vérifier chez le marchand.",
         rules="Seul le flux RSS est lu, jamais les pages du site.", url="https://www.dealabs.com/rss/nouveaux"),
    dict(key="ebay", label="eBay", role="Achat et vente", search=True, prices=True, publish=False,
         access="Compte développeur gratuit. eBay soumet l'accès de production des Buy APIs à son approbation. "
                "5 000 appels par jour.",
         rules="La licence interdit d'utiliser les données eBay pour suggérer ou modéliser des prix sans accord écrit : "
               "elles ne servent donc jamais à calculer un prix de revente. Annonces à vendre : texte prêt à copier.",
         url="https://developer.ebay.com/join/api-license-agreement", sell_url="https://www.ebay.fr/sl/sell"),
    dict(key="email", label="Leboncoin (alertes e-mail)", role="Achat", search=True, prices=True, publish=False,
         access="Vos recherches sauvegardées Leboncoin vous envoient des e-mails ; l'application lit votre boîte en IMAP.",
         rules="Aucun accès au site lui-même. Lecture des e-mails signés DKIM, sans les modifier.",
         url="https://www.leboncoin.fr"),
    dict(key="leboncoin", label="Leboncoin (site)", role="Vente", manual=True,
         access="Aucune API publique de recherche trouvée ; accès automatisés bloqués par un anti-robot.",
         rules="Pas d'extraction automatique. Passez par les alertes e-mail et publiez à la main, en compte Pro.",
         url="https://www.leboncoin.fr", sell_url="https://www.leboncoin.fr/deposer-une-annonce"),
    dict(key="vinted", label="Vinted", role="Analyse manuelle", manual=True, resale_blocked=True,
         access="API réservée à certains vendeurs Vinted Pro sélectionnés, sans recherche de catalogue.",
         rules="Un compte particulier ne sert pas à vendre du stock acheté pour la revente : Vinted est exclu des "
               "annonces générées, sauf si vous déclarez un compte Vinted Pro.",
         url="https://pro-docs.svc.vinted.com", sell_url="https://www.vinted.fr/items/new"),
    dict(key="amazon", label="Amazon", role="Vente", manual=True,
         access="Creators API réservée aux affiliés actifs (au moins 10 ventes qualifiées sur 30 jours). "
                "SP-API réservée aux vendeurs professionnels.",
         rules="Certaines marques et catégories exigent une autorisation de vente.",
         url="https://developer-docs.amazon.com", sell_url="https://sellercentral.amazon.fr"),
    dict(key="backmarket", label="Back Market", role="Vente", manual=True,
         access="API réservée aux reconditionneurs dont le compte vendeur a été validé.",
         rules="Inadapté à la revente à l'unité par un indépendant.",
         url="https://api.backmarket.dev"),
]


def http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=25, headers={"User-Agent": UA}, follow_redirects=False)


async def build(key: str, http: httpx.AsyncClient) -> Connector:
    cls = CONNECTORS[key]
    return cls(await get_secrets(*cls.secret_names) if cls.secret_names else {}, http)
