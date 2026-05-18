# FLUJO

## Entrada
Solo se parte de estos dos archivos guardados desde el navegador con Ctrl+S:
- Instala y Integra Postgress - 5. Instala tu Servidor VPS · Scaleup Academy.html
- Instala y Integra Postgress - 5. Instala tu Servidor VPS · Scaleup Academy_files/

## Idea general
El HTML guardado no contiene el video final. Sirve como punto de entrada para encontrar el reproductor real y, desde ahí, llegar al manifiesto HLS del video.

En este caso, dentro del HTML se vio algo como:
- mediaplaylist-video-bitrate3200.m3u8
- mediaplaylist-audio.m3u8

Eso indica que el contenido llega separado en video y audio.

## Proceso básico
1. Abrir el archivo HTML guardado en el navegador o leerlo desde disco.
2. Buscar el iframe del reproductor dentro del HTML.
3. Entrar al contenido cargado por ese iframe.
4. Localizar la URL del manifiesto .m3u8.
5. Identificar si hay un manifiesto para video y otro para audio.
6. Descargar ambos archivos dentro de la misma sesión.
7. Guardar las pistas temporales como audio_final.ts y video_final.ts.
8. Unir ambas pistas con ffmpeg.
9. Generar el MP4 final.

## Flujo resumido
```mermaid
flowchart TD
    A[HTML guardado + carpeta _files] --> B[Encontrar iframe]
    B --> C[Abrir HTML interno]
    C --> D[Encontrar .m3u8]
    D --> E[Separar audio y video]
    E --> F[Descargar audio_final.ts]
    E --> G[Descargar video_final.ts]
    F --> H[Unir con ffmpeg]
    G --> H
    H --> I[MP4 final]
```

## Puntos importantes
- El HTML guardado solo ayuda a llegar al reproductor.
- El archivo final no sale directamente del HTML.
- Hay que descargar el stream cuando todavía está válido.
- Si audio y video vienen separados, primero se juntan y después se remuxea a MP4.
- El proceso está pensado para automatizarse, no para hacerse manualmente cada vez.
- No importa demasiado el nombre final del archivo; lo importante es que salga el MP4 con audio.

## Resultado observado en test02
En el test02, el flujo terminó usando dos entradas temporales:
- audio_final.ts
- video_final.ts

Con esos dos archivos se obtuvo el video final en MP4.

## Resultado esperado
Un archivo final con audio y video sincronizados, listo para reproducirse como video completo.
