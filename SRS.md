# Software Requirements Specification (SRS) — Vyaara Freight Forwarding ERP

## 1. Purpose & Initial Commercial Scope
Vyaara automates end-to-end commercial, operational, documentation, customs coordination, and financial workflows for an Indian freight forwarding company specializing initially in **Sea Export (FCL first, LCL-ready)** from **Surat, Gujarat, India** (configurable origin ports) to **Dubai / Jebel Ali, UAE** (configurable destination ports).

## 2. User Roles & Authorization Matrix

| Role | Scope & Primary Responsibilities |
| :--- | :--- |
| **Super Administrator** | Full platform governance, company configuration, roles/permissions, system settings, audit log inspection, backup verification |
| **Company Administrator** | Company legal/GST/IEC/bank settings, ports/carriers/currency setup, user onboarding, approval threshold overrides |
| **Operations Manager** | Booking confirmation, shipment lifecycle, carrier/vessel/voyage assignment, container/seal tracking, milestone verification, operational approvals |
| **Documentation Executive** | Commercial Invoice / Packing List cross-check, Shipping Instructions, VGM, Certificate of Origin workflow, Draft/Final BL workflows, document versioning |
| **Sales Executive** | Customer onboarding, enquiry qualification, rate lookup, quotation preparation, margin check within approval thresholds, sending offers |
| **Accounts Executive** | Customer invoicing, vendor bill verification, expense allocation, payment receipts/disbursements, credit/debit notes, shipment P&L reconciliation |
| **Customs Coordinator** | IEC verification, HS code & restricted goods checks, Shipping Bill prep, e-SANCHIT upload tracking, CHA assignment, customs exam & LEO tracking |
| **Customer** | Mobile/portal access restricted strictly to own company data: profile/KYC, enquiry creation + attachments, quote review/acceptance, live milestones, documents, invoices |

## 3. Functional Modules

### Module A: Authentication, Sessions & RBAC
- Argon2id password hashing; brute-force lockout/throttling; JWT access tokens + database-backed `user_sessions` (revocable refresh tokens).
- Password reset flow using cryptographically random time-limited hashed tokens.
- Every endpoint validates authenticated user, active session, role permission code, and object-level scope.

### Module B: Customer Relationship Management (CRM)
- Customer registration (staff-created or self-registered mobile account pending KYC verification).
- Legal profile, GSTIN format & state code validation, 10-character DGFT IEC validation, registered/billing/pickup addresses, multiple contacts, KYC document storage, customer-specific commercial terms, and full interaction/shipment history.

### Module C: Enquiry Management
- Capture shipper, consignee, origin city/port, destination city/port, cargo description, cargo category, HS code, package count, gross/net weight (KG), dimensions/volume (CBM), container requirements (`20GP`, `40GP`, `40HC`, `20RF`, `40RF`, or `LCL` CBM/KG), cargo value + currency, Incoterms (`EXW`, `FCA`, `FOB`, `CFR`, `CIF`, `DAP`, `DDP`), DG declaration (UN/IMDG class if applicable), and preferred sailing date.
- Attachments (Commercial Invoice, Packing List, MSDS, etc.) stored via object storage with SHA-256 checksums.

### Module D: Deterministic Freight Pricing Engine
- Separated `PricingEngine` service computing exclusively with `Decimal`.
- Inputs: active `rate_cards` and `rate_components` (carrier ocean freight, origin THC, destination THC, documentation, customs brokerage, inland haulage from Surat, port charges, BAF/CAF/LSS surcharges, minimum charges, customer-specific tariffs, company markup rules, FX `exchange_rates`, and configured GST/tax rules).
- Validations:
  - Reject final confirmed quotation if required components for the selected Incoterm/mode are missing or expired on the pricing date.
  - Reject currency conversion when no non-expired exchange rate exists for the source/target currency pair.
  - Label every charge item explicitly as `INCLUDED`, `EXCLUDED`, `ESTIMATED`, or `UNVERIFIED`.
  - Version every calculation with full input snapshot (`quotation_versions`).

### Module E: Quotation Management
- Unique configurable quotation numbering (`company.quotation_number_prefix` + sequence).
- Clear display of included services, excluded services, conditions, payment terms, validity date, taxes, and grand total.
- Internal approval gate (`approval_requests`) triggered automatically when margin falls below threshold, rate contains `ESTIMATED`/`UNVERIFIED` items, or discount exceeds threshold.
- Customer acceptance/rejection workflow (from mobile app or authorized staff recording signed acceptance) locks the quotation version and enables conversion to Booking.

