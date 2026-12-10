# ClipHunter (Fase 3, parte 1)

Pega el link de un stream o video, míralo en vivo mientras se guarda un buffer de 10 minutos,
saca clips al instante, recórtalos y expórtalos en vertical (1080x1920).

## Requisitos
- Python 3.10+
- FFmpeg instalado (`ffmpeg` y `ffprobe` en el PATH)

## Instalar y ejecutar
```bash
pip install -r requirements.txt
uvicorn main:app --port 8000
```
Abre http://localhost:8000

## Uso
1. Pega el link (Twitch, YouTube en vivo, Kick, .m3u8 o un .mp4) y pulsa **Cargar**.
2. Mira el stream. Se guarda el buffer de los últimos 10 min.
3. **Grabar / Detener**: guarda lo que pasó entre los dos clics.
   **−10 s / −30 s / −60 s / −N s** o la tecla **C**: guarda lo que acabas de ver.
4. En **Clips guardados** pulsa **Editar**: ajusta inicio y fin (o usa "Inicio = aquí" / "Fin = aquí").
5. Elige el diseño y pulsa **Exportar vertical**.

## Diseños (3)
- **Normal con bordes difuminados**: video completo en 16:9, y arriba y abajo el mismo video ampliado y difuminado.
- **Doble recorte**: el mismo video arriba y abajo, cada uno con su horizontal, vertical y zoom; se ajusta el alto de cada recuadro.
- **9:16 recortado**: llena la pantalla; el control "Encuadre" mueve el recorte a izquierda o derecha.

## Textos
Botón **Añadir texto**: fondo negro y letras blancas. Arrástralo sobre la vista previa, cambia tamaño y elige de qué segundo a qué segundo aparece. Puedes añadir varios.

## Video encima
**Subir video** (mp4, mov, webm): se coloca encima del clip como un recuadro (reacción, gameplay, meme). Arrástralo, cambia el tamaño, elige en qué segundo aparece y desaparece, desde qué segundo del video empieza y su volumen. Si el video termina antes de lo previsto, desaparece solo.

## Imágenes y stickers
**Subir imagen** (png, jpg, webp, gif): se coloca encima del clip; arrástrala, cambia el tamaño y elige de qué segundo a qué segundo aparece. Las imágenes subidas quedan guardadas para reutilizarlas.

## Audio
- **Volumen del audio original**: de 0 a 150 %.
- **Música**: sube un mp3/wav/m4a, elige desde qué segundo del archivo empieza y su volumen.
- **Sonidos**: sube tus efectos y colócalos en el segundo exacto del clip. Puedes poner varios.
- Usa archivos que tengas derecho a usar; las plataformas pueden silenciar música con copyright.

## Archivos
- `main.py`: servidor (buffer con FFmpeg, clips, exportación)
- `static/index.html`: interfaz
- `data/`: buffer temporal, clips, exportaciones y archivos subidos

## Próximas fases
Subida directa a redes (Fase 3, partes 2 y 3).

## Aviso
Clipear streams ajenos puede ir contra los términos de la plataforma o los derechos del streamer.

## Acceso seguro (Fase 3, parte 1)

Al arrancar, la consola muestra el usuario y una contraseña aleatoria si no
has configurado una. Abre http://localhost:8000 e introduce esas credenciales
en el diálogo del navegador. La contraseña aleatoria cambia al reiniciar.

Para usar credenciales propias, establece las variables de entorno
`CLIPHUNTER_USER` y `CLIPHUNTER_PASSWORD` antes de iniciar. Usa una contraseña
larga y única. No las guardes en Git.

Windows: ejecuta `iniciar.bat` (comprueba FFmpeg e instala dependencias).
Alternativamente, desde el directorio del proyecto:

    py -m venv .venv
    .venv\Scripts\activate
    python -m pip install -r requirements.txt
    python -m uvicorn main:app --host 127.0.0.1 --port 8000

En Linux/macOS activa el entorno con `source .venv/bin/activate` y usa
`python3` para crearlo. Instala FFmpeg mediante el gestor de paquetes del sistema.

La aplicación es de uso local y de un solo usuario: no la expongas a Internet.
HTTP Basic no cifra credenciales; para acceso remoto se necesita HTTPS y
controles adicionales. Los archivos se validan por formato, tipo de pista y
decodificación inicial; no es un escaneo antivirus ni garantiza toda la duración.

