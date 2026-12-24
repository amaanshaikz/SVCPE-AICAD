-- SVCPE Design AI: core schema. Runs on Supabase (Postgres 15+) and on plain Postgres with pgvector.
-- Every row carries org_id; RLS limits browser access to the user's own organisation.
-- The API connects with a role that bypasses RLS and filters by org_id itself.

create extension if not exists vector;
create extension if not exists pgcrypto;

create table if not exists org (
  id          uuid primary key default gen_random_uuid(),
  name        text not null unique,
  created_at  timestamptz not null default now()
);

-- id = Supabase auth.users.id (or a fixed id in dev mode)
create table if not exists app_user (
  id          uuid primary key,
  org_id      uuid not null references org(id),
  email       text,
  name        text,
  role        text not null default 'engineer' check (role in ('engineer', 'admin')),
  created_at  timestamptz not null default now()
);

-- Past projects (from the archive / golden set) and their design records
create table if not exists project (
  id          uuid primary key default gen_random_uuid(),
  org_id      uuid not null references org(id),
  source      text not null,                 -- 'svcpe', 'odisha_ppms', ...
  ext_id      text not null,                 -- id in the source (folder name, work code)
  name        text not null,
  agency      text,
  scheme      text,
  district    text,
  place       text,
  lat         double precision,
  lng         double precision,
  year        int,
  meta        jsonb not null default '{}',
  created_at  timestamptz not null default now(),
  unique (org_id, source, ext_id)
);

create table if not exists design_record (
  id             uuid primary key default gen_random_uuid(),
  org_id         uuid not null references org(id),
  project_id     uuid not null references project(id) on delete cascade,
  label          text not null,              -- e.g. 'T1 cc_new', 'Odisha #31'
  template_id    text not null,
  structure      text not null,              -- road | drain | road_with_drain
  params         jsonb not null,
  summary        text not null,
  context        text not null default '',   -- site / usage context in words
  quantities     jsonb not null default '[]',
  preview_path   text,                       -- SVG preview in storage
  source_file    text,
  review_status  text not null default 'approved' check (review_status in ('pending', 'approved', 'rejected')),
  search_text    tsvector generated always as (to_tsvector('english', label || ' ' || summary || ' ' || context)) stored,
  embedding      vector(1024),
  created_at     timestamptz not null default now(),
  unique (org_id, label)
);
create index if not exists design_record_search_idx on design_record using gin (search_text);
create index if not exists design_record_struct_idx on design_record (org_id, structure, review_status);
create index if not exists design_record_embedding_idx on design_record using hnsw (embedding vector_cosine_ops);

-- Conversations
create table if not exists chat (
  id          uuid primary key default gen_random_uuid(),
  org_id      uuid not null references org(id),
  user_id     uuid not null references app_user(id),
  title       text not null default 'New chat',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index if not exists chat_user_idx on chat (org_id, user_id, updated_at desc);

-- content = exactly what is sent to / returned by the Claude Messages API (append-only).
-- role 'event' rows are app events (approval, edits) shown in the UI and folded into the next user turn.
create table if not exists message (
  id          bigserial primary key,
  chat_id     uuid not null references chat(id) on delete cascade,
  role        text not null check (role in ('user', 'assistant', 'event')),
  content     jsonb not null,
  display     jsonb not null default '{}',   -- what the UI shows for user / event rows
  sent        boolean not null default true, -- events: folded into a user turn yet?
  created_at  timestamptz not null default now()
);
create index if not exists message_chat_idx on message (chat_id, id);

create table if not exists attachment (
  id                 uuid primary key default gen_random_uuid(),
  org_id             uuid not null references org(id),
  user_id            uuid not null references app_user(id),
  chat_id            uuid references chat(id) on delete cascade,
  kind               text not null check (kind in ('image', 'document', 'survey', 'other')),
  filename           text not null,
  mime               text not null,
  size               bigint not null,
  storage_path       text not null,
  anthropic_file_id  text,
  created_at         timestamptz not null default now()
);

-- Designs proposed in a chat (each edit = new version)
create table if not exists design (
  id           uuid primary key default gen_random_uuid(),
  org_id       uuid not null references org(id),
  chat_id      uuid references chat(id) on delete set null,   -- kept when the chat is deleted (library)
  version      int not null,
  template_id  text not null,
  title        text not null,
  params       jsonb not null,
  summary      text not null,
  rationale    text not null default '',
  assumptions  jsonb not null default '[]',
  refs         jsonb not null default '[]',  -- design_record ids used as references
  checks       jsonb not null default '[]',
  quantities   jsonb not null default '[]',
  status       text not null default 'draft' check (status in ('draft', 'approved', 'superseded')),
  created_by   text not null default 'ai' check (created_by in ('ai', 'engineer')),
  tool_use_id  text,                         -- the propose_design call that made it (AI versions)
  preview_path text,
  approved_by  uuid references app_user(id),
  approved_at  timestamptz,
  created_at   timestamptz not null default now(),
  unique (chat_id, version)
);

create table if not exists generated_file (
  id            uuid primary key default gen_random_uuid(),
  org_id        uuid not null references org(id),
  chat_id       uuid references chat(id) on delete set null,
  design_id     uuid references design(id) on delete set null,
  kind          text not null check (kind in ('dxf', 'pdf', 'svg', 'xlsx', 'csv')),
  filename      text not null,
  storage_path  text not null,
  size          bigint not null,
  created_by    uuid references app_user(id),
  created_at    timestamptz not null default now()
);
create index if not exists generated_file_org_idx on generated_file (org_id, created_at desc);

-- Row-level security (browser access through Supabase). The API uses a privileged role.
do $$
declare t text;
begin
  foreach t in array array['project','design_record','chat','attachment','design','generated_file'] loop
    execute format('alter table %I enable row level security', t);
  end loop;
  alter table app_user enable row level security;
  alter table message enable row level security;
  alter table org enable row level security;
end $$;

-- Supabase puts the verified JWT in request.jwt.claims; 'sub' is the user id.
create or replace function current_org() returns uuid language sql stable as $$
  select org_id from app_user
  where id = nullif(nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub', '')::uuid
$$;

do $$
declare t text;
begin
  foreach t in array array['project','design_record','chat','attachment','design','generated_file'] loop
    execute format('drop policy if exists org_isolation on %I', t);
    execute format('create policy org_isolation on %I using (org_id = current_org())', t);
  end loop;
  drop policy if exists org_isolation on message;
  create policy org_isolation on message using (chat_id in (select id from chat where org_id = current_org()));
  drop policy if exists self_read on app_user;
  create policy self_read on app_user using (org_id = current_org());
end $$;