### Module F: Shipment & Booking Management
- Convert `ACCEPTED` quotation into a `bookings` record, then into `shipments` with unique shipment reference.
- Track POL, POD, carrier, vessel, voyage, booking reference, container numbers (ISO 6346 check-digit validator warning/verification), seal numbers, ETD/ATD/ETA/ATA, status transitions, attached documents, allocated costs, and milestones.
- Extensible container/consolidation structure supporting `FCL` container rows and `LCL` package/CBM consolidation lines.

### Module G: Document Management
- Structured metadata for each document type (`COMMERCIAL_INVOICE`, `PACKING_LIST`, `SHIPPING_INSTRUCTIONS`, `SHIPPING_BILL_SUPPORT`, `HOUSE_BL`, `MASTER_BL`, `CERTIFICATE_OF_ORIGIN`, `VGM_DECLARATION`, `BOOKING_CONFIRMATION`, `CARGO_MANIFEST`, `INSURANCE_CERTIFICATE`, `E_WAY_BILL`, `CUSTOMS_SUPPORTING`, `PROOF_OF_DELIVERY`).
- Required metadata per document: `issuing_authority`, `responsible_party`, `data_source`, `validation_rules`, `approval_requirements`, `version`, `signature_required`, `issuance_status`.
- Deterministic PDF generation (ReportLab / WeasyPrint) from company-approved templates with clear `DRAFT — NOT AN OFFICIAL CARRIER/CUSTOMS DOCUMENT` watermarks until authorized issuance.

### Module H: Customs Coordination (India Export / UAE Import Readiness)
- Export compliance checklist per shipment (`IEC_VERIFIED`, `AD_CODE_REGISTERED`, `HS_CODE_RESTRICTED_CHECK`, `SCOMET_CHECK`, `INVOICE_PACKING_MATCH`, `E_SANCHIT_IRN_UPLOADED`, `SHIPPING_BILL_FILED`, `CUSTOMS_EXAMINATION`, `LEO_GRANTED`).
- Records CHA (Customs Broker) assignment, Shipping Bill number/date (entered by authorized coordinator or verified channel — never invented), examination status, duty drawback/RoDTEP reference notes, and clearance status.
- External ICEGATE/DGFT/CBIC integrations explicitly tracked as `PENDING_AUTHORIZED_CREDENTIALS` unless configured with verified credentials.

### Module I: Shipment Tracking
- Real persisted milestone timeline (`BOOKING_CREATED`, `EMPTY_CONTAINER_PICKUP`, `FACTORY_STUFFING`, `GATE_IN_POL`, `CUSTOMS_CLEARED_LEO`, `VESSEL_LOADED`, `VESSEL_DEPARTED`, `TRANSSHIPMENT`, `VESSEL_ARRIVED_POD`, `DISCHARGED`, `DELIVERED`).
- Manual verified milestone updates + extensible carrier connector interface (`integration_logs`). Zero simulated events.

### Module J: Finance & Accounting
- Customer invoices (`invoices` + `invoice_items`) linked to shipment & approved quote/extras; duplicate invoice prevention via idempotency keys & unique constraints on `(invoice_number)` and controlled billing per shipment/type.
- Vendor bills (`vendor_bills`) and operational `expenses` allocated directly to shipments for real-time gross margin & net profitability (`Revenue - Direct Costs`).
- Multi-currency ledger with realized/booked FX rate recording, payments (`payments`), Credit/Debit Notes for post-issuance adjustments, and outstanding balance calculation.

### Module K: AI Assisted Automation (Strictly Guarded)
- Automated text/OCR extraction from uploaded Commercial Invoices / Packing Lists, email enquiry triage, missing-field detection, document cross-check warnings (e.g., weight mismatch between Invoice and Packing List), and customer update drafts.
- All outputs include JSON schema validation, confidence score `[0.0, 1.0]`, and mandatory human approval before applying to business records.

### Module L: Customer Mobile App (Flutter/Dart)
- Dedicated mobile experience for `Customer` accounts connected to the live FastAPI API:
  - Secure login, registration, password reset, KYC upload & status.
  - Create & track export enquiries with attachment uploads.
  - View transparent itemized quotes (included/excluded/estimated/unverified), download quote PDF, approve/reject with audit timestamp.
  - Track live shipment milestones, vessel/container details, download verified documents, and inspect invoices & outstanding balances.
