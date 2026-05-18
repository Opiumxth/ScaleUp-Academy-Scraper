# ScaleUp Academy Scraper

Automatiza la descarga de lecciones con sesion autenticada y organiza los MP4 por modulo.

## Que hace
- Abre cada leccion con Playwright usando cookies persistentes.
- Detecta y descarga HLS (audio y video por separado) y genera `output.mp4`.
- Procesa una lista completa desde `urls.txt`.
- Crea un arbol organizado de archivos finales.

## Requisitos
- Python 3.10+
- ffmpeg en el PATH
- Playwright (ver `requirements.txt`)

## Instalacion rapida
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m playwright install
```

## Uso basico
### 1) Descargar videos (batch)
Asegurate de tener `cookies.txt` y `urls.txt` en la raiz.

```bash
python3 scripts/download_lesson_hls.py \
  --urls urls.txt \
  --cookies cookies.txt \
  --out-root outputs \
  --log-dir logs \
  --cleanup \
  --continue-on-error \
  --delay-on-error 7 \
  --skip-existing
```

### 2) Generar CSV de titulos
```bash
python3 scripts/extract_titles_csv.py --urls urls.txt --cookies cookies.txt --out lessons.csv
python3 scripts/clean_lessons_csv.py --in lessons.csv --out lessons_clean.csv
```

### 3) Organizar MP4 por modulo
```bash
python3 scripts/organize_outputs.py --csv lessons_clean.csv --outputs outputs --dest output_tree
```

## Archivos clave
- `urls.txt`: lista de lecciones
- `cookies.txt`: cookies de sesion autenticada
- `outputs/`: MP4 por leccion
- `output_tree/`: MP4 organizados por modulo
- `logs/`: logs por leccion

## Flujo auditable
```mermaid
flowchart TD
  A[urls.txt] --> B[Playwright con cookies.txt]
  B --> C[Leccion cargada]
  C --> D[Extraer .m3u8]
  D --> E{Master playlist?}
  E -- Si --> F[Resolver video.m3u8]
  E -- Si --> G[Resolver audio.m3u8]
  E -- No --> H[Media playlist]
  F --> I[Descargar segmentos video]
  G --> J[Descargar segmentos audio]
  H --> I
  I --> K[video_final.ts]
  J --> L[audio_final.ts]
  K --> M[ffmpeg mux]
  L --> M
  M --> N[outputs/<md>/output.mp4]
  N --> O[lessons.csv]
  O --> P[lessons_clean.csv]
  P --> Q[output_tree/]
  N --> R[logs/<md>.log]
```

## Notas
- Las URLs HLS pueden expirar rapido; por eso la descarga ocurre dentro de la misma sesion que obtiene el `.m3u8`.
- Si una leccion falla, usa `--continue-on-error` y revisa el log correspondiente.

## Disclaimer
Este proyecto se comparte con fines educativos y no lucrativos. El uso debe respetar los terminos de servicio y los derechos de autor de la plataforma.
