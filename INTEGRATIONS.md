# External Integrations & Verification Boundaries

## Integration Principle
**No mock API is ever presented as a live external integration in production paths.**
Every external integration without active production credentials runs in an explicit `PENDING_AUTHORIZED_INTEGRATION` state and logs attempts cleanly to `integration_logs`.

## Integration Inventory

| System | Purpose | Current Implementation State | Authorization & Operational Requirement |
| :--- | :--- | :--- | :--- |
| **ICEGATE** (`https://www.icegate.gov.in/`) | Shipping Bill status, e-SANCHIT IRN coordination, LEO confirmation | **Workflow & Schema Ready — External API Pending** | Requires registered Indian exporter/CHA ICEGATE digital signature (DSC) & authorized EDI/API access; no public unauthenticated filing API exists |
| **DGFT** (`https://www.dgft.gov.in/`) | IEC verification, HS export policy / SCOMET reference | **Verification Record Workflow Ready — External API Pending** | Authorized exporter/CHA portal or approved verification provider credentials required; manual verification evidence upload supported now |
| **CBIC** (`https://www.cbic.gov.in/`) | Customs tariff, drawback / RoDTEP reference | **Reference Recording Ready — External Lookup Pending** | Customs Coordinator enters verified tariff/notification citations and attaches supporting evidence |
| **Shipping Line / Carrier APIs** (INTTRA / Maersk / MSC / CMA CGM / Hapag-Lloyd) | Automated booking requests, container tracking milestones, VGM submission | **Adapter Interface + Manual Verified Entry Ready — Carrier Keys Pending** | Requires bilateral carrier/INTTRA API onboarding & SCAC credentials; manual verified milestones work immediately without fabricated events |
| **Object Storage (S3 / MinIO)** | KYC documents, commercial invoices, packing lists, generated PDFs | **Implemented** | Uses MinIO in Docker Compose; configurable to AWS S3 / GCS in `.env` |
| **AI Extraction / Drafting Provider** | OCR/PDF text extraction (`pypdf`) from enquiry attachments, enquiry triage, draft customer emails | **Deterministic PDF Extraction Active; External LLM Pending** | `pypdf` extracts embedded text from PDFs locally; set `AI_API_KEY` and provider settings for cloud LLM enrichment; low-confidence results remain gated behind human `REVIEW_REQUIRED` |
| **Transactional Email (SMTP)** | Password reset emails, quotation/invoice alerts | **Adapter Ready — `PENDING_AUTHORIZED_CREDENTIALS`** | Set `SMTP_ENABLED=true`, `SMTP_HOST`, `SMTP_FROM_EMAIL`, and credentials in `.env`; attempts log safely to `integration_logs` when disabled |
| **Mobile Push Notifications (FCM)** | Push notifications on quote/shipment/payment updates (`/notifications/devices` token registry active) | **Token Registry & Adapter Ready — `PENDING_AUTHORIZED_CREDENTIALS`** | Register Firebase service credentials (`FCM_ENABLED=true`, `FCM_PROJECT_ID`, `FCM_SERVER_KEY`); Android release builds require HTTPS endpoint |
| **Automated DB Backups** | Scheduled `pg_dump` snapshots + restore verification | **Script & Compose Job Ready** | Configure retention schedule and off-site encrypted bucket target in production |
