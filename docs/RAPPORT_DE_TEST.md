# Rapport de test, 29 décembre 2026

## Résultat : 89 tests automatiques sur 89 réussis
Exécutés sur un vrai PostgreSQL 17 (`python -m pytest -q`). Analyse statique (ruff, TypeScript) sans erreur.

| Sujet | Vérifié |
|---|---|
| Achat | Cycle complet ; deux validations simultanées ne donnent qu'un achat ; budget impossible à dépasser en parallèle ; prix changé ou annonce expirée = refus |
| Finance | Commission, taxes, cotisations, port inconnu, annulation remboursée, livre de caisse inaltérable |
| Analyse | Aucune cote sans vente, prix anormalement bas signalé, inconnu affiché inconnu |
| Alertes | Groupées, jamais répétées, plafond horaire, réessai, aucun secret dans les erreurs |
| Pannes | Source en panne puis rétablie, worker interrompu, un seul worker actif, quota |
| Sécurité | Connexion, limitation, CSRF, rôles, secrets chiffrés, injection SQL, SSRF, faux e-mails, fichiers piégés |
| Sauvegarde | Contenu identique après restauration, refus d'écraser une base utilisée, fichier altéré rejeté |

## Essais réels sur Internet
- **Dealabs** : 27 annonces lues.
- **Boutique Shopify** cabaia.fr : 42 annonces lues, revérification réussie, aucun doublon au second passage.
- Boutique sans catalogue ouvert : erreur affichée clairement.

## Interface
Toutes les pages ouvertes en 390 × 844 ; tableau de bord, validation, analyse, annonces, plateformes, finances et
administration aussi en 1360 × 900. Parcours accepter > confirmer > commander effectué dans le navigateur, données fictives.
Corrigés à cette occasion : liste du Radar qui débordait sur mobile, fichiers introuvables lors de la navigation.

Réorganisation du 30/12/2026 (5 rubriques) : parcours « Vérifier, garder, accepter » joué en entier, puis 15 pages ouvertes
deux fois de suite en largeur téléphone, sans erreur ni débordement. Corrigé : la page « Mettre en vente » plantait quand la
liste des objets arrivait avant celle des plateformes.
Mise en ligne : service actif, 15 pages servies en moins de 0,4 s. Corrigé : le navigateur ressortait l'ancien accueil.

Produits phares (01/01/2027) : parcours « produit, prix, annonce, décision » joué en largeur téléphone, 15 pages ouvertes deux
fois. Corrigés : des prix saisis très vite étaient perdus ; une annonce « HS » paraissait rentable. Les liens de recherche
Leboncoin et eBay sont vérifiés dans leur forme, pas ouverts : l'application n'accède pas à ces sites.

## NON testé en conditions réelles
| Élément | Pourquoi | Niveau de preuve |
|---|---|---|
| eBay | Pas de clés, accès soumis à approbation | Réponses simulées d'après la documentation |
| Leboncoin par e-mail | Pas d'accès à une boîte | E-mails **fabriqués** : le format réel peut demander un ajustement |
| Envoi Telegram et e-mail | Pas de bot ni de compte | Envois simulés |
| Rédaction par Claude | Pas de clé | Aucune exécution |
| Sauvegarde GitHub | À configurer | Format du fichier YAML validé, aucune exécution |
| docker-compose | Docker absent du PC | Jamais lancé ; l'image Docker, elle, tourne sur Render |
| Rentabilité réelle | Aucune vente enregistrée | Aucune promesse possible |

Page Affaires (01/01/2027) : 34 produits interrogés avec de vraies annonces, 3 avec un bénéfice estimé, parcours « affaire,
prix vendus, décision » joué jusqu'à « En attente de validation » avec des prix de vente fictifs. Aucun achat réel. Les prix de
revente sans vente relevée sont des estimations et n'ont pas été comparés aux ventes eBay.
