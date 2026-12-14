<?php
/**
 * Almacenamiento cifrado de la llave de comercio (libsodium secretbox).
 *
 * La llave se cifra con una clave derivada de AUTH_KEY y SECURE_AUTH_KEY de
 * WordPress; nunca se guarda en claro ni se devuelve al navegador. Si no hay
 * libsodium, no se almacena nada (fail-closed).
 *
 * @package Codi_Gateway_Woo
 */

defined( 'ABSPATH' ) || exit;

final class Codi_Woo_Secrets {

	public const OPTION = 'codi_woo_api_key_enc';

	public static function available(): bool {
		return function_exists( 'sodium_crypto_secretbox' )
			&& defined( 'AUTH_KEY' ) && '' !== AUTH_KEY
			&& defined( 'SECURE_AUTH_KEY' ) && '' !== SECURE_AUTH_KEY;
	}

	private static function key(): string {
		return hash_hmac( 'sha256', 'codi-gateway-woo:api-key:v1', AUTH_KEY . '|' . SECURE_AUTH_KEY, true );
	}

	public static function encrypt( string $plain ): string|false {
		if ( ! self::available() ) {
			return false;
		}
		$nonce  = random_bytes( SODIUM_CRYPTO_SECRETBOX_NONCEBYTES );
		$cipher = sodium_crypto_secretbox( $plain, $nonce, self::key() );
		return base64_encode( $nonce . $cipher ); // phpcs:ignore WordPress.PHP.DiscouragedPHPFunctions.obfuscation_base64_encode
	}

	public static function decrypt( string $encoded ): string|false {
		if ( ! self::available() || '' === $encoded ) {
			return false;
		}
		$raw = base64_decode( $encoded, true ); // phpcs:ignore WordPress.PHP.DiscouragedPHPFunctions.obfuscation_base64_decode
		if ( false === $raw || strlen( $raw ) <= SODIUM_CRYPTO_SECRETBOX_NONCEBYTES ) {
			return false;
		}
		$nonce  = substr( $raw, 0, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES );
		$cipher = substr( $raw, SODIUM_CRYPTO_SECRETBOX_NONCEBYTES );
		$plain  = sodium_crypto_secretbox_open( $cipher, $nonce, self::key() );
		return false === $plain ? false : $plain;
	}

	public static function store_api_key( string $plain ): bool {
		$enc = self::encrypt( trim( $plain ) );
		if ( false === $enc ) {
			return false;
		}
		update_option( self::OPTION, $enc, false );
		return true;
	}

	public static function get_api_key(): string {
		$enc = (string) get_option( self::OPTION, '' );
		if ( '' === $enc ) {
			return '';
		}
		$plain = self::decrypt( $enc );
		return false === $plain ? '' : $plain;
	}

	public static function has_api_key(): bool {
		return '' !== self::get_api_key();
	}

	public static function delete(): void {
		delete_option( self::OPTION );
	}
}
