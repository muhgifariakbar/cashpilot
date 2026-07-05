-- CashPilot — Phase 4 Database Schema
-- Paste into https://dbdiagram.io/d -> Import -> From SQL (PostgreSQL)
-- Mirrors docs/DATABASE.md exactly. Not a migration file (Phase 20 will generate
-- real Alembic/SQLAlchemy migrations) — this exists to visualize the ERD.

create extension if not exists pgcrypto;
create extension if not exists citext;

-- ============================================================================
-- ENUM TYPES
-- ============================================================================

create type transaction_type_enum as enum ('expense', 'income', 'transfer', 'refund');
create type transaction_source_enum as enum ('text', 'receipt_image', 'receipt_pdf', 'voice', 'manual');
create type transaction_status_enum as enum ('pending_confirmation', 'active', 'voided');
create type google_connection_status_enum as enum ('active', 'revoked');
create type merchant_mapping_source_enum as enum ('user_correction', 'ai_suggested');
create type category_mapping_type_enum as enum ('merge');
create type sync_entity_type_enum as enum ('transaction', 'category', 'merchant_mapping');
create type sync_operation_enum as enum ('insert', 'update', 'delete');
create type sync_status_enum as enum ('pending', 'processing', 'done', 'failed', 'dead_letter');
create type ocr_status_enum as enum ('pending_confirmation', 'confirmed', 'rejected');
create type ai_task_type_enum as enum ('intent_classification', 'extraction', 'ocr_validation', 'analytics_answer');
create type channel_enum as enum ('telegram', 'whatsapp');
create type message_direction_enum as enum ('inbound', 'outbound');
create type webhook_status_enum as enum ('received', 'processed', 'duplicate', 'failed');
create type audit_source_enum as enum ('user_command', 'system', 'undo');
create type subscription_status_enum as enum ('active', 'canceled', 'past_due');
create type plan_code_enum as enum ('free', 'pro', 'business');
create type api_key_status_enum as enum ('active', 'revoked');

-- ============================================================================
-- PLANS (no dependencies)
-- ============================================================================

create table plans (
  id uuid primary key default gen_random_uuid(),
  code plan_code_enum not null unique,
  name text not null,
  monthly_transaction_limit int,              -- null = unlimited
  features jsonb not null default '{}',
  price_usd_cents int not null default 0,
  created_at timestamptz not null default now()
);

-- ============================================================================
-- ORGANIZATIONS (owner_user_id FK added after users exists — circular ref)
-- ============================================================================

create table organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  owner_user_id uuid,                          -- FK added below via ALTER TABLE
  created_at timestamptz not null default now()
);

-- ============================================================================
-- USERS
-- ============================================================================

