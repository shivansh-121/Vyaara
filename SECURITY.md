# Security Architecture — Vyaara Freight Forwarding ERP

## 1. Threat Model & Defense Controls
Given the commercial, financial, and customs sensitivity of international sea exports, the system enforces defense-in-depth across identity, authorization, data integrity, storage, and auditability.

## 2. Authentication & Session Security
- **Password Hashing**: Argon2id (`argon2-cffi` via `passlib`/native `argon2`) with per-user cryptographic salt and memory-hard parameters.
- **Brute-Force Protection**: Per-account failed attempt counter with configurable temporary lockout (`locked_until`) and audit logging on `LOGIN_FAILED` / `ACCOUNT_LOCKED`.
- **Session Lifecycle**: Short-lived signed JWT access tokens + database-persisted opaque refresh tokens (`user_sessions` storing SHA-256 hash only). Logout and admin revocation immediately invalidate sessions server-side.
- **Password Reset**: Cryptographically random reset tokens stored only as SHA-256 hashes with 30-minute expiry and single-use enforcement.

## 3. Authorization & Multi-Tenant Customer Isolation
- **Backend-Enforced RBAC**: Every route enforces permission dependencies (e.g., `require_permissions("pricing:write")`) independent of frontend UI state.
- **Customer Row-Level Isolation**: Users with role `Customer` can access only records linked to their `user.customer_id`. Attempting to query another customer's enquiry, quotation, shipment, document, or invoice returns `403 Forbidden` and logs an authorization denial event.
- **Dual Control / Approval Gates**: Sensitive actions (low-margin quotes, provisional quotes, invoice issuance, credit/debit notes, document official issuance, customs submission prep) generate `approval_requests` requiring authorized role sign-off.

## 4. Financial & Document Integrity Controls
- **No Float Arithmetic**: Monetary amounts and exchange rates use `Decimal` exclusively; Pydantic validates string/decimal inputs and rejects `NaN`/`Infinity`.
- **Immutable Ledger & Snapshot Rules**:
  - Accepted quotations cannot be altered in place.
  - Issued invoices cannot be updated; adjustments occur exclusively via Credit/Debit Notes linked to `parent_invoice_id`.
  - Document files store SHA-256 checksums (`sha256_hash`) on upload and PDF generation to detect tampering.
- **Idempotency**: Financial invoice issuance supports `idempotency_key` and transactional `SELECT ... FOR UPDATE` sequences to prevent duplicate invoices or booking collisions under concurrency.

## 5. API, Storage & Transport Hardening
- Strict CORS origin allowlist configured via environment variables.
- Request-ID correlation middleware + structured JSON logs excluding passwords, JWTs, bank credentials, and PII secrets.
- File upload validation: MIME inspection, extension allowlist, size limits, sanitized filenames, and private object keys in MinIO/S3 (no direct public bucket listing).
- Security headers on web responses (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, CSP template for production proxy).
