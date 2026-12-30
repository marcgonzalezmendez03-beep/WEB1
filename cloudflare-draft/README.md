# Los Intocables FC — Draft Arena

Proyecto independiente de WEB1 para Cloudflare Workers, con diseño original azul marino y dorado. No incluye datos, código, imágenes ni marcas de NovaSkil.

## Desplegar desde la carpeta cloudflare-draft

1. Instala Node y ejecuta `npx wrangler login`.
2. `npx wrangler d1 create intocables-draft`.
3. Copia el ID devuelto en `wrangler.toml`, en database_id.
4. `npx wrangler d1 migrations apply intocables-draft --remote`.
5. `npx wrangler secret put ADMIN_KEY`: establece una clave robusta y privada.
6. `npx wrangler deploy`.

La edición inicial está cerrada. Desde Administración introduce la clave, configura equipos y plazas, abre inscripción, inicia el draft, selecciona cada jugador y registra campeón. La sala y OBS consultan cada 3 segundos. La clave no se guarda en GitHub.

La inscripción inicial es por EA ID sin verificación de identidad; moderar antes de iniciar. Los fichajes están controlados por administración (todavía no por cuentas individuales de capitán). El cronómetro indica tiempo pero no selecciona automáticamente. Elo sencillo +25/-15, como punto de partida; sin API EA ni Twitch conectadas. Vista sin base de datos: simulación local con datos ficticios opcionales.
