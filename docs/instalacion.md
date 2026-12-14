# Instalación — CoDi Gateway para WooCommerce

Pasos para que un comercio ponga el proyecto a funcionar en su propia cuenta. Las rutas son relativas a la raíz del repositorio.

## Úsalo en tu tienda en 5 pasos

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

El webhook es parte de este proyecto y corre en tu cuenta: `POST /webhook/pey`, atendido por [`lambdas/webhook_pey`](../lambdas/webhook_pey/handler.py). No pasa por ningún intermediario.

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

**5. Instala el plugin:** en WordPress, **Plugins → Añadir nuevo → Subir plugin** y sube `codi-gateway-woo-1.4.0.zip` (descárgalo de la demo o genéralo con `python plugin/build_zip.py`). Actívalo, ve a **WooCommerce → Ajustes → Pagos → CoDi Gateway**, pega la `ApiUrl` y tu llave `cgwp_live_…` y guarda. Al guardar, el plugin verifica la conexión.

Listo: el método "Pago con CoDi (QR)" ya aparece en tu checkout. Si algo falta, el sistema no inventa nada: sin llave de Pey responde `503` y un pedido solo pasa a pagado cuando el backend confirma el cobro con Pey.

Humans: este README. Agentes: [`docs/arquitectura.md`](../docs/arquitectura.md) + [`docs/prueba.md`](../docs/prueba.md).
