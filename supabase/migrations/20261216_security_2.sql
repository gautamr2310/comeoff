-- Security hardening, part 2 (16 Dec 2026)

-- 1. Contact matching can't be spoofed: the server works out the phone hash itself, and only a number the rider
--    signed in with (verified by SMS) can be found by friends.
create or replace function public.profile_private_guard() returns trigger
language plpgsql security definer set search_path = public as
$$
declare v text; ap text;
begin
  v := regexp_replace(coalesce(new.phone, ''), '\D', '', 'g');
  v := regexp_replace(v, '^00', '');
  if length(v) = 11 and left(v, 1) = '0' then v := substr(v, 2); end if;
  if length(v) = 12 and left(v, 2) = '91' then v := substr(v, 3); end if;
  if length(v) < 8 or length(v) > 15 then v := null; end if;
  new.phone := v;
  new.phone_hash := case when v is null then null else encode(sha256(convert_to('comeoff:' || v, 'UTF8')), 'hex') end;
  select right(regexp_replace(coalesce(phone, ''), '\D', '', 'g'), 10) into ap from auth.users where id = new.id;
  if new.discoverable and (v is null or coalesce(ap, '') = '' or right(v, 10) <> ap) then new.discoverable := false; end if;
  return new;
end $$;
drop trigger if exists profile_private_guard on public.profile_private;
create trigger profile_private_guard before insert or update on public.profile_private
  for each row execute function public.profile_private_guard();
revoke execute on function public.profile_private_guard() from public, anon, authenticated;

-- 2. A group ride's live code is unique and can't be changed, and its plan locks once riders have checked in
create unique index if not exists group_rides_code_key on public.group_rides (code);
create or replace function public.group_rides_guard() returns trigger
language plpgsql security definer set search_path = public as
$$
begin
  if new.code is distinct from old.code then raise exception 'The live ride code can''t be changed'; end if;
  if new.owner is distinct from old.owner then raise exception 'The host can''t be changed'; end if;
  if exists (select 1 from public.ride_checkins where ride_id = old.id)
     and (new.dest is distinct from old.dest or new.meet is distinct from old.meet or new.plan is distinct from old.plan or new.starts_at is distinct from old.starts_at) then
    raise exception 'Riders have checked in, so the plan for this ride is locked';
  end if;
  return new;
end $$;
drop trigger if exists group_rides_guard on public.group_rides;
create trigger group_rides_guard before update on public.group_rides for each row execute function public.group_rides_guard();
revoke execute on function public.group_rides_guard() from public, anon, authenticated;

-- 3. Ride details need a signed-in rider (the app is sign-in only)
revoke execute on function public.ride_by_slug(text) from public, anon;
grant execute on function public.ride_by_slug(text) to authenticated;

-- 4. Rewards: the finish time is the server's clock, and distance is capped by what a bike can cover
create or replace function public.finish_ride_core(p_user uuid, p_ride uuid, p_track jsonb, p_finished timestamptz) returns json
language plpgsql security definer set search_path = public as
$$
declare t_km float8; t_n int; t_j int; out json;
begin
  with pts as (
    select (e->>0)::float8 lat, (e->>1)::float8 lon, (e->>2)::float8 t, i
      from jsonb_array_elements(case when jsonb_typeof(p_track) = 'array' then p_track else '[]'::jsonb end) with ordinality x(e, i)
     where i <= 4000 and jsonb_typeof(e) = 'array' and jsonb_array_length(e) >= 3),
  seg as (
    select public.geo_m(lag(lat) over w, lag(lon) over w, lat, lon) m, (t - lag(t) over w) / 1000.0 s from pts window w as (order by i))
  select coalesce(sum(m), 0) / 1000, (select count(*) from pts),
         count(*) filter (where m > 1000 and (s <= 0 or m / s > 45))
    into t_km, t_n, t_j from seg where m is not null;
  insert into public.ride_results (ride_id, user_id, track_km, track_points, jumps, finished_at)
  values (p_ride, p_user, least(coalesce(t_km, 0), 2000), coalesce(t_n, 0), coalesce(t_j, 0), p_finished)
  on conflict (ride_id, user_id) do update set
    track_km = least(public.ride_results.track_km + excluded.track_km, 5000),
    track_points = public.ride_results.track_points + excluded.track_points,
    jumps = public.ride_results.jumps + excluded.jumps,
    finished_at = greatest(public.ride_results.finished_at, excluded.finished_at);
  perform public.eval_ride(p_ride);
  select row_to_json(r) into out from public.ride_results r where ride_id = p_ride and user_id = p_user;
  return out;
