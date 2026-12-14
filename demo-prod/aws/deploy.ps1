# Servidor de la tienda de prueba (pila codi-gateway-woo-store).
#   ./deploy.ps1 -DiffOnly   solo muestra lo que se crearía
#   ./deploy.ps1             despliega y carga el secreto desde ../.env (sin imprimirlo)
#   ./deploy.ps1 -Destroy    borra el servidor al terminar
param(
    [switch]$DiffOnly,
    [switch]$Destroy,
    # Omite la pregunta de CDK por cambios de permisos; úsalo solo tras revisar -DiffOnly.
    [switch]$Approved,
    [string]$VenvScripts = "$PSScriptRoot\..\..\infra\.venv\Scripts"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path "$VenvScripts\python.exe")) {
    throw "No hay Python con aws-cdk-lib en $VenvScripts. Pásalo con -VenvScripts."
}
$env:PATH = "$VenvScripts;$env:PATH"
$env:PYTHONUTF8 = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
$stack = "codi-gateway-woo-store"
$common = "--app", "python app.py", "-c", "@aws-cdk/core:bootstrapQualifier=bounties", "--profile", "bounties", "--output", (Join-Path $env:TEMP "codi-woo-cdk-store")

if ($DiffOnly) { npx --yes aws-cdk@2 diff @common --change-set=false; exit $LASTEXITCODE }
if ($Destroy) { npx --yes aws-cdk@2 destroy @common; exit $LASTEXITCODE }

$approval = if ($Approved) { "--require-approval", "never" } else { @() }
npx --yes aws-cdk@2 deploy @common @approval
if ($LASTEXITCODE -ne 0) { throw "cdk deploy falló. Copia el error completo." }

$cfg = @{}
foreach ($line in Get-Content ..\.env) { if ($line -match '^([A-Z_]+)=(.*)$') { $cfg[$Matches[1]] = $Matches[2] } }
$keys = "CODI_WP_API_BASE", "CODI_WP_API_KEY", "CODI_DEMO_SECRET", "DB_PASSWORD", "WP_ADMIN_PASSWORD", "CODI_PROOF_CHARGES"
$value = @{}
foreach ($k in $keys) { $value[$k] = "$($cfg[$k])" }
$tmp = New-TemporaryFile
try {
    $value | ConvertTo-Json -Compress | Set-Content $tmp -NoNewline
    aws secretsmanager put-secret-value --secret-id $stack --secret-string "file://$($tmp.FullName)" --profile bounties --region us-east-1 --query Name --output text
    if ($LASTEXITCODE -ne 0) { throw "No se pudo cargar el secreto" }
}
finally { Remove-Item $tmp -Force }

aws cloudformation describe-stacks --stack-name $stack --profile bounties --region us-east-1 --query "Stacks[0].Outputs" --output table
Write-Host "El servidor tarda unos 10 minutos en quedar listo. Registro: /aws/lambda/$stack-boot"
