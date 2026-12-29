# Installation sur votre PC (Windows)

Prérequis : [uv](https://docs.astral.sh/uv/) et Node.js 24 ou plus. Docker n'est pas nécessaire.
Sur le PC où l'application a été développée, tout est déjà installé : passez à « Lancer ».

## Première installation
Depuis le dossier du projet :

```powershell
cd backend; uv sync; .venv\Scripts\python.exe -m nlk.cli init; cd ..
```
```powershell
cd frontend; npm ci; npm run build; cd ..
```
```powershell
cd tools\postgres-local; npm ci; cd ..\..
```

`init` crée `backend/.env` avec des clés aléatoires. **Gardez une copie de `MASTER_KEY` dans un gestionnaire de mots de
passe** : sans elle, les clés API enregistrées et les sauvegardes sont illisibles.

## Lancer
Fenêtre 1, la base de données (à laisser ouverte) :

```powershell
cd "D:\claude full\resell\tools\postgres-local"; npm start
```

Fenêtre 2, l'application (surveillance incluse) :

```powershell
cd "D:\claude full\resell\backend"; .venv\Scripts\python.exe -m uvicorn nlk.main:app --port 8000
```

Ouvrez http://localhost:8000 et créez votre compte avec le `SETUP_TOKEN` écrit dans `backend/.env`.
Ce formulaire se ferme définitivement dès que le premier compte existe.

## Commandes utiles (dans `backend`)

| Commande | Effet |
|---|---|
| `python -m nlk.cli reset-password` | Nouveau mot de passe, ferme toutes les sessions |
| `python -m nlk.cli backup fichier.nlk` | Sauvegarde complète chiffrée |
| `python -m nlk.cli restore fichier.nlk` | Restauration dans une base **sans compte**, avec la même `MASTER_KEY` |
| `python -m nlk.cli tick` | Un cycle de surveillance immédiat |
| `python -m pytest -q` | Tests (base séparée `nlk_test`) |

Remplacez `python` par `.venv\Scripts\python.exe`.

Pour voir l'interface avec des données fictives, sur une base jetable : `backend\.venv\Scripts\python.exe tools\ui_test_server.py`,
puis http://localhost:8010 (identifiants en tête de la fonction `seed` du fichier).
