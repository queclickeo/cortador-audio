# Cortador de audio por silencios · v2.0.0 (QueClickeo, 23/12/2026)

Versión nueva de la Grabadora de voz por frases. La v1 (carpeta `v1-prospeccion/`) sigue igual y sigue funcionando.

## Qué hace
1. Cargás cualquier audio o video (MP3, WAV, M4A, OGG, WEBM, MP4), o grabás una toma con el micrófono.
2. Lo corta solo donde encuentra silencios. Se ajusta con tres controles: sensibilidad, silencio mínimo y margen. También puede cortarlo en un número fijo de partes (por ejemplo, las 11 frases de un guion).
3. Cada corte se puede escuchar, nombrar, ponerle texto, ajustar, unir con el siguiente o borrar.
4. Cada corte se puede regrabar con tu voz o cambiar por otro audio (por ejemplo, una frase de ElevenLabs).
5. Se baja todo en un ZIP (cortes + reemplazos + manifiesto.json) o el audio armado en WAV o MP3, con el silencio original o uno fijo entre cortes, y con el volumen emparejado si querés.

Todo pasa en el navegador: no sube nada a ningún servidor. Recuerda el último audio y los cambios aunque cierres la página.

## Archivos
- `index.html`: la página completa, en un solo archivo. Es lo que se publica. Se arma con `python3 armar_pagina.py`.
- `pagina.html` + `nucleo.js`: el código fuente de la página (el núcleo es el corte en sí).
- `cortador.py`: lo mismo por terminal, para IAs o para procesar muchos audios. Mismo algoritmo y mismo manifiesto: un corte hecho en la página se puede terminar en el script y al revés.
- `PARA-IAS.md`: instrucciones para que cualquier IA (Claude, ChatGPT, Codex, Gemini...) use la página o el script.
- `ejemplo-manifiesto.json`: ejemplo del formato.

## Probado (23/12/2026)
- La página y el script dan exactamente los mismos cortes sobre el mismo audio (11 frases de la voz de Emma: 15 cortes en modo automático, 11 en modo "11 partes").
- Audio con ruido de fondo: con silencio mínimo 0,7 s o "11 partes" encuentra las 11 frases.
- ZIP bajado de la página y armado con el script: misma duración al milisegundo.
- Falta probar en un navegador de verdad (grabar con micrófono, bajar archivos), una vez publicada.
