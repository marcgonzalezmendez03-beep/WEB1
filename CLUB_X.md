# Publicaciones en X desde Northflank

Desactivado por defecto. No usa la API de pago de X. Conecta en Buffer Free únicamente la cuenta de X del club. Crea una clave en Settings → API. No compartas la clave ni la guardes en el repositorio.

1. Despliega la rama con CLUB_X_MODE=preview. Comprueba en los logs de Northflank los borradores y los posibles avisos de calendario. No actives los envíos si faltan partidos, los nombres no coinciden o hay errores de lectura.
2. En las variables privadas del servicio configura BUFFER_API_KEY como secreto y CLUB_X_HANDLE con el usuario exacto del club. Reutiliza DATABASE_URL del PostgreSQL persistente con permiso para crear club_x_posts. Nunca uses variables VITE_ para estos valores.
3. Tras verificar la cuenta y los textos, cambia CLUB_X_MODE a live y redespliega. Para detenerlo usa off y redespliega. No se requiere otro servicio ni otro cron.

Cada diez minutos revisa los calendarios de EAFCStats 294, 301 y 259 en horario de Madrid. En directo descansa de 04:00 a 16:00. Publica una previa por partido entre cinco horas y quince minutos antes del inicio, y el resultado entre veinte minutos y cuatro horas después de la hora programada si hay marcador. Omite calendarios vacíos o no legibles, años diferentes y cruces contradictorios. Revisa los IDs al cambiar de temporada. Los datos dependen del HTML público de EAFCStats. No se contrastan con VPG, ni se publican correcciones posteriores automáticamente. Un cambio de horario genera otra clave.

La cuenta se busca por nombre de usuario entre los canales de X conectados. Se requiere una sola coincidencia. Buffer recibe el texto con shareNow. Comprueba el estado final en Buffer. Un registro sin buffer_id indica un envío sin confirmar. Revisa el historial antes de intervenir. Nunca se reenvía automáticamente tras una respuesta incierta. La cuota gratuita se comparte con otros usos de la clave. No hay compra de créditos ni cambio automático de plan.

Pruebas locales sin publicaciones reales

    python -m unittest -v test_club_social
