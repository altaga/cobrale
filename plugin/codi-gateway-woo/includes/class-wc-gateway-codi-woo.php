<?php
/**
 * Pasarela WooCommerce — cobros CoDi (QR) vía backend del comercio.
 *
 * Hooks públicos (extensión):
 *  - do_action( 'codi_woo_charge_created', WC_Order $order, string $charge_id, string $qr_string )
 *  - do_action( 'codi_woo_paid', WC_Order $order, array $data )
 *  - apply_filters( 'codi_woo_concept', string $concept, WC_Order $order )
 *
 * @package Codi_Gateway_Woo
 */

defined( 'ABSPATH' ) || exit;

class WC_Gateway_Codi_Woo extends WC_Payment_Gateway {

	public const ID = 'codi_gateway_woo';

	private const AJAX_NONCE_PREFIX = 'codi_woo_';

	private ?Codi_Woo_API $api = null;

	public function __construct() {
		$this->id                 = self::ID;
		$this->icon               = '';
		$this->has_fields         = false;
		$this->method_title       = __( 'CoDi Gateway', 'codi-gateway-woo' );
		$this->method_description = __(
			'Cobros CoDi con QR. Los cobros se crean y se verifican en el backend de tu comercio, con tu propia API key de Pey.',
			'codi-gateway-woo'
		);
		$this->supports = [ 'products' ];

		$this->init_form_fields();
		$this->init_settings();

		$this->title       = (string) $this->get_option( 'title', __( 'Pago con CoDi (QR)', 'codi-gateway-woo' ) );
		$this->description = (string) $this->get_option(
			'description',
			__( 'Paga escaneando un código QR desde tu aplicación bancaria.', 'codi-gateway-woo' )
		);
		$this->enabled    = (string) $this->get_option( 'enabled', 'no' );
		$this->has_fields = $this->push_enabled();

		add_action( 'woocommerce_update_options_payment_gateways_' . $this->id, [ $this, 'process_admin_options' ] );
		add_action( 'woocommerce_thankyou_' . $this->id, [ $this, 'thankyou_page' ] );
		add_filter( 'woocommerce_order_actions', [ $this, 'add_reconcile_action' ] );
		add_action( 'woocommerce_order_action_codi_woo_reconcile', [ $this, 'handle_reconcile_action' ] );
		add_action( 'woocommerce_email_before_order_table', [ $this, 'email_instructions' ], 10, 3 );

		add_action( 'wp_ajax_codi_woo_poll', [ $this, 'ajax_poll_status' ] );
		add_action( 'wp_ajax_nopriv_codi_woo_poll', [ $this, 'ajax_poll_status' ] );
	}

	// ── Ajustes ─────────────────────────────────────────────────────

