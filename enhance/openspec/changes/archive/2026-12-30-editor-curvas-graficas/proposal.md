# Proposal

## Why

La sección "Curva" del editor son cuatro cajas de texto con puntos `x/y` (por ejemplo `0/0.03 0.25/0.22 ...`). Para alguien sin experiencia eso marea: no se ve qué hace cada punto ni cómo queda la curva. Las apps de fotos usan un gráfico que se toca y se arrastra, y los ejemplos se entienden mejor viendo cómo queda la imagen que leyendo un nombre.

## What Changes

- Editor gráfico de curvas (SVG, JS puro, sin recursos externos) que reemplaza las cajas de texto:
  - Gráfico cuadrado con cuadrícula y la diagonal neutra; pestañas Maestra / R / G / B. La línea de cada canal se dibuja en su color y los canales no activos se ven tenues.
  - Clic en el gráfico agrega un punto; arrastrar lo mueve (los extremos quedan fijos en x=0 y x=1 y solo se mueven en vertical); doble clic en un punto lo quita; con un punto seleccionado, las flechas lo mueven (Shift = pasos grandes) y Supr lo quita; botón "Restablecer" por canal.
  - La curva se dibuja con interpolación monótona (pchip), la misma idea que `curves=...:interp=pchip` de ffmpeg, para que lo que se ve en el gráfico coincida con la imagen.
  - Histograma de luminosidad tenue del cuadro actual detrás de la curva, calculado en el navegador desde el original ya cargado.
  - El texto `x/y` sigue ahí, pequeño y secundario bajo el gráfico, editable y sincronizado en ambos sentidos.
  - Arrastrar dispara la vista previa existente (con su debounce), no una por cada píxel.
- Los ejemplos ("Fílmica suave", "Contraste en S", "Levantar negros", "Quitar") pasan a ser miniaturas del cuadro actual con esa curva aplicada; un clic la aplica.
- Nuevo endpoint genérico `POST /api/thumbs`: dado un conjunto de valores base y una lista de variantes, devuelve una miniatura (~140 px) del cuadro actual por variante, renderizada con el mismo motor que la vista previa y en caché por (cuadro, valores). Está pensado para reutilizarse en el change `editor-selectores-visuales` (filtros, LUTs y opciones).
- Documentar el endpoint y el editor de curvas en `tools/html/README.md` y el README.

Fuera de alcance: modo experto/novato, curvas por zonas o por tono, cambios en el formato YAML de las curvas (se mantiene `x/y x/y ...` entre 0 y 1) y cambios fuera del editor.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `editor-de-filtros`: editor gráfico de curvas, miniaturas de ejemplos y endpoint de miniaturas.

## Impact

- Código: `tools/html/{index.html,styles.css,app.js}`, `enhancer/editor/{server.py,render.py}`, tests del editor y documentación del editor.
- Depende de `grading.build_graph` y del esquema de curvas (sin cambios). No toca runner, ui, runlog, state, frames, upscale, interpolate, cli, doctor ni benchmark.
