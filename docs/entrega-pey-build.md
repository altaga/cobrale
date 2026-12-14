# Textos de entrega — CoDi Gateway para WooCommerce

Borradores para pegar en el Portal de pey.build (descripción ≤ 500 palabras, instrucciones de prueba ≤ 1000, español).

## CoDi Gateway para WooCommerce

### 1. Nombre y descripción

**CoDi Gateway para WooCommerce**

Plugin nativo de WooCommerce (`codi-gateway-woo` 1.4.0, GPL-2.0+) y backend serverless propio para cobrar pedidos en MXN con CoDi (QR Banxico) mediante Pey.

**Probado en producción:** tres cobros reales de $0.01 MXN pagados con una app bancaria el 5 dic 2026 dejaron el pedido como pagado en una tienda WooCommerce real, con backend real en AWS. Demo viva, con capturas y las transacciones de Pey: https://codi-woo-prueba.vercel.app. **Para usarlo:** despliega el backend con `cdk deploy`, guarda tu llave de Pey, emite tu llave de comercio, sube el zip a WordPress y pega la URL y la llave en los ajustes. Pasos con comandos en el `README.md` del repositorio.

**El problema**

Una tienda WooCommerce que quiere cobrar con CoDi necesita crear el QR, confirmar el pago sin confiar en el navegador y marcar el pedido correcto una sola vez. Este entregable resuelve ese recorrido dentro del checkout, con la infraestructura y la llave de Pey del propio comercio.

**Cómo usa el API de Pey**

1. Al finalizar el pedido con «Pago con CoDi (QR)», el plugin llama a `POST /charges` en el backend del comercio, que crea el QR en Pey (`POST /codi/qr`) en MXN con idempotencia por pedido.
2. Pey notifica el pago en `POST /webhook/pey`; el backend verifica la firma Standard Webhooks, valida el monto exacto al centavo y marca el cobro como `paid` una sola vez.
3. Como respaldo del webhook, cuando la tienda pregunta por un cobro pendiente el backend consulta las transacciones del QR en Pey (`GET /transaction/codi/qr/{id}`, como máximo una vez cada 15 segundos) y solo acepta una transacción `PAID` por el monto exacto.
4. El plugin detecta `paid` mediante polling AJAX (protegido con nonce + `order_key`) o con su revisión cada 5 minutos en Action Scheduler (pedidos de las últimas 24 h), y llama a `payment_complete()` en WooCommerce.

**Demo en producción**

https://codi-woo-prueba.vercel.app muestra el módulo activo en una tienda WooCommerce alojada en AWS, permite descargar el ZIP instalable (con su SHA-256) y generar un cobro real de $0.01 MXN. Al pagarlo, el pedido cambia a pagado y muestra la transacción de Pey. El 5 de diciembre de 2026 se comprobó con dinero real desde la página: transacción de Pey `01M92PZ66DHJRFA59RBTNSW1JB`.

**Estándares 2026 y seguridad**

Compatible con WooCommerce Checkout Blocks (`AbstractPaymentMethodType` + `registerPaymentMethod`) y HPOS (`custom_order_tables`). Cada comercio despliega `CodiWpStack` (AWS CDK, API Gateway REST, Lambdas Python 3.12, DynamoDB single-table `codi-wp-charges`, Secrets Manager) en su propia cuenta AWS. La llave de comercio (`cgwp_live_…`) se almacena como hash SHA-256 en DynamoDB y cifrada con `libsodium` en WordPress. Fail-closed: sin llave de Pey, responde `503`.

Para este proyecto se usaron herramientas de inteligencia artificial como apoyo en el código, el diseño y la documentación.

---

## Instrucciones de prueba · WooCommerce

**Demo pública (sin cuenta ni instalación): https://codi-woo-prueba.vercel.app**

1. Revise «Lo que WordPress responde ahora mismo»: la página consulta en ese momento la tienda y muestra versiones de WordPress, WooCommerce y del módulo, y sus comprobaciones.
2. En «El entregable», descargue el ZIP. La página muestra su SHA-256 y la lista de archivos.
3. En «Pedidos en la tienda» y «Pagos anteriores en el mismo backend» puede ver cobros reales y sus transacciones de Pey.
4. Opcional, mueve dinero real: pulse «Generar QR de cobro», escanee el QR con una app bancaria con CoDi y pague $0.01 MXN. La página consulta el estado sola y muestra el comprobante. No hay devoluciones. El QR se muestra durante 10 minutos y la creación de pedidos tiene límite de frecuencia.

Alcance de la demo: la página crea el pedido en WooCommerce mediante una API de prueba firmada que ejecuta el método de pago del módulo. El administrador y el checkout de esa tienda no están expuestos a internet; la página incluye capturas de ambos.

**Instalarlo en una tienda propia**

1. Despliegue el backend con AWS CDK (`CodiWpStack`) y cargue la llave de Pey y el secreto del webhook en Secrets Manager.
2. Registre en Pey la URL `WebhookUrl` para los eventos `codi.qr.payment_received` y `codi.pn.payment_received` (Pago CoDi QR y Pago CoDi Push).
3. Emita una llave de comercio con `ops/keys.py`.
4. Suba `codi-gateway-woo-1.4.0.zip` en WordPress (WooCommerce activo, moneda MXN) y pegue la URL del backend y la llave en WooCommerce → Ajustes → Pagos.

Guía completa: el `README.md` del repositorio.

**Pruebas automatizadas:** `python -m unittest discover -s tests -p "test_*.py"` (60 pruebas). Las de integración requieren DynamoDB Local en el puerto 8000 con las tablas creadas y la variable `AWS_ENDPOINT_URL`; sin ella se omiten 12. No llaman a Pey ni a AWS real. Pasos en `docs/prueba.md`.

---

## Componentes previos y de terceros

Todo el código de este proyecto se creó durante el Periodo de Construcción.

| Entregable | Componente | Uso |
| --- | --- | --- |
| CoDi Gateway para WooCommerce | WooCommerce (plugin requerido) | Pasarela, HPOS y Checkout Blocks |
| CoDi Gateway para WooCommerce | libsodium (extensión PHP) | Cifrado de la llave de comercio |
| CoDi Gateway para WooCommerce | boto3, requests, standardwebhooks (pip) | Backend Lambda y verificación de firma |
| CoDi Gateway para WooCommerce | aws-cdk-lib, constructs (pip) | Infraestructura CDK (`CodiWpStack`) |
| CoDi Gateway para WooCommerce | qrcode (JavaScript), archivo vendoreado | Render del QR en la página |
| Demo pública de WooCommerce | Next.js, React, qrcode y server-only (npm); tipografías Schibsted Grotesk e IBM Plex Mono | Página publicada en Vercel |
| Demo pública de WooCommerce | WordPress 6.7, WooCommerce 9.8.5, MySQL 8.4 (imágenes Docker); Amazon EC2 y CloudFront | Tienda de prueba |

Los entornos locales (DynamoDB Local, FastAPI, uvicorn, WordPress y MySQL en Docker) son herramientas de desarrollo y no forman parte de los entregables.

En este proyecto se usaron herramientas de inteligencia artificial como apoyo en el código, el diseño y la documentación.
