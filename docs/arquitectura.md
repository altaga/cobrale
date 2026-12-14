# Arquitectura — CoDi Gateway para WooCommerce

## Objetivo

Pasarela WooCommerce independiente que cobra con CoDi vía Pey y confirma el pedido cuando el backend verifica el pago. Modelo de entrega BYO: el comercio despliega el motor en su cuenta AWS y usa su propia llave de Pey.

## Vista general

```mermaid
flowchart TB
  Checkout["Checkout WooCommerce<br/>(Clásico o Blocks)"] --> Plugin["Plugin codi-gateway-woo<br/>WC_Payment_Gateway + Blocks"]
  Plugin -->|"POST /charges (Bearer cgwp_)"| API["API Gateway + Lambda"]
  ThankYou["Confirmación + AJAX"] -->|"poll (nonce + order_key)"| Plugin
  Cron["Action Scheduler (5 min)"] -->|revisa pedidos en espera| Plugin
  Plugin --> API
  API --> Pey["Pey CoDi"]
  API -.->|"conciliación: GET /transaction/codi/qr/{id}"| Pey
  Pey -->|"POST /webhook/pey (Standard Webhooks)"| WH["webhook_pey"]
  WH --> DDB[(codi-wp-charges)]
  API --> DDB
```

## Capas

| Capa | Tecnología | Responsabilidad |
| --- | --- | --- |
| Tienda | WordPress 6.5+, PHP 8.1+, WooCommerce 8.5+, HPOS, Checkout Blocks | UI, meta del pedido, AJAX con nonce y clave del pedido |
| Cliente API (plugin) | `Codi_Woo_API` | HTTP al backend, sin redirecciones, Bearer, errores tipados |
| Secretos (plugin) | `Codi_Woo_Secrets` | Llave de comercio cifrada con libsodium |
| Backend | Lambda Python 3.12 + API Gateway REST | Auth por llave, cobros, estado, webhook |
| Secretos (backend) | AWS Secrets Manager | Llave de Pey y `whsec_` del webhook (caché 5 min) |
| Datos | DynamoDB single-table, PITR | Cobros, claims de pedido, webhooks, llaves |

## Esquema DynamoDB (`codi-wp-charges`)

| Registro | PK | SK |
| --- | --- | --- |
| Cobro | `CHARGE#<chargeId>` | `META` |
| Claim de pedido (idempotencia, TTL 30 d) | `ORDER#<tenantId>#<orderId>` | `META` |
| Webhook procesado | `WEBHOOK#<transactionId>` | `META` |
| Llave de comercio | `KEY#<sha256>` | `META` |

GSI: `GSI-NumRef`, `GSI-PeyQrId`.

## Flujo de estados

```
(sin cobro) --POST /charges--> pending --(webhook de Pey o conciliación)--> paid
```

Transición condicional (`ConditionExpression`):

- `pending → paid` solo si el monto coincide y el estado sigue en `pending`. El webhook tolera ±0.01 MXN; la conciliación exige el monto exacto.

## Conciliación (respaldo del webhook)

`GET /charges/{chargeId}` sobre un cobro propio en `pending` consulta en Pey las transacciones de su QR (`shared/reconcile.py`), como máximo una vez cada 15 s por cobro. Solo acepta una transacción `PAID` por el monto exacto. Ante cualquier error el cobro se queda en `pending`.

En WooCommerce: pedido `on-hold` → `payment_complete()` al detectar `paid`, una sola vez (`codi_woo_paid`).

## Creación de cobros

1. Valida llave (hash SHA-256, no revocada) → `tenantId`.
2. Valida y limita el body (máx. 8 KB), `orderId`, `amount`, `concept`.
3. Si el pedido ya tiene cobro, lo devuelve (mismo monto) sin llamar a Pey.
4. Reclama `ORDER#<tenant>#<orderId>` con escritura condicional; dos peticiones simultáneas no crean dos cobros.
5. Llama a Pey (`POST /codi/qr`, MXN, `numRef`). Si Pey o DynamoDB fallan, libera el claim y responde `502`/`503`.

## Seguridad

