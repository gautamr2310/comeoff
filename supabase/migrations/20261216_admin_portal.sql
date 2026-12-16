-- Admin portal: gear rewards, claims, billing and shipping, plus admin-only read functions.

create table if not exists public.gear_items (
  id text primary key,
  name text not null,
  rank int not null,
  unit_cost numeric(10,2),
  active boolean not null default true,
  notes text
);
insert into public.gear_items (id, name, rank) values
  ('gloves','Riding gloves',1),('pants','Riding pants',2),('jacket','Riding jacket',3),('helmet','Helmet',4)
on conflict (id) do nothing;

create table if not exists public.gear_claims (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  item_id text not null references public.gear_items(id),
  size text,
  ship_name text, ship_phone text, ship_address text, ship_pincode text,
  status text not null default 'requested'
    check (status in ('requested','approved','rejected','ordered','shipped','delivered','cancelled')),
  claim_month text not null default to_char(now() at time zone 'Asia/Kolkata','YYYY-MM'),
  claimed_at timestamptz not null default now(),
  reviewed_at timestamptz, review_note text,
  cost numeric(10,2), vendor text, order_ref text, ordered_at timestamptz,
  courier text, tracking_no text, shipped_at timestamptz, delivered_at timestamptz,
  updated_at timestamptz not null default now()
);
-- one live claim per rider per month, and one of each item per rider
create unique index if not exists gear_claims_one_per_month on public.gear_claims (user_id, claim_month)
  where status not in ('rejected','cancelled');
create unique index if not exists gear_claims_one_per_item on public.gear_claims (user_id, item_id)
  where status not in ('rejected','cancelled');

create table if not exists public.claim_events (
  id bigserial primary key,
  claim_id uuid not null references public.gear_claims(id) on delete cascade,
  at timestamptz not null default now(),
  by_user uuid,
  status text,
  note text
);

alter table public.gear_items enable row level security;
alter table public.gear_claims enable row level security;
alter table public.claim_events enable row level security;
drop policy if exists gear_items_read on public.gear_items;
create policy gear_items_read on public.gear_items for select using (true);
drop policy if exists gear_claims_own_read on public.gear_claims;
create policy gear_claims_own_read on public.gear_claims for select to authenticated using (user_id = auth.uid());
-- riders will claim from the app later: only their own, only as a fresh request
drop policy if exists gear_claims_own_insert on public.gear_claims;
create policy gear_claims_own_insert on public.gear_claims for insert to authenticated
  with check (user_id = auth.uid() and status = 'requested' and cost is null and order_ref is null
              and tracking_no is null and reviewed_at is null);

create or replace function public.is_app_admin() returns boolean
language sql stable security definer set search_path = public as
$$ select exists (select 1 from public.app_admins where user_id = auth.uid()) $$;

create or replace function public.admin_guard() returns void
language plpgsql stable security definer set search_path = public as
$$ begin if not public.is_app_admin() then raise exception 'not allowed' using errcode = '42501'; end if; end $$;

-- Overview numbers
create or replace function public.admin_overview() returns json
language plpgsql stable security definer set search_path = public, auth as
$$
declare r json; tz text := 'Asia/Kolkata';
begin
  perform public.admin_guard();
  select json_build_object(
    'riders', (select count(*) from auth.users),
    'today', (select count(*) from auth.users where (created_at at time zone tz)::date = (now() at time zone tz)::date),
    'week', (select count(*) from auth.users where created_at > now() - interval '7 days'),
    'month', (select count(*) from auth.users where created_at > now() - interval '30 days'),
    'by_method', (select coalesce(json_object_agg(m, n), '{}'::json) from
        (select coalesce(raw_app_meta_data->>'provider','other') m, count(*) n from auth.users group by 1) x),
    'by_day', (select coalesce(json_agg(json_build_object('d', d, 'n', n) order by d), '[]'::json) from
        (select g::date d, (select count(*) from auth.users u where (u.created_at at time zone tz)::date = g::date) n
           from generate_series((now() at time zone tz)::date - 29, (now() at time zone tz)::date, interval '1 day') g) x),
    'claims', (select coalesce(json_object_agg(status, n), '{}'::json) from
        (select status, count(*) n from public.gear_claims group by 1) x),
    'spend_month', (select coalesce(sum(cost),0) from public.gear_claims
        where ordered_at is not null and to_char(ordered_at at time zone tz,'YYYY-MM') = to_char(now() at time zone tz,'YYYY-MM')),
    'spend_total', (select coalesce(sum(cost),0) from public.gear_claims where ordered_at is not null),
    'group_rides', (select count(*) from public.group_rides),
    'upcoming_rides', (select count(*) from public.group_rides where starts_at > now()),
    'live_rides', (select count(*) from public.ride_history)
  ) into r;
  return r;
end $$;

-- Riders with contact and ride progress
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
      (select count(*) from public.ride_history h where h.user_id = u.id) as rides,
      (select coalesce(round(sum(h.km)),0) from public.ride_history h where h.user_id = u.id) as km,
      (select count(distinct coalesce(h.dest->>'id', h.dest->>'name', h.title)) from public.ride_history h where h.user_id = u.id) as places,
      (select count(*) from public.group_ride_members m where m.user_id = u.id and m.status = 'going') as group_rides,
      (select count(*) from public.group_rides g where g.owner = u.id) as hosted,
      (select count(*) from public.gear_claims c where c.user_id = u.id and c.status not in ('rejected','cancelled')) as claims,
      exists (select 1 from public.app_admins a where a.user_id = u.id) as is_admin
    from auth.users u
    left join public.profiles p on p.id = u.id
    left join public.profile_private pp on pp.id = u.id
  ) x;
  return r;
