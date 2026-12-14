"""Contrato del plugin con CoDi Push, conciliación manual y monto exacto (verificación estática).

No ejecuta WordPress: comprueba lo que el código del plugin promete, para que un cambio que lo
rompa falle aquí. El comportamiento del backend lo cubre test_wp_push.py.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugin" / "codi-gateway-woo"


def read(*parts: str) -> str:
    return PLUGIN.joinpath(*parts).read_text(encoding="utf-8")


class PushPluginContractTests(unittest.TestCase):
    def test_api_sends_phone_only_for_push(self) -> None:
        api = read("includes", "class-codi-woo-api.php")
        self.assertIn("'phoneNumber'", api)
        self.assertRegex(api, r"if \( 'push' === \$method \) \{\s*//[^\n]*\n\s*\$body\['phoneNumber'\]")

    def test_phone_is_never_stored_or_logged_by_the_gateway(self) -> None:
        gw = read("includes", "class-wc-gateway-codi-woo.php")
        self.assertNotRegex(gw, r"update_meta_data\(\s*'[^']*phone")
        self.assertNotRegex(gw, r"\$this->log\([^;]*\$phone")
        self.assertNotRegex(gw, r"add_order_note\([^;]*\$phone")

    def test_push_is_opt_in_and_validated_on_both_checkouts(self) -> None:
        gw = read("includes", "class-wc-gateway-codi-woo.php")
        self.assertIn("'enable_push'", gw)
        self.assertIn("'default'     => 'no'", gw)
        self.assertEqual(gw.count("preg_match( '/^[0-9]{10}$/'"), 2)  # validate_fields (clásico) y process_payment (bloques)
        js = read("assets", "js", "codi-woo-blocks.js")
        self.assertIn("codi_woo_method", js)
        self.assertIn("codi_woo_phone", js)
        self.assertIn("pushEnabled", js)
        self.assertIn("pushEnabled", read("includes", "class-codi-woo-blocks.php"))

    def test_thankyou_page_has_no_qr_for_push_orders(self) -> None:
        gw = read("includes", "class-wc-gateway-codi-woo.php")
        self.assertIn("$is_push", gw)
        self.assertIn("_codi_woo_method", gw)
        self.assertRegex(gw, r"'' === \$charge_id \|\| \( ! \$is_push && '' === \$qr_string \)")

    def test_manual_reconciliation_is_admin_only(self) -> None:
        gw = read("includes", "class-wc-gateway-codi-woo.php")
        self.assertIn("woocommerce_order_action_codi_woo_reconcile", gw)
        self.assertIn("woocommerce_order_actions", gw)
        # Se exige el permiso al ofrecer la acción y otra vez al ejecutarla.
        self.assertEqual(gw.count("current_user_can( 'manage_woocommerce' )"), 2)

    def test_order_is_marked_paid_only_for_the_exact_total(self) -> None:
        gw = read("includes", "class-wc-gateway-codi-woo.php")
        body = gw[gw.index("public function mark_order_paid"):]
        self.assertLess(body.index("round( (float) $data['amount'] * 100 )"), body.index("payment_complete("))

    def test_version_is_aligned_after_the_bump(self) -> None:
        main = read("codi-gateway-woo.php")
        readme = read("readme.txt")
        header = re.search(r"^\s*\*\s*Version:\s*(\S+)", main, re.MULTILINE).group(1)
        self.assertEqual(header, "1.4.0")
        self.assertIn(f"codi-gateway-woo-{header}.zip", readme)
        self.assertIn(f"= {header} =", readme)


if __name__ == "__main__":
    unittest.main()