	public function init_form_fields(): void {
		$this->form_fields = [
			'enabled'      => [
				'title'   => __( 'Activar', 'codi-gateway-woo' ),
				'type'    => 'checkbox',
				'label'   => __( 'Habilitar Pago con CoDi (QR) en el checkout', 'codi-gateway-woo' ),
				'default' => 'no',
			],
			'title'        => [
				'title'       => __( 'Título', 'codi-gateway-woo' ),
				'type'        => 'text',
				'description' => __( 'Nombre visible para el cliente.', 'codi-gateway-woo' ),
				'default'     => __( 'Pago con CoDi (QR)', 'codi-gateway-woo' ),
				'desc_tip'    => true,
			],
			'description'  => [
				'title'       => __( 'Descripción', 'codi-gateway-woo' ),
				'type'        => 'textarea',
				'description' => __( 'Texto bajo el método de pago.', 'codi-gateway-woo' ),
				'default'     => __( 'Paga escaneando un código QR desde tu aplicación bancaria.', 'codi-gateway-woo' ),
			],
			'api_base_url' => [
				'title'       => __( 'URL del backend', 'codi-gateway-woo' ),
				'type'        => 'codi_woo_url',
				'description' => __( 'URL base de la API desplegada en tu cuenta AWS (salida del stack CDK, sin barra final). Debe usar https.', 'codi-gateway-woo' ),
				'default'     => '',
				'placeholder' => 'https://xxxx.execute-api.<region>.amazonaws.com/prod',
			],
			'api_key'      => [
				'title'       => __( 'Llave de comercio', 'codi-gateway-woo' ),
				'type'        => 'codi_woo_secret',
				'description' => __( 'Llave cgwp_live_… generada con el comando de emisión. Se guarda cifrada y nunca se muestra de nuevo.', 'codi-gateway-woo' ),
				'default'     => '',
			],
			'enable_push'  => [
				'title'       => __( 'CoDi push', 'codi-gateway-woo' ),
				'type'        => 'checkbox',
				'label'       => __( 'Ofrecer también el pago con solicitud en la app del banco (CoDi push)', 'codi-gateway-woo' ),
				'description' => __( 'El cliente escribe su celular y recibe la solicitud de pago en su banca. El celular solo viaja a Pey: no se guarda en el pedido ni en el backend. Requiere que el evento codi.pn.payment_received esté registrado en Pey.', 'codi-gateway-woo' ),
				'default'     => 'no',
			],
			'require_mxn'  => [
				'title'   => __( 'Solo MXN', 'codi-gateway-woo' ),
				'type'    => 'checkbox',
				'label'   => __( 'Ocultar el método si la moneda de la tienda no es MXN', 'codi-gateway-woo' ),
				'default' => 'yes',
			],
			'debug_log'    => [
				'title'       => __( 'Registro de diagnóstico', 'codi-gateway-woo' ),
				'type'        => 'checkbox',
				'label'       => __( 'Guardar eventos de cobro en WooCommerce → Estado → Registros (nunca registra llaves)', 'codi-gateway-woo' ),
				'default'     => 'no',
			],
		];
	}

	/**
	 * Campo de URL: validado con la misma regla que usa el cliente (https; http solo en desarrollo).
	 *
	 * @param string $key   Clave del campo.
	 * @param mixed  $value Valor enviado.
	 */
	public function validate_codi_woo_url_field( $key, $value ): string {
		$raw = is_string( $value ) ? trim( $value ) : '';
		if ( '' === $raw ) {
			return '';
		}
		$valid = Codi_Woo_API::validate_base_url( $raw );
		if ( is_wp_error( $valid ) ) {
			$this->add_error( $valid->get_error_message() );
			return (string) $this->get_option( 'api_base_url', '' );
		}
		return $valid;
	}

	public function generate_codi_woo_url_html( $key, $data ): string {
		return $this->generate_text_html( $key, $data );
	}

	/**
	 * Campo de llave: nunca se muestra el valor. Se guarda cifrado fuera de los ajustes.
	 *
	 * @param string $key   Clave del campo.
	 * @param mixed  $value Valor enviado.
	 */
	public function validate_codi_woo_secret_field( $key, $value ): string {
		$raw = is_string( $value ) ? trim( $value ) : '';
		if ( '' === $raw ) {
			return '';
		}
		if ( ! Codi_Woo_Secrets::available() ) {
			$this->add_error( __( 'Este sitio no tiene libsodium o las sales AUTH_KEY/SECURE_AUTH_KEY. La llave no se guardó.', 'codi-gateway-woo' ) );
			return '';
		}
		if ( ! preg_match( '/^cgwp_(live|test)_[A-Za-z0-9_-]{43}$/', $raw ) ) {
			$this->add_error( __( 'El formato de la llave de comercio no es válido.', 'codi-gateway-woo' ) );
			return '';
		}
		if ( ! Codi_Woo_Secrets::store_api_key( $raw ) ) {
			$this->add_error( __( 'No se pudo guardar la llave de comercio.', 'codi-gateway-woo' ) );
		}
		return ''; // El valor real vive cifrado en su propia opción.
	}

	public function generate_codi_woo_secret_html( $key, $data ): string {
		$field_id = $this->get_field_key( $key );
		$has_key  = Codi_Woo_Secrets::has_api_key();
		$status   = $has_key
			? __( 'Llave guardada (cifrada). Escribe una nueva solo si quieres reemplazarla.', 'codi-gateway-woo' )
			: __( 'Aún no hay llave guardada.', 'codi-gateway-woo' );

		ob_start();
		?>
		<tr valign="top">
			<th scope="row" class="titledesc">
				<label for="<?php echo esc_attr( $field_id ); ?>"><?php echo esc_html( (string) $data['title'] ); ?></label>
			</th>
			<td class="forminp">
				<input
					type="password"
					class="input-text regular-input"
					name="<?php echo esc_attr( $field_id ); ?>"
					id="<?php echo esc_attr( $field_id ); ?>"
					value=""
					autocomplete="new-password"
					spellcheck="false"
					placeholder="cgwp_live_…"
				/>
				<p class="description"><?php echo esc_html( (string) $data['description'] ); ?></p>
				<p class="description"><strong><?php echo esc_html( $status ); ?></strong></p>
			</td>
		</tr>
		<?php
		return (string) ob_get_clean();
	}

