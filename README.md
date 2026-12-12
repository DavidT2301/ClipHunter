# VeyClip Desktop

VeyClip, de DT-Studios, es una aplicación para Windows x64 que permite capturar momentos de fuentes compatibles, organizar clips y proyectos, editar en múltiples pistas y exportar vídeos verticales. Smart Clips sugiere momentos mediante análisis local de audio y cambios de escena.

## Distribución

- **Microsoft Store:** v0.7.5 (MSIX 0.7.5.0), enviada a certificación el 12 de diciembre de 2026; aún no confirmada como publicada. [Ficha de Store](https://apps.microsoft.com/detail/9NZM3855GFCT).
- **GitHub:** [versiones históricas](https://github.com/DavidT2301/ClipHunter/releases), incluida la beta independiente 0.7.0 sin firma de confianza. Windows puede bloquearla; no desactives las protecciones.
- [Web oficial](https://cliphunter-website.vercel.app/) · [Privacidad](https://cliphunter-website.vercel.app/privacy.html) · [Licencias](https://cliphunter-website.vercel.app/licenses.html).

## Desarrollo

La interfaz HTML se ejecuta dentro de pywebview (WebView2); FastAPI sirve exclusivamente en loopback. Python, FFmpeg, FFprobe y yt-dlp se empaquetan en las distribuciones Windows. No es un editor web público.

La rama `main` integra la base 0.7.5; `store-msix-0.7.5` conserva el código de la compilación enviada. No modificar esa rama para futuras versiones.

Con las dependencias de desarrollo instaladas en un entorno aislado, ejecutar:

```bash
python -m unittest discover -s tests
node tests/test_history.js
node tests/test_timeline.js
```

Consultar [edición Store](desktop/store/README.md), [distribución independiente e historial](desktop/RELEASES.md) y [revisión de licencias](desktop/store/LICENSE-REVIEW.md).

## Compatibilidad

VeyClip es la marca visible. Se conservan el nombre interno `ClipHunter.exe`, la identidad MSIX `DT-Studios.ClipsHunter`, el identificador de aplicación `ClipsHunter` y las rutas históricas para mantener compatibilidad. La edición independiente usa `%LOCALAPPDATA%/ClipHunterDesktop/data`; Store usa LocalState y puede copiar los proyectos previos sin borrar el original. Los paquetes Store reciben actualizaciones desde Microsoft Store, no GitHub.
