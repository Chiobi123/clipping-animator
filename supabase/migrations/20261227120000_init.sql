-- AI Video Clipping System initial schema (Postgres/Supabase)
create table if not exists public.users (
  id bigint generated always as identity primary key,
  email text not null unique,
  password_hash text not null,
  role text not null default 'user',
  is_active smallint not null default 1,
  created_at text not null
);

create table if not exists public.sessions (
  id bigint generated always as identity primary key,
  user_id bigint not null references public.users(id) on delete cascade,
  token_hash text not null unique,
  created_at text not null,
  expires_at text not null,
  revoked smallint not null default 0
);

create table if not exists public.videos (
  id bigint generated always as identity primary key,
  filename text not null,
  source_path text not null,
  source_type text not null,
  duration_s double precision,
  width integer,
  height integer,
  fps double precision,
  codec text,
  size_bytes bigint,
  status text not null default 'new',
  error text,
  created_at text not null,
  meta_json text,
  owner_user_id bigint references public.users(id)
);

create table if not exists public.jobs (
  id bigint generated always as identity primary key,
  video_id bigint not null references public.videos(id) on delete cascade,
  kind text not null,
  status text not null default 'queued',
  progress double precision not null default 0,
  stage text,
  message text,
  cancel_requested smallint not null default 0,
  created_at text not null,
  started_at text,
  finished_at text,
  result_json text,
  preference text,
  owner_user_id bigint references public.users(id)
);

create table if not exists public.transcripts (
  id bigint generated always as identity primary key,
  video_id bigint not null references public.videos(id) on delete cascade,
  job_id bigint references public.jobs(id),
  model text,
  is_mock smallint not null default 0,
  language text,
  text text,
  srt_path text,
  json_path text,
  created_at text not null
);

create table if not exists public.scenes (
  id bigint generated always as identity primary key,
  video_id bigint not null references public.videos(id) on delete cascade,
  job_id bigint references public.jobs(id),
  start_s double precision not null,
  end_s double precision not null,
  score double precision,
  created_at text not null
);

create table if not exists public.clips (
  id bigint generated always as identity primary key,
  video_id bigint not null references public.videos(id) on delete cascade,
  job_id bigint references public.jobs(id),
  idx integer not null,
  start_s double precision not null,
  end_s double precision not null,
  duration_s double precision not null,
  score double precision,
  reason text,
  status text not null default 'generated',
  preview_path text,
  srt_path text,
  handoff_dir text,
  meta_json text,
  created_at text not null,
  score_breakdown_json text,
  explanation text,
  confidence double precision,
  weaknesses_json text,
  hook_type text,
  transcript_excerpt text,
  owner_user_id bigint references public.users(id),
  version_no integer default 1
);

create table if not exists public.exports (
  id bigint generated always as identity primary key,
  clip_id bigint not null references public.clips(id) on delete cascade,
  path text not null,
  size_bytes bigint,
  sha256 text,
  mtime_ns bigint,
  imported_at text not null,
  is_final smallint not null default 1,
  owner_user_id bigint references public.users(id)
);

create table if not exists public.approvals (
  id bigint generated always as identity primary key,
  clip_id bigint not null references public.clips(id) on delete cascade,
  export_id bigint references public.exports(id),
  decision text not null,
  note text,
  approved_render_hash text,
  approved_render_mtime_ns bigint,
  created_at text not null,
  owner_user_id bigint references public.users(id)
);

create table if not exists public.logs (
  id bigint generated always as identity primary key,
  job_id bigint references public.jobs(id) on delete cascade,
  level text not null,
  message text not null,
  created_at text not null
);

create table if not exists public.clip_versions (
  id bigint generated always as identity primary key,
  clip_id bigint not null references public.clips(id) on delete cascade,
  version_no integer not null,
  start_s double precision,
  end_s double precision,
  duration_s double precision,
  preview_path text,
  srt_path text,
  handoff_dir text,
  meta_json text,
  created_at text not null
);

create table if not exists public.social_accounts (
  id bigint generated always as identity primary key,
  user_id bigint references public.users(id) on delete cascade,
  provider text not null,
  label text,
  status text not null default 'not_connected',
  config_json text,
  created_at text not null
);

create table if not exists public.audit_logs (
  id bigint generated always as identity primary key,
  actor_user_id bigint references public.users(id),
  action text not null,
  target_type text,
  target_id text,
  detail_json text,
  created_at text not null
);

create table if not exists public.settings (
  key text primary key,
  value text
);

create index if not exists idx_jobs_status on public.jobs(status);
create index if not exists idx_jobs_video on public.jobs(video_id);
create index if not exists idx_clips_video on public.clips(video_id);
create index if not exists idx_logs_job on public.logs(job_id);
create index if not exists idx_sessions_token on public.sessions(token_hash);
