-- Gemelo digital: chequeos diarios.
-- Pega todo en Supabase > SQL Editor y pulsa Run (una sola vez).

create table public.chequeos (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  fecha date not null,
  hrv real check (hrv between 5 and 250),
  pulso real check (pulso between 30 and 120),
  sueno real check (sueno between 0 and 16),
  glucosa real check (glucosa between 30 and 500),
  sensacion int not null check (sensacion between 1 and 10),
  unique (user_id, fecha)
);

-- Son datos de salud: cada persona solo puede ver y modificar los suyos
alter table public.chequeos enable row level security;

create policy "solo lo propio" on public.chequeos for all to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

revoke all on public.chequeos from anon, authenticated;
grant select, insert, update, delete on public.chequeos to authenticated;
