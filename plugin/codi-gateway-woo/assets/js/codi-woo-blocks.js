/* global wc, wp */
(function () {
	"use strict";

	if (
		typeof wc === "undefined" ||
		!wc.wcBlocksRegistry ||
		!wc.wcSettings ||
		typeof wp === "undefined" ||
		!wp.element ||
		!wp.htmlEntities
	) {
		return;
	}

	var registerPaymentMethod = wc.wcBlocksRegistry.registerPaymentMethod;
	var getSetting = wc.wcSettings.getSetting;
	var createElement = wp.element.createElement;
	var useState = wp.element.useState;
	var useEffect = wp.element.useEffect;
	var decodeEntities = wp.htmlEntities.decodeEntities;

	var settings = getSetting("codi_gateway_woo_data", {});
	var label = decodeEntities(settings.title || "Pago CoDi");
	var description = decodeEntities(
		settings.description ||
			"Paga con CoDi desde tu aplicación bancaria."
	);
	var pushEnabled = settings.pushEnabled === true;
	var PHONE = /^[0-9]{10}$/;

	/**
	 * Contenido del método en el Checkout por bloques: forma de pago (QR o Push) y, para Push,
	 * el celular. Se envía como datos del método de pago; el celular no se guarda en el pedido.
	 */
	function Content(props) {
		var method = useState("qr");
		var phone = useState("");
		var m = method[0];
		var p = phone[0];
		var eventRegistration = props.eventRegistration;
		var emitResponse = props.emitResponse;

		useEffect(
			function () {
				if (!eventRegistration || !eventRegistration.onPaymentSetup) return undefined;
				return eventRegistration.onPaymentSetup(function () {
					if (m === "push" && !PHONE.test(p)) {
						return {
							type: emitResponse.responseTypes.ERROR,
							message: "Escribe tu celular a 10 dígitos para recibir la solicitud de pago.",
						};
					}
					return {
						type: emitResponse.responseTypes.SUCCESS,
						meta: {
							paymentMethodData: {
								codi_woo_method: m,
								codi_woo_phone: m === "push" ? p : "",
							},
						},
					};
				});
			},
			[m, p, eventRegistration, emitResponse]
		);

		var children = [createElement("p", { key: "d", className: "codi-woo-blocks-desc" }, description)];
		if (pushEnabled) {
			children.push(
				createElement(
					"fieldset",
					{ key: "f", className: "codi-woo-fields" },
					createElement("legend", null, "Forma de pago"),
					createElement(
						"label",
						null,
						createElement("input", {
							type: "radio",
							name: "codi_woo_method_block",
							value: "qr",
							checked: m === "qr",
							onChange: function () {
								method[1]("qr");
							},
						}),
						" Pago CoDi QR"
					),
					createElement(
						"label",
						null,
						createElement("input", {
							type: "radio",
							name: "codi_woo_method_block",
							value: "push",
							checked: m === "push",
							onChange: function () {
								method[1]("push");
							},
						}),
						" Pago CoDi Push"
					),
					m === "push"
						? createElement(
								"label",
								{ className: "codi-woo-phone" },
								"Celular (10 dígitos, solo para la solicitud)",
								createElement("input", {
									type: "tel",
									inputMode: "numeric",
									autoComplete: "tel-national",
									maxLength: 10,
									value: p,
									onChange: function (e) {
										phone[1](String(e.target.value).replace(/\D/g, "").slice(0, 10));
									},
								})
						  )
						: null
				)
			);
		}
		return createElement("div", null, children);
	}

	function Label(props) {
		var PaymentMethodLabel = props.components.PaymentMethodLabel;
		return createElement(PaymentMethodLabel, { text: label });
	}

	registerPaymentMethod({
		name: "codi_gateway_woo",
		label: createElement(Label, null),
		content: createElement(Content, null),
		edit: createElement(Content, null),
		canMakePayment: function () {
			return true;
		},
		ariaLabel: label,
		supports: {
			features: Array.isArray(settings.supports) ? settings.supports : ["products"],
		},
	});
})();
