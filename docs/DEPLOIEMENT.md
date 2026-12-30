# Déploiement : fonctionner PC éteint

> État au 29 décembre 2026 : les étapes 1 et 2 sont faites (code sur GitHub, projet Supabase « NLK Resell », tables installées). Les autres restent à
> faire : elles créent des comptes et des ressources à votre nom et attendent votre accord. L'image Docker est construite avec succès par GitHub, mais n'a pas encore été démarrée.

## Option A, gratuite : Supabase + Render

Principe : Render héberge l'application ; Supabase garde les données et réveille Render toutes les 5 minutes.

1. **GitHub** : le dépôt contient le code, jamais `.env`. S'il est public, tout le monde peut lire le code.
2. **Supabase** (projet créé, Francfort) : ouvrez le [projet](https://supabase.com/dashboard),
   *Database > Settings > Reset database password*, et conservez le mot de passe. Dans *Connect*, copiez l'adresse **Session pooler, port 5432**
   (pas « Transaction », port 6543 : le verrou du worker n'y fonctionne pas). Ajoutez `?sslmode=require` à la fin.
3. **Render** : *New > Blueprint*, choisissez le dépôt. Renseignez :
   - `DATABASE_URL` : l'adresse ci-dessus, **sans** mot de passe (`postgresql://postgres.REF@HOTE:5432/postgres?sslmode=require`)
   - `PGPASSWORD` : le mot de passe de la base
   - `PUBLIC_URL` : `https://votre-service.onrender.com`, sans barre finale
   - `MASTER_KEY` et `SETUP_TOKEN` : générés par Render. **Copiez `MASTER_KEY` dans un gestionnaire de mots de passe.**
   - `EBAY_VERIFICATION_TOKEN` : vide pour l'instant
4. Ouvrez l'adresse, créez votre compte avec `SETUP_TOKEN`. Les tables se créent toutes seules au démarrage.
5. **Réveil** : `deploy/supabase_cron.sql`, exécuté dans Supabase avec l'adresse du service. La requête de contrôle en bas
   du fichier doit montrer `status_code` = 200.
6. **Sauvegarde** :
   - *Dépôt public* : depuis votre PC, une fois par semaine, dans `backend`, avec dans `.env` la `DATABASE_URL` de Supabase et la
     `MASTER_KEY` de Render : `.venv\Scripts\python.exe -m nlk.cli backup C:\chemin\nlk.nlk`. Gardez le fichier hors du dépôt.
   - *Dépôt privé* : dans *Settings > Secrets and variables > Actions*, ajoutez les secrets `DATABASE_URL` et `MASTER_KEY`, lancez
     « Sauvegarde » à la main, puis créez la variable `SAUVEGARDE_ACTIVE` = `oui` pour la rendre quotidienne. Ce workflow
     refuse de tourner dans un dépôt public.

### Limites réelles du gratuit
- Render endort un service après 15 min sans trafic et met environ une minute à le réveiller. Le réveil régulier l'évite.
- 750 h gratuites par mois et par espace Render ; un service éveillé en permanence en consomme jusqu'à 744. **N'y mettez
  aucun autre service gratuit**, sinon tout est suspendu jusqu'au mois suivant.
- **Render gratuit bloque l'envoi d'e-mails (ports 25, 465, 587)** : utilisez Telegram. La lecture IMAP n'est pas concernée.
- Supabase gratuit : 500 Mo, mise en pause après environ une semaine de faible activité, pas de sauvegarde garantie.
- Aucun engagement de disponibilité. La page « État du système » affiche l'état mesuré, et `/api/health` répond 503 si le
  moteur est arrêté : vous pouvez y brancher un service de surveillance externe.

### Passer au payant (seulement avec votre accord)
Render « Starter », environ 7 $/mois : ne dort jamais et autorise l'e-mail (465/587). Vérifiez le tarif avant de souscrire.
Cette dépense est technique : enregistrez-la en « Dépense » si elle sort de votre caisse, ou ne la mêlez pas aux 100 €.

## Option B : votre propre serveur (VPS)
Avec Docker et un nom de domaine pointant vers le serveur, créez un `.env` à côté de `docker-compose.yml` :
`DOMAIN`, `POSTGRES_PASSWORD` (lettres et chiffres uniquement), `MASTER_KEY`, `TICK_TOKEN`, `SETUP_TOKEN`. Puis :

```sh
docker compose up -d --build
```

Base, API, worker séparé et HTTPS automatique redémarrent seuls après une panne.

## Restaurer après un sinistre
1. Base neuve (ou nouveau projet Supabase), même `MASTER_KEY`, **sans créer de compte**.
2. `python -m nlk.cli restore sauvegarde.nlk` avec `DATABASE_URL` pointant vers cette base.
3. Connectez-vous avec vos identifiants habituels.

## Que se passe-t-il en cas de panne ?
| Panne | Comportement |
|---|---|
| Une source ne répond plus | Les autres continuent ; essais espacés jusqu'à 8 fois ; une alerte de panne, une de rétablissement |
| Le worker meurt en pleine tâche | Tâche marquée « interrompue » et relancée au plus tard 5 min après |
| Telegram indisponible | Message conservé et réessayé ; visible dans l'application |
| Base indisponible | Nouvel essai toutes les 30 s |
| Quota quotidien atteint | La source s'arrête jusqu'au lendemain |
