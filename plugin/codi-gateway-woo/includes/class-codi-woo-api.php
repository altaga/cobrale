<?php
/**
 * Cliente HTTP hacia el backend del comercio (API Gateway de su cuenta AWS).
 *
 * - La llave de comercio viaja solo en la cabecera Authorization.
 * - No se siguen redirecciones y se rechazan destinos inseguros (salvo desarrollo local).
 * - Todas las respuestas se validan; un error del backend nunca se muestra como éxito.
 *
 * @package Codi_Gateway_Woo
 */

defined( 'ABSPATH' ) || exit;

final class Codi_Woo_API {

	private const TIMEOUT = 15;

	private string $base_url;
	private string $api_key;

	public function __construct( string $base_url, string $api_key ) {
		$this->base_url = untrailingslashit( trim( $base_url ) );
		$this->api_key  = trim( $api_key );
	}

	/**
	 * Permite http:// solo con la constante CODI_WOO_ALLOW_HTTP en wp-config.php
	 * y únicamente para hosts locales (desarrollo con Docker).
	 */
	public static function allows_insecure_dev(): bool {
		return defined( 'CODI_WOO_ALLOW_HTTP' ) && true === CODI_WOO_ALLOW_HTTP;
	}

	/**
	 * Valida la URL base. Devuelve la URL normalizada o WP_Error.
	 *
	 * @return string|WP_Error
	 */
	public static function validate_base_url( string $raw ) {
		$url = untrailingslashit( trim( $raw ) );
		if ( '' === $url ) {
			return new WP_Error( 'codi_woo_url_empty', __( 'Indica la URL base del backend.', 'codi-gateway-woo' ) );
		}
		$parts = wp_parse_url( $url );
		if ( ! is_array( $parts ) || empty( $parts['scheme'] ) || empty( $parts['host'] ) ) {
			return new WP_Error( 'codi_woo_url_invalid', __( 'La URL base no es válida.', 'codi-gateway-woo' ) );
		}
		if ( isset( $parts['user'] ) || isset( $parts['pass'] ) ) {
			return new WP_Error( 'codi_woo_url_credentials', __( 'La URL no puede incluir usuario ni contraseña.', 'codi-gateway-woo' ) );
		}
		$scheme = strtolower( $parts['scheme'] );
		if ( 'https' === $scheme ) {
			return $url;
		}
		$local_hosts = [ 'localhost', '127.0.0.1', 'wordpress-api', 'host.docker.internal' ];
		if ( 'http' === $scheme && self::allows_insecure_dev() && in_array( strtolower( $parts['host'] ), $local_hosts, true ) ) {
			return $url;
		}
		return new WP_Error( 'codi_woo_url_insecure', __( 'La URL base debe usar https.', 'codi-gateway-woo' ) );
	}

	public function is_configured(): bool {
		return '' !== $this->api_key && ! is_wp_error( self::validate_base_url( $this->base_url ) );
	}

	/**
	 * Verifica la llave contra el backend real.
	 *
	 * @return array<string,mixed>|WP_Error
	 */
	public function whoami() {
		return $this->request( 'GET', '/whoami' );
	}

	/**
	 * @return array<string,mixed>|WP_Error
	 */
	public function create_charge( int $order_id, float $amount, string $concept, string $method = 'qr', string $phone = '' ) {
		$body = [
			'orderId' => (string) $order_id,
			'amount'  => round( $amount, 2 ),
			'concept' => mb_substr( $concept, 0, 40 ),
			'method'  => 'push' === $method ? 'push' : 'qr',
		];
		if ( 'push' === $method ) {
			// El celular solo se reenvía a Pey desde el backend; aquí no se guarda ni se registra.
			$body['phoneNumber'] = $phone;
		}
		return $this->request(
			'POST',
			'/charges',
			$body,
			[
				'Idempotency-Key' => 'wp-order-' . $order_id,
			]
		);
	}

	/**
	 * @return array<string,mixed>|WP_Error
	 */
	public function get_status( string $charge_id ) {
		return $this->request( 'GET', '/charges/' . rawurlencode( $charge_id ) );
	}

	/**
	 * @param array<string,mixed>|null  $body
	 * @param array<string,string>      $extra_headers
	 * @return array<string,mixed>|WP_Error
	 */
	private function request( string $method, string $path, ?array $body = null, array $extra_headers = [] ) {
		if ( '' === $this->api_key ) {
			return new WP_Error( 'codi_woo_key_missing', __( 'Falta la llave de comercio en los ajustes.', 'codi-gateway-woo' ) );
		}
		$base = self::validate_base_url( $this->base_url );
		if ( is_wp_error( $base ) ) {
			return $base;
		}

		$args = [
			'timeout'            => self::TIMEOUT,
			'redirection'        => 0,
			'reject_unsafe_urls' => ! self::allows_insecure_dev(),
			'headers'            => array_merge(
				[
					'Accept'        => 'application/json',
					'Content-Type'  => 'application/json',
					'Authorization' => 'Bearer ' . $this->api_key,
					'User-Agent'    => 'CodiGatewayWoo/' . CODI_WOO_VERSION,
				],
				$extra_headers
			),
		];

		$url = $base . $path;
		// En producción usa wp_safe_remote_* (bloquea IPs privadas y metadatos cloud 169.254.169.254).
		if ( 'GET' === $method ) {
			$response = self::allows_insecure_dev() ? wp_remote_get( $url, $args ) : wp_safe_remote_get( $url, $args );
		} else {
			$args['body'] = wp_json_encode( $body ?? new stdClass() );
			$response     = self::allows_insecure_dev() ? wp_remote_post( $url, $args ) : wp_safe_remote_post( $url, $args );
		}

		return $this->parse_response( $response );
	}

	/**
	 * @param array|WP_Error $response
	 * @return array<string,mixed>|WP_Error
	 */
	private function parse_response( $response ) {
		if ( is_wp_error( $response ) ) {
			return new WP_Error(
				'codi_woo_api_http',
				/* translators: %s: transport error */
				sprintf( __( 'No se pudo contactar el backend: %s', 'codi-gateway-woo' ), $response->get_error_message() )
			);
		}

		$code = (int) wp_remote_retrieve_response_code( $response );
		$data = json_decode( (string) wp_remote_retrieve_body( $response ), true );

		if ( ! is_array( $data ) ) {
			return new WP_Error(
				'codi_woo_api_json',
				/* translators: %d: HTTP status */
				sprintf( __( 'Respuesta inválida del backend (HTTP %d).', 'codi-gateway-woo' ), $code ),
				[ 'status' => $code ]
			);
		}

		if ( $code >= 400 ) {
			$message = isset( $data['error'] ) && is_string( $data['error'] )
				? $data['error']
				: sprintf( 'HTTP %d', $code );
			return new WP_Error( 'codi_woo_api_error', $message, [ 'status' => $code ] );
		}

		return $data;
	}
}
