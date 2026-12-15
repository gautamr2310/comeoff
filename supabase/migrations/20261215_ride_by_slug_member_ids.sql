-- Riders on a ride (members and host) can see each other's account ids, so the app can nudge
-- people who haven't replied and match invitees to riders in the live ride. Others still see names only.
CREATE OR REPLACE FUNCTION public.ride_by_slug(s text)
 RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO 'public'
AS $function$
  select jsonb_build_object('id', g.id, 'slug', g.slug, 'title', g.title, 'starts_at', g.starts_at, 'dest', g.dest, 'meet', g.meet,
    'plan', g.plan, 'notes', g.notes, 'code', case when auth.uid() is not null then g.code end,
    'owner_name', (select split_part(coalesce(p.name,'A rider'),' ',1) from profiles p where p.id = g.owner),
    'owner_id', case when public.is_ride_member(g.id) then g.owner end,
    'mine', g.owner = auth.uid(),
    'my_status', (select status from group_ride_members m where m.ride_id = g.id and m.user_id = auth.uid()),
    'members', coalesce((select jsonb_agg(jsonb_build_object('name', split_part(coalesce(m.name,'Rider'),' ',1), 'status', m.status,
                   'id', case when public.is_ride_member(g.id) then m.user_id end,
                   'invited_by_me', m.invited_by = auth.uid()) order by m.updated_at)
                from group_ride_members m where m.ride_id = g.id), '[]'::jsonb))
  from group_rides g where g.slug = s;
$function$;
