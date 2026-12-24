-- 002: designs are made from inputs (with their sources), carry calculations and three-layer guardrail flags,
-- and approval records the engineer's reasons for warnings. Organisations choose optional rule profiles.

alter table org add column if not exists settings jsonb not null default '{}'::jsonb;   -- {"profiles": ["svcpe-practice"]}

-- The working inputs of a chat, one set per design type: {input_id: {value, source, basis, confirmed}}
create table if not exists chat_input (
  chat_id      uuid not null references chat(id) on delete cascade,
  org_id       uuid not null references org(id) on delete cascade,
  design_type  text not null,
  inputs       jsonb not null default '{}'::jsonb,
  updated_at   timestamptz not null default now(),
  primary key (chat_id, design_type)
);
alter table chat_input enable row level security;
drop policy if exists org_isolation on chat_input;
create policy org_isolation on chat_input using (org_id = current_org());

alter table design
  add column if not exists design_type    text,
  add column if not exists level          text not null default 'engineered',
  add column if not exists inputs         jsonb not null default '[]'::jsonb,   -- snapshot: [{id, label, unit, value, source, basis}]
  add column if not exists calc           jsonb not null default '[]'::jsonb,   -- calculation steps
  add column if not exists results        jsonb not null default '{}'::jsonb,
  add column if not exists results_table  jsonb not null default '[]'::jsonb,
  add column if not exists flags          jsonb not null default '[]'::jsonb,   -- guardrail flags
  add column if not exists reasons        jsonb not null default '{}'::jsonb,   -- {flag_id: engineer's reason}
  add column if not exists engine_version text;
alter table design drop constraint if exists design_level_check;
alter table design add constraint design_level_check check (level in ('engineered', 'drafted'));

-- designs made before 002 (template parameters only)
update design set design_type = case template_id when 'road_section' then 'road' when 'rect_drain' then 'drain' else template_id end
 where design_type is null;
update design set flags = coalesce((
    select jsonb_agg(jsonb_build_object(
      'id', 'legacy.' || (c->>'param'), 'layer', 'universal',
      'level', case c->>'level' when 'error' then 'stop' when 'warning' then 'warning' else 'note' end,
      'message', c->>'message', 'source', c->>'source'))
    from jsonb_array_elements(checks) c), '[]'::jsonb)
 where flags = '[]'::jsonb and checks <> '[]'::jsonb;
alter table design alter column design_type set not null;

-- calculation sheets are issued with the drawings
alter table generated_file drop constraint if exists generated_file_kind_check;
alter table generated_file add constraint generated_file_kind_check check (kind in ('dxf', 'pdf', 'svg', 'calc', 'xlsx', 'csv'));