end $$;

-- Claims with rider and item
create or replace function public.admin_claims() returns json
language plpgsql stable security definer set search_path = public as
$$
declare r json;
begin
  perform public.admin_guard();
  select coalesce(json_agg(x order by x.claimed_at desc), '[]'::json) into r from (
    select c.*, i.name as item_name, i.rank as item_rank, i.unit_cost, p.name as rider_name,
      (select coalesce(json_agg(json_build_object('at', e.at, 'status', e.status, 'note', e.note) order by e.at), '[]'::json)
         from public.claim_events e where e.claim_id = c.id) as events
    from public.gear_claims c
    join public.gear_items i on i.id = c.item_id
    left join public.profiles p on p.id = c.user_id
  ) x;
  return r;
end $$;

create or replace function public.admin_items() returns json
language plpgsql stable security definer set search_path = public as
$$ declare r json; begin perform public.admin_guard();
  select coalesce(json_agg(i order by i.rank), '[]'::json) into r from public.gear_items i; return r; end $$;

-- Log a claim by hand (for example one that came in on WhatsApp)
create or replace function public.admin_claim_create(p_user uuid, p_item text, p jsonb default '{}'::jsonb) returns uuid
language plpgsql security definer set search_path = public as
$$
declare v_id uuid;
begin
  perform public.admin_guard();
  insert into public.gear_claims (user_id, item_id, size, ship_name, ship_phone, ship_address, ship_pincode)
  values (p_user, p_item, p->>'size', p->>'ship_name', p->>'ship_phone', p->>'ship_address', p->>'ship_pincode')
  returning id into v_id;
  insert into public.claim_events (claim_id, by_user, status, note) values (v_id, auth.uid(), 'requested', 'Logged by admin');
  return v_id;
end $$;

-- Move a claim along: review, order (cost), ship (courier, tracking), deliver
create or replace function public.admin_claim_update(p_id uuid, p jsonb) returns json
language plpgsql security definer set search_path = public as
$$
declare c public.gear_claims; v_status text := p->>'status';
begin
  perform public.admin_guard();
  select * into c from public.gear_claims where id = p_id for update;
  if not found then raise exception 'claim not found'; end if;
  if v_status is not null and v_status not in ('requested','approved','rejected','ordered','shipped','delivered','cancelled') then
    raise exception 'bad status'; end if;
  update public.gear_claims set
    status = coalesce(v_status, status),
    size = case when p ? 'size' then p->>'size' else size end,
    ship_name = case when p ? 'ship_name' then p->>'ship_name' else ship_name end,
    ship_phone = case when p ? 'ship_phone' then p->>'ship_phone' else ship_phone end,
    ship_address = case when p ? 'ship_address' then p->>'ship_address' else ship_address end,
    ship_pincode = case when p ? 'ship_pincode' then p->>'ship_pincode' else ship_pincode end,
    review_note = case when p ? 'review_note' then p->>'review_note' else review_note end,
    cost = case when p ? 'cost' then nullif(p->>'cost','')::numeric else cost end,
    vendor = case when p ? 'vendor' then p->>'vendor' else vendor end,
    order_ref = case when p ? 'order_ref' then p->>'order_ref' else order_ref end,
    courier = case when p ? 'courier' then p->>'courier' else courier end,
    tracking_no = case when p ? 'tracking_no' then p->>'tracking_no' else tracking_no end,
    reviewed_at = case when v_status in ('approved','rejected') then now() else reviewed_at end,
    ordered_at = case when v_status = 'ordered' then now() else ordered_at end,
    shipped_at = case when v_status = 'shipped' then now() else shipped_at end,
    delivered_at = case when v_status = 'delivered' then now() else delivered_at end,
    updated_at = now()
  where id = p_id returning * into c;
  insert into public.claim_events (claim_id, by_user, status, note)
  values (p_id, auth.uid(), v_status, nullif(p->>'event_note',''));
  return row_to_json(c);
end $$;

create or replace function public.admin_item_update(p_id text, p_cost numeric, p_active boolean) returns void
language plpgsql security definer set search_path = public as
$$ begin perform public.admin_guard();
  update public.gear_items set unit_cost = p_cost, active = coalesce(p_active, active) where id = p_id; end $$;

revoke all on function public.admin_guard(), public.admin_overview(), public.admin_riders(), public.admin_claims(),
  public.admin_items(), public.admin_claim_create(uuid, text, jsonb), public.admin_claim_update(uuid, jsonb),
  public.admin_item_update(text, numeric, boolean) from public, anon;
grant execute on function public.is_app_admin(), public.admin_overview(), public.admin_riders(), public.admin_claims(),
  public.admin_items(), public.admin_claim_create(uuid, text, jsonb), public.admin_claim_update(uuid, jsonb),
  public.admin_item_update(text, numeric, boolean) to authenticated;
