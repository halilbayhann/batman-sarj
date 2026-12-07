-- =====================================================================
-- Batman Şarj · günde 3 kez tam saatinde güncelleme (pg_cron)
-- Supabase → SQL Editor'e yapıştırıp "Run" de. Yeniden çalıştırmak güvenlidir:
-- aynı adlı eski zamanlama önce kaldırılır, sonra yenisi kurulur.
-- GitHub'ın kendi zamanlayıcısı saat başlarında işi geciktirip atlayabildiği için bu, asıl tetikleyicidir;
-- GitHub'ınki (:07 ve :37) yedek kalır. Fonksiyon veri yeniyse yeniden başlatmaz, çift çalışma olmaz.
-- Saatler UTC: 4, 10, 16 = Türkiye 07:00, 13:00, 19:00.
-- =====================================================================

create extension if not exists pg_cron with schema pg_catalog;
create extension if not exists pg_net with schema extensions;

select cron.unschedule(jobid) from cron.job where jobname = 'batman-sarj-guncelle';

select cron.schedule(
  'batman-sarj-guncelle',
  '0 4,10,16 * * *',
  $$
  select net.http_post(
    url := 'https://oacwdyndmxbxpfqaqfqq.supabase.co/functions/v1/batman-guncelle',
    headers := jsonb_build_object('Content-Type', 'application/json'),
    body := '{}'::jsonb,
    timeout_milliseconds := 30000
  ) as request_id;
  $$
);

-- Denetim (isteğe bağlı):
--   select * from cron.job_run_details where jobid = (select jobid from cron.job where jobname = 'batman-sarj-guncelle') order by start_time desc limit 5;
--   select id, status_code, content from net._http_response order by created desc limit 5;
-- Kaldırmak için:
--   select cron.unschedule(jobid) from cron.job where jobname = 'batman-sarj-guncelle';
