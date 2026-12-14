# Levanta la tienda de prueba contra el backend de producción.
#   ./up.ps1          crea o actualiza la tienda en http://127.0.0.1:8086
#   ./up.ps1 -Down    la detiene (los datos se conservan)
param([switch]$Down)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .env)) {
    $source = "..\demo\.env"
    $lines = @()
    if (Test-Path $source) { $lines = Get-Content $source | Where-Object { $_ -match '^CODI_WP_API_(BASE|KEY)=' } }
    if ($lines.Count -ne 2) { throw "Crea demo-prod\.env con CODI_WP_API_BASE y CODI_WP_API_KEY (llave emitida con ops\keys.py)." }
    $new = { [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(16)).ToLower() }
    $lines + "DB_PASSWORD=$(& $new)" + "WP_ADMIN_PASSWORD=$(& $new)" | Set-Content .env
}
if (-not (Select-String -Path .env -Pattern '^CODI_DEMO_SECRET=' -Quiet)) {
    Add-Content .env "CODI_DEMO_SECRET=$([Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLower())"
}
# La página (Next.js) en local usa la misma tienda y el mismo secreto.
if (-not (Test-Path web\.env.local)) {
    $secret = (Select-String -Path .env -Pattern '^CODI_DEMO_SECRET=(.+)$').Matches[0].Groups[1].Value
    "STORE_URL=http://127.0.0.1:8086", "STORE_SECRET=$secret" | Set-Content web\.env.local
}

if ($Down) { docker compose --profile init down; exit $LASTEXITCODE }

docker compose up -d db wordpress
if ($LASTEXITCODE -ne 0) { throw "No arrancaron los contenedores" }

# Si otro entorno local ya tiene WooCommerce 9.8.5, se copia en lugar de descargarlo.
$cache = "codi-woo-local_wp_data"
if (docker volume ls -q --filter "name=^$cache$") {
    docker run --rm --user 33:33 --entrypoint sh -v "${cache}:/src:ro" -v codi-woo-prod_wp:/dst wordpress:cli-php8.2 -c 'i=0; while [ ! -d /dst/wp-content/plugins ] && [ $i -lt 60 ]; do i=$((i+1)); sleep 2; done; [ -d /dst/wp-content/plugins/woocommerce ] || cp -r /src/wp-content/plugins/woocommerce /dst/wp-content/plugins/'
}

docker compose run --rm wp-init
if ($LASTEXITCODE -ne 0) { throw "Falló la configuración de la tienda" }
Write-Host "Tienda lista en http://127.0.0.1:8086. Página: cd web; npm install; npm run build; npm start  ->  http://127.0.0.1:3460"
