-- Base de datos de Cycling Performance Forecast · Titanes Sport Clinic
-- Pega TODO este archivo en Supabase > SQL Editor y pulsa Run (una sola vez, en un proyecto nuevo).

-- ========== Cuentas, objetivos y seguimientos ==========

create table public.perfiles (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  edad int not null check (edad between 18 and 80),
  estatura real not null check (estatura between 130 and 220),
  nivel text not null check (nivel in ('principiante','intermedio','avanzado')),
  experiencia real not null check (experiencia between 0 and 60),
  acepta_investigacion boolean not null default false,
  actualizado timestamptz not null default now()
);

create table public.objetivos (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references public.perfiles(user_id) on delete cascade,
  creado timestamptz not null default now(),
  edad int not null,
  nivel text not null,
  experiencia real not null,
  ftp_inicial real not null check (ftp_inicial between 80 and 500),
  peso_inicial real not null check (peso_inicial between 40 and 150),
  horas_plan real not null check (horas_plan between 1 and 30),
  meta_wkg real not null check (meta_wkg between 2.5 and 6),
  semanas int not null check (semanas between 1 and 52),
  factor_plan real not null default 1,
  probabilidad real not null check (probabilidad between 0 and 1),
  unique (id, user_id)
);

create table public.seguimientos (
  id uuid primary key default gen_random_uuid(),
  objetivo_id uuid not null,
  user_id uuid not null default auth.uid(),
  fecha date not null default current_date,
  ftp real not null check (ftp between 80 and 500),
  peso real not null check (peso between 40 and 150),
  horas real check (horas between 0 and 40),
  foreign key (objetivo_id, user_id) references public.objetivos(id, user_id) on delete cascade,
  unique (objetivo_id, fecha)
);

create index objetivos_user_idx on public.objetivos(user_id);
create index seguimientos_user_idx on public.seguimientos(user_id);
create index seguimientos_objetivo_idx on public.seguimientos(objetivo_id, user_id);

alter table public.perfiles enable row level security;
alter table public.objetivos enable row level security;
alter table public.seguimientos enable row level security;

create policy "solo lo propio" on public.perfiles for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "solo lo propio" on public.objetivos for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "solo lo propio" on public.seguimientos for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

revoke all on public.perfiles, public.objetivos, public.seguimientos from anon;
grant select, insert, update, delete on public.perfiles, public.objetivos, public.seguimientos to authenticated;

-- Estadísticas de la comunidad: solo cifras agregadas, de quienes dieron permiso,
-- y solo si hay al menos 5 personas (para que nadie sea identificable).
create function public.estadisticas() returns json
language sql security definer set search_path = '' as $$
  with ultimos as (
    select distinct on (o.user_id) o.user_id, o.peso_inicial, o.ftp_inicial, o.meta_wkg, p.nivel
    from public.objetivos o join public.perfiles p using (user_id)
    where p.acepta_investigacion
    order by o.user_id, o.creado desc
  )
  select case when (select count(*) from ultimos) < 5
    then json_build_object('suficientes', false)
    else json_build_object(
      'suficientes', true,
      'usuarios', (select count(*) from ultimos),
      'peso_medio', (select avg(peso_inicial) from ultimos),
      'ftp_medio', (select avg(ftp_inicial) from ultimos),
      'objetivos', (select json_agg(x) from (
          select round(meta_wkg::numeric, 1) as meta, count(*) as total from ultimos
          group by 1 having count(*) >= 2 order by 2 desc limit 5) x),
      'niveles', (select json_agg(x) from (
          select nivel, count(*) as total from ultimos group by 1 order by 2 desc) x)
    ) end
$$;

create function public.borrar_mi_cuenta() returns void
language sql security definer set search_path = '' as $$
  delete from auth.users where id = (select auth.uid())
$$;

revoke execute on function public.estadisticas(), public.borrar_mi_cuenta() from public, anon;
grant execute on function public.estadisticas(), public.borrar_mi_cuenta() to authenticated;

-- Vista para el dueño de la app (no accesible desde la API): predicción contra resultado real.
create schema if not exists analitica;
create view analitica.resultados as
select
  o.edad, o.nivel, o.experiencia, o.ftp_inicial, o.peso_inicial, o.horas_plan,
  o.meta_wkg, o.semanas, o.probabilidad,
  s.horas_reales, s.ftp_final, s.peso_final,
  case
    when s.mejor_wkg >= o.meta_wkg then 1
    when s.ultima_fecha >= (o.creado::date + (o.semanas - 4) * 7) then 0
  end as logrado
from public.objetivos o
join public.perfiles p using (user_id)
join lateral (
  select max(ftp / peso) as mejor_wkg, max(fecha) as ultima_fecha, avg(horas) as horas_reales,
    (array_agg(ftp order by fecha desc))[1] as ftp_final,
    (array_agg(peso order by fecha desc))[1] as peso_final
  from public.seguimientos where objetivo_id = o.id
) s on s.ultima_fecha is not null
where p.acepta_investigacion and o.ftp_inicial / o.peso_inicial < o.meta_wkg;

