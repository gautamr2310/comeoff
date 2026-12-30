-- Sign-up funnel: the visit counter now also records the steps between opening the app and signing in,
-- so the admin page can show where visitors stop. Still a random device ID only: no name, number, location or account ID.
--   open    app opened                      browse  left the first screen to look at rides
--   plan    a ride plan opened              nav     tapped Navigate
--   save    tapped Save ride                remind  turned ride reminders on
--   gear    opened the free gear card       wall    the sign-in sheet was shown (ride_id holds why)
--   try     asked for a code or a Google/email sign-in (ride_id holds the method)
--   signin  finished signing in
alter table public.app_events drop constraint if exists app_events_kind_check;
alter table public.app_events add constraint app_events_kind_check
  check (kind in ('open','browse','plan','nav','save','remind','gear','wall','try','signin'));
create index if not exists app_events_kind_idx on public.app_events (kind, at);

create or replace function public.log_event(p_kind text, p_ride text, p_device text, p_platform text, p_src text)
returns void language plpgsql security definer set search_path = public as $$
declare v_ride text := null;
begin
  if p_kind is null or p_kind not in ('open','browse','plan','nav','save','remind','gear','wall','try','signin') then return; end if;
  if p_device is null or p_device !~ '^[A-Za-z0-9-]{12,64}$' then return; end if;
  if public.is_app_admin() then return; end if;                      -- the owner's own use is not counted
  if (select count(*) from public.app_events where device = p_device and at > now() - interval '1 day') >= 200 then return; end if;
  if p_kind in ('plan','nav','save','remind') then
    select id into v_ride from public.rides where id = p_ride;
    if v_ride is null then v_ride := 'custom'; end if;               -- a rider's own place is never stored
  elsif p_kind = 'wall' then
    v_ride := case when p_ride in ('navigate','save','remind','group','gear','account') then p_ride else 'other' end;
  elsif p_kind = 'try' then
    v_ride := case when p_ride in ('phone','google','email') then p_ride else null end;
  end if;
  insert into public.app_events (kind, ride_id, device, signed_in, platform, src)
  values (p_kind, v_ride, p_device, auth.uid() is not null,
          case when p_platform in ('web','installed','android','ios') then p_platform else 'web' end,
          nullif(left(regexp_replace(coalesce(p_src,''), '[^A-Za-z0-9._-]', '', 'g'), 40), ''));
end $$;
revoke all on function public.log_event(text, text, text, text, text) from public;
grant execute on function public.log_event(text, text, text, text, text) to anon, authenticated;

create or replace function public.admin_usage() returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare tz constant text := 'Asia/Kolkata'; d0 date := (now() at time zone tz)::date; res jsonb;
begin
  perform public.admin_guard();
  with ev as (select *, (at at time zone tz)::date d from public.app_events where at > now() - interval '31 days'),
  days as (select generate_series(d0 - 13, d0, interval '1 day')::date d)
  select jsonb_build_object(
    'today',     (select count(distinct device) from ev where d = d0),
    'week',      (select count(distinct device) from ev where d > d0 - 7),
    'month',     (select count(distinct device) from ev where d > d0 - 30),
    'returning', (select count(*) from (select device from ev where d > d0 - 7 group by device having count(distinct d) > 1) x),
    'signed_week', (select count(distinct device) from ev where d > d0 - 7 and signed_in),
    'plans_week',  (select count(*) from ev where d > d0 - 7 and kind = 'plan'),
    'planners_week', (select count(distinct device) from ev where d > d0 - 7 and kind = 'plan'),
    'by_day', (select jsonb_agg(jsonb_build_object('d', days.d, 'n', (select count(distinct device) from ev where ev.d = days.d),
                 'plans', (select count(*) from ev where ev.d = days.d and kind = 'plan')) order by days.d) from days),
    'rides', coalesce((select jsonb_agg(x) from (select e.ride_id id, coalesce(r.name, 'A place the rider searched for') name, count(*) n, count(distinct e.device) riders
                 from ev e left join public.rides r on r.id = e.ride_id where e.kind = 'plan' and e.d > d0 - 30 group by 1, 2 order by n desc, 2 limit 15) x), '[]'::jsonb),
    'sources', coalesce((select jsonb_agg(x) from (select coalesce(src, 'Direct or unknown') src, count(distinct device) n
                 from ev where kind = 'open' and d > d0 - 30 group by 1 order by n desc limit 10) x), '[]'::jsonb),
    'platforms', coalesce((select jsonb_object_agg(platform, n) from (select platform, count(distinct device) n from ev where d > d0 - 30 group by 1) x), '{}'::jsonb),
    -- the funnel: visitors (one phone or browser each) who reached each step in the last 7 days, overall and by where they came from
    'funnel', coalesce((select jsonb_object_agg(kind, n) from (select kind, count(distinct device) n from ev where d > d0 - 7 group by 1) x), '{}'::jsonb),
    'funnel_src', coalesce((select jsonb_agg(x) from (select coalesce(src, 'Direct or unknown') src,
                   count(distinct device) filter (where kind = 'open') opened, count(distinct device) filter (where kind = 'plan') planned,
                   count(distinct device) filter (where kind = 'wall') asked, count(distinct device) filter (where kind = 'try') tried,
                   count(distinct device) filter (where kind = 'signin') signed
                 from ev where d > d0 - 7 group by 1 order by 2 desc limit 8) x), '[]'::jsonb),
    'walls', coalesce((select jsonb_object_agg(ride_id, n) from (select ride_id, count(distinct device) n from ev where kind = 'wall' and d > d0 - 7 group by 1) x), '{}'::jsonb),
    'since', (select min(at) from public.app_events)
  ) into res;
  return res;
end $$;
revoke all on function public.admin_usage() from public, anon;
grant execute on function public.admin_usage() to authenticated;
