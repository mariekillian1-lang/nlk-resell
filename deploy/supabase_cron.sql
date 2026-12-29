-- À exécuter une fois dans Supabase > SQL Editor, après le premier déploiement.
-- Remplacez les deux valeurs. Elles sont rangées dans Vault (chiffrées), pas dans la tâche.
create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;

select vault.create_secret('https://VOTRE-SERVICE.onrender.com', 'nlk_url');
select vault.create_secret('VOTRE_TICK_TOKEN', 'nlk_tick_token');

-- Toutes les 5 minutes : réveille le service s'il dort, puis il enchaîne seul un cycle toutes les 30 s.
select cron.schedule('nlk-reveil', '*/5 * * * *', $$
  select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name = 'nlk_url') || '/api/tick',
    headers := jsonb_build_object('Content-Type', 'application/json', 'Authorization',
      'Bearer ' || (select decrypted_secret from vault.decrypted_secrets where name = 'nlk_tick_token')),
    timeout_milliseconds := 120000)
$$);

-- L'historique de pg_cron n'est jamais purgé tout seul.
select cron.schedule('nlk-menage-cron', '17 4 * * *',
  $$delete from cron.job_run_details where end_time < now() - interval '3 days'$$);

-- Contrôle, quelques minutes plus tard : status_code doit valoir 200.
-- select created, status_code, error_msg from net._http_response order by created desc limit 5;
-- Arrêt : select cron.unschedule('nlk-reveil');