-- ========== Club: rachas, competencias y entrenadores ==========

create table public.miembros (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  apodo text not null check (apodo ~ '^[[:alnum:] _.-]{3,20}$'),
  en_ranking boolean not null default false,
  comparte_entrenador boolean not null default false,
  creado timestamptz not null default now()
);
create unique index miembros_apodo_idx on public.miembros (lower(apodo));

create table public.actividades (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  fecha date not null,
  tipo text not null check (char_length(tipo) between 1 and 60),
  minutos int not null check (minutos between 1 and 720),
  km real not null default 0 check (km between 0 and 400),
  esfuerzo int not null check (esfuerzo between 1 and 10),
  unique (user_id, fecha, tipo)
);

create table public.competencias (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  nombre text not null check (char_length(nombre) between 1 and 80),
  fecha date not null,
  distancia_km real check (distancia_km between 0 and 2000),
  resultado text check (char_length(resultado) <= 120),
  unique (user_id, nombre, fecha)
);

-- Solo el dueño de la app añade entrenadores (desde el panel de Supabase)
create table public.entrenadores (
  user_id uuid primary key references auth.users(id) on delete cascade
);

alter table public.miembros enable row level security;
alter table public.actividades enable row level security;
alter table public.competencias enable row level security;
alter table public.entrenadores enable row level security;

create policy "solo lo propio" on public.miembros for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "solo lo propio" on public.actividades for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "solo lo propio" on public.competencias for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "saber si soy entrenador" on public.entrenadores for select to authenticated
  using ((select auth.uid()) = user_id);

revoke all on public.miembros, public.actividades, public.competencias, public.entrenadores from anon, authenticated;
grant select, insert, update, delete on public.miembros, public.actividades, public.competencias to authenticated;
grant select on public.entrenadores to authenticated;

-- Semanas seguidas con al menos 2 días de entrenamiento. La semana en curso no rompe la racha.
create function analitica.racha(uid uuid) returns int
language sql stable set search_path = '' as $$
  with semanas as (
    select date_trunc('week', fecha)::date as s
    from public.actividades where user_id = uid and fecha <= current_date
    group by 1 having count(distinct fecha) >= 2
  ),
  numeradas as (
    select s, s + 7 * (row_number() over (order by s desc) - 1)::int as grupo from semanas
  )
  select count(*)::int from numeradas
  where grupo = (select max(s) from semanas)
    and (select max(s) from semanas) >= date_trunc('week', current_date)::date - 7
$$;

-- Clasificación: solo quienes aceptaron aparecer; solo apodo y cifras de constancia
create function public.ranking() returns table (
  apodo text, racha int, sesiones int, km_mes real, mejora_ftp real, soy_yo boolean
)
language sql stable security definer set search_path = '' as $$
  select m.apodo,
    analitica.racha(m.user_id),
    (select count(*)::int from public.actividades a
      where a.user_id = m.user_id and a.fecha > current_date - 28 and a.fecha <= current_date),
    (select coalesce(sum(a.km), 0)::real from public.actividades a
      where a.user_id = m.user_id and a.fecha >= date_trunc('month', current_date) and a.fecha <= current_date),
    (select ((s.ftp / o.ftp_inicial - 1) * 100)::real
      from (select ftp_inicial from public.objetivos where user_id = m.user_id order by creado limit 1) o,
           (select ftp from public.seguimientos where user_id = m.user_id order by fecha desc limit 1) s),
    m.user_id = (select auth.uid())
  from public.miembros m
  where m.en_ranking and (select auth.uid()) is not null
$$;

-- Panel del entrenador: solo para entrenadores y solo de quienes lo autorizaron
create function public.panel_entrenador() returns table (
  apodo text, ultima date, sesiones_14 int, sesiones_7 int, esfuerzo_7 real, racha int, proxima_competencia date
)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not exists (select 1 from public.entrenadores e where e.user_id = (select auth.uid())) then
    raise exception 'Solo para entrenadores';
  end if;
  return query
  select m.apodo,
    (select max(a.fecha) from public.actividades a where a.user_id = m.user_id),
    (select count(*)::int from public.actividades a where a.user_id = m.user_id and a.fecha > current_date - 14),
    (select count(*)::int from public.actividades a where a.user_id = m.user_id and a.fecha > current_date - 7),
    (select avg(a.esfuerzo)::real from public.actividades a where a.user_id = m.user_id and a.fecha > current_date - 7),
    analitica.racha(m.user_id),
    (select min(c.fecha) from public.competencias c where c.user_id = m.user_id and c.fecha >= current_date)
  from public.miembros m
  where m.comparte_entrenador
  order by 1;
end
$$;

revoke execute on function public.ranking(), public.panel_entrenador() from public, anon;
grant execute on function public.ranking(), public.panel_entrenador() to authenticated;
