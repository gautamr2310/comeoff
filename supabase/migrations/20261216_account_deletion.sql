-- In-app account deletion (App Store 5.1.1(v), Google Play account deletion policy).
-- Riders delete their own account from the You tab. Everything tied to the account goes:
-- profile, phone and its hash, saved plans, group rides they host (with their members and check-ins),
-- their memberships, check-ins, ride results, ride log, push addresses, contact-lookup counts and sign-up alerts
-- (all of these already cascade from auth.users). Gear claims are the exception: a claim that was already
-- ordered keeps the item, size, cost and dates for the books, with the name, phone and address removed.

alter table public.gear_claims alter column user_id drop not null;
alter table public.gear_claims drop constraint gear_claims_user_id_fkey;
alter table public.gear_claims add constraint gear_claims_user_id_fkey
  foreign key (user_id) references auth.users(id) on delete set null;

create or replace function public.delete_my_account()
returns void
language plpgsql
security definer
set search_path = public, auth
as $$
declare uid uuid := auth.uid();
begin
  if uid is null then
    raise exception 'Sign in first.' using errcode = '28000';
  end if;
  delete from public.contact_lookups where user_id = uid;
  update public.claim_events set by_user = null where by_user = uid;
  -- gear already paid for: keep the record without personal details
  update public.gear_claims
     set ship_name = null, ship_phone = null, ship_address = null, ship_pincode = null, snapshot = null,
         review_note = case when review_note is null then 'Account deleted' else review_note || ' · Account deleted' end
   where user_id = uid and (ordered_at is not null or status in ('ordered', 'shipped', 'delivered'));
  delete from public.gear_claims
   where user_id = uid and not (ordered_at is not null or status in ('ordered', 'shipped', 'delivered'));
  -- the auth user last: the rest cascades (gear claims kept above are set to no user)
  delete from auth.users where id = uid;
end;
$$;

revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;
