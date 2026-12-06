"""
Herramientas (tools) propias del agente: generar gráficos y guardar archivos.

Ambas reciben los datos ya consultados como texto JSON (lista de filas) y
guardan el resultado en la carpeta `resultados/` en la raíz del proyecto.

El agente decide cuándo usarlas a partir de la intención del usuario; las
docstrings de cada tool son lo que el LLM lee para entender qué hace cada una.
"""

import json
import re
import unicodedata
from pathlib import Path
from typing import Literal

import matplotlib

matplotlib.use("Agg")  # sin ventana: solo guarda imágenes
import matplotlib.pyplot as plt
import pandas as pd
from langchain_core.tools import tool
from matplotlib.ticker import FuncFormatter

CARPETA_RESULTADOS = Path(__file__).resolve().parent.parent / "resultados"

COLOR_SERIE = "#257de0"
COLOR_TEXTO = "#191919"
COLOR_SECUNDARIO = "#666666"
COLOR_GRILLA = "#e5e5e5"


def _ruta_salida(nombre_archivo: str, extension: str) -> Path:
    """Limpia el nombre, crea la carpeta de resultados y devuelve la ruta final."""
    nombre = Path(nombre_archivo).stem.strip().lower().replace(" ", "_")
    # Quita tildes (medellín -> medellin) y cualquier carácter raro
    nombre = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    nombre = re.sub(r"[^a-z0-9_\-]", "", nombre) or "resultado"
    CARPETA_RESULTADOS.mkdir(exist_ok=True)
    return CARPETA_RESULTADOS / f"{nombre}.{extension}"


def _a_dataframe(datos: str) -> pd.DataFrame:
    """Convierte el texto JSON que envía el LLM en un DataFrame."""
    filas = json.loads(datos)
    if isinstance(filas, dict):  # una sola fila
        filas = [filas]
    return pd.DataFrame(filas)


def _formato_numero(valor: float, _pos=None) -> str:
    """Formatea números grandes de forma legible: 1.2 mil M, 350 M, 12 mil."""
    if abs(valor) >= 1e9:
        return f"{valor / 1e9:.1f} mil M"
    if abs(valor) >= 1e6:
        return f"{valor / 1e6:.0f} M"
    if abs(valor) >= 1e3:
        return f"{valor / 1e3:.0f} mil"
    return f"{valor:.0f}"


@tool
def generar_grafico(
    datos: str,
    columna_x: str,
    columna_y: str,
    tipo: Literal["barras", "barras_horizontales", "lineas"],
    titulo: str,
    nombre_archivo: str,
) -> str:
    """Genera un gráfico a partir de resultados de una consulta y lo guarda como PNG.

    Úsala cuando el usuario quiera ver los resultados de forma visual.

    Args:
        datos: filas del resultado como texto JSON (lista de objetos), por ejemplo
            '[{"producto": "Mouse", "total": 120}, {"producto": "Monitor", "total": 95}]'.
        columna_x: columna con las categorías o fechas (eje X).
        columna_y: columna numérica a graficar (eje Y).
        tipo: "barras" para comparar categorías, "barras_horizontales" si los
            nombres son largos o hay muchas categorías, "lineas" para evolución
            en el tiempo.
        titulo: título descriptivo del gráfico.
        nombre_archivo: nombre corto sin extensión, por ejemplo "top5_productos_medellin".

    Returns:
        Ruta del archivo PNG generado.
    """
    try:
        df = _a_dataframe(datos)
    except (json.JSONDecodeError, ValueError):
        return "Error: 'datos' debe ser un JSON válido con una lista de filas."
    if df.empty or columna_x not in df or columna_y not in df:
        return f"Error: los datos están vacíos o no tienen las columnas '{columna_x}' y '{columna_y}'."

    x = df[columna_x].astype(str)
    y = pd.to_numeric(df[columna_y])

    fig, ax = plt.subplots(figsize=(9, 5))
    if tipo == "barras":
        ax.bar(x, y, color=COLOR_SERIE, width=0.6)
        ax.yaxis.set_major_formatter(FuncFormatter(_formato_numero))
        ax.grid(axis="y", color=COLOR_GRILLA)
        if len(x) > 6:
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    elif tipo == "barras_horizontales":
        ax.barh(x[::-1], y[::-1], color=COLOR_SERIE, height=0.6)  # el mayor queda arriba
        ax.xaxis.set_major_formatter(FuncFormatter(_formato_numero))
        ax.grid(axis="x", color=COLOR_GRILLA)
    else:  # lineas
        ax.plot(x, y, color=COLOR_SERIE, linewidth=2, marker="o", markersize=5)
        ax.yaxis.set_major_formatter(FuncFormatter(_formato_numero))
        ax.grid(axis="y", color=COLOR_GRILLA)
        if len(x) > 8:
            plt.setp(ax.get_xticklabels(), rotation=45, ha="right")

    ax.set_title(titulo, color=COLOR_TEXTO, fontsize=14, loc="left", pad=12)
    ax.tick_params(colors=COLOR_SECUNDARIO)
    ax.set_axisbelow(True)
    for borde in ("top", "right", "left"):
        ax.spines[borde].set_visible(False)
    ax.spines["bottom"].set_color(COLOR_GRILLA)

    ruta = _ruta_salida(nombre_archivo, "png")
    fig.tight_layout()
    fig.savefig(ruta, dpi=150)
    plt.close(fig)
    return f"Gráfico guardado en {ruta}"


@tool
def guardar_archivo(
    datos: str,
    nombre_archivo: str,
    formato: Literal["csv", "excel"],
) -> str:
    """Guarda resultados de una consulta en un archivo CSV o Excel.

    Úsala cuando el usuario quiera conservar, exportar o descargar los resultados.

    Args:
        datos: filas del resultado como texto JSON (lista de objetos), por ejemplo
            '[{"vendedor": "Ana", "total_ventas": 1500000}]'.
        nombre_archivo: nombre corto sin extensión, por ejemplo "ventas_por_vendedor".
        formato: "csv" o "excel". Si el usuario no lo indica, usa "csv".

    Returns:
        Ruta del archivo generado.
    """
    try:
        df = _a_dataframe(datos)
    except (json.JSONDecodeError, ValueError):
        return "Error: 'datos' debe ser un JSON válido con una lista de filas."
    if df.empty:
        return "Error: no hay datos para guardar."

    if formato == "excel":
        ruta = _ruta_salida(nombre_archivo, "xlsx")
        df.to_excel(ruta, index=False)
    else:
        ruta = _ruta_salida(nombre_archivo, "csv")
        df.to_csv(ruta, index=False, encoding="utf-8-sig")  # utf-8-sig: Excel muestra bien las tildes
    return f"Archivo guardado en {ruta} ({len(df)} filas)"


HERRAMIENTAS = [generar_grafico, guardar_archivo]