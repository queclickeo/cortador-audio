# Cortador de audio por silencios: instrucciones para IAs

Herramienta de QueClickeo para cortar audio en los silencios y trabajar cada corte. Una persona y una IA pueden pasarse el trabajo con un mismo archivo: `manifiesto.json`.

## El manifiesto (formato `cortador-de-audio/1`)
```json
{
  "formato": "cortador-de-audio/1", "version": "2.0.0", "herramienta": "pagina | cortador.py",
  "audio": {"nombre": "voz.mp3", "duracion": 57.14, "frecuencia": 44100},
  "ajustes": {"sensibilidad": 30, "silencio_min": 0.35, "margen": 0.08, "voz_min": 0.12, "partes": 0},
  "umbral_db": -43.8,
  "segmentos": [
    {"n": 1, "inicio": 0.0, "fin": 2.98, "duracion": 2.98, "etiqueta": "Gancho", "texto": "Hice la búsqueda...",
     "archivo": "segmentos/01-gancho.wav", "reemplazo": null}
  ]
}
```
- Tiempos en segundos, con 3 decimales. `archivo` es el corte original; `reemplazo` es el audio nuevo que va en su lugar (o null).
- `etiqueta` y `texto` son libres: nombre de la escena, la frase dicha, una nota, el id de la escena de un video.

## Cómo corta
Mide el volumen cada 20 ms. El umbral es el 10% más bajo del audio más `sensibilidad`% del rango hasta el 95%. Corta en cada silencio de al menos `silencio_min` segundos, deja `margen` antes y después, y descarta ruiditos más cortos que `voz_min`. Con `partes: N` corta exactamente en los N-1 silencios más largos (sirve cuando se sabe cuántas frases tiene un guion).
- ¿Corta de más (dentro de una misma frase)? Subí `silencio_min` (0,6 a 0,8) o usá `partes`.
- ¿Corta de menos? Bajá `silencio_min` o subí `sensibilidad`.

## Opción A: por terminal (`cortador.py`, necesita Python 3 y ffmpeg)
```bash
python3 cortador.py cortar voz.mp3 -o cortes/ [--partes 11] [--silencio-min 0.6] [--sensibilidad 30] [--margen 0.08]
python3 cortador.py etiquetar cortes/manifiesto.json 3 --etiqueta "Oferta" --texto "Ustedes tienen buena oferta."
python3 cortador.py reemplazar cortes/manifiesto.json 3 frase3_elevenlabs.mp3   # 'ninguno' lo quita
python3 cortador.py armar cortes/manifiesto.json -o final.mp3 --pausa original [--nivelar]   # o --pausa 1.0
python3 cortador.py aplicar manifiesto_de_la_pagina.json voz.mp3 -o cortes2/   # usa tiempos editados por una persona
```
Cada orden imprime el manifiesto en JSON. `reemplazar` recorta solo los silencios del borde del audio nuevo (`--sin-recortar` para no hacerlo). Acepta video como entrada (saca el audio).

## Opción B: en la página, desde un navegador (Claude in Chrome u otro)
La página expone `window.cortador`. Todo devuelve promesas y JSON simple:
```js
await cortador.cargarURL(url)                 // o cargarBase64(base64, "voz.mp3")
await cortador.cortar({partes: 11})           // o {sensibilidad, silencio_min, margen}
cortador.manifiesto()
await cortador.etiquetar(1, {etiqueta: "Gancho", texto: "..."})
await cortador.ajustar(2, {inicio: 3.2, fin: 4.7})
await cortador.unir(4); await cortador.borrar(9)
await cortador.reemplazarBase64(3, b64, "eleven.mp3")   // o reemplazarURL(3, url)
await cortador.segmentoBase64(3)              // WAV del corte (con su reemplazo si tiene; {original:true} para el original)
await cortador.armar({pausa: "original", nivelar: true, formato: "mp3", bajar: false})  // {duracion, bytes, base64}
await cortador.zipBase64(); cortador.descargarZip()
await cortador.aplicarManifiesto(json)
```
- El estado completo está siempre en el bloque `#estado-json` (sirve para leer la página como texto).
- Los botones tienen `data-accion`. Evento `cortador:cambio` en `document` con el manifiesto.
- Link directo: `?audio=<url>&partes=11&silencio=0.6&sensibilidad=30&margen=0.08&manifiesto=<url>&ia=1`. Solo anda si el sitio del audio permite que otras páginas lo lean (CORS).

## Recetas
- **Voz de ElevenLabs por frase**: cortar la voz original, poner en `texto` la frase de cada corte, generar cada frase con ElevenLabs, `reemplazar` corte por corte y `armar` con `--pausa original` para que entre en los mismos tiempos del video.
- **Transcribir**: cortar y pasar cada `segmentos/NN.wav` a un transcriptor (por ejemplo, el de ElevenLabs); guardar el resultado en `texto`.
- **Persona + IA**: la persona corta y nombra en la página y baja el ZIP; la IA lo descomprime y sigue con `cortador.py` sobre ese `manifiesto.json` (o al revés: la IA corta y la persona importa el manifiesto en la página, sección 4).

## Reglas de Emma para quien lo use
- Guardar en Notion lo que se haga (entregables, código, versiones); Git como respaldo.
- Para pruebas con herramientas de IA, usar cuentas gratuitas.
- Borrar archivos temporales al terminar.
