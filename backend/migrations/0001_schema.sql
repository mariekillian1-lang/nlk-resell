-- NLK Resell AI - schéma initial.
-- Tout vit dans le schéma privé "nlk", jamais exposé par l'API de données Supabase :
-- seul le backend (connexion PostgreSQL directe) y accède.
create schema if not exists nlk;

create table nlk.users (
  id            bigint generated always as identity primary key,
  email         text not null unique check (email = lower(email)),
  password_hash text not null,
  role          text not null default 'lecteur' check (role in ('admin', 'lecteur')),
  created_at    timestamptz not null default now()
);

create table nlk.sessions (
  token_hash  bytea primary key,            -- SHA-256 du jeton : une fuite de la base ne donne aucune session
  user_id     bigint not null references nlk.users (id) on delete cascade,
  user_agent  text,
  created_at  timestamptz not null default now(),
  last_seen   timestamptz not null default now(),
  expires_at  timestamptz not null
);
create index sessions_user_idx on nlk.sessions (user_id);

create table nlk.login_attempts (
  id bigint generated always as identity primary key,
  bucket text not null,                     -- e-mail ou adresse IP
  at timestamptz not null default now()
);
create index login_attempts_idx on nlk.login_attempts (bucket, at);

-- Une seule ligne : les paramètres du compte.
create table nlk.settings (
  id                  smallint primary key default 1 check (id = 1),
  safety_reserve      numeric(12,2) not null default 20  check (safety_reserve >= 0),
  min_profit          numeric(12,2) not null default 10  check (min_profit >= 0),
  target_profit_min   numeric(12,2) not null default 20  check (target_profit_min >= 0),
  target_profit_max   numeric(12,2) not null default 50  check (target_profit_max >= target_profit_min),
  min_score           smallint      not null default 50  check (min_score between 0 and 100),
  min_confidence      text          not null default 'a_verifier'
                        check (min_confidence in ('a_verifier', 'fiable', 'tres_fiable')),
  social_rate_pct     numeric(5,2)  not null default 12.40 check (social_rate_pct between 0 and 60),
  fee_vat_pct         numeric(5,2)  not null default 20    check (fee_vat_pct between 0 and 30),
  packaging_cost      numeric(12,2) not null default 1     check (packaging_cost >= 0),
  ship_out_cost       numeric(12,2) not null default 6     check (ship_out_cost >= 0),
  ship_out_charged    numeric(12,2) not null default 6     check (ship_out_charged >= 0),
  unknown_ship_in     numeric(12,2) not null default 6     check (unknown_ship_in >= 0),
  max_alerts_per_hour smallint      not null default 10    check (max_alerts_per_hour between 1 and 100),
  notify_telegram     boolean       not null default true,
  notify_email        boolean       not null default true,
  vinted_pro          boolean       not null default false,
  updated_at          timestamptz   not null default now()
);
insert into nlk.settings default values;

-- Secrets chiffrés (Fernet/AES) avec MASTER_KEY, qui n'est jamais en base.
create table nlk.secrets (
  name       text primary key,
  ciphertext bytea not null,
  updated_at timestamptz not null default now()
);

