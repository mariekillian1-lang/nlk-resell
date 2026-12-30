# Rapport de test, 29 décembre 2026

## Résultat : 81 tests automatiques sur 81 réussis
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

## NON testé en conditions réelles
| Élément | Pourquoi | Niveau de preuve |
|---|---|---|
| eBay | Pas de clés, accès soumis à approbation | Réponses simulées d'après la documentation |
| Leboncoin par e-mail | Pas d'accès à une boîte | E-mails **fabriqués** : le format réel peut demander un ajustement |
| Envoi Telegram et e-mail | Pas de bot ni de compte | Envois simulés |
| Rédaction par Claude | Pas de clé | Aucune exécution |
| Base Supabase | Projet créé, tables identiques à la base locale (empreintes comparées) | L'application ne s'y est pas encore connectée |
| Render, réveil pg_cron, sauvegarde GitHub | À configurer | Formats des fichiers YAML validés, aucune exécution |
| Image Docker et docker-compose | Docker absent du PC | Image construite avec succès par GitHub ; jamais démarrée. docker-compose jamais lancé |
| Rentabilité réelle | Aucune cote ni vente enregistrée | Aucune promesse possible |
