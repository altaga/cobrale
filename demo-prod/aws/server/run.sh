#!/bin/sh
# Levanta la tienda de prueba. Corre en el servidor (y en local para probarlo).
# Requiere en el entorno: CODI_WP_API_BASE CODI_WP_API_KEY CODI_DEMO_SECRET
#   DB_PASSWORD WP_ADMIN_PASSWORD   (opcional: CODI_PROOF_CHARGES, PORT)
set -eu
ROOT=${ROOT:-$(cd "$(dirname "$0")" && pwd)}
PORT=${PORT:-80}
P=${PREFIX:-codistore}
: "${CODI_WP_API_BASE:?}" "${CODI_WP_API_KEY:?}" "${CODI_DEMO_SECRET:?}" "${DB_PASSWORD:?}" "${WP_ADMIN_PASSWORD:?}"
export CODI_PROOF_CHARGES="${CODI_PROOF_CHARGES:-}"
export WORDPRESS_DB_HOST="$P-db" WORDPRESS_DB_USER=wordpress WORDPRESS_DB_NAME=wordpress WORDPRESS_DB_PASSWORD="$DB_PASSWORD"
export MYSQL_PASSWORD="$DB_PASSWORD" MYSQL_USER=wordpress MYSQL_DATABASE=wordpress MYSQL_RANDOM_ROOT_PASSWORD=yes

docker network inspect "$P" >/dev/null 2>&1 || docker network create "$P" >/dev/null
docker rm -f "$P-web" "$P-db" >/dev/null 2>&1 || true

# Los valores secretos se pasan por nombre (-e NOMBRE): no aparecen en la línea de comandos.
docker run -d --name "$P-db" --network "$P" --restart unless-stopped \
  -e MYSQL_DATABASE -e MYSQL_USER -e MYSQL_PASSWORD -e MYSQL_RANDOM_ROOT_PASSWORD \
  -v "$P-db:/var/lib/mysql" mysql:8.4 >/dev/null

docker run -d --name "$P-web" --network "$P" --restart unless-stopped -p "$PORT:80" \
  -e WORDPRESS_DB_HOST -e WORDPRESS_DB_USER -e WORDPRESS_DB_NAME -e WORDPRESS_DB_PASSWORD -e CODI_DEMO_SECRET \
  -v "$P-wp:/var/www/html" \
  -v "$ROOT/mu-plugins:/var/www/html/wp-content/mu-plugins:ro" \
  -v "$ROOT/solo-prueba.conf:/etc/apache2/conf-enabled/zz-solo-prueba.conf:ro" \
  wordpress:6.7-php8.2-apache >/dev/null

wpcli() {
  docker run --rm --network "$P" --user 33:33 \
    -e WORDPRESS_DB_HOST -e WORDPRESS_DB_USER -e WORDPRESS_DB_NAME -e WORDPRESS_DB_PASSWORD \
    -e CODI_WP_API_BASE -e CODI_WP_API_KEY -e CODI_PROOF_CHARGES -e WP_ADMIN_PASSWORD \
    -v "$P-wp:/var/www/html" \
    -v "$ROOT/mu-plugins:/var/www/html/wp-content/mu-plugins:ro" \
    -v "$ROOT/dist:/dist:ro" -v "$ROOT/init.sh:/init.sh:ro" \
    --entrypoint sh wordpress:cli-php8.2 "$@"
}

i=0
until docker exec "$P-db" sh -c 'mysql -h 127.0.0.1 -uwordpress -p"$MYSQL_PASSWORD" -e "select 1" wordpress' >/dev/null 2>&1; do
  i=$((i + 1)); [ "$i" -gt 90 ] && { echo "MySQL no respondió"; exit 1; }; sleep 3
done
i=0
until docker logs "$P-web" 2>&1 | grep -q "resuming normal operations"; do
  i=$((i + 1)); [ "$i" -gt 90 ] && { echo "WordPress no terminó de copiarse"; exit 1; }; sleep 3
done
wpcli /init.sh
# El módulo permite la moneda MXN y programa su revisión en el primer acceso de administración.
wpcli -c 'cd /var/www/html && wp eval "codi_woo_load_core() && Codi_Woo_Reconciler::ensure_scheduled();" && wp cron event run --due-now'
echo "Tienda configurada"
