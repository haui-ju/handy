"""Pantalla compartida por repair.py y optimize.py: limpia, con lo importante en grande."""
from rich.console import Group
from rich.progress_bar import ProgressBar
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

ACENTO, BIEN, AVISO, MAL, SUAVE = "cyan", "green", "yellow", "red", "grey70"
ANCHO = 100
GLIFOS = {
    "0": ("█▀█", "█ █", "▀▀▀"), "1": ("▀█ ", " █ ", "▀▀▀"), "2": ("▀▀█", "█▀▀", "▀▀▀"), "3": ("▀▀█", " ▀█", "▀▀▀"),
    "4": ("█ █", "▀▀█", "  ▀"), "5": ("█▀▀", "▀▀█", "▀▀▀"), "6": ("█▀▀", "█▀█", "▀▀▀"), "7": ("▀▀█", "  █", "  ▀"),
    "8": ("█▀█", "█▀█", "▀▀▀"), "9": ("█▀█", "▀▀█", "▀▀▀"), "%": ("▀ ▄", "▄▀ ", "▀ ▀"), "-": ("   ", "▀▀▀", "   "),
    "h": ("█  ", "█▀█", "▀ ▀"), "m": ("     ", "█▀█▀█", "▀ ▀ ▀"),
}


def grande(texto, estilo):
    """Numeros de tres lineas de alto (la terminal no permite cambiar el tamaño de la letra)."""
    return Text("\n".join(" ".join(GLIFOS[c][i] for c in texto) for i in range(3)), style=f"bold {estilo}", no_wrap=True)


def reloj(s):
    if s is None:
        return "-"
    m = max(1, round(s / 60))
    return f"{m // 60}h{m % 60:02d}" if m >= 60 else f"{m}m"


class Pantalla:
    def __init__(self, con):
        self.con = con
        self.girar = Spinner("dots", style=f"bold {ACENTO}")

    def dibujar(self, titulo, detalle, parte, hechos, total, resta, cuentas, activos, listos, pie, reservado=4):
        """cuentas: (icono, nombre, numero, color) · activos: (archivo, etapa, avance)
        listos: (icono, color, archivo, resultado), el mas reciente primero."""
        ancho = max(40, min(self.con.width, ANCHO)) - 4
        parte = min(1, max(0, parte))
        cab = Table.grid(expand=True)
        cab.add_column(no_wrap=True)
        cab.add_column(ratio=1, justify="right", no_wrap=True, overflow="ellipsis")
        cab.add_row(Text(titulo, f"bold {ACENTO}"), Text(detalle, SUAVE))

        datos = [("PROGRESO", f"{int(parte * 100)}%", ACENTO), ("LISTOS", str(hechos), BIEN),
                 ("FALTAN", str(total - hechos), "white"), ("TIEMPO", reloj(resta), AVISO)]
        alto_total = self.con.height
        mide = sum(sum(len(GLIFOS[c][0]) + 1 for c in x) for _, x, _ in datos) + 12
        en_grande = mide <= ancho and alto_total >= 22
        n = Table.grid(expand=True, padding=(0, 1))
        for _ in datos:
            n.add_column(no_wrap=True)
        if en_grande:
            n.add_row(*(grande(x, c) for _, x, c in datos))
        else:
            n.add_row(*(Text(x, f"bold {c}") for _, x, c in datos))
        n.add_row(*(Text(t, f"bold {SUAVE}") for t, _, _ in datos))
        barra = ProgressBar(total=1, completed=parte, width=ancho, style="grey30", complete_style=ACENTO,
                            finished_style=BIEN)
        c = Text(no_wrap=True, overflow="ellipsis")
        for icono, nombre, num, color in cuentas:
            c.append(f"{icono + ' ' if icono else ''}{num}", f"bold {color}").append(f" {nombre}   ", SUAVE)

        partes = [cab, Text(), n, Text(), barra, Text(), c, Text(), Text("EN PROCESO", f"bold {SUAVE}")]
        a = Table.grid(expand=True, padding=(0, 1))
        a.add_column(width=2)
        a.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
        a.add_column(justify="right", no_wrap=True)
        for nombre, etapa, x in activos:
            fin = Text(etapa, SUAVE)
            if x is not None:
                fin.append(f"  {x:>4.0%}", f"bold {ACENTO}")
            a.add_row(self.girar, Text(nombre, "bold"), fin)
        for _ in range(reservado - len(activos)):     # altura fija: la pantalla no salta
            a.add_row("", "", "")
        partes.append(a)

        usado = 14 + (2 if en_grande else 0) + max(reservado, len(activos))
        caben = min(12, alto_total - usado - 3)
        if caben > 0:
            partes += [Text(), Text("COMPLETADOS", f"bold {SUAVE}")]
            t = Table.grid(expand=True, padding=(0, 1))
            t.add_column(width=2)
            t.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
            t.add_column(justify="right", no_wrap=True, max_width=ancho // 2, overflow="ellipsis")
            for icono, color, nombre, res in list(listos)[:caben]:
                t.add_row(Text(icono, f"bold {color}"), Text(nombre), res if isinstance(res, Text) else Text(res, color))
            partes.append(t if listos else Text("todavía ninguno", SUAVE))
        partes += [Text(), Text(pie, SUAVE)]
        t = Table.grid()
        t.add_column(width=2)
        t.add_column(width=ancho)
        t.add_row("", Group(*partes))
        return t


def resumen(con, titulo, color, filas):
    """Cierre: titulo y pares (icono, color, nombre, valor)."""
    con.print()
    con.print(Text(f"  {titulo}", f"bold {color}"))
    con.print()
    t = Table.grid(padding=(0, 2))
    t.add_column(width=3, justify="right")
    t.add_column(style=SUAVE, no_wrap=True)
    t.add_column(overflow="fold")
    for icono, c, nombre, valor in filas:
        t.add_row(Text(icono, f"bold {c}"), nombre, Text(str(valor), f"bold {c}"))
    con.print(t)
    con.print()
