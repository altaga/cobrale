# Prueba en producción del módulo WooCommerce

```
Navegador ─► Página Next.js (Vercel) ─ Server Actions, petición firmada ─► Tienda WooCommerce
             + zip del módulo ─► backend de producción (AWS) ─► Pey
```

El navegador solo habla con la página. La URL de la tienda, la del backend y las llaves
quedan del lado del servidor. Los cobros mueven dinero real.

```powershell
./up.ps1
```

```powershell
cd web; npm install; npm run build; npm start
```

| Ruta | Rol |
| --- | --- |
| `web/` | Página Next.js 16 que se publica en Vercel (`STORE_URL`, `STORE_SECRET`) |
| `tools/capturas.py` | Capturas reales del administrador y el checkout para `web/public/capturas/` |
| `web/public/codi-gateway-woo-1.4.0.zip` | Copia del entregable que la página ofrece para descargar |
| `mu-plugins/codi-prueba.php` | API firmada (HMAC, hora y nonce) con límite de pedidos. No es parte del entregable |
| `init.sh`, `docker-compose.yml`, `up.ps1` | Tienda WordPress 6.7 + WooCommerce 9.8.5 con `../plugin/dist/codi-gateway-woo-1.4.0.zip` |
| `.env` (ignorado) | `CODI_WP_API_BASE`, `CODI_WP_API_KEY`, `CODI_DEMO_SECRET`, contraseñas locales, `CODI_PROOF_CHARGES` |

La confirmación del pago la hace el backend (webhook firmado de Pey o, si no llega,
consulta directa a Pey). La tienda solo pregunta el estado.

Para publicar en Vercel, la tienda necesita una dirección https accesible desde
internet que exponga únicamente `/wp-json/codi-prueba/`.

## Servidor en AWS

`aws/` crea la pila `codi-gateway-woo-store`: EC2 t4g.small en la red por defecto y
CloudFront delante. Desde fuera solo responde `/wp-json/codi-prueba/v1/`; no hay SSH ni
administrador. El registro del arranque queda en `/aws/lambda/codi-gateway-woo-store-boot`.

```powershell
./aws/deploy.ps1 -DiffOnly
```

```powershell
./aws/deploy.ps1
```

`./aws/deploy.ps1 -Destroy` lo borra al terminar.
