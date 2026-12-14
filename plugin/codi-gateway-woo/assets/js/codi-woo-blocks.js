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
	var decodeEntities = wp.htmlEntities.decodeEntities;

	var settings = getSetting("codi_gateway_woo_data", {});
	var label = decodeEntities(settings.title || "Pago con CoDi (QR)");
	var description = decodeEntities(
		settings.description ||
			"Paga escaneando un código QR desde tu aplicación bancaria."
	);

	function Content() {
		return createElement("p", { className: "codi-woo-blocks-desc" }, description);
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
