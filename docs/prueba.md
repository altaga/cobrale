# Guía de prueba — CoDi Gateway para WooCommerce

Esta guía separa lo que se puede verificar **sin** llave de Pey (estructura, seguridad, errores explícitos) de lo que requiere **una llave real de Pey** (pago QR de extremo a extremo). No hay modo simulado: si falta la llave de Pey, el backend responde con error, no con un pago falso.

## 1 · Verificación automática (sin Docker de la tienda)

```bash
docker run --rm --add-host=host.docker.internal:host-gateway -v "<proyecto>:/repo" -w /repo python:3.12-slim \
  sh -c "pip install -q -r lambdas/requirements.txt && python -m unittest discover -s tests -p 'test_*.py'"
```

Con DynamoDB Local en `localhost:8000` (crea antes las tablas con `local/create_tables.py`) añade `-e AWS_ENDPOINT_URL=http://host.docker.internal:8000 -e AWS_ACCESS_KEY_ID=local -e AWS_SECRET_ACCESS_KEY=local`. Sin ese endpoint, las pruebas de integración se omiten (se reportan como `skipped`).

Lint del plugin:

```bash
docker run --rm -v "<proyecto>/plugin/codi-gateway-woo:/app" -w /app php:8.2-cli \
  sh -c 'for f in codi-gateway-woo.php uninstall.php includes/*.php; do php -l "$f" || exit 1; done'
```

Empaquetado:

```bash
cd plugin && python build_zip.py
```

## 2 · Smoke del backend local (sin llave de Pey)

Stack local: `docker compose -f local/docker-compose.yml up --build`. API en `http://127.0.0.1:4102`.

```powershell
$API = "http://127.0.0.1:4102"
$KEY = "cgwp_live_<tu-llave-local>"   # emítela con ops/keys.py contra DynamoDB Local
$H   = @{ Authorization = "Bearer $KEY" }

# Sin llave: 401
Invoke-RestMethod -Uri "$API/whoami"  # debe fallar con 401

# Con llave: identidad y estado de configuración
Invoke-RestMethod -Uri "$API/whoami" -Headers $H   # peyConfigured = false hasta cargar la llave de Pey

# Sin llave de Pey: 503 explícito, y el pedido no queda reclamado
Invoke-RestMethod -Method POST -Uri "$API/charges" -Headers $H -ContentType "application/json" `
  -Body '{"orderId":"1001","amount":1.5,"concept":"Pedido de prueba"}'
```

Resultado esperado sin Pey: `503` con mensaje de configuración. Eso es correcto: el sistema no inventa un cobro.

## 3 · Smoke con llave de Pey real

Requiere `PEY_SECRET_ID` y `PEY_WEBHOOK_SECRET_ID` con valores reales. Con eso:

1. `POST /charges` → `201` con `chargeId` y `qrString` CoDi.
2. Escanear el QR con una app bancaria CoDi (en MXN).
3. Pey llama a `POST /webhook/pey` (firma Standard Webhooks). El cobro pasa a `paid`.
4. `GET /charges/{chargeId}` → `status = paid` y `transactionId`.

Negativos que deben cumplirse: webhook con firma inválida → `401`; `GET` de otro comercio → `404`; llave revocada → `401`.

## 4 · Checkout en WordPress

1. Plugins: WooCommerce y **CoDi Gateway para WooCommerce** activos. Moneda MXN.
2. WooCommerce → Ajustes → Pagos → CoDi Gateway.
3. URL del backend (`https://…/prod` en AWS; `http://wordpress-api:8080` en Docker con `CODI_WOO_ALLOW_HTTP` en `wp-config.php`).
4. Pega la llave de comercio `cgwp_live_…` y guarda.
5. Debe aparecer «Conexión verificada con el backend». Si además aparece «aún no tiene la llave de Pey», carga `PEY_SECRET_ID` en el backend.
6. Producto simple → checkout → **Pago con CoDi (QR)**.
7. Confirmación: QR visible, «Esperando pago…». Tras el webhook, «¡Pago recibido! Tu pedido quedó confirmado.»
8. Admin: pedido en *Pagado* con nota «Pago CoDi confirmado. transactionId: …».

Sin llave de Pey real, el paso 7 no llega a «pagado»: el pedido queda en espera. Es el comportamiento esperado, no un fallo del plugin.

## 5 · Checklist

- [x] Tests Python WordPress OK (motor, contrato 2026 del plugin, firma de webhook, DynamoDB Local)
- [x] Registro del método en Checkout Blocks y en WooCommerce (verificado en vivo con WooCommerce 9.8.5)
- [x] `php -l` OK en todos los archivos del plugin
- [x] `node --check` OK en `codi-woo-checkout.js` y `codi-woo-blocks.js`
- [x] ZIP generado con carpeta raíz `codi-gateway-woo/`
- [x] Declara compatibilidad HPOS y Checkout Blocks
- [x] Método oculto si la moneda no es MXN (con la opción activa)
- [x] La llave de comercio nunca aparece en el HTML de ajustes ni en la respuesta AJAX
- [x] Poll exige nonce **y** `order_key` del pedido
- [x] Reintento de checkout reutiliza el cobro existente (no crea otro)
- [ ] Checkout en navegador: pedido → QR → confirmación (pendiente)
- [x] Cobro real con Pey en producción: pedido pagado en WooCommerce y webhook aceptado (5 dic 2026)

## Fallos frecuentes

| Síntoma | Causa |
| --- | --- |
| Método no aparece | Moneda ≠ MXN, URL o llave vacías |
| «La URL base debe usar https» | Usa `https`, o `http` solo en local con `CODI_WOO_ALLOW_HTTP` |
| «Sesión de pago expirada» | El nonce caducó: recarga la página de confirmación |
| `403` en poll | `order_key` o `charge_id` no coinciden con el pedido |
| `503` al crear cobro | Falta `PEY_SECRET_ID` (o la llave de Pey) en el backend |
| `401` en `/whoami` | Llave de comercio inválida o revocada |
