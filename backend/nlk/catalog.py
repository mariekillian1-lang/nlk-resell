"""Produits phares : uniquement des produits dont les ventes mondiales sont publiées par leur fabricant ou éditeur.

Ces volumes prouvent que le produit est très répandu. Ils ne disent rien du prix de revente ni du bénéfice, qui
viennent toujours des ventes relevées par l'utilisateur.
"""
from dataclasses import dataclass
from urllib.parse import urlencode

NIN = "https://www.nintendo.co.jp/ir/en/finance/"
SWITCH = ("Nintendo", NIN + "software/switch.html", "30/09/2026")
N3DS = ("Nintendo", NIN + "software/3ds.html", "31/03/2026")
HARD = ("Nintendo", NIN + "hard_soft/index.html", "30/09/2026")
SONY = ("Sony", "https://sonyinteractive.com/en/our-company/business-data-sales/", "dernier chiffre publié")
TAKE2 = ("Take-Two", "https://www.gamedeveloper.com/business/gta-v-surpasses-230-million-sales-months-before-gta-vi-touches-down",
         "30/06/2026")

NOT_GAME = ["manette", "volant", "coque", "etui", "housse", "guide", "amiibo", "steelbook", "figurine", "peluche", "poster",
            "boitier", "carte cadeau", "compte", "account", "code", "pack", "console", "lot", "dlc", "pass"]
NOT_CONSOLE = ["jeu", "jeux pour", "coque", "etui", "housse", "chargeur", "manette", "dock", "support", "protection", "verre",
               "sacoche", "boite", "ecran", "batterie", "carte"]


@dataclass(frozen=True)
class Product:
    key: str
    label: str
    group: str
    category: str
    millions: float
    source: tuple[str, str, str]
    include: list[str]
    exclude: list[str]
    note: str = ""


def _g(key, label, group, millions, source, include, exclude=(), note=""):
    return Product(key, label, group, "jeux-video", millions, source, include, NOT_GAME + list(exclude), note)


def _c(key, label, millions, source, include, exclude=(), note=""):
    return Product(key, label, "Consoles", "gaming", millions, source, include, NOT_CONSOLE + list(exclude), note)


