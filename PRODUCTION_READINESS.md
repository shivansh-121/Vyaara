# Production Readiness Checklist

## 1. Unavailable Business Information Required Before Commercial Go-Live
The software intentionally does **not** hardcode commercial or regulatory defaults. An administrator must configure the following via **System Settings** / **Rate Management**:
- [ ] Company legal name, trade name, registered Surat office address
- [ ] Validated GSTIN, PAN, and DGFT Import Export Code (IEC)
- [ ] Authorized bank account details (Beneficiary, Account No., IFSC, SWIFT) for invoices
- [ ] Approved company logo and signed document templates (Commercial Invoice, Packing List, Shipping Instructions, HBL)
- [ ] Confirmed Ports of Loading (e.g., Hazira / Mundra / Nhava Sheva) and Discharge (e.g., Jebel Ali)
- [ ] Live Carrier & Vendor contracts and verified rate cards with explicit validity windows
- [ ] Verified RBI / bank / treasury FX exchange rates with source attribution
- [ ] Approval margin thresholds and invoice numbering sequences

## 2. Infrastructure & Security Readiness
- [ ] Replace `.env` development secrets (`JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, `S3_SECRET_KEY`) with high-entropy secrets in a secrets manager
- [ ] Mount TLS certificates (`fullchain.pem`, `privkey.pem`) in Nginx (`infra/nginx/default.conf` / `docker-compose.prod.yml`) or terminate TLS at Load Balancer for Web, API, and Mobile HTTPS traffic
- [ ] Build Android release APK/AAB with `flutter build appbundle --dart-define=API_BASE_URL=https://api.yourcompany.com/api/v1` and a production signing keystore (`AndroidManifest.xml` enforces `usesCleartextTraffic="false"` in release builds)
- [ ] Configure strict `CORS_ORIGINS` allowlist
- [ ] Enable automated encrypted PostgreSQL backups (`infra/postgres/backup.sh`) and run a restore drill
- [ ] Verify MinIO / S3 bucket private access policy (no anonymous read)
- [ ] Configure production SMTP (`SMTP_ENABLED=true`) and FCM (`FCM_ENABLED=true`) credentials for password resets and customer notifications
- [ ] Confirm `ALLOW_DEV_SEED=false` in production environment (default in `docker-compose.prod.yml`)

## 3. Operational & Compliance Sign-Off
- [ ] Run `pytest` financial precision & regression test suite (`100% pass`)
- [ ] Run RBAC & customer isolation security suite (`100% pass`)
- [ ] Validate end-to-end India -> Dubai sea export dry run using non-production test tenant before onboarding first live shipper
- [ ] Obtain Customs Coordinator sign-off on CHA / ICEGATE manual filing handoff SOP
