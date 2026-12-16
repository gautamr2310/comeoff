-- Security hardening (16 Dec 2026)

-- 1. Table privileges: row rules already protect every table; also take away the privileges nobody needs,
--    so a future policy mistake can't open a table up.
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('revoke truncate, trigger, references on public.%I from anon, authenticated', t);
  end loop;
end $$;
-- signed-out visitors only ever read the public ride guide
revoke all on public.app_admins, public.claim_events, public.daily_log, public.premium_candidates, public.proposed_changes,
  public.signup_alerts, public.gear_claims, public.group_ride_members, public.group_rides, public.profile_private,
  public.profiles, public.ride_checkins, public.ride_history, public.ride_results, public.saved_plans from anon;
revoke insert, update, delete on public.rides, public.routes, public.stops, public.tips, public.sources, public.gear_items from anon, authenticated;
-- server-only tables
revoke all on public.app_admins, public.claim_events, public.daily_log, public.premium_candidates, public.proposed_changes,
  public.signup_alerts from authenticated;
-- written only through the rewards and claims functions
revoke insert, update, delete on public.gear_claims, public.ride_checkins, public.ride_results from authenticated;
-- RSVPs go through join_ride(); a direct update could move your row to another ride
revoke insert, update on public.group_ride_members from authenticated;

-- 2. Function access: nothing signed-out visitors don't need
revoke execute on function public.handle_new_user() from public, anon, authenticated;
revoke execute on function public.invite_to_ride(uuid, uuid[]), public.join_ride(text, text), public.match_contacts(text[]),
  public.is_app_admin(), public.is_ride_member(uuid), public.shares_ride(uuid) from public, anon;
grant execute on function public.invite_to_ride(uuid, uuid[]), public.join_ride(text, text), public.match_contacts(text[]),
  public.is_app_admin(), public.is_ride_member(uuid), public.shares_ride(uuid) to authenticated;

-- 3. Size limits so nobody can stuff huge values into shared rows
alter table public.profiles add constraint profiles_sizes check (
  char_length(coalesce(name,'')) <= 60 and char_length(coalesce(bike,'')) <= 80
  and (avatar is null or (char_length(avatar) <= 500 and avatar ~ '^https://'))
  and (home is null or octet_length(home::text) <= 2000)) not valid;
alter table public.profiles validate constraint profiles_sizes;
alter table public.group_rides add constraint group_rides_sizes check (
  char_length(coalesce(title,'')) <= 120 and char_length(coalesce(notes,'')) <= 1000
  and octet_length(coalesce(plan,'{}'::jsonb)::text) <= 20000 and octet_length(coalesce(dest,'{}'::jsonb)::text) <= 2000
  and octet_length(coalesce(meet,'{}'::jsonb)::text) <= 2000 and char_length(code) between 4 and 12) not valid;
alter table public.group_rides validate constraint group_rides_sizes;
alter table public.saved_plans add constraint saved_plans_sizes check (
  char_length(coalesce(title,'')) <= 120 and octet_length(coalesce(plan,'{}'::jsonb)::text) <= 20000
  and octet_length(coalesce(dest,'{}'::jsonb)::text) <= 2000) not valid;
alter table public.saved_plans validate constraint saved_plans_sizes;
alter table public.ride_history add constraint ride_history_sizes check (
  char_length(coalesce(title,'')) <= 120 and octet_length(coalesce(dest,'{}'::jsonb)::text) <= 2000) not valid;
alter table public.ride_history validate constraint ride_history_sizes;

-- 4. Contact matching: cap lookups so nobody can sweep phone numbers to find who is on ComeOff
create table if not exists public.contact_lookups (user_id uuid not null, at timestamptz not null default now(), n int not null);
create index if not exists contact_lookups_user_at on public.contact_lookups (user_id, at);
alter table public.contact_lookups enable row level security;
revoke all on public.contact_lookups from anon, authenticated;

create or replace function public.match_contacts(hashes text[])
returns table(id uuid, name text, avatar text, phone_hash text)
language plpgsql volatile security definer set search_path = public as
$$
declare me uuid := auth.uid(); used int;
begin
  if me is null then return; end if;
  select coalesce(sum(n), 0) into used from public.contact_lookups where user_id = me and at > now() - interval '1 day';
  if used + least(coalesce(array_length(hashes, 1), 0), 500) > 3000 then
    raise exception 'Too many contact lookups today. Try again tomorrow.';
  end if;
  insert into public.contact_lookups (user_id, n) values (me, least(coalesce(array_length(hashes, 1), 0), 500));
  delete from public.contact_lookups where at < now() - interval '2 days';
  return query
    select p.id, p.name, p.avatar, pp.phone_hash from public.profile_private pp join public.profiles p on p.id = pp.id
     where pp.discoverable and pp.id <> me and pp.phone_hash = any(hashes[1:500]);
end $$;
revoke execute on function public.match_contacts(text[]) from public, anon;
grant execute on function public.match_contacts(text[]) to authenticated;

-- 5. Invites: at most 100 people a day per inviter
create or replace function public.invite_to_ride(r uuid, users uuid[])
returns integer language plpgsql security definer set search_path = public as
$$
declare n int; today int;
begin
  if auth.uid() is null or not public.is_ride_member(r) then raise exception 'not your ride'; end if;
  if array_length(users, 1) > 50 then raise exception 'too many'; end if;
  select count(*) into today from group_ride_members where invited_by = auth.uid() and updated_at > now() - interval '1 day';
  if today + coalesce(array_length(users, 1), 0) > 100 then raise exception 'Too many invites today'; end if;
  insert into group_ride_members(ride_id, user_id, status, name, invited_by)
  select r, u, 'invited', (select name from profiles where id = u), auth.uid() from unnest(users) u
  where u <> auth.uid() and exists(select 1 from auth.users where id = u)
  on conflict do nothing;
  get diagnostics n = row_count; return n;
end $$;
revoke execute on function public.invite_to_ride(uuid, uuid[]) from public, anon;
grant execute on function public.invite_to_ride(uuid, uuid[]) to authenticated;

-- 6. Membership check used by the push function: is this user on the group ride with this live code?
create or replace function public.code_access(p_code text, p_user uuid) returns text
language sql stable security definer set search_path = public as
$$ select case
    when not exists (select 1 from public.group_rides g where g.code = p_code) then 'open'
    when exists (select 1 from public.group_rides g where g.code = p_code and (g.owner = p_user
           or exists (select 1 from public.group_ride_members m where m.ride_id = g.id and m.user_id = p_user and m.status in ('going','maybe','invited')))) then 'member'
    else 'denied' end $$;
revoke execute on function public.code_access(text, uuid) from public, anon, authenticated;
grant execute on function public.code_access(text, uuid) to service_role;
