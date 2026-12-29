# Clés et autorisations

Rien n'est obligatoire pour démarrer : Dealabs, boutiques Shopify, saisie manuelle et cotes marchent sans clé.
Les clés se saisissent dans l'application (Plateformes, Notifications, Paramètres). Elles sont chiffrées et ne sont
jamais réaffichées.

| Service | Prix | À quoi ça sert | Où l'obtenir | Alternative gratuite |
|---|---|---|---|---|
| **Telegram** (conseillé en premier) | Gratuit | Alertes sur téléphone | @BotFather, `/newbot` | Alertes dans l'application |
| **eBay** | Gratuit | Recherche d'annonces | developer.ebay.com | Saisie dans « Analyse » |
| **Boîte e-mail (IMAP)** | Gratuit | Lire vos alertes Leboncoin | Gmail : validation en 2 étapes, puis « mots de passe d'application » | Saisie dans « Analyse » |
| **E-mail (SMTP)** | Gratuit | Alertes par e-mail (pas sur Render gratuit) | Même mot de passe d'application | Telegram |
| **Supabase** | Gratuit | Base de données en ligne | supabase.com | PostgreSQL local |
| **Render** | Gratuit | Hébergement | render.com | Votre PC allumé |
| **Claude Haiku 5.5** | Payant à l'usage : 0,10 $ / 0,50 $ par million de jetons en entrée / sortie, soit bien moins d'un centime par annonce | Rédaction plus soignée des annonces | platform.claude.com | Modèle de texte intégré (par défaut) |

## eBay, étape par étape
1. Créez un compte développeur, puis un jeu de clés **Production**.
2. eBay exige un point de notification de suppression de compte : adresse `https://VOTRE-ADRESSE/api/ebay/account-deletion`,
   et un jeton de 32 à 80 caractères (lettres, chiffres, `_`, `-`) à mettre aussi dans `EBAY_VERIFICATION_TOKEN`. Il faut donc
   avoir déployé l'application avant.
3. L'accès de production à l'API d'achat (Browse) est soumis à l'approbation d'eBay. Tant qu'il est refusé, l'application
   affiche « Configuration ou autorisation nécessaire ».
4. Envoyez [la demande d'accord écrit](LETTRE_EBAY.md) : la licence interdit, sans cet accord, d'utiliser les données eBay
   pour suggérer ou modéliser des prix. **L'application compare une annonce eBay à *votre* cote ; il est prudent de faire
   confirmer par eBay que cet usage lui convient avant d'activer cette source.**

## Leboncoin
Pas d'API de recherche publique, et les robots sont bloqués : l'application ne visite jamais le site. Créez vos recherches
sauvegardées avec alerte e-mail sur Leboncoin, puis renseignez votre boîte. Les e-mails sont lus sans être modifiés.
Une boîte dédiée à ces alertes est préférable à votre boîte personnelle.

## Non automatisables aujourd'hui
| Plateforme | Pourquoi |
|---|---|
| Vinted | API réservée à certains vendeurs Pro. Un compte particulier n'est pas fait pour revendre du stock : exclu des annonces générées, sauf si vous déclarez un compte Pro |
| Amazon | API réservée aux affiliés actifs ou aux vendeurs professionnels |
| Back Market | API réservée aux reconditionneurs validés |

## Votre situation légale
Acheter pour revendre est une activité commerciale, même à petite échelle : une immatriculation (en général
micro-entreprise) est nécessaire, avec des comptes *professionnels* sur les plateformes et un droit de rétractation pour vos
acheteurs. Le taux de cotisations par défaut (12,40 % du chiffre d'affaires) et la commission eBay sont modifiables dans
Paramètres. Faites confirmer votre cas auprès de l'Urssaf ou d'un conseiller : ce document n'est pas un avis juridique.
