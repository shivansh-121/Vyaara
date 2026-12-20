# Architecture Specification — Vyaara Freight Forwarding ERP

## 1. System Topology

Vyaara follows a strict **single-source-of-truth modular monolith backend** paired with two purpose-built clients:

1. **Internal Enterprise Operations Web (`web/`)**: React + TypeScript + Vite + Tailwind CSS SPA serving staff roles (`Super Administrator`, `Company Administrator`, `Operations Manager`, `Documentation Executive`, `Sales Executive`, `Accounts Executive`, `Customs Coordinator`).
2. **Customer Mobile Application (`mobile/`)**: Flutter + Dart application serving `Customer` role users (Surat exporters / commercial shippers) for creating enquiries with document uploads, inspecting transparent quotation breakdowns, approving/rejecting offers, tracking real shipment milestones, downloading documents, and reviewing invoices/balances.
3. **Authoritative Backend (`backend/`)**: Python 3.12 + FastAPI REST API + Pydantic v2 + SQLAlchemy 2.0 + Alembic + Background Worker, connected to PostgreSQL 16, Redis 7, and S3-compatible Object Storage (MinIO in dev/self-hosted, AWS S3/GCS compatible in production).

```
┌────────────────────────────┐      ┌──────────────────────────────┐
│  React + TS Staff Web ERP  │      │ Flutter/Dart Customer Mobile │
│  (16 Enterprise Modules)   │      │ (Enquiry/Quote/Track/Pay)    │
└─────────────┬──────────────┘      └──────────────┬───────────────┘
              │ HTTPS / JSON + Bearer JWT          │ HTTPS / JSON + Bearer JWT
              └──────────────────┬─────────────────┘
                                 ▼
              ┌─────────────────────────────────────┐
              │       FastAPI Application API       │
              │  RBAC Middleware + Audit Interceptor│
              ├─────────────────────────────────────┤
              │ Domain Services (Pure Python/Decimal│
              │ - Auth & Session Service            │
              │ - CRM & KYC Service                 │
              │ - Deterministic Pricing Engine      │
              │ - Quotation Snapshot & Approval     │
              │ - Booking & Shipment Operations     │
              │ - Document & PDF Template Engine    │
              │ - Customs Compliance & Workflow     │
              │ - Financial Ledger & Reconciliation │
              │ - AI Extraction Triage (Gated)      │
              └──────────┬─────────────┬────────────┘
                         │             │
           ┌─────────────▼──┐       ┌──▼───────────────┐
           │ PostgreSQL 16  │       │ Redis + Worker   │
           │ (38+ tables)   │       │ (Alerts/OCR/Jobs)│
           └────────────────┘       └─────────┬────────┘
                                              │
                                    ┌─────────▼────────┐
                                    │ MinIO / S3 Store │
                                    │ (KYC/PDF/Docs)   │
                                    └──────────────────┘
```

## 2. Core Architectural Principles

### 2.1 Deterministic Financial & Pricing Core
- **Zero floats**: Monetary quantities, weights, volumes, FX rates, markups, and tax rates use `DECIMAL` / `NUMERIC` in PostgreSQL (`NUMERIC(18, 6)` for unit rates/FX, `NUMERIC(18, 2)` or currency-precision scaled amounts for totals) and `decimal.Decimal` in Python.
- **Explicit Rounding Policy**: Rounding mode (`ROUND_HALF_UP` default, configurable per company/currency) and scale (`minor_units`) are resolved from database records and recorded inside each `quotation_versions` and `invoices` snapshot.
- **Rate Component Isolation**: Freight, origin THC, destination THC, documentation fee, customs brokerage, inland haulage, BAF/LSS surcharges, and taxes are discrete rows in `rate_components` and `quotation_items`.

### 2.2 Fail-Safe Commercial & Operational State Machines
- **Quotation States**: `DRAFT` -> `INCOMPLETE_RATE_DATA` / `READY_FOR_REVIEW` -> `PENDING_APPROVAL` -> `APPROVED_INTERNAL` -> `SENT_TO_CUSTOMER` (`CONFIRMED_OFFER` or `PROVISIONAL_ESTIMATE` explicitly flagged) -> `ACCEPTED` / `REJECTED` / `EXPIRED` / `SUPERSEDED`.
- **Immutability Boundaries**:
  - `ACCEPTED` quotations cannot be mutated; modifications spawn a new `quotation_versions` record and require re-approval.
  - `ISSUED` customer invoices and `POSTED` vendor bills cannot be edited; corrections occur only via linked Credit Notes / Debit Notes (`adjustment_notes`).
  - `OFFICIALLY_ISSUED` documents cannot be overwritten; corrections create a new `document_versions` revision and mark prior revisions `SUPERSEDED` with audit reason.

### 2.3 Security & Data Isolation
- **Server-Side RBAC**: FastAPI dependencies verify JWT validity, active `user_sessions` record (allowing instant logout/revocation), role permissions from PostgreSQL (`roles`, `permissions`, `role_permissions`), and customer ownership (`customer_id` scoping for `Customer` role).
- **Object Storage Isolation**: Uploaded KYC files, commercial invoices, packing lists, shipping bills, and generated PDFs are stored by content SHA-256 + object key in MinIO/S3 (with local encrypted/controlled workspace storage fallback only when explicitly configured for unit tests), served only through authenticated RBAC-checked download endpoints.
- **Tamper-Evident Audit Logging**: All mutations record `actor_user_id`, `actor_role`, `action`, `entity_type`, `entity_id`, `before_state`, `after_state`, `request_id`, `ip_address`, and `created_at` inside the same database transaction where feasible.

### 2.4 Extensibility Across Modes and Trade Lanes
- Trade lane configuration uses normalized `countries`, `ports`, `carriers`, `cargo_categories`, and `rate_cards` with explicit `transport_mode` (`SEA`, extensible to `AIR`, `ROAD`, `RAIL`), `operation_type` (`EXPORT`, extensible to `IMPORT`, `CROSS_TRADE`), and `shipment_type` (`FCL`, extensible to `LCL`, `BULK`, `AIR_CARGO`).
- Port of Loading (e.g., Hazira `INHZR`, Mundra `INMUN`, Nhava Sheva `INNSA`) and Port of Discharge (e.g., Jebel Ali `AEJEA`) are strictly database-configured, never hardcoded.
