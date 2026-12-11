-- Gemelo digital del atleta visto por su entrenador.
-- Requisito: haber ejecutado antes base_de_datos.sql y equipo.sql.
-- Pega todo en Supabase > SQL Editor y pulsa Run (una sola vez).
--
-- El entrenador solo recibe entrenamientos y pruebas de FTP de atletas que activaron
-- "Compartir mi actividad con los entrenadores". NUNCA recibe los chequeos de salud
-- (variabilidad cardiaca, pulso, sueño, glucosa). Cada consulta queda registrada
-- y el atleta puede ver quién consultó sus datos.

create table public.accesos_entrenador (
  id uuid primary key default gen_random_uuid(),
  entrenador_id uuid not null references auth.users(id) on delete cascade,
  atleta_id uuid not null references auth.users(id) on delete cascade,
  fecha timestamptz not null default now(),
  motivo text not null default 'gemelo'
);

alter table public.accesos_entrenador enable row level security;

-- El atleta ve los accesos a sus datos; nadie puede editar ni borrar el registro
create policy "el atleta ve quién consultó" on public.accesos_entrenador for select to authenticated
  using ((select auth.uid()) = atleta_id);

revoke all on public.accesos_entrenador from anon, authenticated;
grant select on public.accesos_entrenador to authenticated;

create function public.datos_gemelo_atleta(atleta uuid) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare resultado jsonb;
begin
  if not public.es_mi_atleta(atleta) then
    raise exception 'Sin autorización para este atleta';
  end if;

  insert into public.accesos_entrenador (entrenador_id, atleta_id)
  values ((select auth.uid()), atleta);

  select jsonb_build_object(
    'actividades', coalesce((
      select jsonb_agg(jsonb_build_object('fecha', a.fecha, 'minutos', a.minutos,
                                          'esfuerzo', a.esfuerzo))
      from public.actividades a
      where a.user_id = atleta and a.fecha >= current_date - 400), '[]'::jsonb),
    'pruebas', coalesce((
      select jsonb_agg(jsonb_build_object('fecha', t.fecha, 'ftp', t.ftp))
      from (select s.fecha, s.ftp from public.seguimientos s where s.user_id = atleta
            union all
            select o.creado::date, o.ftp_inicial from public.objetivos o
            where o.user_id = atleta) t), '[]'::jsonb),
    'horas', (select o.horas_plan from public.objetivos o where o.user_id = atleta
              order by o.creado desc limit 1)
  ) into resultado;
  return resultado;
end $$;

revoke execute on function public.datos_gemelo_atleta(uuid) from public, anon;
grant execute on function public.datos_gemelo_atleta(uuid) to authenticated;

-- Para que el atleta consulte quién vio sus datos
create function public.mis_accesos() returns table (fecha timestamptz, apodo text)
language sql stable security definer set search_path = '' as $$
  select a.fecha, coalesce(m.apodo, 'Entrenador') from public.accesos_entrenador a
  left join public.miembros m on m.user_id = a.entrenador_id
  where a.atleta_id = (select auth.uid())
  order by a.fecha desc limit 50
$$;

revoke execute on function public.mis_accesos() from public, anon;
grant execute on function public.mis_accesos() to authenticated;
