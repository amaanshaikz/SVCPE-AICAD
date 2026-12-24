# Going live

Everything that holds client data stays in India: the database and file storage in a Supabase project in Mumbai
(ap-south-1), and the API and web app on servers in an Indian region. The only data that leaves is what a chat
sends to the Claude API (the conversation, the attachments the engineer adds to it).

## 1. Supabase (Mumbai)

1. Create the project in **ap-south-1 (Mumbai)**. Paid plan (daily backups; add Point-in-Time Recovery).
2. SQL Editor: run every file in `db/migrations/` once, in order (`001` to the latest). Re-run nothing; each later
   release adds a new numbered file to run.
3. Storage: create a **private** bucket `svcpe` (no public access).
4. Authentication: turn off public sign-ups; invite each engineer by email. Require email confirmation.
5. Note the names you will need (values go in the server's secret store, never in the repository or chat):
   `DATABASE_URL` (Connect > Session pooler, port 5432), `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`,
   `NEXT_PUBLIC_SUPABASE_ANON_KEY`.

## 2. Servers (India)

Two containers, in an Indian region of any cloud (AWS ap-south-1 Mumbai, Azure Central India, GCP asia-south1):

```bash
docker build -f services/api/Dockerfile -t svcpe-api .
```

```bash
docker build -t svcpe-web apps/web
```

| Container | Port | Environment |
|---|---|---|
| svcpe-api | 8000 | `DATABASE_URL`, `AUTH_MODE=supabase`, `SUPABASE_URL`, `STORAGE=supabase`, `SUPABASE_SERVICE_ROLE_KEY`, `ANTHROPIC_API_KEY`, `ADMIN_EMAILS`, `CORS_ORIGINS`, optional `VOYAGE_API_KEY`, `CLAUDE_MODEL`, `CLAUDE_EFFORT` |
| svcpe-web | 3000 | `API_URL` (the API's internal address), `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` |

- Put both behind HTTPS (the cloud's load balancer or Caddy/nginx). Only the web app needs to be public; the browser
  reaches the API through the web app's `/api` route.
- The API can run as several containers: one assistant reply per chat is a lease row in Postgres (`chat_run`).
- `ADMIN_EMAILS`: the people who manage roles (comma separated). Everyone else starts as an engineer; an admin
  makes read-only users viewers (`PATCH /api/admin/users/{id}`).
- Then load the library: `python scripts/ingest_golden.py <golden folder>` with `DATABASE_URL` pointing at Supabase.

## 3. Backups and restore

- Supabase daily backups plus Point-in-Time Recovery (database).
- Storage (drawings, uploads) is not in the database backup. Copy the bucket nightly to a second private bucket or
  an S3 bucket **in ap-south-1**, e.g. with `rclone sync`, keeping 30 days of versions.
- Weekly logical dump as a second copy: `pg_dump --format=custom "$DATABASE_URL" > svcpe_$(date +%F).dump`, stored
  in the same Mumbai bucket.
- Test a restore every quarter: restore the dump into a scratch Supabase project, run the API against it, open an
  approved design and download its files.

## 4. Monitoring

- Uptime: `GET /api/health` every minute (200 with `db_ms`; 503 when the database is unreachable).
- Admin status: `GET /api/admin/status` (engine version, configured modes, whether Claude credentials are present,
  database pool, counts, replies running).
- Logs: one line per request (method, path, status, time; no bodies). Alert on 5xx rates and on
  `agent run failed` lines.
- Audit: `GET /api/admin/audit` (who changed, ran, approved, uploaded or downloaded what, and when).

## 5. Before the first real project

- Load the SVCPE drawing standard (`.dwt`: layers, text and dimension styles, title block) into `cad/draw.py`.
- Review the profile rules (`reviewed: true` once an SVCPE engineer confirms each), and load the IRC pavement
  catalogue and building-rule minimum room sizes as profile tables if wanted.
- Run the acceptance test on a real SVCPE drain DPR (its survey and design sheet) and a road with levels.