| Control | Dónde |
| --- | --- |
| Llave de comercio solo como hash; revocación con `revoked` | `shared/auth.py`, `shared/db.py`, `ops/keys.py` |
| Ownership (BOLA): un cobro de otro comercio responde `404` | `get_status` |
| Fail-closed: sin secreto de Pey → `503`; firma inválida → `401` | `shared/config.py`, `webhook_pey` |
| Webhook con Standard Webhooks; deduplicado por `transactionId` | `webhook_pey` |
| Plugin: AJAX con nonce **y** clave del pedido (`hash_equals`) | `class-wc-gateway-codi-woo.php` |
| Plugin: llave cifrada, nunca en HTML ni en respuestas | `class-codi-woo-secrets.php` |
| Plugin: `http://` solo en local con `CODI_WOO_ALLOW_HTTP` | `class-codi-woo-api.php` |
| Sin CORS en API Gateway (la tienda llama al backend desde PHP) | `infra/stacks/wordpress_stack.py` |
| Límites: throttling de stage, body de 8 KB | `infra`, `shared/http.py` |

## Plugin (v1.3.0 — estándares WooCommerce 2026)

Clasificación oficial: **WooCommerce Payment Gateway Extension** (pasarela asíncrona QR sin manejo de tarjetas / fuera de alcance PCI SAQ-D), con registro dual para Checkout clásico (`WC_Payment_Gateway`) y **Checkout Blocks** (`AbstractPaymentMethodType`).

| Archivo | Rol |
| --- | --- |
| `codi-gateway-woo.php` | Bootstrap, `Requires Plugins: woocommerce`, HPOS + `cart_checkout_blocks`, privacidad, assets |
| `includes/class-codi-woo-blocks.php` | Integración servidor para WooCommerce Checkout Blocks (`AbstractPaymentMethodType`) |
| `assets/js/codi-woo-blocks.js` | Registro cliente (`wc.wcBlocksRegistry.registerPaymentMethod`) con `content` y `edit` |
| `includes/class-codi-woo-api.php` | Cliente HTTP del backend (`wp_safe_remote_*` en prod, `Idempotency-Key`) |
| `includes/class-codi-woo-secrets.php` | Cifrado de la llave de comercio (libsodium) |
| `includes/class-wc-gateway-codi-woo.php` | Pasarela, ajustes, `wc_get_logger`, checkout, confirmación sin `<script>` inline, AJAX |
| `includes/class-codi-woo-reconciler.php` | Job de Action Scheduler cada 5 min |
| `assets/js/codi-woo-checkout.js` | QR, polling de 3 s, lectura `data-*` CSP-safe |
| `assets/css/codi-woo.css` | Estilos de la tarjeta QR y estados de confirmación |
| `uninstall.php` | Borra ajustes y llave cifrada |
| `build_zip.py` (en `plugin/`) | Empaqueta el ZIP instalable (`codi-gateway-woo-1.3.0.zip`) |

Reglas del plugin:

- Solo MXN (opción activable).
- Al guardar ajustes se verifica `GET /whoami`; se informa si Pey no está configurado en el backend.
- El método de pago no aparece si falta URL o llave.
- El reintento de checkout reutiliza el cobro existente.

## Separación de IP

Prefijos `codi-wp-*`, slug `codi-gateway-woo`, gateway ID `codi_gateway_woo`. Sin código compartido con otros proyectos.

## Límites conocidos

- `numRef` de 6 dígitos puede colisionar a volumen alto.
- La conciliación ocurre solo cuando la tienda pregunta por el cobro: la página de confirmación abierta o la revisión de Action Scheduler (pedidos en espera de las últimas 24 h). Pasado ese plazo, un pago sin webhook queda pendiente hasta que se consulte.
- **Verificado en vivo:** WordPress 6.7.2 + WooCommerce 9.8.5 + `codi-gateway-woo` 1.3.0: registro en `WC_Payment_Gateways` y en el `PaymentMethodRegistry` de Checkout Blocks, HPOS y Blocks declarados, fail-closed sin llave.
- **Verificado en producción (5 dic 2026):** pedido creado con el método de pago del módulo → QR de Pey → pago real de $0.01 MXN → pedido pagado en WooCommerce (la conciliación lo confirmó primero; el webhook de Pey llegó unos segundos después y el backend respondió 200).
- **No verificado todavía:** el mismo recorrido haciendo clic por el checkout en un navegador (la demo crea el pedido mediante una API de prueba firmada).
