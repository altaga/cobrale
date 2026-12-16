#!/bin/sh
set -eu
cd /var/www/html
ZIP=/dist/codi-gateway-woo-1.4.0.zip

i=0
until [ -f wp-config.php ] && php -r 'mysqli_report(MYSQLI_REPORT_OFF); exit(@mysqli_connect(getenv("WORDPRESS_DB_HOST"), getenv("WORDPRESS_DB_USER"), getenv("WORDPRESS_DB_PASSWORD"), getenv("WORDPRESS_DB_NAME")) ? 0 : 1);'; do
  i=$((i + 1))
  [ "$i" -gt 60 ] && { echo "WordPress no respondió"; exit 1; }
  sleep 2
done

if ! wp core is-installed 2>/dev/null; then
  wp core install --url="${SITE_URL:-http://127.0.0.1:8086}" --title="Tienda de prueba CoDi" \
    --admin_user="admin" --admin_password="$WP_ADMIN_PASSWORD" \
    --admin_email="admin@example.com" --skip-email
  # El backend es idempotente por número de pedido y conserva los de instalaciones
  # anteriores: cada tienda nueva empieza en un número que no se repite.
  wp eval "global \$wpdb; \$wpdb->query( \"ALTER TABLE {\$wpdb->posts} AUTO_INCREMENT = $(( $(date +%s) - 1790000000 ))\" );"
fi

if [ -d wp-content/plugins/woocommerce ]; then
  wp plugin activate woocommerce
else
  wp plugin install woocommerce --version=9.8.5 --activate
fi

# Se instala exactamente el zip entregable del módulo.
wp plugin install "$ZIP" --force --activate
if ! wp plugin is-active codi-gateway-woo; then
  echo "DIAG el módulo no quedó activo; reintento"
  id; ls -la /dist wp-content/plugins; wp plugin list 2>&1
  wp plugin install "$ZIP" --force --activate --debug 2>&1 | tail -30
fi
if ! wp plugin is-active codi-gateway-woo; then
  echo "DIAG descompresión directa del mismo zip"
  php -r '$z = new ZipArchive(); if ( true !== $z->open($argv[1]) || ! $z->extractTo("wp-content/plugins") ) { fwrite(STDERR, "zip ilegible
"); exit(1); }' "$ZIP"
  wp plugin activate codi-gateway-woo
fi
wp plugin is-active codi-gateway-woo || { echo "El módulo no se pudo activar"; exit 1; }
wp option update codi_prueba_zip_sha256 "$(sha256sum "$ZIP" | cut -d' ' -f1)"

wp option update woocommerce_currency MXN
wp option update woocommerce_default_country 'MX:CMX'
wp option update woocommerce_coming_soon no
wp option update woocommerce_onboarding_profile '{"skipped":true}' --format=json
wp option update timezone_string 'America/Mexico_City'
wp rewrite structure '/%postname%/' --hard
wp wc tool run install_pages --user=admin

wp option update woocommerce_codi_gateway_woo_settings \
  "{\"enabled\":\"yes\",\"title\":\"Pago con CoDi (QR)\",\"description\":\"Paga escaneando un código QR desde tu aplicación bancaria.\",\"api_base_url\":\"${CODI_WP_API_BASE%/}\",\"require_mxn\":\"yes\",\"enable_push\":\"yes\",\"debug_log\":\"yes\"}" \
  --format=json

# La llave se guarda cifrada con la misma clase que usa la pantalla de ajustes.
wp eval 'if ( ! codi_woo_load_core() || ! Codi_Woo_Secrets::store_api_key( getenv( "CODI_WP_API_KEY" ) ) ) { WP_CLI::error( "No se pudo guardar la llave" ); } WP_CLI::success( "Llave guardada (cifrada)" );'

if [ -z "$(wp post list --post_type=product --name=prueba-codi --field=ID)" ]; then
  wp wc product create --user=admin --name="Prueba CoDi" --slug=prueba-codi \
    --regular_price=0.01 --virtual=true --sold_individually=true --status=publish
fi

# IDs de cobros pagados antes de esta tienda (opcional, separados por comas).
wp option update codi_prueba_charges "${CODI_PROOF_CHARGES:-}"

echo "Tienda lista: http://127.0.0.1:8086"