G1, G2, G3 = "Jeux Nintendo Switch", "Jeux Nintendo 3DS", "Jeux PS4"
S2 = ["switch 2"]
PAIR = "Chiffre commun aux deux versions du jeu."
PRODUCTS = [
    _g("mk8", "Mario Kart 8 Deluxe", G1, 72.00, SWITCH, ["mario kart 8 deluxe"], S2),
    _g("acnh", "Animal Crossing New Horizons", G1, 50.63, SWITCH, ["animal crossing", "new horizons"], S2),
    _g("smash", "Super Smash Bros Ultimate", G1, 38.50, SWITCH, ["smash bros", "ultimate"]),
    _g("botw", "Zelda Breath of the Wild Switch", G1, 34.28, SWITCH, ["breath of the wild", "switch"], [*S2, "wii u"]),
    _g("odyssey", "Super Mario Odyssey", G1, 31.06, SWITCH, ["mario odyssey"]),
    _g("ecarlate", "Pokémon Écarlate", G1, 28.66, SWITCH, ["pokemon", "ecarlate"], [*S2, "violet"], PAIR),
    _g("violet", "Pokémon Violet", G1, 28.66, SWITCH, ["pokemon", "violet"], [*S2, "ecarlate"], PAIR),
    _g("epee", "Pokémon Épée", G1, 27.36, SWITCH, ["pokemon", "epee"], ["bouclier"], PAIR),
    _g("bouclier", "Pokémon Bouclier", G1, 27.36, SWITCH, ["pokemon", "bouclier"], ["epee"], PAIR),
    _g("totk", "Zelda Tears of the Kingdom", G1, 22.90, SWITCH, ["tears of the kingdom"], S2),
    _g("party", "Super Mario Party", G1, 21.39, SWITCH, ["super mario party"], ["jamboree"]),
    _g("nsmbu", "New Super Mario Bros U Deluxe", G1, 19.22, SWITCH, ["new super mario bros u deluxe"]),
    _g("mk7", "Mario Kart 7", G2, 18.99, N3DS, ["mario kart 7"]),
    _g("pokx", "Pokémon X 3DS", G2, 16.80, N3DS, ["pokemon x"], ["pokemon y"], PAIR),
    _g("poky", "Pokémon Y 3DS", G2, 16.80, N3DS, ["pokemon y"], ["pokemon x"], PAIR),
    _g("soleil", "Pokémon Soleil 3DS", G2, 16.34, N3DS, ["pokemon soleil"], ["lune", "ultra"], PAIR),
    _g("lune", "Pokémon Lune 3DS", G2, 16.34, N3DS, ["pokemon lune"], ["soleil", "ultra"], PAIR),
    _g("rubis", "Pokémon Rubis Oméga", G2, 14.68, N3DS, ["rubis omega"], ["saphir alpha"], PAIR),
    _g("saphir", "Pokémon Saphir Alpha", G2, 14.68, N3DS, ["saphir alpha"], ["rubis omega"], PAIR),
    _g("nsmb2", "New Super Mario Bros 2", G2, 13.42, N3DS, ["new super mario bros 2"]),
    _g("acnl", "Animal Crossing New Leaf", G2, 13.07, N3DS, ["animal crossing", "new leaf"]),
    _g("3dland", "Super Mario 3D Land", G2, 12.89, N3DS, ["mario 3d land"]),
    _g("smash3ds", "Super Smash Bros 3DS", G2, 9.65, N3DS, ["smash bros", "3ds"], ["wii u"]),
    _g("usoleil", "Pokémon Ultra-Soleil", G2, 9.28, N3DS, ["pokemon", "ultra soleil"], ["lune"], PAIR),
    _g("ulune", "Pokémon Ultra-Lune", G2, 9.28, N3DS, ["pokemon", "ultra lune"], ["soleil"], PAIR),
    _g("tomodachi", "Tomodachi Life", G2, 6.73, N3DS, ["tomodachi life"]),
    _g("gta5", "GTA V PS4", G3, 230, TAKE2, ["gta v|gta 5|grand theft auto v|grand theft auto 5", "ps4|playstation 4"],
       note="Chiffre toutes consoles et PC confondus."),
    _g("rdr2", "Red Dead Redemption 2 PS4", G3, 87, TAKE2, ["red dead redemption 2|red dead redemption ii", "ps4|playstation 4"],
       note="Chiffre toutes consoles et PC confondus."),
    _c("ps2", "Console PS2", 160, SONY, ["console|slim", "ps2|playstation 2"]),
    _c("switch", "Console Nintendo Switch", 157.20, HARD, ["console", "switch"], [*S2, "lite", "oled"],
       "Chiffre commun aux modèles classique, Lite et OLED."),
    _c("ps4", "Console PS4", 117, SONY, ["console|slim", "ps4|playstation 4"], ["pro"], "Chiffre commun à tous les modèles."),
    _c("3ds", "Console Nintendo 3DS", 75.94, HARD, ["console", "3ds"], ["2ds", "xl"],
       "Chiffre commun à toute la famille 3DS et 2DS."),
]
BY_KEY = {p.key: p for p in PRODUCTS}


def links(label: str, max_price: int | None) -> dict:
    """Recherches que l'utilisateur ouvre lui-même. Aucune page n'est lue par l'application.

    Vinted est absent : un compte particulier ne sert pas à l'achat-revente (voir registry.py).
    """
    cap = bool(max_price)
    return {
        "sold": "https://www.ebay.fr/sch/i.html?" + urlencode({"_nkw": label, "LH_Sold": 1, "LH_Complete": 1}),
        "leboncoin": "https://www.leboncoin.fr/recherche?" + urlencode(
            {"text": label} | ({"price": f"min-{max_price}"} if cap else {})),
        "ebay": "https://www.ebay.fr/sch/i.html?" + urlencode(
            {"_nkw": label, "LH_BIN": 1, "_sop": 15} | ({"_udhi": max_price} if cap else {})),
    }
