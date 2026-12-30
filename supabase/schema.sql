-- JEE Intelligence — Supabase Cloud Sync Schema
-- Run this in Supabase Dashboard -> SQL Editor -> New Query.
--
-- Security: Row Level Security (RLS) ensures each authenticated user
-- can ONLY read, insert, update, or delete their own workspace row.
-- This makes it safe to use your Supabase PUBLIC anon key in app.html.

create table if not exists public.student_workspaces (
  user_id uuid primary key references auth.users (id) on delete cascade,
  email text not null,
  workspace_json jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

alter table public.student_workspaces enable row level security;

drop policy if exists "Users read own workspace" on public.student_workspaces;
create policy "Users read own workspace"
  on public.student_workspaces
  for select
  using (auth.uid() = user_id);

drop policy if exists "Users insert own workspace" on public.student_workspaces;
create policy "Users insert own workspace"
  on public.student_workspaces
  for insert
  with check (auth.uid() = user_id);

drop policy if exists "Users update own workspace" on public.student_workspaces;
create policy "Users update own workspace"
  on public.student_workspaces
  for update
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

drop policy if exists "Users delete own workspace" on public.student_workspaces;
create policy "Users delete own workspace"
  on public.student_workspaces
  for delete
  using (auth.uid() = user_id);

-- Automatically maintain updated_at
create or replace function public.set_workspace_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists trg_student_workspaces_updated_at on public.student_workspaces;
create trigger trg_student_workspaces_updated_at
  before update on public.student_workspaces
  for each row
  execute function public.set_workspace_updated_at();

-- Enable Email/Password Auth in Supabase:
-- Authentication -> Providers -> Email (ON)
-- Authentication -> URL Configuration -> Site URL: https://thehsiddarth.com/JEE-INTLG/app.html
-- (Add your site URL to Redirect URLs as well for verification/reset links.)