	/**
	 * Guarda los ajustes y verifica la conexión real con el backend.
	 */
	public function process_admin_options() {
		$saved     = parent::process_admin_options();
		$this->api = null;

		$api = $this->build_api();
		if ( ! $api->is_configured() ) {
			WC_Admin_Settings::add_error(
				__( 'Indica la URL del backend (https) y la llave de comercio para activar CoDi Gateway.', 'codi-gateway-woo' )
			);
			return $saved;
		}

		$who = $api->whoami();
		if ( is_wp_error( $who ) ) {
			WC_Admin_Settings::add_error(
				/* translators: %s: error */
				sprintf( __( 'No se pudo verificar la conexión: %s', 'codi-gateway-woo' ), $who->get_error_message() )
			);
			return $saved;
		}

		WC_Admin_Settings::add_message( __( 'Conexión verificada con el backend.', 'codi-gateway-woo' ) );
		if ( empty( $who['peyConfigured'] ) ) {
			WC_Admin_Settings::add_error(
				__( 'El backend responde, pero aún no tiene la llave de Pey cargada en Secrets Manager. Los cobros fallarán hasta cargarla.', 'codi-gateway-woo' )
			);
		}
		return $saved;
	}

	public function is_available(): bool {
		if ( ! parent::is_available() ) {
			return false;
		}
		if ( ! $this->build_api()->is_configured() ) {
			return false;
		}
		if ( 'yes' === $this->get_option( 'require_mxn', 'yes' ) && function_exists( 'get_woocommerce_currency' ) ) {
			$currency = strtoupper( (string) get_woocommerce_currency() );
			if ( '' !== $currency && 'MXN' !== $currency ) {
				return false;
			}
		}
		return true;
	}

	private function build_api(): Codi_Woo_API {
		if ( null === $this->api ) {
			$this->api = new Codi_Woo_API(
				(string) $this->get_option( 'api_base_url', '' ),
				Codi_Woo_Secrets::get_api_key()
			);
		}
		return $this->api;
	}

	/**
	 * Registro estructurado en WooCommerce (wc_get_logger). Nunca escribe llaves ni tokens.
	 *
	 * @param array<string,scalar> $context Datos no sensibles (order_id, charge_id, status).
	 */
	private function log( string $level, string $message, array $context = [] ): void {
		if ( 'error' !== $level && 'yes' !== $this->get_option( 'debug_log', 'no' ) ) {
			return;
		}
		if ( ! function_exists( 'wc_get_logger' ) ) {
			return;
		}
		$logger = wc_get_logger();
		$ctx    = array_merge( [ 'source' => 'codi-gateway-woo' ], $context );
		if ( method_exists( $logger, $level ) ) {
			$logger->{$level}( $message, $ctx );
		} else {
			$logger->info( $message, $ctx );
		}
	}

	// ── Checkout ────────────────────────────────────────────────────

	public function push_enabled(): bool {
		return 'yes' === (string) $this->get_option( 'enable_push', 'no' );
	}

	/**
	 * Forma de pago elegida y celular, leídos de la petición del checkout (clásico o bloques:
	 * en ambos WooCommerce deja los campos del método en $_POST). El celular no se guarda.
	 *
	 * @return array{0:string,1:string} [ método, celular ]
	 */
	private function requested_method(): array {
		// phpcs:disable WordPress.Security.NonceVerification.Missing -- el nonce del checkout lo verifica WooCommerce antes de process_payment.
		$method = isset( $_POST['codi_woo_method'] ) ? sanitize_key( wp_unslash( (string) $_POST['codi_woo_method'] ) ) : 'qr';
		$phone  = isset( $_POST['codi_woo_phone'] ) ? preg_replace( '/\D/', '', wp_unslash( (string) $_POST['codi_woo_phone'] ) ) : '';
		// phpcs:enable
		if ( 'push' !== $method || ! $this->push_enabled() ) {
			return [ 'qr', '' ];
		}
		return [ 'push', (string) $phone ];
	}

