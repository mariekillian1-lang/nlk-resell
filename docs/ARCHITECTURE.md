# Architecture

```
Navigateur ─ Next.js (statique) ─┐
Telegram / e-mail  <── worker ───┼─ FastAPI ─ PostgreSQL, schéma privé « nlk »
pg_cron ──> GET /api/live ───────┘        └─ connecteurs : eBay, Shopify, RSS, e-mail
```

| Module (`backend/nlk`) | Rôle |
|---|---|
| `connectors/` | Un fichier par source : `search` et `check`. Une panne reste isolée |
| `engine.py` | Quotas, enregistrement des annonces, rapprochement avec les cotes, revérification |
| `catalog.py` | Produits phares et leurs volumes de vente officiels |
| `deals.py` | Affaires : catalogue mondial Shopify lu à la demande, en mémoire moins de 10 minutes, jamais en base |
| `scoring.py`, `finance.py`, `matching.py` | Calcul pur, sans base ni réseau |
| `approvals.py`, `budget.py` | Acceptation d'un achat, sous verrou |
| `stock.py`, `drafts.py` | Cycle de l'objet, livre de caisse, textes d'annonces |
| `notify.py`, `worker.py` | Alertes groupées, cycle toutes les 30 s |
| `backup.py`, `security.py` | Sauvegarde chiffrée, mots de passe, sessions, chiffrement |

## Règles qui protègent votre argent
- **Disponible = caisse − réserve − achats validés non payés**, recalculé sous verrou au moment d'accepter.
- Accepter une annonce la revérifie à la source. Prix changé ou annonce disparue : refus. Source non vérifiable
  (RSS, e-mail, saisie) : vous devez confirmer l'avoir contrôlée vous-même.
- Une opportunité ne peut produire qu'un seul achat : contrainte unique en base.
- Livre de caisse en ajout seul : même le code ne peut ni modifier ni supprimer une ligne.

## Valeur de revente
Médiane de **vos** ventes relevées sur 180 jours ; scénario prudent au quart inférieur. Les prix affichés (non vendus) ne
comptent pas. Moins de 2 ventes : « Données insuffisantes », aucune alerte.

| Niveau | Conditions |
|---|---|
| Très fiable | 8 ventes ou plus, dernière < 30 j, écart ≤ 20 %, état, port et vendeur connus |
| Fiable | 4 ventes ou plus, dernière < 60 j, écart ≤ 35 %, état connu |
| À vérifier | 2 ventes ou plus, ou source non structurée (RSS, e-mail) |
| Insuffisant | Le reste, ou prix trop dispersés |

Bénéfice net = revente + port payé par l'acheteur − achat − port d'achat − commission et ses taxes − envoi − emballage −
cotisations. Port d'achat inconnu : compté 6 €, jamais gratuit, et signalé comme hypothèse.

## Sécurité
Argon2, cookie `HttpOnly` `SameSite=Strict`, en-tête anti-CSRF, limitation des essais de connexion, clés chiffrées en
écriture seule, politique CSP, protection contre les adresses internes (SSRF), RLS sans aucune politique sur toutes les
tables. Seul le rôle administrateur valide un achat ou modifie les paramètres. Aucune donnée bancaire n'a de champ prévu.
