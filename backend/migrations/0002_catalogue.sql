-- Lien entre un objet suivi et la liste de produits phares (nlk/catalog.py). Vide : objet ajouté à la main.
alter table nlk.refs add column catalog text;
create unique index refs_catalog_idx on nlk.refs (catalog) where catalog is not null and not archived;
