# MOP — Monitor de Opinión Pública del Chaco · 1.0 inicial

Proyecto independiente. Solo encuestas y estudios de terceros, exclusivamente datos de Chaco. No hay encuestas propias, microdatos personales, perfiles individuales, proyecciones ni promedios de mediciones incompatibles.

## Instalación única
1. Crear repositorio `mop-chaco` en GitHub, independiente de `opgc-chaco`.
2. Subir **el contenido** del ZIP descomprimido; conservar `public/` y `scripts/`. Verificar que `.github/workflows/mop-sync.yml` exista en GitHub. Si no se cargó, crear ese archivo con el contenido de `ACTIVAR-AUTOMATIZACION.txt` (incluido en la raíz).
3. Crear Cloudflare Pages conectado al repositorio: rama `main`, framework None, comando vacío, directorio de salida `public`, raíz vacía. No se requiere D1 ni Apps Script.
4. Para verificar la actualización automática, ejecutar una vez `Actualizar publicaciones MOP` en Actions. La programación diaria es 08:37 Argentina. Si Cloudflare no despliega los commits del bot, crear un deploy hook de Pages para main, y guardar la URL como secret `CF_DEPLOY_HOOK` de GitHub Actions. No publicar la URL.

## Datos
- `public/data/studies.json`: estudios revisados; único conjunto que debe consumir el motor técnico. Las métricas incluyen unidad, población, período, fuente y limitaciones a nivel de estudio. No se calculan promedios.
- `public/data/candidates.json`: descubrimientos para revisar, NO resultados. La automatización agrega publicaciones sin eliminar anteriores. No convierte titulares en datos ni accede a informes restringidos. Los resultados de búsqueda de noticias pueden requerir corroboración de autoría y alcance.
- `public/data/status.json`: última revisión y estado individual por fuente. Fallos parciales generan advertencias; caída de todas las fuentes falla. Un conector que responde sin resultados no implica ausencia de estudios.
- `public/data/sources.json`: directorio de conectores.

Para incorporar un estudio validado, editar `studies.json` con una nueva ficha siguiendo el ejemplo. Verificar derechos de uso, fuente original, muestra, fechas, universo, método y límites. No inferir fechas exactas si no aparecen. Eliminar manualmente de candidatos los duplicados ya revisados. El sitio permite exportar los estudios filtrados a JSON. No incluye un panel de edición web ni un motor de informes.

El catálogo inicial tiene un estudio con datos agregados publicados en un repositorio académico y cinco referencias pendientes. No presenta la muestra del CAPS como representativa de toda la provincia. Los conectores de AR Labs y CB buscan enlaces; las otras cuatro categorías emplean búsquedas RSS de noticias. No se ha verificado su ejecución remota. La cifra de candidatos no equivale a estudios revisados. Para una futura integración automática de cifras se necesitará un parser específico por formato y fuente con control metodológico.
