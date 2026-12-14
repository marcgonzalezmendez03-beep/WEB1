# Música de Discord
En Northflank crea un Combined Service independiente en el proyecto existente.
Usa WEB1, rama discord-musica, contexto /discord-musica y Dockerfile /discord-musica/Dockerfile (Dockerfile si es relativo al contexto).
Activa despliegue automático, una réplica permanente y reinicio en caso de fallo. Evita suspensión y escalado a cero. No necesita puertos públicos ni comprobación HTTP. Requiere salida HTTPS y UDP para voz. Revisa el precio antes de confirmar.
Añade DISCORD_TOKEN como secreto de ejecución, nunca de compilación. No compartas el token.
En https://discord.com/developers/applications crea una aplicación y obtén su token en Bot. En Installation elige Guild Install con bot y applications.commands. Concede View Channels, Send Messages, Connect y Speak. Abre el enlace de instalación e invita al bot al servidor.
Comprueba que los logs muestran Conectado a Discord y al menos un servidor tras reiniciar. Entra en voz y prueba /play con un enlace HTTPS de un vídeo autorizado. Comprueba /cola, /pausa, /seguir, /saltar y /salir.
La cola es temporal. Tras dos minutos de inactividad se desconecta de voz y sigue escuchando comandos. YouTube puede restringir las IP de centros de datos. Para actualizar yt-dlp recompila sin caché.