Los archivos de trabajo se crean automáticamente en `data/` y no se suben a Git.

### Pruebas

    python -m pip install httpx
    python -m unittest discover -s tests -v

Requiere FFmpeg y FFprobe disponibles en PATH.

## Mejoras de estabilidad y edición

- Los clips deben solicitarse con una duración positiva de hasta 600 segundos.
  Si el momento solicitado está fuera del buffer, la API rechaza la solicitud.
- Los recortes deben tener inicio no negativo y fin positivo, posterior al inicio.
- Cada exportación utiliza un nombre único, incluso dentro del mismo segundo.
- Se admite una exportación activa y hasta tres en espera; la espera máxima es
  de 60 segundos y el proceso FFmpeg tiene un límite de 10 minutos.
- El editor guarda automáticamente por clip ajustes de recorte, diseño, capas
  y audio en el almacenamiento local del navegador. Se restauran al volver
  al clip o recargar y elegirlo de nuevo. Usa el mismo navegador y dirección
  (localhost o 127.0.0.1); borrar sus datos elimina estos ajustes.
- El atajo C no se activa al editar textos, formularios o usar modificadores.


## Línea de tiempo multipista

Selecciona un clip para mostrar la línea de tiempo debajo del reproductor.
Cada capa de vídeo, imagen, texto y sonido tiene su propia pista. Usa el
deslizador para navegar, arrastra las barras para desplazar los intervalos
o selecciona una barra y ajusta los segundos con los campos numéricos.
La música se representa durante el recorte y los efectos de sonido como
marcadores de inicio. Los cambios se guardan con el proyecto y se utilizan
en la exportación. No incluye aún formas de onda ni montaje de varios
clips base en una misma secuencia.

Prueba de lógica JavaScript (requiere Node.js):

    node tests/test_timeline.js

## Deshacer y rehacer

Los botones del editor permiten retroceder o repetir hasta 50 cambios
por clip en la sesión actual. También puedes usar Ctrl+Z, Ctrl+Y o
Ctrl+Mayús+Z (Cmd en macOS), fuera de los campos de edición. Los estados
restaurados se guardan automáticamente; el historial de deshacer no
persiste al cerrar o recargar la página.

## Progreso de exportación

El editor muestra el estado de espera y un porcentaje calculado con el
tiempo de salida informado por FFmpeg. El 100% aparece únicamente al
recibir una respuesta de exportación exitosa. No es una estimación del
tiempo restante; el ritmo puede variar según los efectos.

## Aceleración de codificación por hardware (opcional)

Por defecto se usa CPU. Si FFmpeg y los controladores de tu equipo
admiten codificación H.264 por hardware, configura antes de iniciar:

    set CLIPHUNTER_ENCODER=nvenc

En Windows CMD, usa `nvenc` para NVIDIA, `qsv` para Intel Quick Sync o
`amf` para AMD. En Linux/macOS usa `export CLIPHUNTER_ENCODER=nvenc`
si corresponde. Si el codificador falla, se intenta CPU dentro del
mismo presupuesto de tiempo. Los filtros y composición siguen en CPU.
La disponibilidad efectiva depende del hardware, FFmpeg y controladores.

## Subida privada a YouTube (integración experimental)

Requiere un proyecto de Google Cloud con YouTube Data API habilitada y
un token OAuth vigente con permiso youtube.upload. Configura el token
localmente en la variable CLIPHUNTER_YOUTUBE_TOKEN antes de iniciar.
No lo pegues en GitHub ni en el código. La obtención y renovación del
token todavía se hacen fuera de ClipHunter.

Después de exportar, aparecerá el formulario de subida si hay un token
configurado. Escribe título y descripción y confirma el envío privado.
La aplicación no publica automáticamente ni reintenta subidas ambiguas.
Comprueba YouTube Studio si la respuesta falla. Esta integración no se
ha probado contra una cuenta real. TikTok e Instagram siguen pendientes
de configuración de aplicaciones, permisos y revisión de sus APIs.

Documentación: https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol

## Instalador beta para Windows

Consulta [installer/README.md](installer/README.md). Descarga y extrae el repositorio, ejecuta `installer/instalar.cmd` y confirma la instalación de dependencias. Requiere Python 3.10+ y FFmpeg/FFprobe preinstalados. No es un .exe ni se ha probado en Windows real; las pruebas de lógica usan comandos simulados.
