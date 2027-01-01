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


## Monid: integración privada, exclusivamente gratuita

Desde el panel de administración, entra en **Centro de datos** para consultar scouting y monitorizar AFJ, VPG y Bronze Zero. En **Media Hub → Publicaciones**, consulta los últimos vídeos de tus cuentas oficiales. Las consultas automáticas se realizan cada 30 minutos, solo si Monid está configurado. No alteran los partidos, clasificaciones, importadores EA/VPG ni datos verificados.

Configura estas variables **en el entorno del servicio FastAPI (Northflank/Render)**, nunca en GitHub ni en variables VITE:

- `MONID_API_KEY`: clave dedicada, creada en https://app.monid.ai/access/api-keys (permisos mínimos para inspeccionar, ejecutar y consultar runs). Sin clave, el módulo permanece inactivo.
- `MONID_YOUTUBE_CHANNEL`: handle o ID del canal oficial.
- `MONID_TIKTOK_HANDLE`: usuario oficial de TikTok.

Cada consulta verifica en tiempo real que el endpoint pertenece a una lista permitida con etiqueta free, importe USD 0 y sin credenciales propias del proveedor. El servidor envía maxCost=0 en todas las ejecuciones, no usa alternativas de pago y se desactiva si recibe una ejecución con coste no cero o credenciales propias. Como defensa adicional se recomienda fijar un límite de gasto de cero en Monid si está disponible y no asociar credenciales de proveedores a esta clave/workspace. Los límites de gratuidad son por workspace; al agotarse, la aplicación mostrará un error sin alternativa de pago. No hay claves ni llamadas directas a Monid en React.

Los resultados públicos son informativos, no fuentes oficiales verificadas. Cambios del texto de una página pueden ser causados por elementos dinámicos y no confirman cambios de horario ni resultados. La caché y el historial de detección de cambios se conservan en memoria por proceso; tras reiniciar se establece una nueva referencia. El flujo requiere credenciales en el hosting y acceso de red a api.monid.ai.

Pruebas del módulo (sin red ni gasto): `python -m unittest test_monid_free`.

## Relámpagos Pro · EA Clubs + Monid (sin gasto)

La web ofrece un centro de competición en `/?page=relampagos`: calendario, tablas,
cuadros, participantes, progreso y origen de cada acta. La actualización pública
se realiza cada 30 segundos. Los torneos anteriores mantienen su formato.

- **Administración:** `/admin/relampagos` permite crear la liguilla original o un formato
  opcional de 8/16 equipos en dos grupos (todos contra todos dentro del grupo).
  En Champions: 1.º A vs 2.º B y 1.º B vs 2.º A. En 16 equipos, Europa: 5.º A vs
  6.º B y viceversa; en 8, 3.º A vs 4.º B y viceversa. Solo semifinales y final.
  Los partidos posteriores disputados protegen sus antecedentes ante reinicios.
- **Vinculación:** en `/admin/capitanes`, un administrador puede buscar y vincular el ID
  exacto de cada club en EA incluso antes de aprobar a sus capitanes.
- **Resultados:** el importador usa `fc-clubs-api` con los datos públicos del sitio EA
  Clubs, y consulta el JSON directo si el cliente no está disponible. Conserva las
  estadísticas ya importadas y los partidos históricos. No es una API oficial
  documentada por EA; cada tipo de partido expone las últimas diez actas disponibles.
  Para el torneo, el sincronizador solo confirma automáticamente un único partido con
  ambos IDs exactos y marcador coherente dentro del margen horario. Si EA solo devuelve
  `timestamp`, exige que el ID, marcador y hora coincidan en las respuestas de ambos
  clubes y que ninguna otra jornada programada sea compatible con esa hora.
  Si hay varios candidatos, falta coincidencia o una eliminatoria acaba en empate,
  el administrador debe elegir y confirmar el acta. Un ID de partido no se
  puede utilizar en dos encuentros. Los reinicios exigen nueva revisión.
- **Monid:** desde el encuentro, el botón **Monid gratis** consulta la URL pública EA
  mediante TinyFish `/free/fetch` y solo acepta JSON de partidos si corresponde a la
  URL exacta y supera las mismas validaciones. No se aplica automáticamente ni recurre
  a ningún endpoint de pago. Si TinyFish devuelve texto transformado/bloqueado o datos
  incompletos, se rechazan; queda disponible EA directo o acta manual. La consulta
  requiere la clave de Monid ya descrita arriba. Scouting: búsqueda gratuita de
  referencias en EA, SpotXI, EAFCStats y VPG, sin publicar sus resultados como actas.
- **Entorno del backend:** `FC27_CLUB_ID=5360`, `EA_PLATFORM=common-gen5`
  (PS5/Series/PC, único modo verificado por la biblioteca), `FC27_REFRESH_SECONDS=300`
  o mayor, `MONID_API_KEY` en los secretos del servicio. No introducir claves en
  GitHub ni en VITE. Mantener el valor existente de `MATCHES_DB_PATH` y su almacenamiento
  persistente (este módulo usa SQLite; no migra ninguna base de datos).
  Si se publica desde Cloudflare Pages, configurar `MATCH_API_ORIGIN` con el origen
  HTTPS del backend activo (por ejemplo, el dominio del servicio Northflank).
- **Diagnóstico:** `/api/matches/import/status` informa del origen por tipo de partido;
  `/api/relampagos/sync/status` (admin) informa de verificaciones/revisiones y errores.
- **Pruebas offline:** `python -m unittest test_lightning test_monid_free test_relampagos_pro`
  y `npm run build`. Ninguna prueba usa credenciales ni ejecuta consultas de pago.

### Centro del club y noticias gratuitas

La portada consulta `GET /api/club-hub`: últimos cinco resultados registrados, instantáneas de las ligas, progreso de torneos y datos públicos de la caché de Monid. El endpoint no ejecuta consultas de pago (ni llamadas a Monid). Los resultados anteriores se conservan cuando falta el backend; no se asignan posiciones sin evidencia.

Para actualizar noticias y medios automáticamente, configura `MONID_API_KEY` como secreto del servicio de Northflank (nunca como variable Vite ni en el repositorio). La búsqueda X usa exclusivamente `sft /free/x/search`, limitada a los perfiles públicos del club y AFJ. La indexación no representa una cronología completa; los fallos conservan la última publicación y los enlaces oficiales. El backend verifica el coste cero antes de cada ejecución con `maxCost: 0` y no utiliza reintentos de pago. La configuración de YouTube/TikTok y el monitor de ligas siguen siendo opcionales.
