# Implementation Checklist — Vyaara Freight Forwarding ERP

## Phase 1: Foundation, Database, Auth & Configuration
- [x] Monorepo structure (`backend/`, `web/`, `mobile/`, `infra/`)
- [x] Docker Compose (`postgres`, `redis`, `minio`, `backend`, `worker`, `web`) + backup/restore scripts
- [x] Normalized PostgreSQL ORM models (48 tables) + Alembic migrations (`03a28d32dc2b_initial_schema.py`, `9b2c4e6f1a10_production_extensions.py`)
- [x] Argon2id authentication, JWT + revocable `user_sessions`, password reset tokens, account lockout
- [x] 8-role RBAC enforcement & permission seeders (`bootstrap_system_data`)
- [x] Configurable Company Settings API (no hardcoded company info)
- [x] Audit log middleware & immutable `audit_logs` service

## Phase 2: Master Data, CRM & Enquiries
- [x] Countries, currencies, FX exchange rates (with source & validity)
- [x] Ports (configurable POL/POD), carriers, cargo categories, HS codes
- [x] Vendors management (CHA, transporters, CFS, co-loaders)
- [x] Customers, contacts, GSTIN/IEC validation, KYC upload & verification
- [x] Enquiries CRUD + attachment upload (SHA-256 + object storage)

## Phase 3: Deterministic Pricing Engine & Quotations
- [x] Rate cards & rate components (source, currency, validity, basis, tax rate, mandatory Incoterm flags)
- [x] Deterministic `Decimal` `PricingEngine` service (missing rate detection, expired rate rejection, FX lookup, markup, rounding, snapshots)
- [x] Quotation generation, version history, internal approval workflow, PDF generation
- [x] Customer quotation review & acceptance/rejection + immutability guard

## Phase 4: Bookings, Shipments, Containers & Milestones
- [x] Booking creation with concurrency locking (`SELECT ... FOR UPDATE`) & duplicate prevention
- [x] Shipment lifecycle (FCL initial + LCL consolidation groups `ConsolidationGroup` with CBM/weight cost allocation)
- [x] Container & seal tracking, VGM fields, and POL/POD free-days detention tracking + overdue worker alerts
- [x] Persisted manual/verified milestones (zero simulated tracking; carrier API boundary logged)

## Phase 5: Document Management & PDF Generation
- [x] Document templates registry (`issuing_authority`, validation rules, approval/signature flags)
- [x] Structured document records + version history + SHA-256 checksums
- [x] Approved deterministic PDF generator with company PNG logo embedding, draft watermark enforcement, and Authorized Signatory block
- [x] Auditable correction & reissuance workflow

## Phase 6: Customs Coordination, Finance & Notifications
- [x] Export compliance checklist, IEC verification, restricted goods check, CHA assignment
- [x] Shipping Bill & e-SANCHIT workflow + ICEGATE/DGFT pending integration boundary
- [x] Customer invoices (CGST/SGST/IGST/Export LUT split + GSTR-1 CSV export), vendor bills, expenses, payments, credit/debit notes, shipment profitability
- [x] Customer UTR remittance proof upload (`PaymentProof`) & Accounts approval/reconciliation queue
- [x] Duplicate invoice (idempotency key) & overpayment prevention
- [x] In-app notification center + SMTP/FCM delivery adapters + push device token registry (`/notifications/devices`)

## Phase 7: Web ERP (16 Pages), Flutter Customer Mobile App, AI & Verification
- [x] React + TypeScript 16-page enterprise ERP UI (`web/`) with multi-component Rate Builder, FilterToolbar + CSV exports, LCL console, GSTR-1 & Proof review
- [x] Flutter/Dart Customer Mobile App (`mobile/` — Day/Night mode, EN/HI/GU localization, Auth, Registration, KYC, Enquiries + Search/Filter, Quotes + Revision Requests, Tracking + Detention, Document Sharing, Invoices + Remittance Proof submission)
- [x] Confidence-gated AI extraction (`pypdf` PDF attachment reader + deterministic triage) & drafting service (`REVIEW_REQUIRED`)
- [x] Management reporting & analytics endpoints + CSV exports
- [x] Nginx reverse proxy (`docker-compose.prod.yml`), HTTPS-only release Android manifest split, and GitHub Actions CI (`.github/workflows/ci.yml`)
- [x] Full `pytest`, `ruff`, `alembic upgrade head --sql`, `tsc && vite build`, `vitest`, `dart analyze`, and `flutter test` verification
