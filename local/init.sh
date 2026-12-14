#!/bin/sh
set -eu

echo "Waiting for WordPress files..."
i=0
while [ ! -f /var/www/html/wp-settings.php ]; do
  i=$((i + 1))
  if [ "$i" -gt 60 ]; then
    echo "WordPress not ready"
    exit 1
  fi
  sleep 2
done

cd /var/www/html

if ! wp core is-installed --allow-root 2>/dev/null; then
  echo "Installing WordPress..."
  wp core install \
    --url="http://127.0.0.1:8085" \
    --title="Tienda WooCommerce Local" \
    --admin_user="admin" \
    --admin_password="adminadmin" \
    --admin_email="admin@tienda.local" \
    --skip-email \
    --allow-root
fi

# Pin WooCommerce 9.8.5 (compatible with wordpress:6.7-php8.2-apache; newer WC requires WP 7.0+)
wp plugin install woocommerce --version=9.8.5 --activate --allow-root || true
wp plugin activate codi-gateway-woo --allow-root || true

# Allow http:// to local Docker DNS (wordpress-api) in development only
wp config set CODI_WOO_ALLOW_HTTP true --raw --allow-root || true

# WooCommerce basic pages / options (idempotent-ish)
wp option update woocommerce_currency 'MXN' --allow-root || true
wp option update woocommerce_onboarding_profile '{"skipped":true}' --format=json --allow-root || true
wp option update woocommerce_coming_soon 'no' --allow-root || true
wp option update woocommerce_task_list_hidden 'yes' --allow-root || true
wp rewrite structure '/%postname%/' --allow-root || true

# Gateway settings (PHP calls API server-side → use Docker DNS name)
wp option update woocommerce_codi_gateway_woo_settings '{"enabled":"yes","title":"Pago con CoDi (QR)","description":"Paga escaneando un código QR desde tu aplicación bancaria.","api_base_url":"http://wordpress-api:8080"}' --format=json --allow-root || true

echo "WordPress ready: http://127.0.0.1:8085  (admin / adminadmin)"
echo "CoDi Gateway API base (inside Docker): http://wordpress-api:8080"
