<?php
/**
 * Limpieza al desinstalar el plugin (no al desactivar).
 *
 * Borra ajustes y la llave de comercio cifrada. No borra metadatos de pedidos
 * (_codi_woo_charge_id, etc.) para conservar el historial contable de la tienda.
 *
 * @package Codi_Gateway_Woo
 */

defined( 'WP_UNINSTALL_PLUGIN' ) || exit;

delete_option( 'woocommerce_codi_gateway_woo_settings' );
delete_option( 'codi_woo_api_key_enc' );