	/**
	 * Campos del checkout clásico: elección del método y celular (solo si el comercio ofrece push).
	 */
	public function payment_fields(): void {
		$description = (string) $this->get_option( 'description', '' );
		if ( '' !== $description ) {
			echo '<p>' . wp_kses_post( $description ) . '</p>';
		}
		if ( ! $this->push_enabled() ) {
			return;
		}
		?>
		<fieldset class="codi-woo-fields">
			<legend><?php echo esc_html__( 'Forma de pago', 'codi-gateway-woo' ); ?></legend>
			<label>
				<input type="radio" name="codi_woo_method" value="qr" checked="checked" />
				<?php echo esc_html__( 'Escanear QR', 'codi-gateway-woo' ); ?>
			</label>
			<label>
				<input type="radio" name="codi_woo_method" value="push" />
				<?php echo esc_html__( 'Solicitud en mi app del banco', 'codi-gateway-woo' ); ?>
			</label>
			<label class="codi-woo-phone">
				<?php echo esc_html__( 'Celular (10 dígitos, solo para la solicitud)', 'codi-gateway-woo' ); ?>
				<input type="tel" name="codi_woo_phone" inputmode="numeric" autocomplete="tel-national" maxlength="10" pattern="[0-9]{10}" />
			</label>
		</fieldset>
		<?php
	}

	public function validate_fields(): bool {
		[ $method, $phone ] = $this->requested_method();
		if ( 'push' === $method && ! preg_match( '/^[0-9]{10}$/', $phone ) ) {
			wc_add_notice( __( 'Escribe tu celular a 10 dígitos para recibir la solicitud de pago.', 'codi-gateway-woo' ), 'error' );
			return false;
		}
		return true;
	}

	public function process_payment( $order_id ): array {
		$order = wc_get_order( $order_id );
		if ( ! $order ) {
			wc_add_notice( __( 'Pedido no encontrado.', 'codi-gateway-woo' ), 'error' );
			return [ 'result' => 'failure' ];
		}

		// En el checkout por bloques no se llama a validate_fields(): se valida aquí también.
		[ $method, $phone ] = $this->requested_method();
		if ( 'push' === $method && ! preg_match( '/^[0-9]{10}$/', $phone ) ) {
			wc_add_notice( __( 'Escribe tu celular a 10 dígitos para recibir la solicitud de pago.', 'codi-gateway-woo' ), 'error' );
			return [ 'result' => 'failure' ];
		}

		// Reintento del cliente: si el pedido ya tiene un cobro vivo, no se crea otro.
		if ( '' !== (string) $order->get_meta( '_codi_woo_charge_id' ) && ! $order->is_paid() ) {
			return [ 'result' => 'success', 'redirect' => $this->get_return_url( $order ) ];
		}

		$total = (float) $order->get_total();
		if ( $total <= 0 ) {
			wc_add_notice( __( 'El monto del pedido debe ser mayor a cero para cobrar con CoDi.', 'codi-gateway-woo' ), 'error' );
			return [ 'result' => 'failure' ];
		}

		$concept = (string) apply_filters(
			'codi_woo_concept',
			/* translators: %s: order number */
			sprintf( __( 'Pedido %s', 'codi-gateway-woo' ), $order->get_order_number() ),
			$order
		);

		$result = $this->build_api()->create_charge( (int) $order_id, $total, $concept, $method, $phone );
		if ( is_wp_error( $result ) ) {
			$this->log(
				'error',
				'Error al crear cobro CoDi: ' . $result->get_error_code(),
				[ 'order_id' => (int) $order_id ]
			);
			wc_add_notice(
				/* translators: %s: error */
				sprintf( __( 'No se pudo crear el cobro CoDi: %s', 'codi-gateway-woo' ), $result->get_error_message() ),
				'error'
			);
			return [ 'result' => 'failure' ];
		}

		$charge_id = sanitize_text_field( (string) ( $result['chargeId'] ?? '' ) );
		$qr_string = (string) ( $result['qrString'] ?? '' );
		// Un cobro por QR necesita su código; uno por push no tiene QR.
		if ( '' === $charge_id || ( 'qr' === $method && '' === $qr_string ) ) {
			$this->log( 'error', 'Backend devolvió cobro incompleto', [ 'order_id' => (int) $order_id ] );
			wc_add_notice( __( 'El backend no devolvió el cobro completo.', 'codi-gateway-woo' ), 'error' );
			return [ 'result' => 'failure' ];
		}

		$order->update_meta_data( '_codi_woo_charge_id', $charge_id );
		$order->update_meta_data( '_codi_woo_method', $method );
		$order->update_meta_data( '_codi_woo_qr_string', 'push' === $method ? '' : $qr_string );
		$order->update_status(
			'on-hold',
			/* translators: %s: charge id */
			sprintf( __( 'Esperando pago CoDi. Cobro: %s', 'codi-gateway-woo' ), $charge_id )
		);
		$order->save();

		if ( function_exists( 'wc_maybe_reduce_stock_levels' ) ) {
			wc_maybe_reduce_stock_levels( $order_id );
		}
		if ( WC()->cart ) {
			WC()->cart->empty_cart();
		}

		$this->log(
			'info',
			'Cobro CoDi creado',
			[ 'order_id' => (int) $order_id, 'charge_id' => $charge_id ]
		);

		do_action( 'codi_woo_charge_created', $order, $charge_id, $qr_string );

		return [ 'result' => 'success', 'redirect' => $this->get_return_url( $order ) ];
	}

