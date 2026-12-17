-- Optional ride reminders (solo and group): a rider turns them on for a ride; each one is pushed to that rider's phones at its time.
-- Delivery: a once-a-minute job calls the ride-push function ("tick"), which claims due reminders and sends them.

create extension if not exists pg_cron;
create extension if not exists pg_net;

create table if not exists public.ride_reminders (
  id bigserial primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  ref text not null check (ref ~ '^(solo|group):[A-Za-z0-9_-]{1,60}$'),
  kind text not null check (kind in ('night', 'wake', 'leave', 'roll', 'home')),
  fire_at timestamptz not null,
  title text not null check (char_length(title) between 1 and 120),
  body text not null default '' check (char_length(body) <= 240),
  url text not null default '/' check (url ~ '^/[A-Za-z0-9_?=&./%-]{0,199}$'),
  ride_start timestamptz,
  sent_at timestamptz,
  created_at timestamptz not null default now(),
  unique (user_id, ref, kind)
);
create index if not exists ride_reminders_due on public.ride_reminders (fire_at) where sent_at is null;
alter table public.ride_reminders enable row level security;
drop policy if exists "own reminders" on public.ride_reminders;
create policy "own reminders" on public.ride_reminders for select to authenticated using (user_id = auth.uid());
revoke all on public.ride_reminders from anon, authenticated;
grant select on public.ride_reminders to authenticated;

-- Replace a rider's reminders for one ride (pass an empty list to turn them off).
create or replace function public.set_reminders(p_ref text, p_items jsonb)
returns int language plpgsql security definer set search_path = public as $$
declare me uuid := auth.uid(); it jsonb; n int := 0; g_id uuid; g_start timestamptz; g_owner uuid; t timestamptz; k text;
begin
  if me is null then raise exception 'Sign in first.' using errcode = '28000'; end if;
  if p_ref is null or p_ref !~ '^(solo|group):[A-Za-z0-9_-]{1,60}$' then raise exception 'bad ride' using errcode = '22023'; end if;
  if p_items is null or jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) > 6 then raise exception 'bad reminders' using errcode = '22023'; end if;
  if p_ref like 'group:%' and jsonb_array_length(p_items) > 0 then
    select r.id, r.starts_at, r.owner into g_id, g_start, g_owner from public.group_rides r where r.id::text = substr(p_ref, 7);
    if g_id is null then raise exception 'Ride not found.' using errcode = '22023'; end if;
    if g_owner <> me and not exists (select 1 from public.group_ride_members m where m.ride_id = g_id and m.user_id = me and m.status in ('going', 'maybe')) then
      raise exception 'Say you''re going first.' using errcode = '42501'; end if;
  end if;
  delete from public.ride_reminders where user_id = me and ref = p_ref and sent_at is null;
  for it in select * from jsonb_array_elements(p_items) loop
    k := it->>'kind'; t := (it->>'at')::timestamptz;
    if k not in ('night', 'wake', 'leave', 'roll', 'home') then raise exception 'bad reminder kind' using errcode = '22023'; end if;
    if t < now() - interval '1 minute' then continue; end if;
    if t > now() + interval '15 days' then raise exception 'Reminders can be set up to 15 days ahead.' using errcode = '22023'; end if;
    insert into public.ride_reminders (user_id, ref, kind, fire_at, title, body, url, ride_start)
    values (me, p_ref, k, t, left(coalesce(it->>'title', 'ComeOff'), 120), left(coalesce(it->>'body', ''), 240), coalesce(nullif(it->>'url', ''), '/'),
            g_start)
    on conflict (user_id, ref, kind) do update set fire_at = excluded.fire_at, title = excluded.title, body = excluded.body, url = excluded.url,
      ride_start = excluded.ride_start, sent_at = null, created_at = now();
    n := n + 1;
  end loop;
  return n;
end $$;
revoke all on function public.set_reminders(text, jsonb) from public, anon;
grant execute on function public.set_reminders(text, jsonb) to authenticated;

-- For the push function only: take the reminders that are due now (each is claimed once).
-- Group reminders whose ride was moved or deleted are dropped instead of sent.
create or replace function public.claim_due_reminders()
returns table (id bigint, user_id uuid, kind text, title text, body text, url text)
language plpgsql security definer set search_path = public as $$
begin
  -- missed by more than 30 minutes (delivery was down): too late to be useful, drop
  update public.ride_reminders r set sent_at = now() where r.sent_at is null and r.fire_at < now() - interval '30 minutes';
  update public.ride_reminders r set sent_at = now()
   where r.sent_at is null and r.fire_at <= now() and r.ref like 'group:%'
     and not exists (select 1 from public.group_rides g where g.id::text = substr(r.ref, 7) and g.starts_at = r.ride_start);
  return query
  update public.ride_reminders r set sent_at = now()
   where r.id in (select q.id from public.ride_reminders q where q.sent_at is null and q.fire_at <= now() order by q.fire_at limit 500 for update skip locked)
  returning r.id, r.user_id, r.kind,
    r.title, r.body, r.url;
end $$;
revoke all on function public.claim_due_reminders() from public, anon, authenticated;
grant execute on function public.claim_due_reminders() to service_role;

-- Reminders more than 3 days old are no longer useful.
create or replace function public.prune_reminders() returns void language sql security definer set search_path = public as $$
  delete from public.ride_reminders where fire_at < now() - interval '3 days';
$$;
revoke all on function public.prune_reminders() from public, anon, authenticated;

-- The key the once-a-minute job sends to the push function (only the service role can read it).
create table if not exists public.cron_keys (id text primary key, key text not null);
alter table public.cron_keys enable row level security;
revoke all on public.cron_keys from anon, authenticated;
insert into public.cron_keys (id, key) values ('reminders', encode(extensions.gen_random_bytes(24), 'hex')) on conflict (id) do nothing;

create or replace function public.reminders_tick() returns void language plpgsql security definer set search_path = public as $$
begin
  if exists (select 1 from public.ride_reminders where sent_at is null and fire_at <= now()) then
    perform net.http_post(
      url := 'https://fttreqayejhsemphkqyj.supabase.co/functions/v1/ride-push',
      body := jsonb_build_object('a', 'tick', 'key', (select key from public.cron_keys where id = 'reminders')),
      headers := '{"Content-Type": "application/json"}'::jsonb,
      timeout_milliseconds := 20000);
  end if;
  if extract(minute from now())::int = 7 and extract(hour from now())::int = 3 then perform public.prune_reminders(); end if;
end $$;
revoke all on function public.reminders_tick() from public, anon, authenticated;

select cron.unschedule('ride-reminders') where exists (select 1 from cron.job where jobname = 'ride-reminders');
select cron.schedule('ride-reminders', '* * * * *', 'select public.reminders_tick()');
