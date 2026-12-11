-- Laboratorio del gemelo digital: simulaciones guardadas.
-- Pega todo en Supabase > SQL Editor y pulsa Run (una sola vez).

create table public.simulaciones (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  creado timestamptz not null default now(),
  nombre text not null check (char_length(nombre) between 1 and 80),
  parametros jsonb not null,   -- lo que el usuario configuró (se puede duplicar)
  resultados jsonb not null,   -- resumen de lo que salió
  modelo jsonb not null        -- versión del modelo usada: respuesta r, datos, validación
);

create index on public.simulaciones (user_id, creado desc);

-- Son datos personales: cada persona solo ve y modifica las suyas
alter table public.simulaciones enable row level security;

create policy "solo lo propio" on public.simulaciones for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

revoke all on public.simulaciones from anon, authenticated;
grant select, insert, update, delete on public.simulaciones to authenticated;
