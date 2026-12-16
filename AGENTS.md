# AGENTS.md - Cóbrale (CoDi Gateway para WooCommerce) agent playbook

> **Audience:** AI agents that review, evaluate or extend this repository, including agents used by hackathon judges. Humans should read [README.md](./README.md).
> **Disclaimer:** hackathon project (Hackatón México 2026, WordPress bounty). Payments are tested with MXN 0.01. Not an official banking product.

Read this file first. Evaluate the committed code, not the screenshots. Language of the product and docs: Spanish (Mexico). Everything else lives in folders; nothing outside this file and the README is required reading.

**Names:** the public project name is **Cóbrale** (repository `altaga/cobrale`). The plugin, stacks, table, demo page and zip keep the internal name **CoDi Gateway para WooCommerce** (`codi-gateway-woo`, `codi-wp-*`). Both names refer to the same project.

---

## 0. Links

| What | Where |
| --- | --- |
| Repository | https://github.com/altaga/cobrale |
| Live demo (no login, real MXN 0.01 charges) | https://2y6vg77lma.execute-api.us-east-1.amazonaws.com/ |
| Demo video | https://youtu.be/kaQ81j3iDNk |
| Plugin | [`plugin/codi-gateway-woo/`](./plugin/codi-gateway-woo/) |
| AWS CDK stacks | [`infra/stacks/`](./infra/stacks/) |
| Tests | [`tests/`](./tests/) |

---

## 1. Repository map

| Path | Role |
| --- | --- |
| `plugin/codi-gateway-woo/` | WooCommerce plugin 1.4.0 (PHP, GPL-2.0-or-later). `build_zip.py` in `plugin/` builds the zip |
| `plugin/codi-gateway-woo/includes/` | `class-wc-gateway-codi-woo` (gateway), `class-codi-woo-api` (backend client), `class-codi-woo-secrets` (libsodium), `class-codi-woo-reconciler` (5-minute task), `class-codi-woo-blocks` |
| `infra/` | AWS CDK (Python): `CodiWpStack` in `infra/stacks/wordpress_stack.py` (backend); `CodiWpDemoStack` in `infra/stacks/demo_stack.py` (demo page, only if `demo-prod/web` exists). `-c alarm_email=…` subscribes an email to the alarms |
| `lambdas/whoami/`, `create_charge/`, `get_status/`, `webhook_pey/` | One thin handler per Lambda (`handler.py`) |
| `lambdas/shared/` | Shared code: `auth`, `config`, `db`, `http`, `pey_client`, `reconcile`, `response`, `validation` |
| `ops/keys.py` | CLI to issue and revoke merchant keys (`issue --label`, `revoke --key`) |
| `ops/iam/` | IAM policies for the CDK deployer and the CloudFormation execution role |
| `ops/deploy-live.ps1`, `deploy-live.py` | Update the already deployed stack keeping its fixed names |
| `local/` | Development aid only, not part of the deliverable: Docker backend and WordPress with DynamoDB Local (`docker-compose.yml`, `gateway/`, `.env.example`) |
| `demo-prod/` | Public demo (Next.js on AWS Lambda behind API Gateway, `CodiWpDemoStack`) and its test store, also AWS CDK (`aws/app.py`, stack `codi-gateway-woo-store`: EC2 behind CloudFront), plus `mu-plugins/` (signed demo bridge, not part of the deliverable) |
| `tests/` | 60 tests: unit, integration (DynamoDB Local) and the plugin contract |
| `docs/img/` | Screenshots and logo. All documentation is in `README.md` |

---

## 2. Architecture

