<?php
/**
 * Plugin Name: Puente de prueba (CoDi Gateway)
 * Description: API firmada que usa la página de prueba (del lado del servidor) para crear pedidos y leer su estado a través del módulo. No forma parte del entregable.
 */

defined( 'ABSPATH' ) || exit;

const CODI_PRUEBA_WINDOW        = 60;  // segundos de tolerancia de la firma
const CODI_PRUEBA_PER_10_MIN    = 6;   // pedidos nuevos
const CODI_PRUEBA_PER_DAY       = 40;

add_action( 'rest_api_init', static function (): void {
	$routes = [
		[ '/estado', 'GET', 'codi_prueba_estado' ],
		[ '/pedidos', 'POST', 'codi_prueba_crear' ],
		[ '/pedidos/(?P<id>\d{1,12})', 'GET', 'codi_prueba_pedido' ],
	];
	foreach ( $routes as [ $path, $method, $callback ] ) {
		register_rest_route( 'codi-prueba/v1', $path, [
			'methods'             => $method,
			'callback'            => $callback,
			'permission_callback' => 'codi_prueba_firma',
		] );
	}
} );

/** HMAC-SHA256 sobre hora, nonce, método, ruta y cuerpo. Sin secreto, todo se rechaza. */
function codi_prueba_firma( WP_REST_Request $request ) {
	$denied = new WP_Error( 'codi_prueba_auth', 'No autorizado', [ 'status' => 401 ] );
	$secret = (string) getenv( 'CODI_DEMO_SECRET' );
	$ts     = (string) $request->get_header( 'x_codi_ts' );
	$nonce  = (string) $request->get_header( 'x_codi_nonce' );
	$given  = (string) $request->get_header( 'x_codi_signature' );
	if ( strlen( $secret ) < 32 || ! ctype_digit( $ts ) || ! preg_match( '/^[0-9a-f]{32}$/', $nonce ) ) {
		return $denied;
	}
	if ( abs( time() - (int) $ts ) > CODI_PRUEBA_WINDOW ) {
		return $denied;
	}
	$base = implode( "\n", [ $ts, $nonce, $request->get_method(), $request->get_route(), hash( 'sha256', (string) $request->get_body() ) ] );
	if ( ! hash_equals( hash_hmac( 'sha256', $base, $secret ), $given ) ) {
		return $denied;
	}
	// Un nonce solo sirve una vez (option_name es único en la base de datos).
	global $wpdb;
	$wpdb->query( $wpdb->prepare( "DELETE FROM {$wpdb->options} WHERE option_name LIKE %s AND CAST(option_value AS UNSIGNED) < %d", $wpdb->esc_like( 'codi_nonce_' ) . '%', time() - 3 * CODI_PRUEBA_WINDOW ) );
	$fresh = $wpdb->query( $wpdb->prepare( "INSERT IGNORE INTO {$wpdb->options} (option_name, option_value, autoload) VALUES (%s, %s, 'off')", 'codi_nonce_' . $nonce, (string) time() ) );
	return 1 === $fresh ? true : $denied;
}

function codi_prueba_gateway(): ?WC_Gateway_Codi_Woo {
	if ( ! function_exists( 'codi_woo_load_core' ) || ! codi_woo_load_core() ) {
		return null;
	}
	$gateway = WC()->payment_gateways()->payment_gateways()[ WC_Gateway_Codi_Woo::ID ] ?? null;
	return $gateway instanceof WC_Gateway_Codi_Woo ? $gateway : null;
}

function codi_prueba_api( WC_Gateway_Codi_Woo $gateway ): Codi_Woo_API {
	return new Codi_Woo_API( (string) $gateway->get_option( 'api_base_url', '' ), Codi_Woo_Secrets::get_api_key() );
}

function codi_prueba_fail( int $status ): WP_Error {
	return new WP_Error( 'codi_prueba', 'No disponible', [ 'status' => $status ] );
}

function codi_prueba_resumen( WC_Order $order ): array {
	$paid = $order->is_paid();
	$date = $order->get_date_paid();
	return [
		'number'        => '#' . $order->get_order_number(),
		'amount'        => (float) $order->get_total(),
		'wooStatus'     => $order->get_status(),
		'paid'          => $paid,
		'transactionId' => $paid ? (string) $order->get_transaction_id() : '',
		'paidAt'        => $paid && $date ? $date->getTimestamp() : 0,
	];
}

function codi_prueba_estado() {
	$gateway = codi_prueba_gateway();
	if ( ! $gateway ) {
		return codi_prueba_fail( 503 );
	}
	$api     = codi_prueba_api( $gateway );
	$start   = microtime( true );
	$who     = $api->whoami();
	$latency = (int) round( ( microtime( true ) - $start ) * 1000 );

	$orders = [];
	foreach ( wc_get_orders( [ 'payment_method' => WC_Gateway_Codi_Woo::ID, 'limit' => 6, 'orderby' => 'date', 'order' => 'DESC' ] ) as $order ) {
		// El mismo método que usa el job de reconciliación del módulo.
		if ( ! $order->is_paid() && $order->get_date_created() && $order->get_date_created()->getTimestamp() > time() - DAY_IN_SECONDS ) {
			$gateway->reconcile_order( $order );
			$order = wc_get_order( $order->get_id() );
		}
		$orders[] = codi_prueba_resumen( $order );
	}

	$earlier = [];
	foreach ( array_slice( array_filter( array_map( 'trim', explode( ',', (string) get_option( 'codi_prueba_charges', '' ) ) ) ), 0, 6 ) as $id ) {
		$data = $api->get_status( $id );
		if ( ! is_wp_error( $data ) ) {
			$earlier[] = [
				'amount'        => (float) ( $data['amount'] ?? 0 ),
				'status'        => (string) ( $data['status'] ?? '' ),
				'transactionId' => (string) ( $data['transactionId'] ?? '' ),
				'paidAt'        => (int) strtotime( (string) ( $data['paidAt'] ?? '' ) ),
			];
		}
	}

	return [
		'checkedAt'   => time(),
		'ready'       => ! is_wp_error( $who ) && ! empty( $who['peyConfigured'] ) && ! empty( $who['webhookConfigured'] ),
		'latencyMs'   => $latency,
		'wordpress'   => get_bloginfo( 'version' ),
		'woocommerce' => WC()->version,
		'plugin'      => CODI_WOO_VERSION,
		'zipSha256'   => (string) get_option( 'codi_prueba_zip_sha256', '' ),
		'checks'      => codi_prueba_checks( $gateway ),
		'orders'      => $orders,
		'earlier'     => $earlier,
	];
}

