# LOS INTOCABLES FC 27 — Élite Deportivo

## Despliegue manual en Render (proyecto independiente)

Este paquete es una **nueva web**, NO una sustitución segura del repositorio existente `los-intocables4`.
No incluye las rutas de administración, las cuentas ni la conexión Discord del repositorio original.
No sobrescribas el repositorio actual sin hacer una copia de seguridad.

1. Crea un repositorio NUEVO en GitHub y sube el contenido de esta carpeta a su raíz.
2. En Render selecciona New > Blueprint y el repositorio nuevo; Render leerá `render.yaml`.
3. Alternativamente crea Web Service (Python), Build Command:
   `npm install && npm run build && pip install -r requirements.txt`
   Start Command: `uvicorn server.main:app --host 0.0.0.0 --port $PORT`
4. Define `SYNC_ADMIN_TOKEN` con un valor aleatorio largo para proteger la sincronización manual.
5. Comprueba `/api/health` y `/api/competitions` en tu dominio.

## Datos de EAFCStats

El conector consulta las competiciones 259 (AFJ), 294 (VPG) y 301 (Bronze Zero)
cada 15 minutos. Solo interpreta tablas HTML reconocibles. No se ha verificado
que EAFCStats exponga esas tablas en producción: puede cargar con JavaScript,
bloquear solicitudes o cambiar su estructura. En esos casos se mostrará
«sin datos», no resultados inventados.

**Persistencia:** Render Free usa almacenamiento efímero. Los archivos JSON
generados pueden perderse tras reinicios o despliegues. Para producción real
se necesita almacenamiento persistente externo o una base de datos.

## Importante
No se ha desplegado en tu cuenta de Render ni se han cambiado los archivos
de tu repositorio original. La compilación de React requiere Node y acceso
a npm durante el despliegue.

## Radio de fondo (Northflank)

El minirreproductor es opcional, está apagado al abrir la web y conserva el volumen
entre visitas. La navegación del portal mantiene el audio; las salidas independientes
de OBS y los paneles no incluyen radio. Sin fuente de audio configurada, permanece oculto.

Para habilitarlo, define `CLUB_RADIO_NAME` y `CLUB_RADIO_AUDIO_URL` con una fuente
cuya reproducción en esta web esté expresamente autorizada. Se admite una ruta local
o una URL HTTPS. No se incluye ninguna emisión comercial ni se retransmite audio
mediante el servidor. No habilites Flaix FM sin el permiso y la fuente correspondientes.

## Monid: integración privada, exclusivamente gratuita

Desde el panel de administración, entra en **Centro de datos** para consultar scouting y monitorizar AFJ, VPG y Bronze Zero. En **Media Hub → Publicaciones**, consulta los últimos vídeos de tus cuentas oficiales. Las consultas automáticas se realizan cada 30 minutos, solo si Monid está configurado. No alteran los partidos, clasificaciones, importadores EA/VPG ni datos verificados.

Configura estas variables **en el entorno del servicio FastAPI (Northflank/Render)**, nunca en GitHub ni en variables VITE:

- `MONID_API_KEY`: clave dedicada, creada en https://app.monid.ai/access/api-keys (permisos mínimos para inspeccionar, ejecutar y consultar runs). Sin clave, el módulo permanece inactivo.
- `MONID_YOUTUBE_CHANNEL`: handle o ID del canal oficial.
- `MONID_TIKTOK_HANDLE`: usuario oficial de TikTok.

Cada consulta verifica en tiempo real que el endpoint pertenece a una lista permitida con etiqueta free, importe USD 0 y sin credenciales propias del proveedor. El servidor envía maxCost=0 en todas las ejecuciones, no usa alternativas de pago y se desactiva si recibe una ejecución con coste no cero o credenciales propias. Como defensa adicional se recomienda fijar un límite de gasto de cero en Monid si está disponible y no asociar credenciales de proveedores a esta clave/workspace. Los límites de gratuidad son por workspace; al agotarse, la aplicación mostrará un error sin alternativa de pago. No hay claves ni llamadas directas a Monid en React.

Los resultados públicos son informativos, no fuentes oficiales verificadas. Cambios del texto de una página pueden ser causados por elementos dinámicos y no confirman cambios de horario ni resultados. La caché y el historial de detección de cambios se conservan en memoria por proceso; tras reiniciar se establece una nueva referencia. El flujo requiere credenciales en el hosting y acceso de red a api.monid.ai.

