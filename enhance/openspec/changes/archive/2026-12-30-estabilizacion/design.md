# Design

## Contexto

`clean` ya estabiliza con vidstab en dos pasadas sobre el video completo. En `ai` y `fps` el video se procesa por tramos de 10 s (`frames.extract` con `-ss` y cuadros exactos por `frame_span`), por lo que hay que alinear el análisis con cada tramo. No se redefine ningún contrato de `docs/arquitectura.md`; la Fase 2 añade un parámetro opcional a `frames.extract` y a `process_by_chunks`.

Dueño de este change: `enhancer/stabilize.py` (nuevo). La Fase 2 toca módulos de otros cambios con edición mínima y coordinada.

## Decisiones

### D1. Análisis único y en ASCII
`vidstabdetect fileformat=ascii` escribe una línea `Frame N (List k [(LM ...)])` por cuadro. El formato binario por defecto no se puede recortar sin la biblioteca; el ASCII sí (cabecera `VID.STAB 1` y líneas de cuadros). El análisis corre sobre `fps=<fps constante>` para que la numeración coincida con la de `frames.extract`. Cache en la carpeta de trabajo (`motion.trf`, `motion-tripod.trf`), escrita como `.part` y renombrada al final. `suave`, `normal` y `fuerte` comparten análisis porque el suavizado solo se aplica en la transformación.

### D2. Alineación en los bordes de tramo (la parte difícil)
`vidstabtransform` con archivo de entrada numera los cuadros desde el inicio del flujo; con `-ss` por tramo el cuadro 0 de la decodificación no es el cuadro 0 del video. Además el suavizado gaussiano mira `smoothing` cuadros a cada lado y `optzoom=1` calcula el zoom con la trayectoria completa que recibe. Solución adoptada:

1. Decodificar el tramo con `margen = smoothing + 2` cuadros extra al inicio (recortado en el inicio del video) y al final.
2. Pasar a vidstab solo la porción del `.trf` que cubre esos cuadros, renumerada desde 1.
3. Calcular el zoom UNA vez para el video completo (`vidstabtransform ... -frames:v 1` registra `Final zoom: X` porque lee toda la trayectoria al empezar, así que cuesta un cuadro) y usarlo fijo en cada tramo con `optzoom=0:zoom=X`.
4. Quitar los cuadros de margen con `trim=start_frame=lead,setpts=PTS-STARTPTS` y limitar la salida con `-frames:v`.

Con `optalgo=gauss` (explícito; el valor por defecto `opt` cae en gauss) el suavizado es local y la corrección `trayectoria - suavizada` no cambia al desplazar el origen de la trayectoria, por lo que el margen basta.

Evidencia (video sintético de 25 s, 750 cuadros, tramos de 300): diferencia absoluta media entre tramos concatenados y una sola pasada 0,0005 (`normal`) y 0,0021 (`fuerte`) sobre 255, máximo 0,03, y en los cuadros 300 y 600 igual a la del resto. Control: sin margen y con zoom propio por tramo la diferencia media es 18 (máximo 43), con saltos visibles en cada borde.

Descartadas: (a) decodificar desde el cuadro 0 hasta el final del tramo: costo cuadrático; (b) analizar por tramo: contradice "analizar una vez" y pierde la trayectoria global; (c) escribir un suavizador propio: reimplementa vidstab sin ganancia.

### D3. Zoom mínimo
`optzoom=1` (estático óptimo) ya elige el zoom mínimo que oculta los bordes; se calcula una vez (D2.3), se guarda junto al `.trf` (`<trf>-<fuerza>.zoom`) y se muestra. `crop=keep` no se usa para rellenar: el zoom evita los bordes negros.

### D4. Fuerzas
`suave` smoothing=6, `normal` 15, `fuerte` 45, `tripode` tripod=1 en análisis y transformación (suavizado 0, relativo=0). Interpolación bicúbica en la transformación para no suavizar de más antes de la IA.

### D5. Estadísticas
Se estima desde el `.trf`: mediana de los vectores locales por cuadro, trayectoria acumulada y la diferencia contra su versión suavizada (en trípode, contra el primer cuadro). Es una estimación; para el resumen basta con orden de magnitud (px promedio y máximo, zoom %).

### D6. Integración (Fase 2)
- `clean`: `build_filters` usa `stabilize.transform_filter` y el análisis de `stabilize.analyze`; el progreso 40/60 no cambia.
- `ai`/`fps`: `Runner` o la etapa llama a `analyze` + `probe_zoom` antes de `process_by_chunks`; `frames.extract` recibe un `stabilizer` opcional y construye `-ss` desde `plan.decode_first`, `-vf fps=R,<chunk_filter>,<pre>` y `-frames:v`.
- La estabilización va antes del filtro `pre` (que ya corre al extraer) para que la IA reciba cuadros corregidos.

## Riesgos

- El análisis de un video largo es secuencial y lento; se reporta con la etiqueta "analizando movimiento" y es reanudable por su caché.
- Videos con cuadros variables: el análisis usa `fps` constante igual que la extracción.
- Un cambio de versión de libvidstab que cambie el ASCII: `slice_trf` falla con mensaje claro si no encuentra cuadros.
