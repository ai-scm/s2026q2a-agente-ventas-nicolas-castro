"""
Genera la base de datos de ejemplo `ventas.db` (SQLite) con datos inventados.

Tabla: ventas(id, vendedor, sede, producto, cantidad, precio, fecha)

- Usa una semilla fija, así que siempre produce exactamente los mismos datos.
- Cada vendedor pertenece a una sola sede.
- Cada producto tiene un precio base estable (con una pequeña variación).
- Las sedes y los vendedores tienen pesos distintos para que los rankings
  muestren diferencias reales.

Uso:
    uv run data/generar_datos.py
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SEMILLA = 42
NUM_VENTAS = 3000
FECHA_INICIO = date(2025, 1, 1)
FECHA_FIN = date(2026, 11, 30)
RUTA_DB = Path(__file__).parent / "ventas.db"

# Sede -> (peso de ventas, vendedores de esa sede)
SEDES = {
    "Bogotá": (0.35, ["Laura Gómez", "Andrés Rojas", "Camila Torres", "Felipe Castro"]),
    "Medellín": (0.30, ["Juliana Restrepo", "Santiago Uribe", "Valentina Arango"]),
    "Cali": (0.20, ["Carlos Mejía", "Daniela Ocampo", "Mateo Herrera"]),
    "Barranquilla": (0.15, ["Sofía Pérez", "Diego Barrios"]),
}

# Producto -> (precio base en COP, popularidad)
PRODUCTOS = {
    "Portátil": (3_200_000, 0.6),
    "Monitor": (850_000, 1.0),
    "Teclado": (180_000, 1.6),
    "Mouse": (90_000, 2.0),
    "Audífonos": (250_000, 1.4),
    "Impresora": (1_100_000, 0.5),
    "Tablet": (1_600_000, 0.7),
    "Celular": (2_100_000, 0.9),
    "Disco SSD": (320_000, 1.2),
    "Cámara web": (210_000, 0.8),
}


def crear_tabla(conexion: sqlite3.Connection) -> None:
    conexion.execute("DROP TABLE IF EXISTS ventas")
    conexion.execute(
        """
        CREATE TABLE ventas (
            id        INTEGER PRIMARY KEY,
            vendedor  TEXT    NOT NULL,
            sede      TEXT    NOT NULL,
            producto  TEXT    NOT NULL,
            cantidad  INTEGER NOT NULL,
            precio    REAL    NOT NULL,  -- precio unitario en COP
            fecha     TEXT    NOT NULL   -- formato YYYY-MM-DD
        )
        """
    )


def generar_ventas(n: int) -> list[tuple]:
    rng = random.Random(SEMILLA)

    sedes = list(SEDES)
    pesos_sede = [SEDES[s][0] for s in sedes]
    productos = list(PRODUCTOS)
    pesos_producto = [PRODUCTOS[p][1] for p in productos]
    # Rendimiento fijo por vendedor (unos venden más que otros)
    rendimiento = {v: rng.uniform(0.5, 1.5) for _, vs in SEDES.values() for v in vs}
    dias_totales = (FECHA_FIN - FECHA_INICIO).days

    ventas = []
    for i in range(1, n + 1):
        sede = rng.choices(sedes, weights=pesos_sede)[0]
        vendedores = SEDES[sede][1]
        vendedor = rng.choices(vendedores, weights=[rendimiento[v] for v in vendedores])[0]
        producto = rng.choices(productos, weights=pesos_producto)[0]

        precio_base = PRODUCTOS[producto][0]
        precio = round(precio_base * rng.uniform(0.95, 1.05), -2)  # ±5 %, redondeado a centenas

        # Los productos baratos se venden en más cantidad por transacción
        cantidad = rng.randint(1, 3) if precio_base > 1_000_000 else rng.randint(1, 8)
        fecha = FECHA_INICIO + timedelta(days=rng.randint(0, dias_totales))

        ventas.append((i, vendedor, sede, producto, cantidad, precio, fecha.isoformat()))
    return ventas


def main() -> None:
    with sqlite3.connect(RUTA_DB) as conexion:
        crear_tabla(conexion)
        conexion.executemany(
            "INSERT INTO ventas VALUES (?, ?, ?, ?, ?, ?, ?)",
            generar_ventas(NUM_VENTAS),
        )
    print(f"Base de datos creada en {RUTA_DB} con {NUM_VENTAS} ventas.")


if __name__ == "__main__":
    main()