# Vyaara Freight Forwarding ERP — India to Dubai (Sea Export)

Production-grade, audit-trailed Freight Forwarding Management System (ERP) engineered for an Indian freight forwarding company managing **Sea Export** operations (initially **Surat, Gujarat, India -> Dubai / Jebel Ali, UAE**, configurable across ports of loading, ports of discharge, and future Air/Road/Rail/Import expansion).

## Architecture Overview

| Component | Path | Stack | Purpose |
| :--- | :--- | :--- | :--- |
| **Core Backend & API** | [`backend/`](./backend) | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL | Authoritative REST API, deterministic `Decimal` pricing engine, financial ledger, document lifecycle, RBAC, audit logging, background jobs |
| **Operations ERP Web** | [`web/`](./web) | React, TypeScript, Vite, Tailwind CSS, TanStack Query, RHF, Zod | 16-page enterprise operations, pricing, documentation, customs, finance, and governance dashboard |
| **Customer Mobile App** | [`mobile/`](./mobile) | Flutter 3.41, Dart 3.11 | Native customer mobile app with Day/Night mode, English/Hindi/Gujarati l10n, KYC upload, Enquiries, Quotes & Revision Requests, Detention Alerts, Document Sharing, and UTR Payment Proof submission |
| **Infrastructure** | [`infra/`](./infra), [`docker-compose.yml`](./docker-compose.yml), [`docker-compose.prod.yml`](./docker-compose.prod.yml) | Docker Compose, Nginx TLS proxy, PostgreSQL 16, Redis 7, MinIO (S3) | Reproducible dev & production deployment, Nginx reverse proxy, object storage, background worker, automated `pg_dump` backups, GitHub Actions CI |

## Core Engineering & Compliance Guarantees

1. **Zero Hardcoded Rates or Taxes**: Every freight rate, surcharge, port charge, exchange rate, tax rate, and vendor cost is stored with source attribution, currency, effective validity window (`valid_from` / `valid_to`), and conditions.
2. **Deterministic `Decimal` Financial Math**: All pricing, currency conversions, GST/tax rules, customer invoices, vendor bills, credit/debit adjustments, and shipment profitability execute in Python `Decimal` with explicit rounding policies — never floating point and never via LLM.
3. **Fail-Safe Quotation Validation**: Quotes cannot be promoted to `CONFIRMED_OFFER` when mandatory rate components or valid FX rates are missing or expired. Every charge is explicitly classified as `INCLUDED`, `EXCLUDED`, `ESTIMATED`, or `UNVERIFIED`.
4. **Immutable Quotations & Financial Adjustments**: Accepted quotations are frozen via immutable snapshots (`quotation_versions`). Issued financial documents cannot be edited in place and must be adjusted via controlled Credit/Debit Notes.
5. **Authentic Document Lifecycle**: Generated PDFs carry explicit issuance status (`DRAFT`, `INTERNAL_REVIEW`, `APPROVED_INTERNAL`, `SUBMITTED_EXTERNAL`, `OFFICIALLY_ISSUED`, `SUPERSEDED`). Unissued drafts are clearly watermarked and never masquerade as official carrier Bills of Lading or government Customs releases.
6. **Backend-Enforced RBAC & Audit Trail**: All 8 roles (`Super Administrator`, `Company Administrator`, `Operations Manager`, `Documentation Executive`, `Sales Executive`, `Accounts Executive`, `Customs Coordinator`, `Customer`) are enforced server-side with row-level customer scoping and tamper-evident `audit_logs`.
7. **AI as Assisted Triage Only**: AI modules extract enquiry/document fields and draft communications with structured confidence thresholds; low-confidence outputs route to mandatory human review and never touch rates, BL numbers, customs clearances, or ledger balances.

## Documentation Index

- [Architecture Specification](./ARCHITECTURE.md)
- [Software Requirements Specification](./SRS.md)
- [Database Design](./DATABASE_DESIGN.md)
- [Security Architecture](./SECURITY.md)
- [Testing & QA Strategy](./TESTING.md)
- [External Integrations & Boundaries](./INTEGRATIONS.md)
- [Production Readiness Checklist](./PRODUCTION_READINESS.md)
- [Implementation Checklist](./IMPLEMENTATION_CHECKLIST.md)

## Quick Start (Full-Scale Docker Compose)

> **Important:** Production starts with an empty commercial configuration (no fake company details, no default freight rates). Configure legal entity, GSTIN, IEC, ports, currencies, and rate cards via **System Settings** / **Rate Management**, or explicitly run the `[DEV TEST DATA]` seeder only in non-production environments.

```bash
cp .env.example .env
# Edit .env with strong secrets before starting
# Development:
docker compose up -d --build
# Production (Nginx + built Vite static bundle + hardened defaults):
docker compose -f docker-compose.prod.yml up -d --build
```

## Development Setup (Local Native Verification)

### One-Command Full-Scale Local Launcher (Windows PowerShell, without Docker)
```powershell
# Clean database (requires BOOTSTRAP_ADMIN_EMAIL / BOOTSTRAP_ADMIN_PASSWORD or -SeedDevData for dev testing):
.\run_local_dev.ps1 -SeedDevData
```
This initializes `.local_dev/vyaara_dev.db`, launches FastAPI on `http://localhost:8000` and the Staff Web ERP on `http://localhost:5173`. Connect the Flutter customer mobile app using:
- Android emulator: `flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1`
- Windows/Chrome: `flutter run --dart-define=API_BASE_URL=http://localhost:8000/api/v1`

### 1. Backend (FastAPI + Python 3.12 via `uv`)
```bash
cd backend
uv sync --extra dev
uv run alembic upgrade head
# Optional non-production synthetic fixtures (NEVER run in production):
# ALLOW_DEV_SEED=true uv run python -m app.seed.dev_seed
uv run uvicorn app.main:app --reload --port 8000
uv run pytest -v
```

### 2. Staff Web ERP (React + TypeScript + Vite)
```bash
cd web
npm install
npm run dev
npm run build
npm test
```

### 3. Customer Mobile App (Flutter + Dart)
```bash
cd mobile
flutter pub get
# Point Android emulator to host API: http://10.0.2.2:8000/api/v1 (default)
# Or override API endpoint at build/run time:
flutter run --dart-define=API_BASE_URL=http://localhost:8000/api/v1
flutter test
```

See [TESTING.md](./TESTING.md) for the complete verification matrix.