create table users (
  id uuid primary key default gen_random_uuid(),
  telegram_user_id bigint unique,
  whatsapp_phone_number text unique,
  email citext unique,
  display_name text,
  base_currency char(3) not null,
  locale text,
  timezone text,
  plan_id uuid references plans(id),
  organization_id uuid references organizations(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  deleted_at timestamptz
);

alter table organizations
  add constraint fk_organizations_owner
  foreign key (owner_user_id) references users(id);

-- ============================================================================
-- AUTH / GOOGLE INTEGRATION
-- ============================================================================

create table oauth_tokens (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  provider text not null default 'google',
  access_token_encrypted bytea not null,
  refresh_token_encrypted bytea,
  scope text,
  expires_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table google_connections (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references users(id),
  google_account_email citext not null,
  spreadsheet_id text not null,
  drive_folder_id text,
  status google_connection_status_enum not null default 'active',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Phase 8 addendum — additive, no change to anything above
create table api_keys (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references users(id),
  organization_id uuid references organizations(id),
  key_hash text not null,              -- sha256 of the plaintext key; shown once, never stored
  key_prefix text not null,            -- e.g. cp_live_a1b2c3d4, for display only
  name text,
  status api_key_status_enum not null default 'active',
  last_used_at timestamptz,
  created_at timestamptz not null default now(),
  revoked_at timestamptz
);

-- ============================================================================
-- CATEGORIES
-- ============================================================================

create table categories (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references users(id),           -- null = system default category
  name text not null,
  parent_category_id uuid references categories(id),
  is_system_default boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  deleted_at timestamptz
);

create table category_mappings (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  old_category_id uuid not null references categories(id),
  new_category_id uuid not null references categories(id),
  mapping_type category_mapping_type_enum not null default 'merge',
  created_at timestamptz not null default now()
);

-- ============================================================================
-- MERCHANTS
-- ============================================================================

create table merchants (
  id uuid primary key default gen_random_uuid(),
  normalized_name text not null unique, -- upsert target for merchant resolution (EXPENSE_PROCESSING.md §3)
  aliases text[] not null default '{}',
  created_at timestamptz not null default now()
);

create table merchant_mappings (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  merchant_id uuid not null references merchants(id),
  category_id uuid not null references categories(id),
  subcategory text,
  source merchant_mapping_source_enum not null default 'ai_suggested',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, merchant_id)
);

-- ============================================================================
-- OCR
-- ============================================================================

create table ocr_results (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  receipt_url text not null,
  provider text not null,
  raw_response jsonb not null default '{}',
  structured_fields jsonb not null default '{}',
  confidence numeric(4,3),
  status ocr_status_enum not null default 'pending_confirmation',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- ============================================================================
-- TRANSACTIONS (unified expense/income/transfer/refund — see DATABASE.md Decision A)
-- ============================================================================

create table transactions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  transaction_type transaction_type_enum not null,
  amount_original numeric(18,4) not null,
  currency_original char(3) not null,
  fx_rate numeric(20,10) not null default 1,
  base_currency char(3) not null,
  amount_base numeric(18,4) not null,
  merchant_id uuid references merchants(id),          -- also used as transfer counterparty
  category_id uuid references categories(id),
  subcategory text,
  payment_method text,
  account text,
  transaction_date date not null,
  transaction_time time,
  notes text,
  receipt_url text,
  ocr_result_id uuid references ocr_results(id),
  source transaction_source_enum not null default 'text',
  location text,
  country text,
  city text,
  is_split_bill boolean not null default false,
  original_bill_total numeric(18,4),
  related_transaction_id uuid references transactions(id),
  status transaction_status_enum not null default 'pending_confirmation', -- sole removal/lifecycle flag; no deleted_at (DATABASE.md Decision C)
  confidence numeric(4,3), -- blended extraction confidence (EXPENSE_PROCESSING.md §1); populated for extractions that went through confidence scoring, stays on the row permanently; null only for transactions that never ran that pipeline (manual/API-created, or split-bill's own default)
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index idx_transactions_user_date on transactions (user_id, transaction_date desc);
create index idx_transactions_user_merchant on transactions (user_id, merchant_id);
create index idx_transactions_user_category on transactions (user_id, category_id);
create index idx_transactions_active on transactions (user_id) where status = 'active';

-- ============================================================================
-- EXCHANGE RATES
-- ============================================================================

create table exchange_rates (
  id uuid primary key default gen_random_uuid(),
  base_currency char(3) not null,
  quote_currency char(3) not null,
  rate_date date not null,
  rate numeric(20,10) not null,
  provider text not null,
  created_at timestamptz not null default now(),
  unique (base_currency, quote_currency, rate_date)
);

-- ============================================================================
-- GOOGLE SHEETS SYNC (TDD §7)
-- ============================================================================

create table sync_outbox (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  entity_type sync_entity_type_enum not null,
  entity_id uuid not null,
  operation sync_operation_enum not null,
  payload jsonb not null,
  status sync_status_enum not null default 'pending',
  attempts int not null default 0,
  last_error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index idx_sync_outbox_status on sync_outbox (status, created_at);

create table sheet_row_map (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  entity_type sync_entity_type_enum not null,
  entity_id uuid not null,
  spreadsheet_id text not null,
  sheet_tab_name text not null,
  row_number int not null, -- cached hint, verified against the sheet's own ID column before writes (TDD §7)
  last_verified_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, entity_type, entity_id)
);

-- ============================================================================
-- AI / OBSERVABILITY
-- ============================================================================

create table ai_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  provider text not null,
  task_type ai_task_type_enum not null,
  input_tokens int,
  output_tokens int,
  cost_usd numeric(10,6),
  latency_ms int,
  confidence numeric(4,3),
  created_at timestamptz not null default now()
);

create table conversation_history (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  chat_id text not null,
  channel channel_enum not null,
  direction message_direction_enum not null,
  message_text text,
  intent text,
  related_transaction_id uuid references transactions(id),
  created_at timestamptz not null default now()
);

create table webhook_events (
  id uuid primary key default gen_random_uuid(),
  channel channel_enum not null,
  external_update_id text not null,
  payload jsonb not null,
  status webhook_status_enum not null default 'received',
  received_at timestamptz not null default now(),
  processed_at timestamptz,
  unique (channel, external_update_id)
);

-- ============================================================================
-- AUDIT
-- ============================================================================

create table audit_logs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  entity_type text not null,
  entity_id uuid not null,
  action text not null,
  previous_value jsonb,
  new_value jsonb,
  source audit_source_enum not null default 'user_command',
  created_at timestamptz not null default now()
);

-- ============================================================================
-- SUBSCRIPTIONS (design only — no payment processing yet, PRD §12)
-- ============================================================================

create table subscriptions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references users(id),
  organization_id uuid references organizations(id),
  plan_id uuid not null references plans(id),
  status subscription_status_enum not null default 'active',
  current_period_start timestamptz not null default now(),
  current_period_end timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table usage (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id),
  period_start date not null,
  period_end date not null,
  transaction_count int not null default 0,
  ocr_count int not null default 0,
  ai_request_count int not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
