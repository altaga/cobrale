/* global QRCode */
(function () {
	"use strict";

	var root = document.getElementById("codi-woo-pay");
	if (!root) return;

	var chargeId = root.dataset.chargeId || "";
	var qrString = root.dataset.qrString || "";
	var ajaxUrl = root.dataset.ajaxUrl || "";
	var nonce = root.dataset.nonce || "";
	var orderId = root.dataset.orderId || "";
	var orderKey = root.dataset.orderKey || "";
	var i18n = {};
	try {
		i18n = JSON.parse(root.dataset.i18n || "{}");
	} catch (_) {
		i18n = {};
	}

	var qrEl = document.getElementById("codi-woo-qr-container");
	var statusEl = document.getElementById("codi-woo-status");

	if (qrEl && qrString && typeof QRCode !== "undefined") {
		new QRCode(qrEl, { text: qrString, width: 224, height: 224 });
	}

	var POLL_INTERVAL_MS = 3000;
	var MAX_DURATION_MS = 5 * 60 * 1000;
	var startedAt = Date.now();
	var stopped = false;

	function setStatus(text, mod) {
		if (!statusEl) return;
		statusEl.textContent = text;
		statusEl.className = "codi-woo-status" + (mod ? " is-" + mod : "");
	}

	function poll() {
		if (stopped) return;
		if (Date.now() - startedAt > MAX_DURATION_MS) {
			stopped = true;
			setStatus(i18n.expired || "Tiempo agotado.", "warn");
			return;
		}

		var params = new URLSearchParams({
			action: "codi_woo_poll",
			order_id: orderId,
			order_key: orderKey,
			charge_id: chargeId,
			nonce: nonce,
		});

		fetch(ajaxUrl + "?" + params.toString(), { credentials: "same-origin" })
			.then(function (r) {
				return r.json();
			})
			.then(function (res) {
				if (res && res.success && res.data && res.data.status === "paid") {
					stopped = true;
					setStatus(i18n.paid || "¡Pago recibido!", "ok");
					return;
				}
				setTimeout(poll, POLL_INTERVAL_MS);
			})
			.catch(function () {
				setStatus(i18n.error || "Reintentando…", "warn");
				setTimeout(poll, POLL_INTERVAL_MS * 2);
			});
	}

	setTimeout(poll, POLL_INTERVAL_MS);
})();
