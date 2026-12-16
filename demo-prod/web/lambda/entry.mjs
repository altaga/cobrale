// Arranque de la demo en Lambda: lee su configuración de Secrets Manager y levanta Next.js.
// Si el secreto falta o está incompleto, el proceso termina: la demo falla cerrada (no hay valores por omisión).
import { GetSecretValueCommand, SecretsManagerClient } from "@aws-sdk/client-secrets-manager";

const REQUIRED = ["STORE_URL", "STORE_SECRET"];

const secretId = process.env.DEMO_CONFIG_SECRET_ID;
if (!secretId) {
  console.error("Falta DEMO_CONFIG_SECRET_ID");
  process.exit(1);
}

let config;
try {
  const client = new SecretsManagerClient({});
  const { SecretString } = await client.send(new GetSecretValueCommand({ SecretId: secretId }));
  config = JSON.parse(SecretString ?? "{}");
} catch {
  console.error("No se pudo leer la configuración de la demo");
  process.exit(1);
}

const missing = REQUIRED.filter((name) => typeof config[name] !== "string" || !config[name].trim());
if (missing.length) {
  console.error(`La configuración de la demo está incompleta: ${missing.join(", ")}`);
  process.exit(1);
}
for (const name of REQUIRED) process.env[name] = config[name];

process.chdir("/app");
await import("/app/server.js");
