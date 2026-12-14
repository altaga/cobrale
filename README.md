# CoDi Gateway para WooCommerce

<p align="center"><img src="./docs/img/logo.svg" width="96" alt="CoDi Gateway"></p>

<h3 align="center">Tu cliente elige <i>Pago con CoDi (QR)</i> en el checkout, paga con la app de su banco<br>y el pedido de WooCommerce pasa solo de <i>En espera</i> a <i>Pagado</i>.</h3>

<p align="center"><sub>Hackatón México 2026 · Bounty WordPress &nbsp;·&nbsp; Humanos: este README &nbsp;·&nbsp; Agentes de IA: <a href="./AGENTS.md">AGENTS.md</a></sub></p>

## 🔗 Fast links

- **DEMO EN VIVO:** [codi-woo-prueba.vercel.app](https://codi-woo-prueba.vercel.app)
- **PRUEBAS EN PRODUCCIÓN:** [salta a la evidencia](#probado-en-producción)
- **DOCUMENTOS:** [Arquitectura](./docs/arquitectura.md) · [Prueba](./docs/prueba.md) · [Instalación](./docs/instalacion.md) · [Evidencia de AWS](./docs/evidencia-produccion.md) · [Textos de entrega](./docs/entrega-pey-build.md)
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

Funciona hoy en una tienda WooCommerce real, con el backend real en AWS y el API real de Pey. Se hicieron **tres cobros reales** de $0.01 MXN con una app bancaria y los tres pasaron a *Pagado*.

| Cobro | Transacción de Pey | Fecha |
| --- | --- | --- |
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

**¿Se movió dinero de verdad?** Las mismas transacciones en el panel de Pey y en la app del banco:

![Panel de Pey](./docs/img/pey-transacciones.png)

![App del banco](./docs/img/banco.png)

En el panel de Pey se ven las transacciones de este proyecto (`01M92PZ66DHJRFA59RBTNSW1JB`, `01M92D60S7BQED13VCP9YC6D2K` y `01M92CP5QT71A9C4VB94YEMJQF`). Lo que no pertenece a él está tapado en las capturas.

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

## API

| Método | Ruta | Descripción |
| --- | --- | --- |
| `GET` | `/whoami` | Verifica la llave de comercio; devuelve `tenantId`, `peyConfigured`, `webhookConfigured`, `version` |
| `POST` | `/charges` | Crea (o reutiliza) un cobro CoDi. Body: `orderId`, `amount`, `concept` |
| `GET` | `/charges/{chargeId}` | Estado del cobro (`pending` / `paid`) y `transactionId` |
| `POST` | `/webhook/pey` | Aviso de Pey con firma Standard Webhooks |

Las rutas de comercio exigen `Authorization: Bearer cgwp_…`. Los errores no incluyen detalles internos, y sin llave de Pey la API responde `503`.

## Qué contiene el repositorio

Todo está en carpetas; aparte de este README y de [AGENTS.md](./AGENTS.md) no hace falta leer nada más para entender el proyecto.

```
.
├── README.md · AGENTS.md
├── docs/        arquitectura, prueba, instalación, evidencia de AWS, textos de entrega e img/
├── plugin/      codi-gateway-woo (GPL-2.0-or-later) y build_zip.py
├── infra/       CDK (CodiWpStack)
├── lambdas/     shared/ (código común) · whoami · create_charge · get_status · webhook_pey
├── ops/         keys.py (llaves de comercio) · iam/ (políticas) · deploy-live (actualiza el stack vivo)
├── local/       backend y WordPress en Docker, con DynamoDB Local y .env.example
├── demo-prod/   demo pública (Next.js en Vercel) y su tienda de prueba
└── tests/       60 pruebas unitarias, de integración y del contrato del plugin
```

## Uso de IA

Para este proyecto se usaron herramientas de inteligencia artificial como apoyo en el código, el diseño y la documentación.
