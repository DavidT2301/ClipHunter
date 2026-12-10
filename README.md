# ClipsHunter Desktop
Aplicación de escritorio para Windows x64: captura de streams, biblioteca de proyectos y edición vertical. No requiere instalar Python ni FFmpeg por separado.

## Descargar
[Versiones oficiales](https://github.com/DavidT2301/ClipHunter/releases). Descarga ClipHunter-Desktop-Setup-x64.exe. La firma digital de confianza está pendiente; Windows puede bloquear esta beta. No desactives la protección del equipo.

## Desarrollo
La interfaz HTML se ejecuta dentro de la ventana nativa de ClipsHunter (WebView2) y no es un sitio web público. El backend solo se expone en loopback. El instalador se genera con Inno Setup y PyInstaller en GitHub Actions.
Los proyectos se guardan en %LOCALAPPDATA%/ClipHunterDesktop/data. Consulta desktop/RELEASES.md para la distribución y verificación de actualizaciones.

## Identidad de marca

**ClipsHunter**, publicado por DT-Studios, es el nombre comercial. Las rutas de datos, identificadores de instalación, variables de entorno, nombre del ejecutable interno y archivos de actualización históricos mantienen la denominación anterior por compatibilidad con instalaciones existentes. La edición de Microsoft Store utilizará la identidad reservada DT-Studios.ClipsHunter.
