# Cóbrale para WooCommerce

<p align="center"><img src="./docs/img/logo.svg" width="96" alt="Cóbrale"></p>

<h3 align="center">Tu cliente elige <i>Pago con CoDi</i> en el checkout, paga con la app de su banco<br>y el pedido de WooCommerce pasa solo de <i>En espera</i> a <i>Pagado</i>.</h3>

<p align="center"><sub>Hackatón México 2026 · Bounty WordPress · API de Pey · AWS CDK &nbsp;·&nbsp; Humanos: este README &nbsp;·&nbsp; Agentes de IA: <a href="./AGENTS.md">AGENTS.md</a></sub></p>

## 🔗 Fast links

- **VIDEO DEMO:** [youtu.be/kaQ81j3iDNk](https://youtu.be/kaQ81j3iDNk)
- **DEMO EN VIVO (sin login):** [2y6vg77lma.execute-api.us-east-1.amazonaws.com](https://2y6vg77lma.execute-api.us-east-1.amazonaws.com/)
- **CÓMO CUMPLE LOS REQUISITOS:** [ir a la tabla](#cómo-cumple-los-requisitos)
- **PAGOS REALES:** [evidencia en producción](#probado-en-producción)
- **INSTALACIÓN CON UN COMANDO:** [AWS CDK](#se-instala-con-un-comando-aws-cdk)
- **CÓDIGO:** [`plugin/codi-gateway-woo/`](./plugin/codi-gateway-woo/) · [`infra/stacks/`](./infra/stacks/) · [`lambdas/`](./lambdas/) · [`tests/`](./tests/)
- **PARA AGENTES DE IA:** [AGENTS.md](./AGENTS.md)

En el código, el plugin y la demo el proyecto aparece con su nombre interno, **CoDi Gateway para WooCommerce** (`codi-gateway-woo`).

## Qué se hizo

Aceptar CoDi en una tienda WooCommerce obliga a conciliar a mano qué transferencia corresponde a qué pedido. **Cóbrale elimina esa revisión:** el cliente elige *Pago con CoDi* en el checkout, paga desde la app de su banco y el pedido se marca como pagado solo.

```mermaid
flowchart LR
  A(["🛒 El cliente elige<br/>Pago con CoDi"]) --> B["💳 CoDi QR o Push<br/><i>API de Pey</i>"]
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

Se construyeron tres piezas: un **plugin de WordPress** que agrega CoDi al checkout, un **backend serverless en AWS** que habla con Pey, y una **demo pública** con una tienda real que cobra de verdad. Todo el backend se instala con **AWS CDK**, con un solo comando.

## Cómo cumple los requisitos

Cada requisito del hackatón y del bounty, la forma en que Cóbrale lo cumple y dónde comprobarlo:

| Requisito | Cómo lo cumple Cóbrale | Evidencia |
| --- | --- | --- |
| **Integración real con el API de Pey** | Crea cobros CoDi por QR (`POST /codi/qr`) y por Push al celular (`POST /codi/pn`) | [`lambdas/shared/pey_client.py`](./lambdas/shared/pey_client.py) |
| **Reaccionar al resultado del pago** | Recibe los webhooks `payment_received`, verifica su firma y el pedido pasa a *Pagado* | [`lambdas/webhook_pey/handler.py`](./lambdas/webhook_pey/handler.py) |
| **Ambiente productivo, dinero real** | Seis cobros pagados con una app bancaria, por QR y por Push | [Probado en producción](#probado-en-producción) |
| **Plugin de WordPress** (bounty) | Pasarela de WooCommerce 1.4.0 con checkout por bloques, checkout clásico y HPOS | [`plugin/codi-gateway-woo/`](./plugin/codi-gateway-woo/) |
| **Fácil de instalar** | Un zip para WordPress y un comando de AWS CDK para el backend | [Se instala con un comando](#se-instala-con-un-comando-aws-cdk) |
| **Demo pública** | Tienda WooCommerce real con el plugin instalado, que cobra $0.01 MXN | [Demo en vivo](https://2y6vg77lma.execute-api.us-east-1.amazonaws.com/) |

Las secciones siguientes muestran la prueba de cada fila, con capturas reales.

## Probado en producción

Funciona hoy en una tienda WooCommerce real, con el backend real en AWS y el API real de Pey. Todos los cobros son de $0.01 MXN, reales, pagados con una app bancaria.

| Cobro | Forma de pago | Transacción de Pey | Fecha |
| --- | --- | --- | --- |
| Pedido de WooCommerce | QR | `01M92PZ66DHJRFA59RBTNSW1JB` | 5 dic 2026 |
| Pedido de WooCommerce | QR | `01M92D60S7BQED13VCP9YC6D2K` | 5 dic 2026 |
| Pedido de WooCommerce | QR | `01M92CP5QT71A9C4VB94YEMJQF` | 5 dic 2026 |
| Directo al backend | Push (autorizado en la app del banco) | `01M9XV65VCK0EX392JPA0J3BAN` | 15 dic 2026 |

Los pedidos pasaron de *En espera* a **Pagado** sin que nadie tocara WordPress. **Compruébalo en 2 minutos:** abre la [demo](https://2y6vg77lma.execute-api.us-east-1.amazonaws.com/), elige *Pago CoDi QR*, pulsa *Pagar con CoDi QR*, escanea el QR y paga un centavo. El cargo es real y no se devuelve.

![La demo en producción: el plugin instalado, su zip y la compra de prueba](./docs/img/demo-modulo.png)

*La demo pública: la tienda responde en vivo con su versión de WordPress, de WooCommerce y del plugin.*

### Lo que muestra la demo en vivo

Debajo de la compra de prueba, la página consulta el backend en cada visita. Así se ven hoy los cobros pagados, cada uno con su transacción de Pey:

![Cobros reales pagados, con su transacción de Pey](./docs/img/demo-pagos-en-vivo.png)

*Captura del 15 dic 2026: seis cobros reales, por QR y por Push.*

La página también le pregunta a WordPress, en cada visita, si el plugin está instalado y configurado como debe:

![Comprobaciones en vivo contra la tienda WordPress](./docs/img/demo-comprobaciones.png)

*El plugin activo, registrado como pasarela, compatible con bloques y HPOS, con su tarea programada y la llave del comercio cifrada.*

### Así se ve dentro de WordPress

Capturas de la misma instalación que atiende la demo: el plugin instalado desde el zip, su pantalla de ajustes y el método de pago en el checkout.

| Plugin instalado | Ajustes de pago | Checkout |
| --- | --- | --- |
| ![Plugins](./docs/img/plugins.png) | ![Ajustes](./docs/img/ajustes.png) | ![Checkout](./docs/img/checkout.png) |

La URL del backend sale difuminada a propósito en la captura de ajustes.

### Las pruebas por dentro

Capturas reales del 6 dic 2026, con el ID de cuenta y las URLs tapados. Cada una responde una pregunta distinta.

**¿Está desplegado en AWS?** El stack `codi-gateway-woo`, creado por AWS CDK, está en `UPDATE_COMPLETE` en CloudFormation:

![CloudFormation](./docs/img/aws-cloudformation.png)

**¿Es código real?** Las 4 funciones Lambda del proyecto, en Python 3.12:

![Lambda](./docs/img/aws-lambda.png)

**¿Tiene una API pública?** El API Gateway `CodiWpApi` que atiende al plugin y a Pey:

![API Gateway](./docs/img/aws-api-gateway.png)

**¿Guarda los pagos?** La tabla de cobros en DynamoDB: los cobros pagados llevan su transacción de Pey, y hay una fila `WEBHOOK#` por cada aviso firmado de Pey:

![DynamoDB](./docs/img/aws-dynamodb.png)

**¿Se movió dinero de verdad?** Las mismas transacciones aparecen en el panel de Pey:

![Transacciones en el panel de Pey](./docs/img/pey-transacciones.png)

En el panel se ven las transacciones de este proyecto; lo demás está tapado. Del otro lado, la app del banco de quien pagó muestra el mismo cargo:

<p align="center"><img src="./docs/img/banco.png" alt="El cargo de $0.01 en la app del banco" width="260"></p>
<p align="center"><sub>La app bancaria con el cobro CoDi de $0.01 MXN.</sub></p>

## Se instala con un comando: AWS CDK

Cóbrale usa **AWS CDK** para que cualquier comercio instale el backend sin configurar nada a mano. Toda la infraestructura está escrita como código en Python, y un solo comando la crea completa en la cuenta de AWS del comercio:

```mermaid
flowchart LR
  CMD(["💻 cdk deploy CodiWpStack"]) --> CF["☁️ AWS CloudFormation"]
  CF --> S1["CodiWpStack<br/><i>el backend</i>"]
  S1 --> R1["API Gateway REST<br/>con límite de tráfico"]
  S1 --> R2["4 Lambdas<br/>Python 3.12"]
  S1 --> R3["DynamoDB<br/>con PITR"]
  S1 --> R4["2 secretos<br/>Secrets Manager"]
  S1 --> R5["4 alarmas CloudWatch<br/>+ aviso SNS"]
  S1 --> R6["Roles IAM<br/>mínimo privilegio"]

  classDef cmd fill:#7f54b3,stroke:#3c1f66,stroke-width:2px,color:#ffffff,font-weight:bold
  classDef stack fill:#2a1747,stroke:#b79adf,stroke-width:2px,color:#ffffff
  classDef res fill:#f1eaf8,stroke:#7f54b3,stroke-width:1px,color:#2a1747
  class CMD cmd
  class S1 stack
  class CF,R1,R2,R3,R4,R5,R6 res
```

No hay servidores que mantener, ni recursos creados en la consola, ni pasos que se puedan olvidar. Además, el backend avisa por correo si algo falla: con `-c alarm_email=…` las alarmas de CloudWatch llegan al comercio.

La demo pública también está hecha con AWS CDK, así que todo lo que se ve funcionando sale del código del repositorio:

| Stack | Archivo | Qué crea |
| --- | --- | --- |
| `CodiWpStack` | [`wordpress_stack.py`](./infra/stacks/wordpress_stack.py) | El backend que usa el plugin |
| `CodiWpDemoStack` | [`demo_stack.py`](./infra/stacks/demo_stack.py) | La página de la demo: Next.js en una Lambda de contenedor detrás de un API Gateway HTTP |
| `codi-gateway-woo-store` | [`demo-prod/aws/app.py`](./demo-prod/aws/app.py) | La tienda WooCommerce de prueba: EC2 detrás de CloudFront |

Como cada comercio lo despliega en su propia cuenta, el dinero, las llaves y los datos nunca pasan por un tercero.

### De cero a cobrar

El comercio necesita cinco pasos: tres en AWS y Pey, y dos en su WordPress.

```mermaid
flowchart LR
  P1["1️⃣ cdk deploy<br/><i>crea el backend</i>"] --> P2["2️⃣ Guarda su llave de Pey<br/><i>Secrets Manager</i>"]
  P2 --> P3["3️⃣ Registra el webhook<br/><i>en Pey</i>"]
  P3 --> P4["4️⃣ Sube el zip<br/><i>a WordPress</i>"]
  P4 --> P5(["5️⃣ Pega URL y llave<br/>y cobra"])

  classDef step fill:#f1eaf8,stroke:#7f54b3,stroke-width:2px,color:#2a1747
  classDef done fill:#2a1747,stroke:#b79adf,stroke-width:3px,color:#ffffff,font-weight:bold
  class P1,P2,P3,P4 step
  class P5 done
```

1. **Despliega el backend** con `cdk deploy CodiWpStack` desde `infra/`. Al terminar entrega la URL del API y la del webhook.
2. **Guarda su llave de Pey** y el secreto del webhook en AWS Secrets Manager.
3. **Registra en Pey** la URL del webhook para los eventos de pago recibido.
4. **Instala el plugin:** en WordPress, *Plugins → Añadir nuevo → Subir plugin* con `codi-gateway-woo-1.4.0.zip`.
5. **Conecta:** emite su llave de comercio con `python ops/keys.py issue` y pégala, junto con la URL del backend, en *WooCommerce → Ajustes → Pagos → CoDi Gateway*. Al guardar, el plugin verifica la conexión.

El zip del plugin se descarga desde la demo, con su huella SHA-256, que coincide con la del archivo instalado en la tienda que cobra ahí:

![El zip del plugin descargable desde la demo, con su SHA-256 y la lista de archivos](./docs/img/demo-entregable.png)

*28 KB. Requiere WordPress 6.5+, WooCommerce 8.5+ y PHP 8.1+.*

## Cómo está hecho

El plugin solo conoce la URL del backend y la llave del comercio; nunca ve la llave de Pey. El backend es quien habla con Pey y quien decide si un cobro está pagado.

```mermaid
flowchart LR
  Checkout["Checkout de WooCommerce<br/>(bloques o clásico)"] --> Plugin["Plugin Cóbrale"]
  Plugin -->|"POST /charges<br/>GET /charges/id"| GW["API Gateway"]
  GW --> L["4 Lambdas<br/>Python 3.12"]
  L -->|"crea el cobro"| Pey["API de Pey"]
  Pey -->|"webhook firmado"| L
  L --> DDB[(DynamoDB)]
  SM["Secrets Manager<br/>llave de Pey"] -.-> L
```

La llave del comercio se guarda en WordPress **cifrada con libsodium**, y en el backend solo como hash. La llave de Pey y el secreto del webhook viven en AWS Secrets Manager.

### Un pago, paso a paso

El diagrama sigue un cobro real de principio a fin, desde el checkout hasta el pedido pagado:

```mermaid
sequenceDiagram
  autonumber
  participant C as Cliente
  participant W as WooCommerce + plugin
  participant B as Backend (AWS)
  participant P as Pey
  C->>W: Elige Pago con CoDi y confirma
  W->>B: POST /charges (pedido y monto)
  B->>P: Crea el cobro CoDi
  P-->>C: QR en pantalla o solicitud en su banco
  C->>P: Paga desde la app del banco
  P->>B: Aviso firmado: pago recibido
  B->>B: Valida firma, monto exacto y que sea nuevo
  W->>B: GET /charges/{id}
  B-->>W: paid
  W->>W: El pedido pasa a Pagado
```

El plugin pregunta el estado desde la página del pedido y, además, una tarea de WordPress revisa cada 5 minutos los pedidos en espera. Si el aviso de Pey no llega, el backend le pregunta a Pey directamente (como máximo una vez cada 15 s) y aplica las mismas validaciones.

### Dos formas de pagar: QR y Push

Con el ajuste *CoDi push* activo, el cliente elige en el checkout cómo pagar, y el backend usa una parte distinta del API de Pey para cada forma:

```mermaid
flowchart TB
  Start(["El cliente elige en el checkout"]) --> Q{"¿Forma de pago?"}
  Q -- "Pago CoDi QR" --> QR["POST /codi/qr<br/><i>el QR aparece en el pedido</i>"]
  Q -- "Pago CoDi Push" --> PN["POST /codi/pn<br/><i>la solicitud llega a su banco</i>"]
  QR --> W1["Webhook<br/>codi.qr.payment_received"]
  PN --> W2["Webhook<br/>codi.pn.payment_received"]
  W1 --> OK(["✅ Pedido pagado"])
  W2 --> OK

  classDef step fill:#f1eaf8,stroke:#7f54b3,stroke-width:2px,color:#2a1747
  classDef done fill:#2a1747,stroke:#b79adf,stroke-width:3px,color:#ffffff,font-weight:bold
  class Q,QR,PN,W1,W2 step
  class Start,OK done
```

Con Push, el celular del cliente solo viaja a Pey y nunca se guarda en el pedido ni en el backend. Un cobro usa una sola forma: un aviso de QR nunca paga un cobro por Push, ni al revés.

### El plugin

Una pasarela de WooCommerce hecha para WordPress de 2026:

- **Checkout por bloques y clásico**, y compatible con pedidos de alto rendimiento (HPOS).
- **QR dibujado con una librería local**, sin scripts en línea, compatible con una CSP estricta.
- **Conciliación manual:** quien administra la tienda puede pulsar *Conciliar pago CoDi con el backend* en un pedido.
- **Ganchos para integradores:** `codi_woo_charge_created`, `codi_woo_paid` y el filtro `codi_woo_concept`.

### Por qué es confiable

Cada falla termina en un rechazo, nunca en un pago inventado:

| Situación | Resultado |
| --- | --- |
| El monto pagado no es exactamente el del pedido | El pedido no se marca |
| El aviso de Pey no trae una firma válida | Se rechaza con `401` |
| El mismo pago llega dos veces | Se procesa una sola vez |
| No hay llave de Pey configurada | `503`; no existe un modo simulado |
| Otro comercio pide un cobro ajeno | `404`, como si no existiera |

Cada una de estas reglas está cubierta por las pruebas automatizadas.

## Pruebas

**60 pruebas automatizadas**, todas en verde el 15 dic 2026. Cubren el backend y el contrato del plugin sin mover dinero.

| Archivo | Pruebas | Qué comprueba |
| --- | --- | --- |
| [`test_wp_engine.py`](./tests/test_wp_engine.py) | 19 | Llaves, aislamiento entre comercios, cobros que no se repiten |
| [`test_wp_push.py`](./tests/test_wp_push.py) | 20 | CoDi Push de punta a punta y monto exacto |
| [`test_wp_push_plugin.py`](./tests/test_wp_push_plugin.py) | 7 | El plugin con Push, conciliación manual y monto exacto |
| [`test_wp_plugin_2026.py`](./tests/test_wp_plugin_2026.py) | 6 | Contrato del plugin con WooCommerce 2026 |
| [`test_wp_reconcile.py`](./tests/test_wp_reconcile.py) | 5 | Conciliación con Pey |
| [`test_wp_webhook.py`](./tests/test_wp_webhook.py) | 3 | Firma y procesamiento del webhook |

Se corren desde la raíz con `python -m unittest discover -s tests -p "test_*.py"`. Sin una base de datos de prueba, las de integración se omiten y las demás corren igual.

## Qué contiene el repositorio

```
.
├── plugin/      el plugin de WordPress (GPL-2.0-or-later) y build_zip.py
├── infra/       AWS CDK: CodiWpStack (backend) y CodiWpDemoStack (demo)
├── lambdas/     whoami · create_charge · get_status · webhook_pey · shared/ (Pey, conciliación)
├── tests/       60 pruebas
├── demo-prod/   la demo pública y su tienda de prueba, también en AWS CDK
├── ops/         llaves de comercio y políticas de IAM
└── docs/img/    capturas
```

## Uso de IA

Para este proyecto se usaron herramientas de inteligencia artificial como apoyo en el código, el diseño y la documentación.
