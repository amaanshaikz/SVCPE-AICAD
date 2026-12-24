-- Production: roles, audit log, and a per-chat run lease (works across several API processes).

-- viewer: reads chats shared in the organisation's library and issued files; cannot change anything.
alter table app_user drop constraint if exists app_user_role_check;
alter table app_user add constraint app_user_role_check check (role in ('viewer', 'engineer', 'admin'));

-- Who did what, when. Written by the API only; never updated or deleted by the app.
create table if not exists audit_log (
  id          bigint generated always as identity primary key,
  org_id      uuid not null references org(id),
  user_id     uuid references app_user(id),          -- null for the assistant acting in a chat
  action      text not null,                          -- e.g. chat.create, inputs.update, design.run, design.approve, file.download
  target_type text,
  target_id   text,
  detail      jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now()
);
create index if not exists audit_log_org_idx on audit_log (org_id, created_at desc);
create index if not exists audit_log_target_idx on audit_log (target_type, target_id);
alter table audit_log enable row level security;
drop policy if exists admin_read on audit_log;
create policy admin_read on audit_log using (
  org_id = current_org() and exists (
    select 1 from app_user u
    where u.id = nullif(nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub', '')::uuid
      and u.role = 'admin'));

-- One assistant run per chat. A run holds the lease and renews it while it streams; a lease older than
-- 15 minutes is treated as abandoned (a crashed process) and can be taken over.
create table if not exists chat_run (
  chat_id     uuid primary key references chat(id) on delete cascade,
  started_at  timestamptz not null default now(),
  renewed_at  timestamptz not null default now(),
  holder      text not null
);
alter table chat_run enable row level security;