	public function thankyou_page( $order_id ): void {
		$order = wc_get_order( $order_id );
		if ( ! $order ) {
			return;
		}
		$charge_id = (string) $order->get_meta( '_codi_woo_charge_id' );
		$qr_string = (string) $order->get_meta( '_codi_woo_qr_string' );
		$is_push   = 'push' === (string) $order->get_meta( '_codi_woo_method' );
		if ( '' === $charge_id || ( ! $is_push && '' === $qr_string ) ) {
			return;
		}

		if ( $order->is_paid() ) {
			echo '<div class="codi-woo-paid"><p><strong>' . esc_html__( 'Pago CoDi recibido', 'codi-gateway-woo' ) . '</strong></p></div>';
			return;
		}

		$nonce = wp_create_nonce( self::AJAX_NONCE_PREFIX . (int) $order_id );
		$i18n  = wp_json_encode(
			[
				'waiting' => __( 'Esperando pago…', 'codi-gateway-woo' ),
				'paid'    => __( '¡Pago recibido! Tu pedido quedó confirmado.', 'codi-gateway-woo' ),
				'expired' => __( 'Tiempo de espera agotado. Recarga la página si ya pagaste.', 'codi-gateway-woo' ),
				'error'   => __( 'No se pudo consultar el estado. Reintentando…', 'codi-gateway-woo' ),
			]
		);
		?>
		<section
			id="codi-woo-pay"
			class="codi-woo-wrapper"
			aria-live="polite"
			data-charge-id="<?php echo esc_attr( $charge_id ); ?>"
			data-qr-string="<?php echo esc_attr( $qr_string ); ?>"
			data-ajax-url="<?php echo esc_url( admin_url( 'admin-ajax.php' ) ); ?>"
			data-nonce="<?php echo esc_attr( $nonce ); ?>"
			data-order-id="<?php echo esc_attr( (string) (int) $order_id ); ?>"
			data-order-key="<?php echo esc_attr( (string) $order->get_order_key() ); ?>"
			data-i18n="<?php echo esc_attr( (string) $i18n ); ?>"
		>
			<?php if ( $is_push ) : ?>
				<h3><?php echo esc_html__( 'Autoriza el pago en tu app del banco', 'codi-gateway-woo' ); ?></h3>
				<p><?php echo esc_html__( 'Te enviamos una solicitud de pago CoDi Push al celular que indicaste. Ábrela en tu banca y autorízala.', 'codi-gateway-woo' ); ?></p>
			<?php else : ?>
				<h3><?php echo esc_html__( 'Escanea el QR para pagar con CoDi', 'codi-gateway-woo' ); ?></h3>
				<div id="codi-woo-qr-container" role="img" aria-label="<?php echo esc_attr__( 'Código QR CoDi', 'codi-gateway-woo' ); ?>"></div>
			<?php endif; ?>
			<p class="codi-woo-amount">
				<?php echo esc_html__( 'Total', 'codi-gateway-woo' ); ?>:
				<strong><?php echo wp_kses_post( wc_price( (float) $order->get_total(), [ 'currency' => $order->get_currency() ] ) ); ?></strong>
			</p>
			<p id="codi-woo-status" class="codi-woo-status"><?php echo esc_html__( 'Esperando pago…', 'codi-gateway-woo' ); ?></p>
		</section>
		<?php
	}

