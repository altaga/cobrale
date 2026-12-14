#!/bin/bash
# Primer arranque del servidor. Variables: SECRET_ID, LOG_GROUP, AWS_REGION.
set -euo pipefail
ROOT=/opt/codi
LOG=/var/log/codi-boot.log
exec > >(tee -a "$LOG") 2>&1

# Sin acceso remoto al servidor: el registro del arranque se envía a CloudWatch (sin secretos).
publish() {
  local stream="boot-$(date +%s)"
  aws logs create-log-stream --log-group-name "$LOG_GROUP" --log-stream-name "$stream" || return 0
  python3 - "$LOG" > /tmp/events.json <<'PY'
import json, sys, time
lines = open(sys.argv[1], errors="replace").read().splitlines()[-600:]
now = int(time.time() * 1000)
print(json.dumps([{"timestamp": now, "message": l[:1000] or " "} for l in lines]))
PY
  aws logs put-log-events --log-group-name "$LOG_GROUP" --log-stream-name "$stream" --log-events file:///tmp/events.json >/dev/null || true
}
trap 'code=$?; echo "fin del arranque, codigo $code"; publish' EXIT

dnf install -y docker
systemctl enable --now docker

echo "Esperando el valor del secreto $SECRET_ID"
umask 077
for i in $(seq 1 180); do
  if aws secretsmanager get-secret-value --secret-id "$SECRET_ID" --query SecretString --output text 2>/dev/null \
    | python3 -c 'import json,shlex,sys
d=json.load(sys.stdin)
need=["CODI_WP_API_BASE","CODI_WP_API_KEY","CODI_DEMO_SECRET","DB_PASSWORD","WP_ADMIN_PASSWORD"]
assert all(d.get(k) for k in need)
for k in need+["CODI_PROOF_CHARGES"]: print("export %s=%s" % (k, shlex.quote(d.get(k,""))))' > "$ROOT/env" 2>/dev/null
  then break; fi
  [ "$i" -eq 180 ] && { echo "El secreto no se cargó a tiempo"; exit 1; }
  sleep 10
done

umask 022
chmod 600 "$ROOT/env"
for img in mysql:8.4 wordpress:6.7-php8.2-apache wordpress:cli-php8.2; do docker pull -q "$img"; done
set -a; . "$ROOT/env"; set +a
sh "$ROOT/run.sh"

# Action Scheduler del módulo: WordPress no recibe visitas que disparen wp-cron.
cat > /etc/systemd/system/codi-cron.service <<UNIT
[Service]
Type=oneshot
ExecStart=/bin/sh -c '. $ROOT/env; export WORDPRESS_DB_PASSWORD="\$DB_PASSWORD"; docker run --rm --network codistore --user 33:33 -e WORDPRESS_DB_HOST=codistore-db -e WORDPRESS_DB_USER=wordpress -e WORDPRESS_DB_NAME=wordpress -e WORDPRESS_DB_PASSWORD -v codistore-wp:/var/www/html -v $ROOT/mu-plugins:/var/www/html/wp-content/mu-plugins:ro --entrypoint wp wordpress:cli-php8.2 cron event run --due-now --path=/var/www/html'
UNIT
cat > /etc/systemd/system/codi-cron.timer <<UNIT
[Timer]
OnBootSec=3min
OnUnitActiveSec=5min
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now codi-cron.timer
echo "Servidor listo"
