# Cóbrale para WooCommerce

<p align="center"><img src="./docs/img/logo.svg" width="96" alt="Cóbrale"></p>

<h3 align="center">Tu cliente elige <i>Pago con CoDi (QR)</i> en el checkout, paga con la app de su banco<br>y el pedido de WooCommerce pasa solo de <i>En espera</i> a <i>Pagado</i>.</h3>

<p align="center"><sub>Hackatón México 2026 · Bounty WordPress &nbsp;·&nbsp; Humanos: este README &nbsp;·&nbsp; Agentes de IA: <a href="./AGENTS.md">AGENTS.md</a></sub></p>

## 🔗 Fast links

- **DEMO EN VIVO:** [2y6vg77lma.execute-api.us-east-1.amazonaws.com](https://2y6vg77lma.execute-api.us-east-1.amazonaws.com/)
- **PRUEBAS EN PRODUCCIÓN:** [salta a la evidencia](#probado-en-producción)
- **EN ESTE README:** [Instalación](#instalación) · [El plugin](#el-plugin-140) · [API](#api) · [Arquitectura](#cómo-está-hecho) · [Pruebas](#pruebas) · [Evidencia de AWS](#evidencia-de-aws)
- **CÓDIGO:** [`plugin/codi-gateway-woo/`](./plugin/codi-gateway-woo/) · [`infra/`](./infra/) · [`lambdas/`](./lambdas/) · [`demo-prod/web/`](./demo-prod/web/) · [`tests/`](./tests/)
- **PARA AGENTES:** [AGENTS.md](./AGENTS.md)

Cada enlace de la demo abre una aplicación real desplegada contra el API real de Pey, no una maqueta.

## En 30 segundos

Aceptar CoDi en WooCommerce suele significar conciliar a mano: ¿qué transferencia corresponde a cuál pedido? Este proyecto lo resuelve con un plugin para el checkout y un backend en la cuenta de AWS del comercio. El cliente paga, Pey avisa con una firma y el pedido se confirma solo.

```mermaid
flowchart LR
  A(["🛒 El cliente elige<br/>Pago con CoDi"]) --> B["💳 QR de CoDi<br/><i>API de Pey</i>"]
  B --> C["📱 Paga desde<br/>su banco"]
  C --> D["🔔 Pey avisa<br/><i>webhook firmado</i>"]
  D --> E["🧠 El backend valida<br/><i>firma y monto exacto</i>"]
  E --> F(["✅ Pedido de WooCommerce<br/><b>Pagado</b>"])

  classDef start fill:#7f54b3,stroke:#3c1f66,stroke-width:2px,color:#ffffff,font-weight:bold
  classDef step fill:#f1eaf8,stroke:#7f54b3,stroke-width:2px,color:#2a1747
  classDef done fill:#2a1747,stroke:#b79adf,stroke-width:3px,color:#ffffff,font-weight:bold
  class A start
  class B,C,D,E step
  class F done
  linkStyle default stroke:#7f54b3,stroke-width:2px
```

El pedido pasa a pagado solo cuando el backend confirma el cobro con Pey, por el monto exacto; el plugin nunca conoce la llave de Pey.

## Probado en producción

Funciona hoy en una tienda WooCommerce real, con el backend real en AWS y el API real de Pey. Se hicieron **tres cobros reales** de $0.01 MXN con una app bancaria y los tres pasaron a *Pagado*. También se probó **CoDi Push** contra el backend desplegado: la solicitud llegó a la app del banco, se autorizó el 15 dic 2026 y el aviso firmado de Pey dejó el cobro en `paid`.

| Cobro | Transacción de Pey | Fecha |
| --- | --- | --- |
| $0.01 MXN (CoDi Push, directo al backend) | `01M9XV65VCK0EX392JPA0J3BAN` | 15 dic 2026 |
| $0.01 MXN | `01M92PZ66DHJRFA59RBTNSW1JB` | 5 dic 2026 |
| $0.01 MXN | `01M92D60S7BQED13VCP9YC6D2K` | 5 dic 2026 |
| $0.01 MXN | `01M92CP5QT71A9C4VB94YEMJQF` | 5 dic 2026 |

**Compruébalo en 2 minutos:** abre la demo, pulsa *Generar QR de cobro*, escanea el QR y paga un centavo. La página crea un pedido en la tienda y lo ves pasar a *Pagado*. El cargo es real y no se devuelve.

![La demo en producción: el módulo instalado, su zip y las comprobaciones en vivo](./docs/img/demo-modulo.png)

*Lo que la tienda responde en vivo: versión de WordPress y WooCommerce, el módulo activo y el zip descargable con su huella SHA-256, la misma del archivo instalado.*

![Los cobros reales y sus transacciones de Pey](./docs/img/demo-pagos.png)

*Los cobros reales hechos en esta tienda, con el número de transacción de Pey de cada uno. Tu banco muestra el mismo cargo.*

### Cómo se ve dentro de WordPress

| Plugin instalado | Ajustes de pago | Checkout |
| --- | --- | --- |
| ![Plugins](./docs/img/plugins.png) | ![Ajustes](./docs/img/ajustes.png) | ![Checkout](./docs/img/checkout.png) |

La URL del backend sale difuminada a propósito en la captura.

### Las pruebas por dentro

Capturas reales del 6 dic 2026, con el ID de cuenta y las URLs tapados. Cada una responde una pregunta distinta.

**¿Está en AWS?** Los stacks de CloudFormation, `codi-gateway-woo` entre ellos, están en `UPDATE_COMPLETE`:

![CloudFormation](./docs/img/aws-cloudformation.png)

**¿Es código real?** Las 4 funciones Lambda de este proyecto, en Python 3.12:

![Lambda](./docs/img/aws-lambda.png)

**¿Guarda los pagos?** La tabla de cobros: los tres cobros pagados llevan su transacción de Pey, y hay una fila `WEBHOOK#` por cada aviso firmado que Pey envió.

![DynamoDB](./docs/img/aws-dynamodb.png)

**¿Hay una API pública?** API Gateway con la API `CodiWpApi`:

![API Gateway](./docs/img/aws-api-gateway.png)

**¿Se movió dinero de verdad?** Las mismas transacciones aparecen en el panel de Pey:

![Transacciones en el panel de Pey](./docs/img/pey-transacciones.png)

En el panel se ven las transacciones de este proyecto (`01M92PZ66DHJRFA59RBTNSW1JB`, `01M92D60S7BQED13VCP9YC6D2K` y `01M92CP5QT71A9C4VB94YEMJQF`); lo que no pertenece a él está tapado. Del otro lado, la app del banco de quien pagó muestra el mismo cargo:

<p align="center"><img src="./docs/img/banco.png" alt="El cargo de $0.01 en la app del banco" width="260"></p>
<p align="center"><sub>La app bancaria con el cobro CoDi de $0.01 MXN.</sub></p>

## El plugin (1.4.0)

Una pasarela de WooCommerce con **Checkout con bloques**, checkout clásico y HPOS, en español (México) y solo MXN. Guarda la llave de comercio **cifrada** con libsodium y nunca la devuelve al navegador. El QR se dibuja con una librería local, sin scripts inline, compatible con una CSP estricta.

El pedido pasa a pagado cuando el backend confirma el cobro: por la consulta de la página o por una tarea cada 5 minutos que revisa los pedidos en espera de las últimas 24 horas. Si el webhook no llega, el backend consulta a Pey las transacciones del QR, a lo más una vez cada 15 s, y solo acepta un pago `PAID` por el monto exacto. Con el ajuste «CoDi push» activo, el cliente elige **Pago CoDi QR** o **Pago CoDi Push**: con Push escribe su celular y autoriza la solicitud en su banca. El celular solo viaja a Pey; no se guarda en el pedido ni en el backend. Quien administra la tienda puede pulsar «Conciliar pago CoDi con el backend» en la pantalla del pedido, y el pedido solo se marca pagado si el monto confirmado es exactamente su total. Para integraciones expone tres ganchos: `codi_woo_charge_created`, `codi_woo_paid` y `codi_woo_concept`.

## Cómo está hecho

Un backend serverless en la cuenta de AWS de cada comercio: API Gateway REST, cuatro funciones Lambda en Python 3.12, una tabla DynamoDB y dos secretos en Secrets Manager, definidos con AWS CDK. El plugin solo conoce la URL del backend y la llave de comercio.

```mermaid
flowchart TB
  Checkout["Checkout WooCommerce<br/>(Clásico o Blocks)"] --> Plugin["Plugin codi-gateway-woo"]
  Plugin -->|"POST /charges (Bearer cgwp_)"| API["API Gateway + Lambda"]
  ThankYou["Confirmación + AJAX"] -->|"consulta (nonce + order_key)"| Plugin
  Cron["Action Scheduler (5 min)"] -->|revisa pedidos en espera| Plugin
  API --> Pey["Pey CoDi"]
  API -.->|"conciliación"| Pey
  Pey -->|"POST /webhook/pey (Standard Webhooks)"| WH["webhook_pey"]
  WH --> DDB[(codi-wp-charges)]
  API --> DDB
```

Las dos entradas de un pago al pedido son el aviso firmado de Pey y la conciliación del backend; el plugin solo pregunta el estado y nunca decide.

### Qué posee cada parte

| Parte | Hace | Nunca hace |
| --- | --- | --- |
| **Plugin** | Muestra el método de pago y el QR, y consulta el estado | Guarda la llave de Pey ni decide que un pedido está pagado |
| **Backend** | Crea cobros, valida la firma, concilia con Pey y confirma el pago | Acepta un aviso sin firma válida ni un monto distinto |
| **Pey** | Cobra con CoDi y avisa con una firma Standard Webhooks | Toca la tienda directamente |
| **Comerciante** | Pone su cuenta AWS, su llave de Pey y su llave de comercio | Comparte esas llaves con el plugin |

### Modelo de datos y estados

| Registro | PK | SK |
| --- | --- | --- |
| Cobro | `CHARGE#<chargeId>` | `META` |
| Claim de pedido (idempotencia, TTL 30 d) | `ORDER#<tenantId>#<orderId>` | `META` |
| Webhook procesado | `WEBHOOK#<transactionId>` | `META` |
| Llave de comercio | `KEY#<sha256>` | `META` |

GSI: `GSI-NumRef`, `GSI-PeyQrId`.

```
(sin cobro) --POST /charges--> pending --(webhook de Pey o conciliación)--> paid
```

Transición condicional (`ConditionExpression`):

- `pending → paid` solo si el monto coincide y el estado sigue en `pending`. El webhook y la conciliación exigen el monto exacto, al centavo.

### Seguridad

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

## API

| Método | Ruta | Descripción |
| --- | --- | --- |
| `GET` | `/whoami` | Verifica la llave de comercio; devuelve `tenantId`, `peyConfigured`, `webhookConfigured`, `version` |
| `POST` | `/charges` | Crea (o reutiliza) un cobro CoDi. Body: `orderId`, `amount`, `concept`; opcional `method` (`qr` o `push`) y, para push, `phoneNumber` de 10 dígitos |
| `GET` | `/charges/{chargeId}` | Estado del cobro (`pending` / `paid`) y `transactionId` |
| `POST` | `/webhook/pey` | Aviso de Pey con firma Standard Webhooks |

Las rutas de comercio exigen `Authorization: Bearer cgwp_…`. Los errores no incluyen detalles internos, y sin llave de Pey la API responde `503`.

## Instalación

Necesitas: una cuenta de AWS con AWS CLI configurado, Python 3.12, Node.js, una llave de API de Pey y una tienda WordPress 6.5+ con WooCommerce y PHP 8.1+.

**1. Despliega el backend** (una sola vez, en tu cuenta de AWS):

```powershell
cd infra
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r ../lambdas/requirements.txt -t ../lambdas/
cdk bootstrap
cdk deploy CodiWpStack
```

Al terminar te da `ApiUrl`, `WebhookUrl` y los nombres de dos secretos. Los vas a usar abajo.

**2. Guarda tu llave de Pey** en AWS (nunca en el código):

```bash
aws secretsmanager put-secret-value --secret-id <PeyApiKeySecretName> --secret-string "<tu llave de Pey>"
aws secretsmanager put-secret-value --secret-id <PeyWebhookSecretName> --secret-string "whsec_..."
```

**3. En Pey, registra el aviso de pago:** pon la `WebhookUrl` de tu despliegue como destino de los eventos `codi.qr.payment_received` y `codi.pn.payment_received` (este segundo solo hace falta si activas CoDi Push). El secreto `whsec_...` que Pey te da para ese destino es el que guardaste en el paso 2.

El webhook es parte de este proyecto y corre en tu cuenta: `POST /webhook/pey`, atendido por [`lambdas/webhook_pey`](./lambdas/webhook_pey/handler.py). No pasa por ningún intermediario.

- Rechaza todo aviso sin una firma Standard Webhooks válida.
- Registra el aviso como procesado solo después de marcar el cobro; si falla al guardar, Pey puede reintentar.
- Solo marca como pagado un cobro pendiente cuyo monto coincide con lo pagado.

Para comprobar que quedó publicado y protegido, un aviso sin firma debe responder `401`:

```powershell
curl.exe -i -X POST "<WebhookUrl>" -d "{}"
```

**4. Crea tu llave de comercio:**

```powershell
cd ..   # raíz del proyecto
$env:CHARGES_TABLE = "codi-wp-charges"
python ops/keys.py issue --label "Mi tienda"
```

Se muestra una sola vez. Guárdala.

**5. Instala el plugin:** en WordPress, **Plugins → Añadir nuevo → Subir plugin** y sube `codi-gateway-woo-1.4.0.zip` (genéralo con `python plugin/build_zip.py`). Actívalo, ve a **WooCommerce → Ajustes → Pagos → CoDi Gateway**, pega la `ApiUrl` y tu llave `cgwp_live_…` y guarda. Al guardar, el plugin verifica la conexión.

Listo: el método «Pago con CoDi» ya aparece en tu checkout. Si algo falta, el sistema no inventa nada: sin llave de Pey responde `503` y un pedido solo pasa a pagado cuando el backend confirma el cobro con Pey.

## Pruebas

Con Docker, desde la raíz del repositorio. Las pruebas no llaman a Pey ni a AWS; sin `AWS_ENDPOINT_URL` las de integración se omiten.

```bash
docker compose -f local/docker-compose.yml up -d --build
docker run --rm --network codi-woo-local_default -v "$PWD:/src:ro" -w /src -e AWS_ENDPOINT_URL=http://dynamodb:8000 -e AWS_DEFAULT_REGION=us-east-1 -e AWS_ACCESS_KEY_ID=local -e AWS_SECRET_ACCESS_KEY=local codi-woo-local-wordpress-api python -m unittest discover -s tests -p "test_*.py"
```

El backend local responde en `http://127.0.0.1:4102`: `/whoami` sin llave da `401` y, sin llave de Pey, `POST /charges` da `503`.

## Evidencia de AWS

Salida real de `aws cloudformation describe-stacks --stack-name codi-gateway-woo`, tomada el 6 dic 2026, sin ID de cuenta, ARN ni URLs.

- Estado: **UPDATE_COMPLETE**, región us-east-1
- Creado: 2026-12-03T23:23:13 UTC · Última actualización: 2026-12-05T06:37:06 UTC

| Recurso de AWS | Cantidad |
| --- | --- |
| `ApiGateway::Account` | 1 |
| `ApiGateway::Deployment` | 1 |
| `ApiGateway::Method` | 4 |
| `ApiGateway::Resource` | 5 |
| `ApiGateway::RestApi` | 1 |
| `ApiGateway::Stage` | 1 |
| `CloudWatch::Alarm` | 4 |
| `DynamoDB::Table` | 1 |
| `IAM::Policy` | 4 |
| `IAM::Role` | 5 |
| `Lambda::Function` | 4 |
| `Lambda::Permission` | 8 |
| `Logs::LogGroup` | 4 |
| `SNS::Topic` | 1 |
| `SecretsManager::Secret` | 2 |

Funciones Lambda:

- `codi-gateway-woo-CreateChargeFn` · UPDATE_COMPLETE
- `codi-gateway-woo-GetStatusFn` · UPDATE_COMPLETE
- `codi-gateway-woo-WebhookPeyFn` · UPDATE_COMPLETE
- `codi-gateway-woo-WhoamiFn` · UPDATE_COMPLETE

## Pago por CoDi Push

Cobro real de $0.01 MXN pedido con `method: "push"` al backend desplegado (`codi-gateway-woo`), el 15 dic 2026. La solicitud se autorizó en la app del banco.

| Qué | Resultado |
| --- | --- |
| Cobro | `22ecd568-acbc-460c-ba15-cd30dcf61da7` |
| Transacción de Pey | `01M9XV65VCK0EX392JPA0J3BAN` |
| Creado / pagado (UTC) | 21:54:24 / 21:59:43 |
| Quién lo marcó pagado | El aviso firmado `codi.pn.payment_received` (la fila ya estaba en `paid` en DynamoDB antes de consultar el API) |

La prueba fue directa al backend, sin pasar por una tienda WooCommerce.

### La demo y su tienda de prueba

La página (`demo-prod/web`, una Lambda de contenedor detrás de un API Gateway HTTP, stack `CodiWpDemoStack`) ofrece Pago CoDi QR y Pago CoDi Push y habla con una tienda WooCommerce de prueba alojada en AWS (EC2 y CloudFront, pila `codi-gateway-woo-store` en `demo-prod/aws/`) mediante una API firmada que solo existe en la demo (`demo-prod/mu-plugins/`) y no es parte del entregable.

## Qué contiene el repositorio

Todo está en carpetas; aparte de este README y de [AGENTS.md](./AGENTS.md) no hace falta leer nada más para entender el proyecto.

```
.
├── README.md · AGENTS.md
├── docs/img/    capturas
├── plugin/      codi-gateway-woo (GPL-2.0-or-later) y build_zip.py
├── infra/       CDK (CodiWpStack)
├── lambdas/     shared/ (código común) · whoami · create_charge · get_status · webhook_pey
├── ops/         keys.py (llaves de comercio) · iam/ (políticas) · deploy-live (actualiza el stack vivo)
├── local/       backend y WordPress en Docker, con DynamoDB Local y .env.example
├── demo-prod/   demo pública (Next.js en Lambda, stack `CodiWpDemoStack`) y su tienda de prueba
└── tests/       60 pruebas unitarias, de integración y del contrato del plugin
```

## Uso de IA

Para este proyecto se usaron herramientas de inteligencia artificial como apoyo en el código, el diseño y la documentación.