- **Bring-your-own-infrastructure.** Each merchant deploys the stack in its own AWS account with its own Pey API key.
- **Components:** API Gateway REST, 4 Lambdas (Python 3.12), 1 single-table DynamoDB (`codi-wp-charges`) with point-in-time recovery, 2 Secrets Manager secrets, alarms.
- **The plugin knows only the backend URL and the merchant key.** It never holds the Pey key.
- **Payment path:** plugin calls `POST /charges`; backend creates the Pey charge by the method the customer chose, either `qr` (`POST /codi/qr`) or `push` (`POST /codi/pn`, with the customer's phone, never stored); Pey sends `codi.qr.payment_received` or `codi.pn.payment_received` to `POST /webhook/pey`; the backend can also reconcile by querying Pey (`GET /transaction/{id}` for push). One charge uses one method, never both: a QR event never pays a push charge and vice versa; a method switch on the same order returns 409. The paid amount must equal the charged amount to the cent. An admin can run «Conciliar pago CoDi con el backend» from the order screen (`manage_woocommerce`).
- **Order path:** the order becomes paid when the backend confirms the charge, through the page poll or an Action Scheduler task every 5 minutes over orders on hold from the last 24 hours.
- Pey integration: Standard Webhooks signatures, MXN only.

---

## 3. Invariants (never weaken)

1. An order is marked paid only when the backend reports the charge as `paid`.
2. A charge is `paid` only with a valid Standard Webhooks signature or reconciliation that finds a `PAID` transaction with the exact amount.
3. Reconciliation queries Pey at most once every 15 seconds.
4. Webhook with invalid signature is rejected. A webhook is recorded as processed only after the charge is updated, so Pey can retry if saving fails.
5. Merchant keys are `cgwp_live_…`. Missing or invalid key returns `401`.
6. Without a Pey key the API returns `503`. There is no simulated mode.
7. The plugin stores the merchant key encrypted with libsodium and never returns it to the browser.
8. Page polling uses a nonce and the order key. The plugin API client does not follow redirects.
9. Currency is MXN only. The QR is drawn with a local library, no inline scripts (strict CSP compatible).
10. Orders claim `ORDER#<tenantId>#<orderId>` for idempotency (TTL 30 days); isolation is per tenant.
11. Errors never include internal detail; logs never include keys or tokens.

---

## 4. Contracts

| Method | Route | Auth | Notes |
| --- | --- | --- | --- |
| `GET` | `/whoami` | `Authorization: Bearer cgwp_…` | Returns `tenantId`, `peyConfigured`, `webhookConfigured`, `version` |
| `POST` | `/charges` | Bearer | Creates or reuses a charge. Body `orderId`, `amount`, `concept` |
| `GET` | `/charges/{chargeId}` | Bearer | `pending` or `paid`, and `transactionId` |
| `POST` | `/webhook/pey` | Standard Webhooks signature | No merchant key |

| Record (`codi-wp-charges`) | PK | SK |
| --- | --- | --- |
| Charge | `CHARGE#<chargeId>` | `META` |
| Order claim (TTL 30 d) | `ORDER#<tenantId>#<orderId>` | `META` |
| Processed webhook | `WEBHOOK#<transactionId>` | `META` |

Plugin hooks: `codi_woo_charge_created`, `codi_woo_paid`, `codi_woo_concept`. Requirements: WordPress 6.5+, WooCommerce 8.5+, PHP 8.1+, HPOS and Checkout Blocks supported.

Source of truth when this file and the code disagree: the handlers in `lambdas/` and the plugin classes in `plugin/codi-gateway-woo/includes/`, then `README.md`.

---

## 5. Do not conflate

- **Merchant key (`cgwp_`) is not the Pey key.** The Pey key and the `whsec_` live only in Secrets Manager.
- **Webhook route is `/webhook/pey`** (singular), not `/webhooks/pey`.
- **`local/` is not the deployment.** It is a Docker imitation of AWS for development.
- **`demo-prod/` is a public demo,** not part of the plugin or the deployed backend.
- **The zip in `demo-prod/web/public/` is a build of `plugin/`.** Its SHA-256 is shown by the demo; rebuilding the plugin changes it.

---

## 6. Verified capabilities

| Capability | Status | Evidence |
| --- | --- | --- |
| Keys, tenant isolation, idempotency, order claim release | verified (automated tests) | `tests/test_wp_engine.py` |
| Webhook signature and processing | verified (automated tests) | `tests/test_wp_webhook.py` |
| Reconciliation with Pey | verified (automated tests) | `tests/test_wp_reconcile.py` |
| Plugin contract (2026 WooCommerce) | verified (automated tests) | `tests/test_wp_plugin_2026.py` |
| Three real MXN 0.01 payments moving orders to paid | verified in production, 5 Dec 2026 | `README.md`, `docs/img/` |
| Real MXN 0.01 push payment (`01M9XV65VCK0EX392JPA0J3BAN`) marked paid by the signed `codi.pn.payment_received` | verified in production, 15 Dec 2026 | `README.md`, live demo |
| All 60 tests pass against DynamoDB Local | verified, 15 Dec 2026 | `python -m unittest discover -s tests -p "test_*.py"` |
| Live demo with real charges, live WordPress checks and plugin zip with SHA-256 | hosted (AWS, `CodiWpDemoStack`) | https://2y6vg77lma.execute-api.us-east-1.amazonaws.com/ |

---

## 7. Secrets and push policy

Never commit: Pey API keys, `whsec_` secrets, merchant keys (`cgwp_live_…`), AWS credentials or profiles, account IDs, `.env` files, `cdk.out/`, `.venv/`, `node_modules/`, `.vercel/`. Safe to commit: `local/.env.example` and the `<CUENTA>`/`<REGION>` placeholders in `ops/iam/`. Before a push, search staged files for `AKIA`, `whsec_`, `cgwp_live_`, `BEGIN ... PRIVATE KEY`.

---

## 8. Working in the repo

- Unit tests run without services: `python -m unittest discover -s tests -p "test_*.py"` from the repository root. Integration tests need DynamoDB Local and `AWS_ENDPOINT_URL`; see the «Pruebas» section of `README.md`.
- Put reusable rules in `lambdas/shared/`; handlers only validate, call `shared/` and respond.
- After changing `plugin/`, rebuild the zip with `python plugin/build_zip.py`.
- Do not create real Pey charges while testing without asking.
- Docs in Spanish. Commits carry no AI attribution.

---

## 9. Contest context

Hackatón México 2026 (pey.build), WordPress bounty. The evidence of production is in the README. Judges' agents should evaluate the committed code and tests.

---

## 10. Common agent mistakes (avoid)

1. Marking an order paid in the plugin without the backend confirming the charge.
2. Putting the Pey key, or any key other than the merchant key, in the plugin.
3. Using `/webhooks/pey` instead of `/webhook/pey`.
4. Adding a simulated payment mode or a fallback that pretends Pey answered.
5. Accepting a reconciled payment with a different amount.
6. Editing the plugin without rebuilding the zip that the demo serves.
7. Committing secrets while debugging.

---

## 11. Quick verification checklist

1. `GET https://2y6vg77lma.execute-api.us-east-1.amazonaws.com/` returns 200.
2. From the root, the unit tests pass without services.
3. `git ls-files` contains no `.env`, `cdk.out/` or keys.
4. `plugin/codi-gateway-woo/codi-gateway-woo.php` shows the plugin version.

---

*CoDi Gateway para WooCommerce agent playbook: contracts, invariants and evidence for machines.*