Pruebas del módulo (sin red ni gasto): `python -m unittest test_monid_free`.

### Rediseño de la rama Northflank

La versión de producción en la rama `northflank` conserva su base de datos PostgreSQL,
sus partidos, clasificaciones, torneos, perfiles, logros, noticias editoriales, radio,
OBS y Media Hub privado. La interfaz incluye navegación lateral con buscador,
menú móvil, tarjetas de liga y enlaces de página compartibles (`/?page=relampagos`).
Los overlays independientes mantienen sus URLs previas.

La portada y Noticias muestran publicaciones públicas de X mediante la caché
de `GET /api/monid/news` (sin consultas de proveedor desde visitantes). Únicamente
se utiliza SFT `/free/x/search` con `maxCost:0`, comprobación del precio y los
perfiles públicos de Los Intocables FC y AFJ. La indexación no es completa;
se conserva la última consulta comprobada y los enlaces oficiales. El secreto
`MONID_API_KEY` debe estar configurado únicamente en el servicio backend de Northflank
para que se actualice la caché. No se modifican datos oficiales de competición.

### Draft propio (Northflank)

La sección `/?page=draft` y las vistas `/draft/obs` y `/draft/demo` son parte del mismo sitio. El motor local de `draft_server/` no usa la web anterior. La nueva base empieza sin inscritos ni cuentas; las antiguas no se modifican. El servicio conserva ediciones, cuentas, sesiones, perfiles, puntos y auditoría en `draft_native_store` del esquema PostgreSQL del club. Los cambios se confirman en PostgreSQL antes de responder, con un bloqueo independiente del resto del club. En producción no hay fallback temporal si falla PostgreSQL. Administración: iniciar sesión en `/admin` con el acceso existente del club; los jugadores usan exclusivamente la sesión de Los Intocables FC (/login). El panel /admin/draft permite abrir y cerrar inscripciones, añadir jugadores manualmente, elegir capitanes y ensayar 30 nombres ficticios. El Draft público no contiene la tienda ni herramientas de administración. La economía del club vive en /?page=intos, /?page=tienda y /admin/intos. Las cuentas antiguas independientes se conservan; no se transfieren saldos automáticamente por coincidencia de nombre. La vista demo contiene solo datos de prueba separados.

Para conectar Twitch directamente, el Draft reutiliza el par existente `TWITCH_CLIENT_ID` / `TWITCH_CLIENT_SECRET` de Northflank si no hay un par dedicado. También puedes configurar ambos `DRAFT_TWITCH_CLIENT_ID` y `DRAFT_TWITCH_CLIENT_SECRET` como variables secretas (no en el frontend), que tendrán prioridad. Configura la URL OAuth `https://p01--los-intocables-fc--rms4yk6fyczc.code.run/draft/api/twitch/callback` en la aplicación de Twitch y autoriza el canal desde /admin/draft → Conectar Twitch. El EventSub se registra en `/draft/api/twitch/eventsub`, y un trabajo periódico repara una suscripción perdida que conserve autorización. Si Twitch revoca permisos, será necesaria una nueva autorización. No se reutiliza el webhook anterior. Opcional: `DRAFT_PUBLIC_ORIGIN` para otro dominio propio y `DRAFT_TWITCH_EVENT_SECRET` para una clave nueva específica del webhook. Sin credenciales no se realizan llamadas a Twitch.

**Vista de retransmisión OBS:** utiliza `/draft/obs` como fuente de navegador a 1920 × 1080. En OBS, clic derecho sobre la fuente → Interactuar para desplazar el contenido con la rueda, arrastrar el fondo o usar los botones de secciones y flechas. La cabecera, el turno y el reloj quedan siempre visibles. El desplazamiento se conserva durante las actualizaciones del Draft. La vista es de solo lectura y reutiliza el estado público. El modo fijo anterior se conserva en `/draft/obs?modo=compacto`; la prueba independiente está en `/draft/demo/obs`.

Pruebas: `python -m unittest -v test_draft_bridge.py`; `node tests/draft-engine.test.mjs`; `npm run build`; `node tests/draft-obs.cjs` (requiere Playwright y Chromium).

