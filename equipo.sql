-- Equipo: sesiones que el entrenador asigna a sus atletas.
-- Pega todo en Supabase > SQL Editor y pulsa Run (una sola vez).

-- ¿El usuario actual es entrenador y este atleta le dio permiso?
create function public.es_mi_atleta(atleta uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.entrenadores e where e.user_id = (select auth.uid()))
     and exists (select 1 from public.miembros m where m.user_id = atleta and m.comparte_entrenador)
$$;

create function public.mis_atletas() returns table (user_id uuid, apodo text)
language sql stable security definer set search_path = '' as $$
  select m.user_id, m.apodo from public.miembros m
  where m.comparte_entrenador
    and exists (select 1 from public.entrenadores e where e.user_id = (select auth.uid()))
  order by 2
$$;

create table public.asignaciones (
  id uuid primary key default gen_random_uuid(),
  atleta_id uuid not null references auth.users(id) on delete cascade,
  entrenador_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  fecha date not null,
  tipo text not null check (char_length(tipo) between 1 and 40),
  escalon int not null default 3 check (escalon between 1 and 6),
  minutos int not null default 60 check (minutos between 20 and 480),
  notas text check (char_length(notas) <= 500),
  unique (atleta_id, fecha)
);

alter table public.asignaciones enable row level security;

create policy "atleta ve las suyas" on public.asignaciones for select to authenticated
  using ((select auth.uid()) = atleta_id or public.es_mi_atleta(atleta_id));
create policy "entrenador asigna" on public.asignaciones for insert to authenticated
  with check ((select auth.uid()) = entrenador_id and public.es_mi_atleta(atleta_id));
create policy "entrenador edita" on public.asignaciones for update to authenticated
  using (public.es_mi_atleta(atleta_id))
  with check ((select auth.uid()) = entrenador_id and public.es_mi_atleta(atleta_id));
create policy "entrenador borra" on public.asignaciones for delete to authenticated
  using (public.es_mi_atleta(atleta_id));

revoke all on public.asignaciones from anon, authenticated;
grant select, insert, update, delete on public.asignaciones to authenticated;

revoke execute on function public.es_mi_atleta(uuid), public.mis_atletas() from public, anon;
grant execute on function public.es_mi_atleta(uuid), public.mis_atletas() to authenticated;