end $$;
revoke execute on function public.finish_ride_core(uuid, uuid, jsonb, timestamptz) from public, anon, authenticated;

drop function if exists public.finish_ride(uuid, jsonb, timestamptz);
create or replace function public.finish_ride(p_ride uuid, p_track jsonb default '[]'::jsonb) returns json
language plpgsql security definer set search_path = public as
$$
declare me uuid := auth.uid();
begin
  if me is null then raise exception 'Sign in first'; end if;
  if not public.on_ride(p_ride, me) and not exists (select 1 from public.ride_checkins where ride_id = p_ride and user_id = me) then
    raise exception 'You are not on this ride'; end if;
  return public.finish_ride_core(me, p_ride, p_track, now());
end $$;
revoke execute on function public.finish_ride(uuid, jsonb) from public, anon;
grant execute on function public.finish_ride(uuid, jsonb) to authenticated;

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
    perform public.finish_ride_core(me, x.ride_id, '[]'::jsonb, x.last_at); n := n + 1;
  end loop;
  return n;
end $$;

create or replace function public.eval_ride(p_ride uuid) returns void
language plpgsql security definer set search_path = public as
$$
declare
  g public.group_rides; r public.ride_results; s public.ride_checkins; d public.ride_checkins;
  tz text := 'Asia/Kolkata';
  plan_km float8; p_km float8; rt_km float8; v_km float8; v_trk float8; fin int; buddies int; hrs float8;
  t_ok boolean; cov_ok boolean; sane boolean; ver boolean; full_house boolean;
  v_tl text[]; v_xp int; earlier int; started timestamptz; dest_id text; v_hl text;
begin
  select * into g from public.group_rides where id = p_ride;
  if not found then return; end if;
  plan_km := nullif(g.plan->>'km','')::float8;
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
    -- the planned distance can't be more than about twice the straight line from where this rider started
    p_km := plan_km;
    if p_km is not null and s.user_id is not null and d.user_id is not null then
      p_km := least(p_km, 2.0 * public.geo_m(s.lat, s.lon, d.lat, d.lon) / 1000 + 5);
    end if;
    rt_km := case when p_km is not null then p_km * 2 end;
    -- a trail can't be longer than a bike covers at 110 km/h since the ride started
    started := coalesce(s.at, g.starts_at);
    hrs := greatest(0, extract(epoch from (coalesce(r.finished_at, now()) - started)) / 3600);
    v_trk := least(r.track_km, hrs * 110);
    t_ok := s.user_id is not null and d.user_id is not null
            and extract(epoch from (d.at - s.at)) >= public.geo_m(s.lat, s.lon, d.lat, d.lon) / 25.0;
    cov_ok := r.track_points < 10 or p_km is null or v_trk >= 0.6 * p_km;
    sane := t_ok and r.jumps = 0 and cov_ok;
    ver := s.user_id is not null and d.user_id is not null and buddies >= 1 and sane;
    if d.user_id is not null and rt_km is not null then v_km := greatest(rt_km, least(v_trk, rt_km * 1.5));
    elsif d.user_id is not null then v_km := greatest(least(v_trk, 1000), 2 * 1.3 * public.geo_m(coalesce(s.lat, d.lat), coalesce(s.lon, d.lon), d.lat, d.lon) / 1000);
    else v_km := least(v_trk, coalesce(rt_km * 1.5, 600)); end if;
    v_tl := '{}'; v_xp := round(v_km);
    if r.user_id = g.owner and fin >= 5 then v_tl := array_append(v_tl, 'Pack Leader'); v_xp := v_xp + 80; end if;
    if v_km >= 200 then v_tl := array_append(v_tl, 'Double Century'); v_xp := v_xp + 50;
    elsif v_km >= 100 then v_tl := array_append(v_tl, 'Century'); v_xp := v_xp + 25; end if;
    if s.user_id is not null and extract(hour from (s.at at time zone tz)) between 3 and 5 then v_tl := array_append(v_tl, 'Dawn Patrol'); v_xp := v_xp + 60; end if;
    if d.user_id is not null and (extract(hour from (d.at at time zone tz)) >= 21 or extract(hour from (d.at at time zone tz)) < 3) then v_tl := array_append(v_tl, 'Night Owl'); v_xp := v_xp + 40; end if;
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
        'sanity', jsonb_build_object('ok', sane, 'timing', t_ok, 'jumps', r.jumps, 'track_km', round(v_trk::numeric, 1), 'planned_km', round(p_km::numeric, 1), 'coverage', cov_ok)),
      updated_at = now()
    where id = r.id;
  end loop;
end $$;
revoke execute on function public.eval_ride(uuid) from public, anon, authenticated;
