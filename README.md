# NLK Resell AI

Trouve des produits à acheter et revendre avec bénéfice, calcule tous les frais, et vous laisse décider de chaque achat.
**L'application ne paie jamais rien** : « ACCEPTER » réserve le budget et ouvre la page du vendeur, vous payez vous-même.

| Document | Contenu |
|---|---|
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | Lancer l'application sur votre PC |
| [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md) | La faire tourner PC éteint, sauvegardes, pannes |
| [docs/CLES_API.md](docs/CLES_API.md) | Clés et autorisations à obtenir, prix, alternatives gratuites |
| [docs/LETTRE_EBAY.md](docs/LETTRE_EBAY.md) | Demande d'accord écrit à eBay |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Fonctionnement interne, règles de calcul |
| [docs/RAPPORT_DE_TEST.md](docs/RAPPORT_DE_TEST.md) | Ce qui est testé, et ce qui ne l'est pas |

## Bien démarrer
1. **Cotes** : créez une cote par produit visé et saisissez 4 à 8 prix de vente *réellement constatés*. Sans cote, aucune
   opportunité : l'application n'invente jamais une valeur de revente.
2. **Radar** : ajoutez des surveillances (Dealabs, boutiques Shopify, puis eBay et Leboncoin une fois configurés).
3. **Validation** : chaque proposition attend votre décision.
4. **Achats, Stock, Annonces, Ventes** : suivez l'objet. Chaque vente enregistrée alimente automatiquement sa cote.