/** Comprobaciones hechas con las propias APIs de WordPress y WooCommerce. */
function codi_prueba_checks( WC_Gateway_Codi_Woo $gateway ): array {
	require_once ABSPATH . 'wp-admin/includes/plugin.php';
	$file   = plugin_basename( CODI_WOO_PLUGIN_FILE );
	$compat = \Automattic\WooCommerce\Utilities\FeaturesUtil::get_compatible_features_for_plugin( $file )['compatible'] ?? [];
	$stored = (string) get_option( Codi_Woo_Secrets::OPTION, '' );
	return [
		'active'    => is_plugin_active( $file ),
		'gateway'   => $gateway->id,
		'enabled'   => 'yes' === $gateway->enabled,
		'hpos'      => in_array( 'custom_order_tables', $compat, true ),
		'blocks'    => in_array( 'cart_checkout_blocks', $compat, true ),
		'scheduled' => function_exists( 'as_has_scheduled_action' ) && as_has_scheduled_action( Codi_Woo_Reconciler::HOOK ),
		'encrypted' => '' !== $stored && ! str_starts_with( $stored, 'cgwp_' ),
	];
}

function codi_prueba_recientes( int $seconds ): int {
	return count( wc_get_orders( [
		'payment_method' => WC_Gateway_Codi_Woo::ID,
		'date_created'   => '>' . ( time() - $seconds ),
		'limit'          => CODI_PRUEBA_PER_DAY,
		'return'         => 'ids',
	] ) );
}

/** Crea un pedido real y lo cobra con process_payment() del módulo, igual que el checkout. */
function codi_prueba_crear( WP_REST_Request $request ) {
	$input  = (array) $request->get_json_params();
	$method = 'push' === ( $input['method'] ?? '' ) ? 'push' : 'qr';
	$phone  = 'push' === $method ? (string) preg_replace( '/\D/', '', (string) ( $input['phone'] ?? '' ) ) : '';
	if ( 'push' === $method && ! preg_match( '/^[0-9]{10}$/', $phone ) ) {
		return codi_prueba_fail( 400 );
	}
	$gateway = codi_prueba_gateway();
	$post    = get_page_by_path( 'prueba-codi', OBJECT, 'product' );
	$product = $post ? wc_get_product( $post->ID ) : null;
	if ( ! $gateway || ! $product ) {
		return codi_prueba_fail( 503 );
	}
	if ( codi_prueba_recientes( 600 ) >= CODI_PRUEBA_PER_10_MIN || codi_prueba_recientes( DAY_IN_SECONDS ) >= CODI_PRUEBA_PER_DAY ) {
		return codi_prueba_fail( 429 );
	}

	wc_load_cart();
	$order = wc_create_order();
	$order->add_product( $product, 1 );
	$order->set_payment_method( $gateway );
	$order->calculate_totals();
	$order->save();

	// Los mismos campos que envía el checkout; el celular no se guarda en el pedido.
	$_POST['codi_woo_method'] = $method;
	$_POST['codi_woo_phone']  = $phone;
	$result = $gateway->process_payment( $order->get_id() );
	unset( $_POST['codi_woo_method'], $_POST['codi_woo_phone'] );
	wc_clear_notices();
	$order = wc_get_order( $order->get_id() );
	$qr    = (string) $order->get_meta( '_codi_woo_qr_string' );
	if ( 'success' !== ( $result['result'] ?? '' ) || $method !== (string) $order->get_meta( '_codi_woo_method' ) || ( 'qr' === $method && '' === $qr ) ) {
		$order->update_status( 'failed' );
		return codi_prueba_fail( 502 );
	}

	return new WP_REST_Response( [
		'id'        => $order->get_id(),
		'number'    => '#' . $order->get_order_number(),
		'amount'    => (float) $order->get_total(),
		'method'    => $method,
		'qrString'  => $qr,
		'expiresAt' => time() + 600, // vigencia del QR que fija el backend
	], 201 );
}

function codi_prueba_pedido( WP_REST_Request $request ) {
	$gateway = codi_prueba_gateway();
	if ( ! $gateway ) {
		return codi_prueba_fail( 503 );
	}
	$order = wc_get_order( (int) $request['id'] );
	if ( ! $order instanceof WC_Order || WC_Gateway_Codi_Woo::ID !== $order->get_payment_method() ) {
		return codi_prueba_fail( 404 );
	}
	if ( ! $order->is_paid() ) {
		$gateway->reconcile_order( $order );
		$order = wc_get_order( $order->get_id() );
	}
	return codi_prueba_resumen( $order );
}
