# Actualiza el stack vivo de CoDi Gateway para WooCommerce.
#   ./ops/deploy-live.ps1 -DiffOnly   solo muestra lo que cambiaría
#   ./ops/deploy-live.ps1             despliega; CDK pide confirmación si cambian permisos
param(
    [switch]$DiffOnly,
    [string]$AwsProfile = "bounties",
    [string]$VenvScripts = "$PSScriptRoot\..\infra\.venv\Scripts"
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path "$VenvScripts\python.exe")) {
    throw "No hay Python con aws-cdk-lib en $VenvScripts. Crea el venv en infra/, instala infra/requirements.txt o pasa -VenvScripts."
}
$env:PATH = "$VenvScripts;$env:PATH"
$env:PYTHONUTF8 = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
$app = "python " + ((Join-Path $PSScriptRoot "deploy-live.py") -replace '\\', '/')
$verb = if ($DiffOnly) { "diff" } else { "deploy" }
$out = Join-Path $env:TEMP "codi-gateway-woocommerce-cdk"
$extra = @()
if ($DiffOnly) { $extra += "--change-set=false" }
Push-Location (Join-Path $PSScriptRoot "..\infra")
try {
    npx --yes aws-cdk@2 $verb --app $app -c "@aws-cdk/core:bootstrapQualifier=bounties" --profile $AwsProfile --output $out @extra
    if ($LASTEXITCODE -ne 0) { throw "cdk $verb falló" }
}
finally { Pop-Location }
