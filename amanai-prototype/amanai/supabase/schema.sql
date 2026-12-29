-- AMANAI — Supabase / PostgreSQL Schema
-- Mirrors the local SQLite prototype schema so migrating to Supabase is 1-step.

create extension if not exists "pgcrypto";

-- 1. Parent / Family accounts (linked to auth.users in production)
create table if not exists public.families (
  id uuid primary key default gen_random_uuid(),
  email text unique not null,
  display_name text not null,
  parent_pin_hash text not null,
  created_at timestamptz not null default now()
);

-- 2. Child profiles & age-tier configuration
create table if not exists public.child_profiles (
  id text primary key,
  family_id uuid references public.families(id) on delete cascade,
  name text not null,
  age int not null check (age between 4 and 17),
  age_tier text not null check (age_tier in ('6-9', '10-12', '13-16')),
  strictness text not null check (strictness in ('strict', 'guided', 'balanced')),
  avatar_color text not null default '#0F766E',
  daily_limit_minutes int not null default 90,
  used_today_minutes int not null default 0,
  safe_search boolean not null default true,
  category_overrides jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

-- 3. Persistent DNS / Domain rules (custom allow & block lists)
create table if not exists public.domain_rules (
  id bigint generated always as identity primary key,
  domain text not null unique,
  action text not null check (action in ('ALLOW', 'BLOCK')),
  category text not null default 'custom',
  source text not null default 'parent',
  note text not null default '',
  created_at timestamptz not null default now()
);

-- 4. Privacy-preserving verdict cache (NO raw child media stored — only SHA-256 hashes & IDs)
create table if not exists public.verdict_cache (
  cache_key text primary key,
  modality text not null check (modality in ('text', 'image', 'video', 'audio', 'domain', 'url')),
  age_tier text not null default 'all',
  verdict text not null check (verdict in ('ALLOW', 'WARN', 'BLOCK')),
  confidence real not null,
  top_category text not null,
  scores_json jsonb not null,
  reasoning text not null,
  language text not null default 'en',
  engine_mode text not null,
  human_override boolean not null default false,
  override_note text,
  hit_count int not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_verdict_cache_modality on public.verdict_cache(modality);

-- 5. Activity & moderation audit logs (no raw sensitive blobs)
create table if not exists public.scan_logs (
  id bigint generated always as identity primary key,
  child_id text references public.child_profiles(id) on delete set null,
  child_name text not null,
  age_tier text not null,
  modality text not null,
  source_surface text not null default 'scanner',
  content_hash text not null,
  preview_label text not null,
  verdict text not null check (verdict in ('ALLOW', 'WARN', 'BLOCK')),
  confidence real not null,
  top_category text not null,
  language text not null default 'en',
  cache_hit boolean not null default false,
  latency_ms real not null,
  tier_resolved text not null,
  engine_mode text not null,
  parent_feedback text check (parent_feedback in ('CONFIRMED_BLOCK', 'OVERRIDDEN_ALLOW', 'OVERRIDDEN_BLOCK')),
  created_at timestamptz not null default now()
);

create index if not exists idx_scan_logs_created_at on public.scan_logs(created_at desc);
create index if not exists idx_scan_logs_child_id on public.scan_logs(child_id);

-- 6. Curated safe & educational alternatives (Slide 3, 5, 7)
create table if not exists public.safe_alternatives (
  id text primary key,
  title text not null,
  subtitle text not null,
  category text not null,
  modality text not null check (modality in ('video', 'web', 'reading', 'audio')),
  language text not null default 'en',
  min_age int not null default 6,
  max_age int not null default 16,
  url text not null,
  youtube_id text,
  duration_label text,
  tags text[] not null default '{}'
);
