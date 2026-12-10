# Instalación de ClipHunter para Windows (beta)

Requisitos: Windows 10/11, Python 3.10+ con lanzador py y FFmpeg/FFprobe disponibles
en PATH. Instala Python desde https://www.python.org/downloads/windows/ y FFmpeg
desde https://ffmpeg.org/download.html siguiendo sus instrucciones oficiales.

1. Extrae el ZIP completo en una carpeta.
2. Ejecuta installer/instalar.cmd.
3. Confirma explícitamente la descarga de las dependencias de PyPI.
4. Busca ClipHunter en el menú Inicio. El navegador abrirá el editor local.
5. Introduce las credenciales que aparecen en la consola; Ctrl+C detiene el servidor.

Instala únicamente para tu usuario en %LOCALAPPDATA%/ClipHunter, sin elevar
privilegios. No sobrescribe instalaciones existentes. Los clips se conservan
en la carpeta data de la instalación. No desactives Smart App Control ni otras
protecciones. El instalador no es un ejecutable .exe firmado; requiere Python
y FFmpeg previamente instalados. No se ha ejecutado en Windows real todavía.

Para desinstalar manualmente: cierra el servidor, respalda la carpeta data,
y elimina la carpeta de instalación y el acceso directo del menú Inicio
solo cuando estés seguro de no necesitar los archivos. No borra datos por sí solo.
