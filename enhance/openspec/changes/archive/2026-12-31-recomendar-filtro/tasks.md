# Tasks

## 1. Recomendación

- [x] 1.1 Crear `enhancer/grading/recommend.py`: métricas de los cuadros (luminosidad media y percentiles, saturación, tinte cálido o frío, contraste, ruido aproximado) y reglas que devuelven 3 filtros con su motivo, usando solo filtros que existan en el conjunto cargado. Verifica: tests con cuadros sintéticos (oscuro, apagado, cálido, plano, normal).
- [x] 1.2 Mostrar los recomendados en la lista de la terminal y en el mosaico HTML (insignia y motivo). Verifica: tests de `preview` y `preview_html`.
- [x] 1.3 Probar con `end.mp4` y TEST.mp4 (generando solo las vistas previas) y revisar que la recomendación tenga sentido mirando los cuadros. Verifica: recomendaciones y motivos en el informe. (pendiente: prueba integrada)
