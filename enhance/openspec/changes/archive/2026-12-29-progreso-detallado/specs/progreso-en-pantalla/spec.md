# Spec Delta

## ADDED Requirements

### Requirement: Panel detallado del archivo en proceso
Mientras un archivo se procesa en una terminal, la pantalla SHALL mostrar un panel con: resolución antes y después; modo con su modelo o preset y el dispositivo que trabaja (GPU o CPU); el tramo actual con su número, el total de tramos y su rango de tiempo dentro del video; la lista de pasos del tramo actual, con los terminados marcados como hechos y el actual con su avance; y el avance global en tramos y cuadros.

#### Scenario: Escalado con IA de un video
- **WHEN** se procesa un video de 40 s con `--mode ai` y va por el segundo tramo
- **THEN** el panel muestra "Tramo 2 de 5 (0:10 – 0:20)", el paso "extraer cuadros" como hecho con su cantidad de cuadros, el paso "escalar con IA" con "cuadro X / Y", su velocidad en cuadros por segundo y el tiempo restante del paso, y los pasos pendientes del tramo

#### Scenario: Modo clean
- **WHEN** se procesa un video con `--mode clean --stabilize`
- **THEN** el panel muestra la pasada actual ("analizando movimiento" o "limpiando"), los segundos de video procesados sobre el total y la velocidad como múltiplo del tiempo real (por ejemplo "1,8× tiempo real")

#### Scenario: Foto
- **WHEN** se procesa una foto con `--mode ai`
- **THEN** el panel muestra el paso actual y la resolución antes y después, sin tramos ni cuadros

### Requirement: Velocidad y tiempo restante del paso
La velocidad mostrada SHALL calcularse con el avance real reciente del paso (unidades hechas por segundo en una ventana móvil), y el tiempo restante del paso MUST derivarse de esa velocidad. Mientras no haya datos suficientes, la pantalla MUST mostrar "calculando…" en vez de un número.

#### Scenario: Inicio de un paso
- **WHEN** un paso acaba de empezar y aún no completó ninguna unidad
- **THEN** la velocidad y el tiempo restante muestran "calculando…"

#### Scenario: Paso en marcha
- **WHEN** el paso lleva varias unidades completadas
- **THEN** se muestran la velocidad y el tiempo restante, y se actualizan al menos una vez por segundo

### Requirement: Salida sin terminal
Cuando la salida no es una terminal, el sistema SHALL escribir una línea por cambio de paso o de tramo, sin códigos de control y sin una línea por cuadro.

#### Scenario: Redirección a archivo
- **WHEN** se ejecuta con la salida redirigida a un archivo
- **THEN** el archivo contiene líneas como "tramo 2/5 · escalar con IA · 300 cuadros", y no contiene una línea por cada cuadro
