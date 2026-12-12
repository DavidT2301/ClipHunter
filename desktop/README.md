# VeyClip Desktop (Windows x64)

La ventana usa pywebview con Edge WebView2 y un backend FastAPI en loopback con puerto aleatorio y autenticación de sesión. El instalador incluye Python, FFmpeg, FFprobe y yt-dlp.

## Ediciones

- Store: MSIX 0.7.5.0, con distribución y actualizaciones gestionadas por Microsoft Store. Consulta [la documentación Store](store/README.md).
- Independiente: beta histórica 0.7.0 en GitHub Releases, empaquetada con PyInstaller e Inno Setup; no tiene firma de confianza. Consulta [el historial y proceso de actualizaciones](RELEASES.md).

La edición independiente mantiene los datos en %LOCALAPPDATA%/ClipHunterDesktop/data; Store utiliza LocalState. No eliminar los datos originales antes de comprobar la migración.

## Validación

GitHub Actions ejecuta las pruebas Python y JavaScript antes de empaquetar. La compilación Store 0.7.5 superó estos pasos; todavía debe verificarse la instalación, inicio de sesión, reproducción, exportación y actualización en Windows con la distribución Store real. No publicar una nueva versión sin revisar identidad, versiones, licencias y resultados.
