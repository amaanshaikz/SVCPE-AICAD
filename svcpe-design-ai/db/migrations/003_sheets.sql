-- Phase 2: a design can have several drawing sheets (e.g. longitudinal section + cross sections).
-- sheets: [{title, preview_path}] in order; preview_path stays the first sheet's preview.
alter table design add column if not exists sheets jsonb not null default '[]'::jsonb;
