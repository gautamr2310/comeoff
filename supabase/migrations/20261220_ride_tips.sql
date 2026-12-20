-- Ride tips: riders can opt in to a weather nudge in the morning and at night.
alter table public.profiles add column if not exists ride_tips boolean;           -- null = never asked, true = on, false = off
grant update (ride_tips) on public.profiles to authenticated;

create table if not exists public.tip_log (
  day date not null,                 -- the morning the tip is about (IST)
  slot text not null check (slot in ('am','pm')),
  ride_id text, title text, body text,
  sent int not null default 0,
  created_at timestamptz not null default now(),
  primary key (day, slot)
);
alter table public.tip_log enable row level security;   -- no policies: only the server reads or writes it

insert into public.cron_keys (id, key) values ('tips', replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '')) on conflict (id) do nothing;

create or replace function public.tips_tick(p_slot text) returns void language plpgsql security definer set search_path to 'public' as $$
begin
  perform net.http_post(
    url := 'https://fttreqayejhsemphkqyj.supabase.co/functions/v1/ride-tips',
    body := jsonb_build_object('slot', p_slot, 'key', (select key from public.cron_keys where id = 'tips')),
    headers := '{"Content-Type": "application/json"}'::jsonb,
    timeout_milliseconds := 60000);
end $$;
revoke all on function public.tips_tick(text) from public, anon, authenticated;

-- Schedules (IST = UTC + 5:30): morning tip 8:00 am, night tip 8:00 pm.
-- select cron.schedule('ride-tips-am', '30 2 * * *', $$select public.tips_tick('am')$$);
-- select cron.schedule('ride-tips-pm', '30 14 * * *', $$select public.tips_tick('pm')$$);