create table nlk.categories (
  slug        text primary key,
  label       text not null,
  ebay_fee_pct numeric(5,2) not null,       -- commission eBay.fr pro HT (page d'aide 4122)
  counterfeit_risk boolean not null default false,
  enabled     boolean not null default true
);
insert into nlk.categories (slug, label, ebay_fee_pct, counterfeit_risk) values
  ('electronique',  'Électronique',         5,   false),
  ('telephones',    'Téléphones',           5,   false),
  ('informatique',  'Informatique',         5,   false),
  ('gaming',        'Gaming (consoles)',    5,   false),
  ('jeux-video',    'Jeux vidéo',           9,   false),
  ('accessoires',   'Accessoires tech',     7.5, true),
  ('vetements',     'Vêtements',            12,  true),
  ('chaussures',    'Chaussures',           12,  true),
  ('sneakers',      'Sneakers',             12,  true),
  ('sacs',          'Sacs',                 12,  true),
  ('mode',          'Mode',                 12,  true),
  ('maison',        'Maison',               9,   false),
  ('decoration',    'Décoration',           9,   false),
  ('bricolage',     'Bricolage',            9,   false),
  ('outillage',     'Outillage',            9,   false),
  ('automobile',    'Automobile (pièces)',  9,   false),
  ('collections',   'Collections',          9,   true),
  ('jouets',        'Jouets',               9,   false),
  ('figurines',     'Figurines',            9,   true),
  ('loisirs',       'Loisirs',              9,   false),
  ('sport',         'Sport',                9,   false),
  ('divers',        'Équipements divers',   9,   false);

-- Cote : le produit dont on connaît la valeur de revente.
create table nlk.refs (
  id         bigint generated always as identity primary key,
  label      text not null check (length(label) between 2 and 200),
  brand      text,
  model      text,
  category   text not null references nlk.categories (slug),
  include    text[] not null check (cardinality(include) > 0),  -- "ps5|playstation 5" = alternatives
  exclude    text[] not null default '{}',
  condition  text not null default 'tous' check (condition in ('neuf', 'occasion', 'tous')),
  archived   boolean not null default false,
  created_at timestamptz not null default now()
);
create index refs_category_idx on nlk.refs (category);

-- Chaque prix relevé, avec sa provenance. Aucune cote n'existe sans relevé.
create table nlk.ref_prices (
  id          bigint generated always as identity primary key,
  ref_id      bigint not null references nlk.refs (id) on delete cascade,
  kind        text not null check (kind in ('vendu', 'affiche')),
  price       numeric(12,2) not null check (price > 0),
  source      text not null check (length(source) between 2 and 200),
  observed_on date not null,
  days_to_sell integer check (days_to_sell >= 0),
  item_id     bigint,
  created_at  timestamptz not null default now()
);
create index ref_prices_ref_idx on nlk.ref_prices (ref_id, observed_on desc);

create table nlk.connectors (
  key            text primary key,
  enabled        boolean not null default true,
  daily_quota    integer not null default 1000 check (daily_quota > 0),
  min_interval_s integer not null default 900 check (min_interval_s >= 60),
  fail_streak    integer not null default 0,
  last_ok        timestamptz,
  last_error     text,
  last_error_at  timestamptz,
  outage_notified boolean not null default false
);
insert into nlk.connectors (key, daily_quota, min_interval_s) values
  ('ebay', 4500, 600), ('shopify', 1000, 1800), ('rss', 200, 900), ('email', 300, 600);

create table nlk.quota_usage (
  connector text not null references nlk.connectors (key) on delete cascade,
  day       date not null,
  used      integer not null default 0,
  primary key (connector, day)
);

-- Surveillance : ce que le moteur cherche, où, et à quelle fréquence.
create table nlk.watches (
  id           bigint generated always as identity primary key,
  label        text not null check (length(label) between 2 and 200),
  connector    text not null references nlk.connectors (key),
  query        text not null default '',
  params       jsonb not null default '{}',
  max_price    numeric(12,2) check (max_price > 0),
  interval_s   integer not null default 1800 check (interval_s >= 60),
  enabled      boolean not null default true,
  next_run     timestamptz not null default now(),
  leased_until timestamptz,
  last_run     timestamptz,
  created_at   timestamptz not null default now()
);
create index watches_due_idx on nlk.watches (next_run) where enabled;
create index watches_connector_idx on nlk.watches (connector);

create table nlk.runs (
  id          bigint generated always as identity primary key,
  job         text not null,
  watch_id    bigint references nlk.watches (id) on delete cascade,
  status      text not null default 'en_cours' check (status in ('en_cours', 'ok', 'erreur', 'interrompu')),
  started_at  timestamptz not null default now(),
  finished_at timestamptz,
  found       integer not null default 0,
  fresh       integer not null default 0,
  qualified   integer not null default 0,
  error       text
);
create index runs_started_idx on nlk.runs (started_at desc);
create index runs_watch_idx on nlk.runs (watch_id);

create table nlk.listings (
  id            bigint generated always as identity primary key,
  connector     text not null,
  external_id   text not null,
  watch_id      bigint references nlk.watches (id) on delete set null,
  title         text not null,
  url           text not null check (url ~* '^https?://'),
  image         text,
  price         numeric(12,2) not null check (price >= 0),
  shipping      numeric(12,2),                 -- null = inconnu
  currency      text not null default 'EUR',
  condition     text not null default 'inconnu' check (condition in ('neuf', 'occasion', 'inconnu')),
  condition_label text,
  brand         text,
  marketplace   text not null,
  seller        text,
  seller_score  numeric(5,2),                  -- % d'avis positifs, null = inconnu
  seller_reviews integer,
  competitors   integer,                       -- offres comparables vues dans la même recherche
  list_price    numeric(12,2),
  active        boolean not null default true,
  ends_at       timestamptz,
  first_seen    timestamptz not null default now(),
  last_seen     timestamptz not null default now(),
  verified_at   timestamptz not null default now(),
  unique (connector, external_id)
);
create index listings_last_seen_idx on nlk.listings (last_seen desc);
create index listings_watch_idx on nlk.listings (watch_id);

create table nlk.listing_prices (
  listing_id bigint not null references nlk.listings (id) on delete cascade,
  at         timestamptz not null default now(),
  price      numeric(12,2) not null,
  shipping   numeric(12,2),
  primary key (listing_id, at)
);

create table nlk.opportunities (
  id           bigint generated always as identity primary key,
  listing_id   bigint not null unique references nlk.listings (id) on delete cascade,
  ref_id       bigint references nlk.refs (id) on delete set null,
  status       text not null default 'detectee'
                 check (status in ('detectee', 'en_attente', 'refusee', 'acceptee', 'expiree')),
  qualified    boolean not null default false,
  resale       numeric(12,2),
  cost         numeric(12,2),
  fees         numeric(12,2),
  net          numeric(12,2),
  net_low      numeric(12,2),
  roi_pct      numeric(8,2),
  margin_pct   numeric(8,2),
  score        smallint not null default 0 check (score between 0 and 100),
  confidence   text not null check (confidence in ('tres_fiable', 'fiable', 'a_verifier', 'insuffisant')),
  analysis     jsonb not null,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  decided_at   timestamptz,
  decided_by   bigint references nlk.users (id) on delete set null,
  alerted_at   timestamptz
);
create index opportunities_rank_idx on nlk.opportunities (status, score desc);
create index opportunities_ref_idx on nlk.opportunities (ref_id);
create index opportunities_alert_idx on nlk.opportunities (created_at) where qualified and alerted_at is null;
create index opportunities_decided_by_idx on nlk.opportunities (decided_by);

-- Achats, stock et ventes : un même objet, du feu vert à la clôture.
create table nlk.items (
  id              bigint generated always as identity primary key,
  opportunity_id  bigint unique references nlk.opportunities (id) on delete set null,  -- anti double achat
  ref_id          bigint references nlk.refs (id) on delete set null,
  title           text not null check (length(title) between 2 and 300),
  category        text not null references nlk.categories (slug),
  source          text not null,
  source_url      text check (source_url ~* '^https?://'),
  status          text not null default 'achat_valide' check (status in (
                    'achat_valide', 'commande', 'en_livraison', 'recu', 'a_photographier', 'pret',
                    'en_vente', 'vendu', 'expedie', 'termine', 'annule')),
  committed       numeric(12,2) not null check (committed >= 0),   -- budget réservé tant que non commandé
  est_resale      numeric(12,2),
  est_net         numeric(12,2),
  paid_price      numeric(12,2) check (paid_price >= 0),
  paid_shipping   numeric(12,2) check (paid_shipping >= 0),
  other_costs     numeric(12,2) not null default 0 check (other_costs >= 0),
  purchased_on    date,
  tracking_in     text,
  received_state  text,
  notes           text,
  sale_platform   text,
  sale_url        text check (sale_url ~* '^https?://'),
  listed_on       date,
  sale_price      numeric(12,2) check (sale_price >= 0),
  sale_shipping   numeric(12,2) check (sale_shipping >= 0),   -- port payé par l'acheteur
  sale_fees       numeric(12,2) check (sale_fees >= 0),
  ship_out_paid   numeric(12,2) check (ship_out_paid >= 0),
  packaging_paid  numeric(12,2) check (packaging_paid >= 0),
  social_charges  numeric(12,2) check (social_charges >= 0),
  refund          numeric(12,2) not null default 0 check (refund >= 0),  -- remboursé après annulation
  sold_on         date,
  tracking_out    text,
  real_net        numeric(12,2),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
create index items_status_idx on nlk.items (status);
create index items_ref_idx on nlk.items (ref_id);
create index items_category_idx on nlk.items (category);
alter table nlk.ref_prices add constraint ref_prices_item_fk
  foreign key (item_id) references nlk.items (id) on delete set null;
create unique index ref_prices_item_idx on nlk.ref_prices (item_id) where item_id is not null;

create table nlk.item_events (
  id bigint generated always as identity primary key,
  item_id bigint not null references nlk.items (id) on delete cascade,
  at timestamptz not null default now(),
  from_status text,
  to_status text not null
);
create index item_events_item_idx on nlk.item_events (item_id, at);

create table nlk.item_photos (
  id bigint generated always as identity primary key,
  item_id bigint not null references nlk.items (id) on delete cascade,
  mime text not null check (mime in ('image/jpeg', 'image/png', 'image/webp')),
  data bytea not null check (octet_length(data) <= 2000000),
  created_at timestamptz not null default now()
);
create index item_photos_item_idx on nlk.item_photos (item_id);

create table nlk.drafts (
  item_id     bigint not null references nlk.items (id) on delete cascade,
  platform    text not null,
  title       text not null,
  description text not null,
  price       numeric(12,2),
  keywords    text[] not null default '{}',
  missing     text[] not null default '{}',
  engine      text not null,
  updated_at  timestamptz not null default now(),
  primary key (item_id, platform)
);

-- Livre de caisse : la seule source de vérité du capital. On n'y modifie jamais une ligne, on contre-passe.
create table nlk.ledger (
  id      bigint generated always as identity primary key,
  at      timestamptz not null default now(),
  kind    text not null check (kind in ('apport', 'retrait', 'achat', 'vente', 'frais_vente', 'charges', 'depense', 'correction')),
  amount  numeric(12,2) not null,           -- signé : + entre, - sort
  item_id bigint references nlk.items (id) on delete restrict,
  note    text
);
create index ledger_at_idx on nlk.ledger (at);
create index ledger_item_idx on nlk.ledger (item_id);
insert into nlk.ledger (kind, amount, note) values ('apport', 100, 'Capital initial');

create table nlk.notifications (
  id             bigint generated always as identity primary key,
  kind           text not null check (kind in ('opportunite', 'groupe', 'panne', 'retablissement', 'systeme')),
  title          text not null,
  body           text not null,
  opportunity_id bigint references nlk.opportunities (id) on delete cascade,
  created_at     timestamptz not null default now(),
  read_at        timestamptz
);
create index notifications_created_idx on nlk.notifications (created_at desc);
create index notifications_opp_idx on nlk.notifications (opportunity_id);

create table nlk.deliveries (
  notification_id bigint not null references nlk.notifications (id) on delete cascade,
  channel    text not null check (channel in ('telegram', 'email')),
  status     text not null default 'a_envoyer' check (status in ('a_envoyer', 'envoye', 'echec')),
  attempts   smallint not null default 0,
  next_try   timestamptz not null default now(),
  error      text,
  sent_at    timestamptz,
  primary key (notification_id, channel)
);
create index deliveries_todo_idx on nlk.deliveries (next_try) where status = 'a_envoyer';

create table nlk.heartbeats (
  service text primary key,
  at      timestamptz not null default now(),
  detail  jsonb not null default '{}'
);

create table nlk.audit (
  id      bigint generated always as identity primary key,
  at      timestamptz not null default now(),
  user_id bigint references nlk.users (id) on delete set null,
  action  text not null,
  target  text,
  detail  jsonb not null default '{}'
);
create index audit_at_idx on nlk.audit (at desc);
create index audit_user_idx on nlk.audit (user_id);

-- Le livre de caisse et le journal ne se réécrivent pas.
create function nlk.forbid_change() returns trigger language plpgsql set search_path = '' as $$
begin
  raise exception 'La table % est en ajout seul', tg_table_name;
end $$;
create trigger ledger_append_only before update or delete on nlk.ledger
  for each row execute function nlk.forbid_change();
create trigger audit_append_only before delete on nlk.audit
  for each row execute function nlk.forbid_change();

-- Défense en profondeur : RLS partout sans aucune politique, et aucun droit pour les rôles publics Supabase.
do $$
declare t record;
begin
  for t in select tablename from pg_tables where schemaname = 'nlk' loop
    execute format('alter table nlk.%I enable row level security', t.tablename);
  end loop;
  revoke all on schema nlk from public;
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on schema nlk from anon, authenticated;
    revoke all on all tables in schema nlk from anon, authenticated;
  end if;
end $$;
