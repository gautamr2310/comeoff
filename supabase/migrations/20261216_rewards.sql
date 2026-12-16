-- Ride rewards: check-ins, ride results with server-side verification, titles, XP, ranks, gear progress and claiming.

create or replace function public.geo_m(a_lat float8, a_lon float8, b_lat float8, b_lon float8) returns float8
language sql immutable as
$$ select 2 * 6371000 * asin(sqrt(power(sin(radians(b_lat - a_lat) / 2), 2)
     + cos(radians(a_lat)) * cos(radians(b_lat)) * power(sin(radians(b_lon - a_lon) / 2), 2))) $$;

create table if not exists public.ride_checkins (
  ride_id uuid not null references public.group_rides(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  kind text not null check (kind in ('start','dest')),
  lat float8 not null, lon float8 not null, acc float8, dist_m int,
  at timestamptz not null default now(),
  primary key (ride_id, user_id, kind)
);

create table if not exists public.ride_results (
  id uuid primary key default gen_random_uuid(),
  ride_id uuid references public.group_rides(id) on delete set null,
  user_id uuid not null references auth.users(id) on delete cascade,
  title text, dest jsonb,
  status text not null default 'solo' check (status in ('verified','solo')),
  started_at timestamptz, finished_at timestamptz,
  km numeric(8,1) not null default 0,
  track_km numeric(8,1) not null default 0, track_points int not null default 0, jumps int not null default 0,
  finishers int not null default 0,
  checks jsonb not null default '{}'::jsonb,
  titles text[] not null default '{}',
  headline text,
  xp int not null default 0,
  updated_at timestamptz not null default now(),
  unique (ride_id, user_id)
);
alter table public.gear_claims add column if not exists snapshot jsonb;

alter table public.ride_checkins enable row level security;
alter table public.ride_results enable row level security;
drop policy if exists ride_checkins_own on public.ride_checkins;
create policy ride_checkins_own on public.ride_checkins for select to authenticated using (user_id = auth.uid());
drop policy if exists ride_results_own on public.ride_results;
create policy ride_results_own on public.ride_results for select to authenticated using (user_id = auth.uid());
-- claims now go through claim_gear(), which checks the rider has really unlocked the item
drop policy if exists gear_claims_own_insert on public.gear_claims;

create or replace function public.on_ride(p_ride uuid, p_user uuid) returns boolean
language sql stable security definer set search_path = public as
$$ select exists (select 1 from public.group_rides g where g.id = p_ride and g.owner = p_user)
       or exists (select 1 from public.group_ride_members m where m.ride_id = p_ride and m.user_id = p_user and m.status in ('going','maybe')) $$;

-- Recompute every result on a ride from the stored check-ins and trail numbers.
create or replace function public.eval_ride(p_ride uuid) returns void
language plpgsql security definer set search_path = public as
$$
declare
  g public.group_rides; r public.ride_results; s public.ride_checkins; d public.ride_checkins;
  tz text := 'Asia/Kolkata';
  plan_km float8; rt_km float8; v_km float8; fin int; buddies int;
  t_ok boolean; cov_ok boolean; sane boolean; ver boolean; full_house boolean;
  v_tl text[]; v_xp int; earlier int; started timestamptz; dest_id text; v_hl text;
begin
  select * into g from public.group_rides where id = p_ride;
  if not found then return; end if;
  plan_km := nullif(g.plan->>'km','')::float8;
  rt_km := case when plan_km is not null then plan_km * 2 end;
  dest_id := coalesce(g.dest->>'id', g.dest->>'name');
  select count(distinct user_id) into fin from public.ride_checkins where ride_id = p_ride and kind = 'dest';
  full_house := fin >= 2
    and exists (select 1 from public.ride_checkins c where c.ride_id = p_ride and c.kind = 'dest' and c.user_id = g.owner)
    and not exists (select 1 from public.group_ride_members m where m.ride_id = p_ride and m.status = 'going'
                    and not exists (select 1 from public.ride_checkins c where c.ride_id = p_ride and c.kind = 'dest' and c.user_id = m.user_id));
  for r in select * from public.ride_results where ride_id = p_ride loop
    select * into s from public.ride_checkins where ride_id = p_ride and user_id = r.user_id and kind = 'start';
    select * into d from public.ride_checkins where ride_id = p_ride and user_id = r.user_id and kind = 'dest';
    buddies := 0;
    if d.user_id is not null then
      select count(distinct c.user_id) into buddies from public.ride_checkins c
       where c.ride_id = p_ride and c.kind = 'dest' and c.user_id <> r.user_id and abs(extract(epoch from (c.at - d.at))) <= 1800;
    end if;
    -- timing: no faster than 90 km/h in a straight line between the two check-ins
    t_ok := s.user_id is not null and d.user_id is not null
            and extract(epoch from (d.at - s.at)) >= public.geo_m(s.lat, s.lon, d.lat, d.lon) / 25.0;
    -- the live map's trail, where it ran long enough, covers at least 60% of the way there
    cov_ok := r.track_points < 10 or plan_km is null or r.track_km >= 0.6 * plan_km;
    sane := t_ok and r.jumps = 0 and cov_ok;
    ver := s.user_id is not null and d.user_id is not null and buddies >= 1 and sane;
    if d.user_id is not null and rt_km is not null then v_km := greatest(rt_km, least(r.track_km, rt_km * 1.5));
    elsif d.user_id is not null then v_km := greatest(r.track_km, 2 * 1.3 * public.geo_m(coalesce(s.lat, d.lat), coalesce(s.lon, d.lon), d.lat, d.lon) / 1000);
    else v_km := r.track_km; end if;
    started := coalesce(s.at, g.starts_at);
    v_tl := '{}'; v_xp := round(v_km);
    if r.user_id = g.owner and fin >= 5 then v_tl := array_append(v_tl, 'Pack Leader'); v_xp := v_xp + 80; end if;
    if v_km >= 200 then v_tl := array_append(v_tl, 'Double Century'); v_xp := v_xp + 50;
    elsif v_km >= 100 then v_tl := array_append(v_tl, 'Century'); v_xp := v_xp + 25; end if;
    if s.user_id is not null and extract(hour from (s.at at time zone tz)) between 3 and 5 then v_tl := array_append(v_tl, 'Dawn Patrol'); v_xp := v_xp + 60; end if;
    if extract(hour from (coalesce(d.at, r.finished_at) at time zone tz)) >= 21 or extract(hour from (coalesce(d.at, r.finished_at) at time zone tz)) < 3 then v_tl := array_append(v_tl, 'Night Owl'); v_xp := v_xp + 40; end if;
    if full_house and d.user_id is not null then v_tl := array_append(v_tl, 'Full House'); v_xp := v_xp + 40; end if;
    if d.user_id is not null then
      select count(*) into earlier from public.ride_results x
       where x.user_id = r.user_id and x.id <> r.id and coalesce(x.dest->>'id', x.dest->>'name') = dest_id
         and (x.checks->'dest'->>'ok')::boolean and x.started_at < started;
      if earlier = 0 then v_tl := array_append(v_tl, 'First Ascent'); v_xp := v_xp + 30;
      elsif earlier >= 4 then v_tl := array_append(v_tl, 'Regular'); v_xp := v_xp + 30; end if;
    end if;
    v_hl := coalesce(g.dest->>'name', 'Ride') || ' ' || coalesce(v_tl[1], 'Ride');
    update public.ride_results set
      title = g.title, dest = g.dest, status = case when ver then 'verified' else 'solo' end,
      started_at = started, km = round(v_km::numeric, 1), finishers = fin, titles = v_tl, headline = v_hl, xp = v_xp,
      checks = jsonb_build_object(
        'start', jsonb_build_object('ok', s.user_id is not null, 'at', s.at),
        'dest', jsonb_build_object('ok', d.user_id is not null, 'at', d.at),
        'buddy', jsonb_build_object('ok', buddies >= 1, 'n', buddies),
        'sanity', jsonb_build_object('ok', sane, 'timing', t_ok, 'jumps', r.jumps, 'track_km', r.track_km, 'planned_km', plan_km, 'coverage', cov_ok)),
      updated_at = now()
    where id = r.id;
  end loop;
end $$;

-- Called by the app with each GPS fix that looks like a check-in. The server decides.
create or replace function public.ride_checkin(p_ride uuid, p_lat float8, p_lon float8, p_acc float8 default null) returns json
language plpgsql security definer set search_path = public as
$$
declare g public.group_rides; me uuid := auth.uid(); d_dest float8; d_meet float8; plan_km float8;
  got_start boolean; got_dest boolean; v_new text;
begin
  if me is null then raise exception 'Sign in first'; end if;
  select * into g from public.group_rides where id = p_ride;
  if not found then raise exception 'Ride not found'; end if;
  if not public.on_ride(p_ride, me) then raise exception 'You are not on this ride'; end if;
  if p_lat is null or p_lon is null or abs(p_lat) > 90 or abs(p_lon) > 180 then raise exception 'Bad position'; end if;
  got_start := exists (select 1 from public.ride_checkins where ride_id = p_ride and user_id = me and kind = 'start');
  got_dest := exists (select 1 from public.ride_checkins where ride_id = p_ride and user_id = me and kind = 'dest');
  if coalesce(p_acc, 0) > 300 or now() < g.starts_at - interval '45 minutes' or now() > g.starts_at + interval '72 hours' then
    return json_build_object('start', got_start, 'dest', got_dest, 'new', null);
  end if;
  d_dest := public.geo_m(p_lat, p_lon, (g.dest->>'lat')::float8, (g.dest->>'lon')::float8);
  plan_km := nullif(g.plan->>'km','')::float8;
  if not got_start and now() <= g.starts_at + interval '3 hours' then
    if g.meet ? 'lat' then
      d_meet := public.geo_m(p_lat, p_lon, (g.meet->>'lat')::float8, (g.meet->>'lon')::float8);
      if d_meet <= 1000 then
        insert into public.ride_checkins (ride_id, user_id, kind, lat, lon, acc, dist_m) values (p_ride, me, 'start', p_lat, p_lon, p_acc, round(d_meet)) on conflict do nothing;
        got_start := true; v_new := 'start';
      end if;
    elsif d_dest >= greatest(5000, coalesce(plan_km, 20) * 500) then
      -- no meet point set: starting well away from the destination counts
      insert into public.ride_checkins (ride_id, user_id, kind, lat, lon, acc, dist_m) values (p_ride, me, 'start', p_lat, p_lon, p_acc, round(d_dest)) on conflict do nothing;
      got_start := true; v_new := 'start';
    end if;
  end if;
  if got_start and not got_dest and d_dest <= 500 then
    insert into public.ride_checkins (ride_id, user_id, kind, lat, lon, acc, dist_m) values (p_ride, me, 'dest', p_lat, p_lon, p_acc, round(d_dest)) on conflict do nothing;
    got_dest := true; v_new := 'dest';
    perform public.eval_ride(p_ride);
  end if;
  return json_build_object('start', got_start, 'dest', got_dest, 'new', v_new);
end $$;

-- Called when a rider leaves or ends the live ride. p_track: [[lat, lon, epoch_ms], ...] since the last call.
create or replace function public.finish_ride(p_ride uuid, p_track jsonb default '[]'::jsonb, p_finished timestamptz default null) returns json
language plpgsql security definer set search_path = public as
$$
declare me uuid := auth.uid(); t_km float8; t_n int; t_j int; out json;
begin
  if me is null then raise exception 'Sign in first'; end if;
  if not public.on_ride(p_ride, me) and not exists (select 1 from public.ride_checkins where ride_id = p_ride and user_id = me) then
    raise exception 'You are not on this ride'; end if;
  with pts as (
    select (e->>0)::float8 lat, (e->>1)::float8 lon, (e->>2)::float8 t, i
      from jsonb_array_elements(case when jsonb_typeof(p_track) = 'array' then p_track else '[]'::jsonb end) with ordinality x(e, i)
     where i <= 4000 and jsonb_typeof(e) = 'array'),
  seg as (
    select public.geo_m(lag(lat) over w, lag(lon) over w, lat, lon) m, (t - lag(t) over w) / 1000.0 s from pts window w as (order by i))
  select coalesce(sum(m), 0) / 1000, (select count(*) from pts),
         count(*) filter (where m > 1000 and (s <= 0 or m / s > 45))
    into t_km, t_n, t_j from seg where m is not null;
  insert into public.ride_results (ride_id, user_id, track_km, track_points, jumps, finished_at)
  values (p_ride, me, coalesce(t_km, 0), coalesce(t_n, 0), coalesce(t_j, 0), coalesce(p_finished, now()))
  on conflict (ride_id, user_id) do update set
    track_km = public.ride_results.track_km + excluded.track_km,
    track_points = public.ride_results.track_points + excluded.track_points,
    jumps = public.ride_results.jumps + excluded.jumps,
    finished_at = greatest(public.ride_results.finished_at, excluded.finished_at);
  perform public.eval_ride(p_ride);
  select row_to_json(r) into out from public.ride_results r where ride_id = p_ride and user_id = me;
  return out;
end $$;

-- Rides a rider checked in to but never finished (app closed): finish them without a trail.
create or replace function public.finish_pending() returns int
language plpgsql security definer set search_path = public as
$$
declare me uuid := auth.uid(); x record; n int := 0;
begin
  if me is null then return 0; end if;
  for x in select c.ride_id, max(c.at) last_at from public.ride_checkins c join public.group_rides g on g.id = c.ride_id
            where c.user_id = me and g.starts_at < now() - interval '6 hours'
              and not exists (select 1 from public.ride_results r where r.ride_id = c.ride_id and r.user_id = me)
            group by c.ride_id loop
    perform public.finish_ride(x.ride_id, '[]'::jsonb, x.last_at); n := n + 1;
  end loop;
  return n;
end $$;

-- Everything the garage shows, for one rider. Gear counts verified rides only.
create or replace function public.rider_progress(p_user uuid) returns json
language plpgsql stable security definer set search_path = public as
$$
declare tz text := 'Asia/Kolkata'; st jsonb; items json; v_xp int; rk json; out json; month_claim boolean;
begin
  with v as (
    select r.*, coalesce(r.dest->>'id', r.dest->>'name') did, g.owner,
           extract(epoch from (r.finished_at - r.started_at)) / 3600 hrs
      from public.ride_results r left join public.group_rides g on g.id = r.ride_id
     where r.user_id = p_user and r.status = 'verified')
  select jsonb_build_object(
    'rides', (select count(*) from v),
    'km', (select coalesce(round(sum(km)), 0) from v),
    'places', (select count(distinct did) from v),
    'group3', (select count(*) from v where finishers >= 3),
    'day300', (select count(*) from v where km >= 300 and hrs <= 20),
    'sunrise', (select count(*) from v where 'Dawn Patrol' = any(titles)),
    'hosted3', (select count(*) from v where owner = p_user and finishers >= 3),
    'overnight', (select count(*) from v where km >= 400 and hrs >= 18 and (started_at at time zone tz)::date <> (finished_at at time zone tz)::date),
    'months', (select count(distinct to_char(started_at at time zone tz, 'YYYY-MM')) from v),
    'day500', (select count(*) from v where km >= 500 and hrs <= 24),
    'directions', (select count(distinct case
         when b >= 315 or b < 45 then 'N' when b < 135 then 'E' when b < 225 then 'S' else 'W' end)
       from (select (degrees(atan2(
               sin(radians((dest->>'lon')::float8 - 77.5946)) * cos(radians((dest->>'lat')::float8)),
               cos(radians(12.9716)) * sin(radians((dest->>'lat')::float8)) - sin(radians(12.9716)) * cos(radians((dest->>'lat')::float8)) * cos(radians((dest->>'lon')::float8 - 77.5946))
             )) + 360)::numeric % 360 b from v where dest ? 'lat') q)
  ) into st;
  select coalesce(sum(r.xp), 0) into v_xp from public.ride_results r where r.user_id = p_user;
  select json_build_object('name', n, 'min', m, 'next', nx, 'next_min', nm) into rk from (
    select n, m, lead(n) over (order by m) nx, lead(m) over (order by m) nm
      from (values ('Kickstart', 0), ('Clutch', 500), ('Throttle', 1500), ('Redline', 3500), ('Road Legend', 8000)) t(n, m)) q
   where m <= v_xp order by m desc limit 1;
  month_claim := exists (select 1 from public.gear_claims c where c.user_id = p_user and c.status not in ('rejected','cancelled')
                          and c.claim_month = to_char(now() at time zone tz, 'YYYY-MM'));
  with goals(item, k, label, g, ord) as (values
    ('gloves','rides','verified rides',10,1),('gloves','km','km',1000,2),('gloves','places','different places',5,3),('gloves','group3','group rides with 3+ finishing',3,4),
    ('pants','rides','verified rides',20,1),('pants','km','km',2500,2),('pants','places','different places',10,3),('pants','day300','300 km day',1,4),('pants','sunrise','sunrise starts',2,5),
    ('jacket','rides','verified rides',35,1),('jacket','km','km',5000,2),('jacket','places','different places',18,3),('jacket','hosted3','hosted rides with 3+ finishing',5,4),('jacket','overnight','overnight ride (2 days, 400+ km)',1,5),
    ('helmet','rides','verified rides',60,1),('helmet','km','km',10000,2),('helmet','places','different places',30,3),('helmet','hosted3','hosted rides with 3+ finishing',10,4),
    ('helmet','months','different months',6,5),('helmet','day500','500 km day',1,6),('helmet','directions','directions out of Bangalore',4,7)),
  per as (
    select i.id, i.name, i.rank,
      json_agg(json_build_object('k', gl.k, 'label', gl.label, 'v', (st->>gl.k)::int, 'g', gl.g) order by gl.ord) goals,
      round(100 * avg(least(1.0, (st->>gl.k)::numeric / gl.g)))::int pct,
      bool_and((st->>gl.k)::int >= gl.g) unlocked
    from public.gear_items i join goals gl on gl.item = i.id where i.active group by i.id, i.name, i.rank)
  select coalesce(json_agg(json_build_object('id', p.id, 'name', p.name, 'rank', p.rank, 'goals', p.goals, 'pct', p.pct, 'unlocked', p.unlocked,
           'claim', (select json_build_object('id', c.id, 'status', c.status, 'claimed_at', c.claimed_at, 'courier', c.courier, 'tracking_no', c.tracking_no)
                       from public.gear_claims c where c.user_id = p_user and c.item_id = p.id and c.status not in ('rejected','cancelled') limit 1))
         order by p.rank), '[]'::json) into items from per p;
  select json_build_object(
    'xp', v_xp, 'rank', rk, 'stats', st,
    'all_rides', (select count(*) from public.ride_results where user_id = p_user),
    'titles', (select coalesce(json_object_agg(t, n), '{}'::json) from (select t, count(*) n from public.ride_results, unnest(titles) t where user_id = p_user group by t) q),
    'stamps', (select coalesce(json_agg(distinct jsonb_build_object('id', coalesce(dest->>'id', dest->>'name'), 'name', dest->>'name')), '[]'::json)
                 from public.ride_results where user_id = p_user and (checks->'dest'->>'ok')::boolean),
    'items', items, 'month_claim', month_claim,
    'recent', (select coalesce(json_agg(q order by q.started_at desc), '[]'::json) from (
        select id, ride_id, headline, title, dest, status, started_at, finished_at, km, finishers, titles, xp, checks
          from public.ride_results where user_id = p_user order by started_at desc nulls last limit 20) q)
  ) into out;
  return out;
end $$;

create or replace function public.my_rewards() returns json
language plpgsql stable security definer set search_path = public as
$$ begin if auth.uid() is null then raise exception 'Sign in first'; end if; return public.rider_progress(auth.uid()); end $$;

create or replace function public.claim_gear(p_item text, p jsonb) returns uuid
language plpgsql security definer set search_path = public as
$$
declare me uuid := auth.uid(); pr json; it json; v_id uuid;
begin
  if me is null then raise exception 'Sign in first'; end if;
  pr := public.rider_progress(me);
  select x into it from json_array_elements(pr->'items') x where x->>'id' = p_item;
  if it is null then raise exception 'Unknown item'; end if;
  if not (it->>'unlocked')::boolean then raise exception 'Not unlocked yet'; end if;
  if it->'claim' is not null and json_typeof(it->'claim') = 'object' then raise exception 'Already claimed'; end if;
  if (pr->>'month_claim')::boolean then raise exception 'One claim per month. Claim this next month.'; end if;
  if coalesce(trim(p->>'size'),'') = '' or coalesce(trim(p->>'ship_name'),'') = '' or coalesce(trim(p->>'ship_address'),'') = ''
     or coalesce(p->>'ship_pincode','') !~ '^[1-9][0-9]{5}$' or length(regexp_replace(coalesce(p->>'ship_phone',''), '\D', '', 'g')) < 10 then
    raise exception 'Fill in size, name, phone, address and a 6-digit pincode'; end if;
  insert into public.gear_claims (user_id, item_id, size, ship_name, ship_phone, ship_address, ship_pincode, snapshot)
  values (me, p_item, left(trim(p->>'size'), 10), left(trim(p->>'ship_name'), 80), left(trim(p->>'ship_phone'), 20),
          left(trim(p->>'ship_address'), 400), p->>'ship_pincode', it::jsonb)
  returning id into v_id;
  insert into public.claim_events (claim_id, by_user, status, note) values (v_id, me, 'requested', 'Claimed in the app');
  return v_id;
end $$;

-- Admin: riders now carry their real progress; a rider's rides for review
create or replace function public.admin_riders() returns json
language plpgsql stable security definer set search_path = public, auth as
$$
declare r json;
begin
  perform public.admin_guard();
  select coalesce(json_agg(x order by x.created_at desc), '[]'::json) into r from (
    select u.id, u.created_at, u.last_sign_in_at,
      coalesce(u.raw_app_meta_data->>'provider','other') as method,
      u.email, coalesce(pp.phone, nullif(u.phone,'')) as phone,
      p.name, p.bike,
      (select count(*) from public.ride_results h where h.user_id = u.id and h.status = 'verified') as rides,
      (select coalesce(round(sum(h.km)),0) from public.ride_results h where h.user_id = u.id and h.status = 'verified') as km,
      (select count(distinct coalesce(h.dest->>'id', h.dest->>'name')) from public.ride_results h where h.user_id = u.id and h.status = 'verified') as places,
      (select count(*) from public.ride_results h where h.user_id = u.id and h.status = 'solo') as solo,
      (select count(*) from public.group_ride_members m where m.user_id = u.id and m.status = 'going') as group_rides,
      (select count(*) from public.group_rides g where g.owner = u.id) as hosted,
      (select count(*) from public.gear_claims c where c.user_id = u.id and c.status not in ('rejected','cancelled')) as claims,
      public.rider_progress(u.id) as progress,
      exists (select 1 from public.app_admins a where a.user_id = u.id) as is_admin
    from auth.users u
    left join public.profiles p on p.id = u.id
    left join public.profile_private pp on pp.id = u.id
  ) x;
  return r;
end $$;

revoke all on function public.eval_ride(uuid), public.rider_progress(uuid), public.on_ride(uuid, uuid) from public, anon, authenticated;
revoke all on function public.ride_checkin(uuid, float8, float8, float8), public.finish_ride(uuid, jsonb, timestamptz),
  public.finish_pending(), public.my_rewards(), public.claim_gear(text, jsonb) from public, anon;
grant execute on function public.ride_checkin(uuid, float8, float8, float8), public.finish_ride(uuid, jsonb, timestamptz),
  public.finish_pending(), public.my_rewards(), public.claim_gear(text, jsonb) to authenticated;
