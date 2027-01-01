# Tasks

## 1. Pulido

- [x] 1.1 Reducción de ruido temporal antes de la IA en el grafo del primer ffmpeg, con parámetros con nombre. Verifica: tests del grafo.
- [x] 1.2 Estabilización temporal de la salida ponderada por movimiento. Verifica: test con video sintético (parpadeo menor en zona quieta, sin estela en zona en movimiento).
- [x] 1.3 Métrica de parpadeo en `--debug`. Verifica: test de la sección.
- [x] 1.4 Prueba final con `ejemplo-video.mp4` y `ejemplo-video-3.mp4` (pendiente: prueba integrada).

## 2. GPU robusta

- [x] 2.1 La IA de un tramo a la vez en la GPU (decodificar y codificar siguen solapados); esperar la GPU no cuenta como falta de avance. Verifica: test con motor falso.
- [x] 2.2 `calidad` infiere los cuadros grandes por tiles solapados con fundido. Verifica: tests sin costuras con cuadros constantes y degradados.
- [x] 2.3 Ante un cuelgue de la GPU: reiniciar en un proceso nuevo y seguir desde el último tramo terminado (hasta 2 veces); luego fallar. Verifica: tests con motor falso que se cuelga.
- [x] 2.4 El proceso siempre termina (salida sin esperar hilos ni destructores, con vigilante). Verifica: test con un proceso trabado.
- [x] 2.5 Corrida real con `--model calidad` sobre `ejemplo-video.mp4`: completa en 4:07 (con 75 s de preparar el modelo del tile), sin cuelgues; parpadeo 1,24 (1,52 sin pulido, entrada 1,54).
