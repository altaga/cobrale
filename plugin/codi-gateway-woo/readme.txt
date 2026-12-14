=== CoDi Gateway para WooCommerce ===
Contributors: altaga
Tags: woocommerce, codi, qr, mexico, payments
Requires at least: 6.5
Tested up to: 6.7
Requires PHP: 8.1
Stable tag: 1.4.0
License: GPLv2 or later
License URI: https://www.gnu.org/licenses/gpl-2.0.html

Pasarela de pago WooCommerce para cobros CoDi (QR) vía Pey, con backend serverless desplegado en tu propia cuenta AWS.

== Description ==

**CoDi Gateway para WooCommerce** agrega **Pago con CoDi (QR)** como método de pago nativo en WooCommerce (Checkout clásico y WooCommerce Checkout Blocks).

Características principales:

* Compatible con **WooCommerce Checkout Blocks** y **HPOS (High-Performance Order Storage)**.
* **Arquitectura BYO (Bring Your Own Infrastructure):** el comercio despliega el backend AWS CDK en su propia cuenta, carga su propia llave de Pey en AWS Secrets Manager y conecta el plugin con su llave de comercio (`cgwp_live_…`).
* **Llave cifrada en reposo:** la llave de comercio se cifra con `libsodium` (`sodium_crypto_secretbox`) antes de guardarse en WordPress y nunca se expone al navegador.
* **Confirmación en tiempo real y reconciliación:** consulta de estado con nonce + `order_key` en la página de agradecimiento y reconciliación automática cada 5 minutos con Action Scheduler.
* **Fail-closed:** si el backend o Pey no responden, no se marca ningún pedido como pagado.

== Installation ==

1. Despliega el backend serverless incluido en `bounties/wordpress/infra/` en tu cuenta AWS y genera tu llave de comercio (`cgwp_live_…`).
2. Instala y activa el ZIP `codi-gateway-woo-1.4.0.zip` desde *Plugins → Añadir nuevo → Subir plugin*.
3. Ve a *WooCommerce → Ajustes → Pagos → CoDi Gateway*, pega la URL HTTPS de tu API Gateway y tu llave de comercio (`cgwp_live_…`), y guarda cambios.

== Frequently Asked Questions ==

= ¿Funciona con Checkout Blocks y HPOS? =
Sí. El plugin declara compatibilidad explícita con `custom_order_tables` y `cart_checkout_blocks` y registra el método de pago en `PaymentMethodRegistry`.

= ¿Se guardan datos de tarjetas en WordPress? =
No. CoDi es un pago por transferencia mediante QR desde la app bancaria del cliente; el plugin solo envía el número de pedido, el monto en MXN y el concepto al backend del comercio.

== Changelog ==

= 1.4.0 =
* Pago CoDi Push: el cliente puede autorizar el pago desde la app de su banco con su celular (opcional, ajuste «CoDi push»). El celular solo viaja a Pey; no se guarda.
* Botón «Conciliar pago CoDi con el backend» en la pantalla del pedido (solo para quien administra la tienda).
* El pedido solo se marca pagado si el monto confirmado coincide, al centavo, con su total.

= 1.3.0 =
* Versión independiente "CoDi Gateway para WooCommerce" (slug `codi-gateway-woo`, gateway ID `codi_gateway_woo`).
* Soporte oficial para WooCommerce Checkout Blocks (`Codi_Woo_Blocks`) y HPOS.
* Registro estructurado opcional (`wc_get_logger`), sugerencia de Política de Privacidad y `uninstall.php`.
* Reconciliación automática con Action Scheduler cada 5 minutos y cifrado de llave con `libsodium`.
