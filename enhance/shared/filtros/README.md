# Filtros

Cada archivo `*.yaml` de esta carpeta es un filtro. El nombre del archivo (sin `.yaml`) es el nombre
del filtro: `uv run enhance.py ... --filtro invierno`. Para crear uno propio, copia cualquiera
(todos son plantillas con todos los campos comentados), cámbiale el nombre y edita los valores.
Todo es opcional: un campo ausente, en `0` o en `false` no cambia nada. Si te equivocas, el programa
te dice el archivo, el campo y el rango, y sugiere el nombre correcto; los demás filtros siguen
funcionando. Editar un valor hace que lo ya procesado con ese filtro se vuelva a procesar; editar
solo comentarios, no.

Los controles son los del panel Básico de Lightroom en español, de -100 a 100 (la exposición, en EV),
así que puedes copiar recetas de presets y tutoriales. ffmpeg los imita con una magnitud parecida, no
idéntica. **[aproximado]** marca los controles que son una imitación más floja.

El orden de trabajo es el de un colorista: 1 corrección, 2 básico, 3 curva, 4 mezcla de colores,
5 gradación de color, 6 LUT, 7 detalle, 8 efectos.

## Orden de la lista: `familia` y `orden`

Dos campos opcionales, arriba del todo, ordenan la lista (terminal, vistas previas, editor y `--help`)
para que los filtros parecidos queden juntos y se comparen por vecinos:

- `familia`: `original`, `natural`, `luminosa`, `fria`, `neutra`, `intensa`, `calida`, `cine`, `suave`,
  `estilizada` o `bn` (este es el orden). `normal` va siempre primero y `bn` al final; un filtro sin
  `familia` va justo antes de `bn`.
- `orden`: 0 a 99 dentro de la familia, de más suave a más fuerte (por defecto 50; a igualdad, por nombre).

Solo organizan: **no cambian la imagen ni cuentan para reprocesar** (no entran en la huella), así que
editarlos no obliga a volver a procesar nada.

## 1. `correccion`

| Campo | Rango | Efecto |
|---|---|---|
| `balance_blancos_auto` | true/false | Quita el tinte de las luces de interior. Se mide una vez por archivo (5 cuadros) y se aplica fijo, con tope de ±10 % por canal y al 60 % de la corrección, para que no parpadee ni pierda el ambiente. |
| `niveles_auto` | true/false | Negros y blancos limpios, medidos una vez (percentiles 1 y 99, dejando un pequeño margen hasta el negro y blanco puros, con tope para no estirar de más). |
| `antiparpadeo` | true/false | Estabiliza el parpadeo de luces fluorescentes (solo video). |
| `quitar_bloques` | false, `suave`, `fuerte` | Suaviza los cuadritos que dejan WhatsApp o Telegram. |
| `tinte_sombras`, `tinte_luces` | -100 a 100 | Empuja solo las sombras o solo las luces hacia frío (-) o cálido (+). |

## 2. `basico`

| Campo | Rango | Efecto |
|---|---|---|
| `exposicion` | -3 a 3 EV | Luz global. |
| `contraste` | -100 a 100 | Separa (+, con curva en S que no corta los extremos) o aplana (-) claros y oscuros. |
| `iluminaciones` | -100 a 100 | Recupera (-) o aviva (+) las zonas claras. |
| `sombras` | -100 a 100 | Abre (+) o cierra (-) las zonas oscuras. |
| `blancos` | -100 a 100 | Blancos más brillantes (+) o suaves (-). |
| `negros` | -100 a 100 | Levanta el negro, efecto mate (+), o lo profundiza (-). |
| `temperatura` | -100 a 100 | Más frío/azul (-) o más cálido/amarillo (+). |
| `matiz` | -100 a 100 | Verdoso (-) o magenta (+). |
| `textura` | -100 a 100 | **[aproximado]** Detalle fino. |
| `claridad` | -100 a 100 | Contraste de medios tonos, da "cuerpo" (+) o suaviza (-). |
| `neblina` | -100 a 100 | **[aproximado]** Quita (+) o agrega (-) bruma. |
| `intensidad` | -100 a 100 | Satura solo los colores apagados; protege la piel. |
| `saturacion` | -100 a 100 | Satura todo por igual (-100 es blanco y negro). |

## 3. `curva`

`maestra`, `rojo`, `verde`, `azul`: puntos `entrada/salida` entre 0 y 1, en orden creciente y
separados por espacios. Ejemplo (curva fílmica suave): `"0/0.03 0.25/0.22 0.75/0.78 1/0.97"`. Se aplica
después de los controles del Básico, como en Lightroom.

## 4. `mezcla_colores`

Para `rojo`, `naranja`, `amarillo`, `verde`, `aguamarina`, `azul`, `morado` y `magenta`: `tono`,
`saturacion` y `luminancia`, de -100 a 100. **[aproximado]** `naranja` se logra con rojo+amarillo y
`morado` con azul+magenta, al 50 %.

## 5. `gradacion_color`

Para `sombras`, `medios` y `luces`: `tono` (0 a 360°: 0 rojo, 40 naranja, 120 verde, 215 azul,
255 azul-morado, 300 magenta) y `saturacion` (0 a 100).

