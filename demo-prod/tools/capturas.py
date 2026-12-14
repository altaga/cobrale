"""Capturas del WordPress local donde está instalado el módulo.

Inicia sesión con la contraseña local de ../.env (no se imprime) y guarda las imágenes
en ../web/public/capturas/. No crea pedidos ni cobros.
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "public" / "capturas"
BASE = "http://127.0.0.1:8086"
env = dict(
    line.split("=", 1)
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines()
    if "=" in line and not line.startswith("#")
)

# La URL del backend y la barra lateral de versiones no deben salir en imágenes públicas.
HIDE = """
#wpadminbar, #wpfooter, .notice, .updated, .woocommerce-layout__header-tasks-reminder-bar,
#screen-meta-links, .woocommerce-store-alerts { display: none !important; }
#woocommerce_codi_gateway_woo_api_base_url { filter: blur(7px) !important; }
"""


def shot(page, path, name, selector="#wpbody-content", max_height=900):
    page.goto(BASE + path, wait_until="load", timeout=90000)
    page.add_style_tag(content=HIDE)
    page.wait_for_timeout(1200)
    box = page.locator(selector).first.bounding_box()
    page.screenshot(
        path=str(OUT / name),
        full_page=True,
        clip={"x": box["x"], "y": box["y"], "width": box["width"], "height": min(box["height"], max_height)},
    )
    print(name, round(box["width"]), "x", round(min(box["height"], max_height)))


OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1.5)
    page.goto(BASE + "/wp-login.php")
    page.fill("#user_login", "admin")
    page.fill("#user_pass", env["WP_ADMIN_PASSWORD"])
    page.wait_for_timeout(500)
    with page.expect_response(lambda r: r.request.method == "POST" and "wp-login" in r.url, timeout=60000) as sent:
        page.click("#wp-submit")
    page.wait_for_timeout(4000)
    if "wp-login" in page.url:
        raise SystemExit(f"login falló: HTTP {sent.value.status} {page.locator('#login_error').all_inner_texts()}")
    shot(page, "/wp-admin/plugins.php", "plugins.png")
    shot(page, "/wp-admin/admin.php?page=wc-settings&tab=checkout&section=codi_gateway_woo", "ajustes.png")

    shop = browser.new_page(viewport={"width": 1100, "height": 1000}, device_scale_factor=1.5)
    shop.goto(BASE + "/?post_type=product&name=prueba-codi")
    shop.click("button[name='add-to-cart'], .single_add_to_cart_button")
    shop.wait_for_timeout(1500)
    shop.goto(BASE + "/checkout/", wait_until="networkidle")
    shop.wait_for_selector("input[value='codi_gateway_woo']", state="attached", timeout=30000)
    shop.wait_for_timeout(1500)
    block = shop.locator("#payment-method").first
    block.screenshot(path=str(OUT / "checkout.png"))
    print("checkout.png")
    browser.close()