	public function email_instructions( $order, $sent_to_admin, $plain_text = false ): void {
		if ( ! $order instanceof WC_Order ) {
			return;
		}
		if ( self::ID !== $order->get_payment_method() || $sent_to_admin || $order->is_paid() ) {
			return;
		}
		$msg = 'push' === (string) $order->get_meta( '_codi_woo_method' )
			? __( 'Tu pedido espera el pago CoDi Push. Autoriza la solicitud en la app de tu banco.', 'codi-gateway-woo' )
			: __( 'Tu pedido espera el pago CoDi. Abre el enlace del pedido y escanea el QR con tu banca.', 'codi-gateway-woo' );
		if ( $plain_text ) {
			echo "\n" . esc_html( $msg ) . "\n";
			return;
		}
		echo '<p><strong>' . esc_html( $msg ) . '</strong></p>';
	}

	// ── AJAX (visitantes sin sesión incluidos) ──────────────────────

	/**
	 * Valida la petición: nonce por pedido, clave del pedido de WooCommerce (secreto que
	 * solo tiene el comprador) y que el cobro coincida con el del pedido.
	 */
	private function authorize_order_request( int $order_id ): WC_Order {
		if ( $order_id <= 0 ) {
			wp_send_json_error( [ 'message' => __( 'Pedido inválido.', 'codi-gateway-woo' ) ], 400 );
		}
		if ( ! check_ajax_referer( self::AJAX_NONCE_PREFIX . $order_id, 'nonce', false ) ) {
			wp_send_json_error( [ 'message' => __( 'Sesión de pago expirada. Recarga la página.', 'codi-gateway-woo' ) ], 403 );
		}
		$order = wc_get_order( $order_id );
		if ( ! $order || self::ID !== $order->get_payment_method() ) {
			wp_send_json_error( [ 'message' => __( 'Pedido no encontrado.', 'codi-gateway-woo' ) ], 404 );
		}
		$order_key = sanitize_text_field( wp_unslash( (string) ( $_REQUEST['order_key'] ?? '' ) ) );
		if ( '' === $order_key || ! hash_equals( (string) $order->get_order_key(), $order_key ) ) {
			wp_send_json_error( [ 'message' => __( 'No autorizado para este pedido.', 'codi-gateway-woo' ) ], 403 );
		}
		return $order;
	}

	private function requested_charge_id( WC_Order $order ): string {
		$charge_id = sanitize_text_field( wp_unslash( (string) ( $_REQUEST['charge_id'] ?? '' ) ) );
		$stored    = (string) $order->get_meta( '_codi_woo_charge_id' );
		if ( '' === $stored || '' === $charge_id || ! hash_equals( $stored, $charge_id ) ) {
			wp_send_json_error( [ 'message' => __( 'Cobro no válido para este pedido.', 'codi-gateway-woo' ) ], 403 );
		}
		return $stored;
	}

	public function ajax_poll_status(): void {
		$order_id  = absint( $_REQUEST['order_id'] ?? 0 );
		$order     = $this->authorize_order_request( $order_id );
		$charge_id = $this->requested_charge_id( $order );

		$data = $this->build_api()->get_status( $charge_id );
		if ( is_wp_error( $data ) ) {
			wp_send_json_error( [ 'message' => $data->get_error_message() ], 502 );
		}

		if ( 'paid' === (string) ( $data['status'] ?? '' ) ) {
			$this->mark_order_paid( $order, $data );
		}

		wp_send_json_success( $data );
	}

	// ── Confirmación de pago (usada por el polling y por la reconciliación) ──