## 6. `lut`

`archivo` (`.cube` o HaldCLUT `.png`) e `intensidad` (0 a 100; 50 queda a medio camino entre el
original y el LUT). Se busca primero como ruta absoluta, luego relativa a esta carpeta y por último
relativa a `vendor/luts/`. Con `../install.sh --luts` se descarga la colección de emulación de película
de RawTherapee (más de 300 películas) en `vendor/luts/rawtherapee/`, y se usa así:

```yaml
lut:
  archivo: rawtherapee/<carpeta>/<película>.png
  intensidad: 60
```

Otros packs gratuitos (no se incluyen en el repositorio; revisa la licencia antes de usarlos):

- RawTherapee Film Simulation Collection (HaldCLUT): CC BY-SA 4.0, con atribución a Pat David,
  Pavlov Dmitry y Michael Ezra. https://rawpedia.pixls.us/film_simulation/
- Clipabay, 16 looks: se declara CC0 (confirma la redistribución). https://clipabay.com/free-luts
- slaycamera/luts: CC BY 4.0, requiere atribución. https://github.com/slaycamera/luts
- Las tablas de G'MIC no declaran licencia: no las uses en proyectos que compartas.

## 7. `detalle`

| Campo | Rango | Efecto |
|---|---|---|
| `reduccion_ruido.luminancia` | 0 a 100 | Limpia el grano de brillo. |
| `reduccion_ruido.color` | 0 a 100 | Limpia las manchas de color. |
| `reduccion_ruido.calidad` | `rapida`, `alta` | `rapida` usa hqdn3d (CPU, muy veloz). `alta` usa nlmeans en la GPU con Vulkan y, si no hay GPU, en CPU (mucho más lento; se avisa). |
| `enfoque.cantidad` | 0 a 150 | Nitidez adaptativa que evita halos. |
| `quitar_bandas` | 0 a 100 | Suaviza escalones de color en cielos y paredes lisas (libplacebo en la GPU, o `deband` en CPU). |

## 8. `efectos`

| Campo | Rango | Efecto |
|---|---|---|
| `vineta` | -100 a 0 | Oscurece las esquinas (solo se admite oscurecer). |
| `granulado` | 0 a 100 | Grano de película, solo en la luminancia. |
| `blanco_negro` | true/false | Convierte a blanco y negro al final; los ajustes de color anteriores (por ejemplo la luminancia del azul) definen los tonos de gris. |

No existen en ffmpeg y no se ofrecen: fusión, punto medio de la viñeta, tamaño del grano, máscara de
enfoque, dehaze real y protección de piel.

## Regla de piel

Los filtros incluidos en color no suben la saturación de `naranja` y `rojo` por encima de +10, no bajan
su luminancia y no usan una saturación de gradación en sombras mayor a 20. Un test lo verifica; sigue
la misma regla en tus filtros para que las caras no se vean naranjas ni grises.

## Filtros incluidos

`normal` (sin ajustes), `natural`, `sobrio` (serio, neutro-frío sin azul, más oscuro y desaturado),
`claro-aireado`, `invierno` (brillante, frío, con morados), `moody`, `pelicula-calida` (estilo Portra),
`pelicula-fria` (estilo Fuji), `cine` (teal y naranja), `vivido`, `mate-pastel`, `hora-dorada`,
`bn-contraste` y `bn-clasico`.

También puedes crearlos y ajustarlos visualmente con `uv run enhance.py editor`: ver la sección "Editor de filtros" del README principal. El editor escribe estos mismos YAML, con los comentarios de rango y efecto generados desde el esquema.

### Looks fuertes (más distintivos)

| Filtro | Qué hace | LUT |
|---|---|---|
| `comercial` | Pop limpio y brillante: claridad, color vivo, piel sana. | no |
| `teal-naranja` | Cine de verdad: sombras teal, luces naranjas, contraste de película. | CreativePack TealOrange1 |
| `editorial` | Revista: color contenido y frío, contraste firme, negros profundos. | no |
| `energia` | Punch para baile: mucho contraste y claridad, piel protegida. | no |
| `documental` | Color honesto con grano suave, estilo Kodak Portra 400 NC. | Portra 400 NC |
| `neon-noche` | Noche de club: sombras azul-moradas, luces magenta, negros profundos. | no |
| `retro-70` | Foto de los 70: ámbar, negros suaves, grano marcado. | Kodachrome 64 |
| `luminoso` | High-key: aireado y fresco, sombras abiertas sin quemar. | no |
| `bn-dramatico` | Blanco y negro con negros profundos, claridad alta y grano. | no |
| `ektar-vivo` | Color saturado y nítido de película de paisaje (Kodak Ektar 100). | Ektar 100 |

Los de LUT necesitan `../install.sh --luts` (RawTherapee Film Simulation, CC BY-SA 4.0) y mezclan el
LUT con una `intensidad` menor a 100 para que la piel no se pase. Sin el paquete instalado, cada uno
se informa como un error de carga ("apunta a ..., que no existe") y los demás filtros siguen funcionando.
