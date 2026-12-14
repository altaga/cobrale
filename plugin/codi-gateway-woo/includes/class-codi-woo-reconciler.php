<?php
/**
 * Reconciliación en servidor: aplica en WooCommerce los pagos confirmados por el backend
 * para pedidos pendientes, aunque el cliente haya cerrado la página. El backend los
 * confirma con el webhook de Pey o, si no ha llegado, consultando a Pey.
 *
 * Límite: solo revisa pedidos en espera de las últimas 24 h.
 * Usa Action Scheduler (incluido con WooCommerce) con un job recurrente único.
 *
 * @package Codi_Gateway_Woo
 */

defined( 'ABSPATH' ) || exit;

final class Codi_Woo_Reconciler {

	public const HOOK      = 'codi_woo_reconcile';
	public const GROUP     = 'codi-gateway-woo';
	public const INTERVAL  = 300; // segundos
	public const LOOKBACK  = 86400; // ventana: pedidos de las últimas 24 h
	public const BATCH     = 50;

	public static function register(): void {
		add_action( self::HOOK, [ __CLASS__, 'run' ] );
		add_action( 'admin_init', [ __CLASS__, 'ensure_scheduled' ] );
	}

	public static function ensure_scheduled(): void {
		if ( ! function_exists( 'as_has_scheduled_action' ) || ! function_exists( 'as_schedule_recurring_action' ) ) {
			return;
		}
		if ( as_has_scheduled_action( self::HOOK, null, self::GROUP ) ) {
			return;
		}
		as_schedule_recurring_action( time() + self::INTERVAL, self::INTERVAL, self::HOOK, [], self::GROUP, true );
	}

	public static function unschedule(): void {
		if ( function_exists( 'as_unschedule_all_actions' ) ) {
			as_unschedule_all_actions( self::HOOK, [], self::GROUP );
		}
	}

	/**
	 * Job de Action Scheduler.
	 */
	public static function run(): void {
		if ( ! function_exists( 'wc_get_orders' ) || ! function_exists( 'WC' ) ) {
			return;
		}
		$gateways = WC()->payment_gateways() ? WC()->payment_gateways()->payment_gateways() : [];
		$gateway  = $gateways[ WC_Gateway_Codi_Woo::ID ] ?? null;
		if ( ! $gateway instanceof WC_Gateway_Codi_Woo ) {
			return;
		}

		$orders = wc_get_orders(
			[
				'status'         => 'on-hold',
				'payment_method' => WC_Gateway_Codi_Woo::ID,
				'date_created'   => '>' . ( time() - self::LOOKBACK ),
				'limit'          => self::BATCH,
				'return'         => 'objects',
			]
		);

		foreach ( $orders as $order ) {
			if ( ! $order instanceof WC_Order ) {
				continue;
			}
			$gateway->reconcile_order( $order );
		}
	}
}
