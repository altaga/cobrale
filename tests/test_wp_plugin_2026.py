"""Verificación de contrato 2026 del plugin CoDi Gateway para WooCommerce.

Comprueba sin mocks ni WordPress en vivo:
- Encabezados obligatorios 2026 (`Requires Plugins: woocommerce`, `WC tested up to`, versión alineada).
- Declaración de compatibilidad HPOS (`custom_order_tables`) y Checkout Blocks (`cart_checkout_blocks`).
- Integración Checkout Blocks (`AbstractPaymentMethodType` + JS `registerPaymentMethod` con `content` y `edit`).
- Sin `<script>` inline en la página de agradecimiento (compatible con CSP estricta y Plugin Check).
- Política de privacidad (`wp_add_privacy_policy_content`) y archivos `index.php` de silencio.
- Uso de `wp_safe_remote_*` y ausencia de `wc_reduce_stock_levels(` legado.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugin" / "codi-gateway-woo"


class WordPressPlugin2026ContractTests(unittest.TestCase):
    def test_headers_and_version_alignment(self) -> None:
        main = (PLUGIN_DIR / "codi-gateway-woo.php").read_text(encoding="utf-8")
        readme = (PLUGIN_DIR / "readme.txt").read_text(encoding="utf-8")

        self.assertRegex(main, r"Requires Plugins:\s*woocommerce")
        self.assertRegex(main, r"WC tested up to:\s*9\.")
        header = re.search(r"^\s*\*\s*Version:\s*(\S+)", main, re.MULTILINE)
        const = re.search(r"define\(\s*'CODI_WOO_VERSION',\s*'([^']+)'\s*\)", main)
        stable = re.search(r"^Stable tag:\s*(\S+)", readme, re.MULTILINE)
        self.assertTrue(header and const and stable)
        self.assertEqual(header.group(1), const.group(1))
        self.assertEqual(header.group(1), stable.group(1))

    def test_declares_hpos_and_checkout_blocks_compatibility(self) -> None:
        main = (PLUGIN_DIR / "codi-gateway-woo.php").read_text(encoding="utf-8")
        self.assertIn("'custom_order_tables'", main)
        self.assertIn("'cart_checkout_blocks'", main)
        self.assertIn("woocommerce_blocks_loaded", main)
        self.assertIn("woocommerce_blocks_payment_method_type_registration", main)
        self.assertIn("wp_add_privacy_policy_content", main)

    def test_checkout_blocks_php_and_js_match_gateway_id(self) -> None:
        blocks_php = (PLUGIN_DIR / "includes" / "class-codi-woo-blocks.php").read_text(encoding="utf-8")
        blocks_js = (PLUGIN_DIR / "assets" / "js" / "codi-woo-blocks.js").read_text(encoding="utf-8")

        self.assertIn("extends AbstractPaymentMethodType", blocks_php)
        self.assertIn("WC_Gateway_Codi_Woo::ID", blocks_php)
        self.assertIn("codi-woo-blocks", blocks_php)

        self.assertIn("registerPaymentMethod", blocks_js)
        self.assertIn('name: "codi_gateway_woo"', blocks_js)
        self.assertIn('getSetting("codi_gateway_woo_data"', blocks_js)
        self.assertIn("content:", blocks_js)
        self.assertIn("edit:", blocks_js)
        self.assertIn("ariaLabel:", blocks_js)

    def test_no_inline_script_or_legacy_stock_call_in_gateway(self) -> None:
        gateway = (PLUGIN_DIR / "includes" / "class-wc-gateway-codi-woo.php").read_text(encoding="utf-8")
        self.assertNotIn("<script>", gateway)
        self.assertIn("data-charge-id=", gateway)
        self.assertIn("wc_get_logger", gateway)
        self.assertNotIn("wc_reduce_stock_levels(", gateway)
        self.assertIn("wc_maybe_reduce_stock_levels(", gateway)

    def test_api_uses_wp_safe_remote_and_idempotency_header(self) -> None:
        api = (PLUGIN_DIR / "includes" / "class-codi-woo-api.php").read_text(encoding="utf-8")
        self.assertIn("wp_safe_remote_get", api)
        self.assertIn("wp_safe_remote_post", api)
        self.assertIn("Idempotency-Key", api)

    def test_silence_index_files_exist(self) -> None:
        self.assertTrue((PLUGIN_DIR / "index.php").is_file())
        self.assertTrue((PLUGIN_DIR / "includes" / "index.php").is_file())


if __name__ == "__main__":
    unittest.main()