	/**
	 * Marca el pedido pagado una sola vez y dispara el hook público.
	 *
	 * @param array<string,mixed> $data Respuesta del backend.
	 */
	public function mark_order_paid( WC_Order $order, array $data ): void {
		if ( $order->is_paid() ) {
			return;
		}
		// Solo se acepta el pago por el importe exacto del pedido, al centavo.
		if ( ! isset( $data['amount'] ) || (int) round( (float) $data['amount'] * 100 ) !== (int) round( (float) $order->get_total() * 100 ) ) {
			$this->log( 'error', 'Monto del cobro distinto al del pedido; no se marca como pagado', [ 'order_id' => $order->get_id() ] );
			$order->add_order_note( __( 'CoDi: el monto confirmado no coincide con el total del pedido. No se marcó como pagado; revísalo.', 'codi-gateway-woo' ) );
			return;
		}
		$txn = sanitize_text_field( (string) ( $data['transactionId'] ?? $order->get_meta( '_codi_woo_charge_id' ) ) );
		$order->payment_complete( $txn );
		$order->add_order_note(
			/* translators: %s: transaction id */
			sprintf( __( 'Pago CoDi confirmado. transactionId: %s', 'codi-gateway-woo' ), $txn )
		);
		$this->log(
			'info',
			'Pedido marcado como pagado por CoDi',
			[ 'order_id' => $order->get_id(), 'transaction_id' => $txn ]
		);
		do_action( 'codi_woo_paid', $order, $data );
	}

	/**
	 * Aplica en WooCommerce un pago ya confirmado por el backend para un pedido pendiente,
	 * sin depender de que el navegador siga abierto.
	 */
	public function reconcile_order( WC_Order $order ): string {
		$charge_id = (string) $order->get_meta( '_codi_woo_charge_id' );
		if ( '' === $charge_id ) {
			return 'no_charge';
		}
		if ( $order->is_paid() ) {
			return 'paid';
		}
		$data = $this->build_api()->get_status( $charge_id );
		if ( is_wp_error( $data ) ) {
			return 'error';
		}
		if ( 'paid' === (string) ( $data['status'] ?? '' ) ) {
			$this->mark_order_paid( $order, $data );
			return $order->is_paid() ? 'paid' : 'mismatch';
		}
		return 'pending';
	}

	// ── Conciliación manual (pantalla del pedido en el administrador) ──

	/**
	 * @param array<string,string> $actions
	 * @return array<string,string>
	 */
	public function add_reconcile_action( array $actions ): array {
		global $theorder;
		$order = $theorder instanceof WC_Order ? $theorder : null;
		if ( ! $order || self::ID !== $order->get_payment_method() || $order->is_paid() ) {
			return $actions;
		}
		if ( ! current_user_can( 'manage_woocommerce' ) ) {
			return $actions;
		}
		$actions['codi_woo_reconcile'] = __( 'Conciliar pago CoDi con el backend', 'codi-gateway-woo' );
		return $actions;
	}

	/**
	 * Acción de pedido «Conciliar pago CoDi». WooCommerce valida el nonce de la pantalla;
	 * aquí se exige además el permiso de administrar la tienda.
	 */
	public function handle_reconcile_action( WC_Order $order ): void {
		if ( ! current_user_can( 'manage_woocommerce' ) || self::ID !== $order->get_payment_method() ) {
			return;
		}
		$result = $this->reconcile_order( $order );
		$notes  = [
			'paid'      => __( 'Conciliación CoDi: el pago está confirmado y el pedido quedó pagado.', 'codi-gateway-woo' ),
			'pending'   => __( 'Conciliación CoDi: el backend aún no confirma el pago.', 'codi-gateway-woo' ),
			'mismatch'  => __( 'Conciliación CoDi: el pago confirmado no coincide con el total; no se marcó como pagado.', 'codi-gateway-woo' ),
			'error'     => __( 'Conciliación CoDi: no se pudo consultar el backend. Intenta de nuevo.', 'codi-gateway-woo' ),
			'no_charge' => __( 'Conciliación CoDi: el pedido no tiene un cobro CoDi.', 'codi-gateway-woo' ),
		];
		$order->add_order_note( $notes[ $result ] ?? $notes['error'] );
	}
}
