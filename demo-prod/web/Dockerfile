# Imagen de la demo para AWS Lambda (la construye y publica el stack CodiWpDemoStack).
FROM public.ecr.aws/docker/library/node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM public.ecr.aws/docker/library/node:22-slim
# Lambda Web Adapter: traduce las invocaciones de Lambda a HTTP hacia el servidor de Next.js.
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.9.1 /lambda-adapter /opt/extensions/lambda-adapter
ENV NODE_ENV=production PORT=8080 HOSTNAME=0.0.0.0 \
    AWS_LWA_PORT=8080 AWS_LWA_READINESS_CHECK_PATH=/icon.svg NEXT_TELEMETRY_DISABLED=1

# Cargador de la configuración desde Secrets Manager (nada de secretos en la imagen ni en el template).
WORKDIR /loader
COPY lambda/package.json ./
RUN npm install --omit=dev --no-audit --no-fund
COPY lambda/entry.mjs ./

WORKDIR /app
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public

WORKDIR /loader
CMD ["node", "entry.mjs"]
