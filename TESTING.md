# Testing & Quality Assurance Strategy

## 1. Automated Test Layers

| Layer | Tooling | Scope |
| :--- | :--- | :--- |
| **Backend Unit & Financial Precision** | `pytest` | Deterministic `Decimal` pricing calculations, currency conversion, rounding modes, minimum charges, expired rate rejection, missing component blocking, margin calculation, GST breakdown |
| **Pricing Regression Suite** | `pytest` | Independently hand-verified reference test cases for India -> Jebel Ali 20GP/40GP/40HC FCL and LCL scenarios; fails CI on any 0.01 variance |
| **Database Constraints & Concurrency** | `pytest` + PostgreSQL / SQLAlchemy | FK restrict checks, unique constraints, duplicate invoice prevention, concurrent booking creation (`SELECT ... FOR UPDATE`) |
| **RBAC & Security Tests** | `pytest` | Unauthenticated denial, cross-customer data isolation, privilege escalation attempts, locked account rejection, revoked session rejection |
| **End-to-End Business Workflow** | `pytest` | Full lifecycle: Customer enquiry -> Rate verification -> Quotation calculation & snapshot -> Approval -> Customer acceptance -> Booking -> Shipment & container -> Document draft/approval/PDF -> Customs checklist -> Invoice & payment reconciliation |
| **Web Frontend Tests** | `vitest` + Testing Library | Enterprise login shell, `FilterToolbar` interactions, CSV export escaping, API error formatting |
| **Mobile App Tests** | `flutter test` | Dart `Decimal` serialization, Day/Night + EN/HI/GU localization & persistence, `PaymentProofModel`, `SearchFilterBar`, `QuotationDetailScreen` |
| **Continuous Integration** | `.github/workflows/ci.yml` | Runs Ruff, PostgreSQL 16 + Alembic migration, `pytest`, `tsc && vite build`, `vitest`, `dart analyze --fatal-infos`, and `flutter test` on push/PR |

## 2. Running Test Suites

```bash
# Backend tests (from backend/)
uv run pytest -v

# Web frontend tests (from web/)
npm test

# Flutter mobile tests (from mobile/)
flutter test
```
