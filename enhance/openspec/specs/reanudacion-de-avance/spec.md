# reanudacion-de-avance Specification

## Purpose

Define cómo el sistema recuerda qué archivos terminó, falló o dejó pendientes para continuar tras una interrupción sin repetir trabajo ni mezclar resultados de opciones distintas.

## Requirements

### Requirement: Estado por archivo persistente
El sistema SHALL guardar en `<output>/.enhance/journal.json` el estado de cada archivo (pendiente, hecho o fallido) con un detalle opcional, y SHALL escribirlo de forma atómica.

#### Scenario: Archivo desconocido
- **WHEN** se consulta un archivo que nunca se registró
- **THEN** su estado es pendiente

#### Scenario: Persistencia entre corridas
- **WHEN** un archivo se marca como hecho y el programa se reinicia con las mismas opciones
- **THEN** el estado sigue siendo hecho

#### Scenario: Corte durante la escritura
- **WHEN** el proceso se interrumpe mientras se guarda el diario
- **THEN** el diario anterior queda íntegro y legible

#### Scenario: Diario corrupto
- **WHEN** el archivo del diario no se puede interpretar
- **THEN** se trata como diario vacío y se avisa en español, sin borrar la salida existente

### Requirement: Invalidación por opciones
El sistema SHALL descartar los estados "hecho" y el trabajo intermedio cuando cambia la huella de las opciones que afectan el resultado.

#### Scenario: Cambia el crf
- **WHEN** se repite el comando con `--crf 22` tras una corrida con `--crf 18`
- **THEN** los archivos hechos vuelven a ser pendientes y su trabajo intermedio se descarta

#### Scenario: Cambia solo dry-run
- **WHEN** se repite el comando agregando `--dry-run`
- **THEN** la huella no cambia y no se descarta nada

### Requirement: Carpeta de trabajo por archivo y etapa
El sistema SHALL ofrecer a cada etapa una carpeta propia y persistente por archivo, que sobreviva a interrupciones y se elimine cuando el archivo termina bien.

#### Scenario: Carpetas separadas
- **WHEN** dos archivos o dos etapas piden su carpeta de trabajo
- **THEN** reciben carpetas distintas, creadas bajo `<output>/.enhance/work/`

#### Scenario: Misma carpeta al reanudar
- **WHEN** una etapa pide su carpeta tras una interrupción, con las mismas opciones
- **THEN** recibe la misma carpeta y su contenido previo sigue ahí
