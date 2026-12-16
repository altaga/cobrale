<?php
/**
 * Plugin Name:       CoDi Gateway para WooCommerce
 * Description:       Pasarela WooCommerce para cobros CoDi (QR y Push). Conecta tu tienda con el backend serverless desplegado en tu cuenta AWS, que usa tu propia llave de comercio de Pey.
 * Version:           1.4.0
 * Requires at least: 6.5
 * Requires PHP:      8.1
 * Requires Plugins:  woocommerce
 * Author:            Hackatón México 2026
 * License:           GPL-2.0-or-later
 * License URI:       https://www.gnu.org/licenses/gpl-2.0.html
 * Text Domain:       codi-gateway-woo
 * Domain Path:       /languages
 * WC requires at least: 8.5
 * WC tested up to:   9.8
 */

defined( 'ABSPATH' ) || exit;

define( 'CODI_WOO_VERSION', '1.4.0' );
define( 'CODI_WOO_PLUGIN_FILE', __FILE__ );
define( 'CODI_WOO_PLUGIN_DIR', plugin_dir_path( __FILE__ ) );
define( 'CODI_WOO_PLUGIN_URL', plugin_dir_url( __FILE__ ) );

/**
 * Compatibilidad oficial WooCommerce: HPOS y Cart/Checkout Blocks.
 */
add_action( 'before_woocommerce_init', static function (): void {
	if ( class_exists( \Automattic\WooCommerce\Utilities\FeaturesUtil::class ) ) {
		\Automattic\WooCommerce\Utilities\FeaturesUtil::declare_compatibility(
			'custom_order_tables',
			CODI_WOO_PLUGIN_FILE,
			true
		);
		\Automattic\WooCommerce\Utilities\FeaturesUtil::declare_compatibility(
			'cart_checkout_blocks',
			CODI_WOO_PLUGIN_FILE,
			true
		);
	}
} );

/**
 * Aviso si WooCommerce no está activo.
 */
add_action( 'admin_notices', static function (): void {
	if ( class_exists( 'WooCommerce' ) ) {
		return;
	}
	if ( ! current_user_can( 'activate_plugins' ) ) {
		return;
	}
	echo '<div class="notice notice-error"><p>';
	echo esc_html__( 'CoDi Gateway para WooCommerce requiere WooCommerce activo para funcionar.', 'codi-gateway-woo' );
	echo '</p></div>';
} );

add_filter( 'woocommerce_payment_gateways', static function ( array $gateways ): array {
	$gateways[] = 'WC_Gateway_Codi_Woo';
	return $gateways;
} );

/**
 * Carga idempotente de clases núcleo cuando WooCommerce ya está disponible.
 */
function codi_woo_load_core(): bool {
	if ( ! class_exists( 'WC_Payment_Gateway' ) ) {
		return false;
	}

	require_once CODI_WOO_PLUGIN_DIR . 'includes/class-codi-woo-secrets.php';
	require_once CODI_WOO_PLUGIN_DIR . 'includes/class-codi-woo-api.php';
	require_once CODI_WOO_PLUGIN_DIR . 'includes/class-wc-gateway-codi-woo.php';
	require_once CODI_WOO_PLUGIN_DIR . 'includes/class-codi-woo-reconciler.php';

	return true;
}

add_action( 'plugins_loaded', static function (): void {
	if ( ! codi_woo_load_core() ) {
		return;
	}

	Codi_Woo_Reconciler::register();
}, 11 );

/**
 * Registro del método de pago en WooCommerce Checkout Blocks.
 *
 * Nota de orden de hooks: `woocommerce_blocks_loaded` puede dispararse en
 * `plugins_loaded` prioridad 10 (antes que nuestra carga en prioridad 11), por lo
 * que diferimos la comprobación de clases a `woocommerce_blocks_payment_method_type_registration`.
 */
add_action( 'woocommerce_blocks_loaded', static function (): void {
	if ( ! class_exists( \Automattic\WooCommerce\Blocks\Payments\Integrations\AbstractPaymentMethodType::class ) ) {
		return;
	}
	add_action(
		'woocommerce_blocks_payment_method_type_registration',
		static function ( \Automattic\WooCommerce\Blocks\Payments\PaymentMethodRegistry $registry ): void {
			if ( ! codi_woo_load_core() ) {
				return;
			}
			require_once CODI_WOO_PLUGIN_DIR . 'includes/class-codi-woo-blocks.php';
			$registry->register( new Codi_Woo_Blocks() );
		}
	);
} );

/**
 * Texto sugerido para la política de privacidad de WordPress (Herramientas → Privacidad).
 */
add_action( 'admin_init', static function (): void {
	if ( ! function_exists( 'wp_add_privacy_policy_content' ) ) {
		return;
	}
	$content = '<p>' . esc_html__(
		'Al elegir Pago con CoDi, esta tienda envía el número de pedido, el monto en MXN y el concepto del pedido (y, si se elige CoDi Push, el celular que el cliente escribe, solo para pedir el pago y sin guardarlo) al backend de cobros CoDi operado por el comercio para generar el código QR y confirmar el pago con Pey. No se recopilan ni almacenan datos de tarjeta bancaria.',
		'codi-gateway-woo'
	) . '</p>';
	wp_add_privacy_policy_content( 'CoDi Gateway para WooCommerce', wp_kses_post( $content ) );
} );

/**
 * Activación/desactivación: el job de reconciliación se gestiona con Action Scheduler.
 */
register_deactivation_hook( __FILE__, static function (): void {
	if ( function_exists( 'as_unschedule_all_actions' ) ) {
		as_unschedule_all_actions( 'codi_woo_reconcile', [], 'codi-gateway-woo' );
	}
} );

add_action( 'wp_enqueue_scripts', static function (): void {
	if ( ! function_exists( 'is_order_received_page' ) ) {
		return;
	}
	if ( ! is_order_received_page() && ! is_checkout_pay_page() ) {
		// En el checkout (clásico o por bloques) solo hacen falta los estilos de la forma de pago.
		if ( is_checkout() ) {
			wp_enqueue_style( 'codi-woo', CODI_WOO_PLUGIN_URL . 'assets/css/codi-woo.css', [], CODI_WOO_VERSION );
		}
		return;
	}

	wp_enqueue_style(
		'codi-woo',
		CODI_WOO_PLUGIN_URL . 'assets/css/codi-woo.css',
		[],
		CODI_WOO_VERSION
	);

	wp_enqueue_script(
		'codi-woo-qrcode',
		CODI_WOO_PLUGIN_URL . 'assets/js/qrcode.min.js',
		[],
		'1.0.0',
		true
	);

	wp_enqueue_script(
		'codi-woo-checkout',
		CODI_WOO_PLUGIN_URL . 'assets/js/codi-woo-checkout.js',
		[ 'codi-woo-qrcode' ],
		CODI_WOO_VERSION,
		true
	);
} );

add_filter(
	'plugin_action_links_' . plugin_basename( CODI_WOO_PLUGIN_FILE ),
	static function ( array $links ): array {
		$url  = admin_url( 'admin.php?page=wc-settings&tab=checkout&section=codi_gateway_woo' );
		$link = '<a href="' . esc_url( $url ) . '">' . esc_html__( 'Configuración', 'codi-gateway-woo' ) . '</a>';
		array_unshift( $links, $link );
		return $links;
	}
);
