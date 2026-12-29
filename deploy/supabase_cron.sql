-- À exécuter une fois dans Supabase > SQL Editor, après le premier déploiement (adresse à adapter).
-- Aucun secret : une simple visite réveille le service, dont le worker enchaîne alors un cycle toutes les 30 s.
create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;

select cron.schedule('nlk-reveil', '*/5 * * * *',
  $$select net.http_get(url := 'https://VOTRE-SERVICE.onrender.com/api/live', timeout_milliseconds := 120000)$$);

-- L'historique de pg_cron n'est jamais purgé tout seul.
select cron.schedule('nlk-menage-cron', '17 4 * * *',
  $$delete from cron.job_run_details where end_time < now() - interval '3 days'$$);

-- Contrôle : select created, status_code, error_msg from net._http_response order by created desc limit 5;
-- Arrêt : select cron.unschedule('nlk-reveil');
