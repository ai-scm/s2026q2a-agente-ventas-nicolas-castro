# Agente de análisis de ventas

Agente que responde preguntas en lenguaje natural sobre una base de datos de ventas. Traduce cada pregunta a SQL, la ejecuta y entrega el resultado como texto, tabla, gráfico o archivo (CSV/Excel), según lo que pida el usuario.

```
Agente-Ventas/
├── main.py                # Interfaz de consola
├── src/
│   ├── agente.py          # Agente: LLM + servidor MCP + memoria
│   └── herramientas.py    # Tools propias: gráficos y archivos
├── data/
│   └── generar_datos.py   # Crea la base de datos de ejemplo
└── resultados/            # Gráficos y archivos generados
```

---

## 1. Instalación

El proyecto usa [uv](https://docs.astral.sh/uv/) para manejar Python y las dependencias.

**Requisitos:** Python 3.12 o superior y `uv` instalado.

```bash
uv sync
```

Este comando crea el entorno virtual (`.venv/`) e instala las versiones exactas definidas en `uv.lock`.

Dependencias principales:

| Paquete | Uso |
|---|---|
| `langchain`, `langgraph` | Framework del agente |
| `langchain-google-genai` | Conexión con Gemini |
| `langchain-mcp-adapters` | Conexión con el servidor MCP |
| `pandas`, `matplotlib`, `openpyxl` | Gráficos y archivos CSV/Excel |
| `python-dotenv` | Lectura de variables de entorno |

---

## 2. Datos

Los datos son inventados y se generan con `data/generar_datos.py`. El script crea una base SQLite (`data/ventas.db`) con 3.000 ventas:

- 4 sedes: Bogotá, Medellín, Cali y Barranquilla.
- 12 vendedores, cada uno asignado a una sola sede.
- 10 productos de tecnología, cada uno con un precio base.
- Fechas entre enero de 2025 y noviembre de 2026.

Usa una semilla fija, así que siempre genera exactamente los mismos datos.

**Esquema de la tabla `ventas`:**

| Columna | Tipo | Descripción |
|---|---|---|
| `id` | INTEGER | Identificador de la venta |
| `vendedor` | TEXT | Nombre del vendedor |
| `sede` | TEXT | Ciudad de la venta |
| `producto` | TEXT | Producto vendido |
| `cantidad` | INTEGER | Unidades vendidas |
| `precio` | REAL | Precio unitario en COP |
| `fecha` | TEXT | Fecha en formato `YYYY-MM-DD` |

**Generar la base de datos:**

```bash
uv run data/generar_datos.py
```

---

## 3. Agente

El agente está en `src/agente.py` y se construye con `create_agent` de LangChain, que corre sobre LangGraph. Combina tres piezas:

1. **LLM: Google Gemini vía API.** Interpreta la pregunta, escribe el SQL y decide qué herramientas usar y en qué orden. Se usa el plan gratuito de Google AI Studio; el modelo por defecto es `gemini-3.6-flash`.
2. **Servidor MCP para SQL: [`mcp-alchemy`](https://github.com/runekaagaard/mcp-alchemy).** Es un servidor MCP ya existente que da acceso a la base de datos. El agente lo lanza automáticamente con `uvx` y se comunica con él por stdio. Expone herramientas como `execute_query` (ejecutar SQL) y `schema_definitions` (ver el esquema). La base se abre en **solo lectura**, así que el agente no puede modificar los datos.
3. **Memoria:** guarda el historial de la conversación, lo que permite hacer preguntas de seguimiento ("ahora en Excel", "compáralo con Bogotá").

**Prompt base.** El prompt del sistema le indica al modelo:

- El esquema de la tabla y las reglas de negocio. Por ejemplo, "productos más vendidos" se mide en unidades y "ventas" de un vendedor se mide en dinero.
- Los valores reales de sedes, productos, vendedores y fechas. Se consultan por MCP al arrancar, para que el modelo los escriba exactamente igual (por ejemplo, `Medellín` con tilde).
- Que elija el formato de respuesta según la **intención** del usuario y no por palabras clave: texto para un dato puntual, tabla para un listado, gráfico para algo visual y archivo para guardar o exportar.
- Que corrija y reintente el SQL si da error, y que nunca invente datos.

---

## 4. Herramientas

Además de las herramientas SQL del servidor MCP, el agente tiene dos herramientas propias en `src/herramientas.py`. Ambas guardan su resultado en la carpeta `resultados/`.

| Herramienta | Qué hace |
|---|---|
| `generar_grafico` | Genera un gráfico PNG de barras, barras horizontales o líneas a partir de los resultados de una consulta. |
| `guardar_archivo` | Guarda los resultados de una consulta en un archivo CSV o Excel. |

Las **tablas** no necesitan herramienta: el agente las muestra directamente en la consola como parte de su respuesta.

El modelo decide cuándo usar cada herramienta leyendo su descripción (docstring), no mediante palabras predefinidas.

---

## 5. Ejecución

**1. Clonar el repositorio e instalar dependencias:**

```bash
git clone <url-del-repositorio>
cd Agente-Ventas
uv sync
```

**2. Configurar la API key de Gemini.** Créenla gratis en [aistudio.google.com](https://aistudio.google.com), en **Get API key**. Luego copien `.env.example` como `.env` y completen la key:

```bash
cp .env.example .env
```

```
GOOGLE_API_KEY=su-api-key
GEMINI_MODEL=gemini-3.6-flash
```

**3. Generar la base de datos:**

```bash
uv run data/generar_datos.py
```

**4. Ejecutar el agente:**

```bash
uv run main.py
```

Escriban `salir` para terminar.

**Ejemplo de uso:**

```
> Quisiera conocer los 5 productos más vendidos de Medellín, en una tabla, con sus precios

[SQL] SELECT producto, SUM(cantidad) AS unidades_vendidas, ROUND(AVG(precio)) AS precio_promedio, ...

| Producto  | Unidades Vendidas | Precio Promedio | Total Ventas |
| Mouse     | 665               | $89.659         | $59.715.400  |
| Audífonos | 584               | $250.521        | $146.379.000 |
...

> Sí, un Excel para poder verlo bien

He generado el archivo Excel con el top 5 de productos más vendidos en Medellín:
resultados/top5_productos_medellin.xlsx

> Genera una gráfica comparativa de los Mouse vendidos en Bogotá vs Medellín vs otra ciudad

[SQL] SELECT sede, SUM(cantidad) AS unidades_vendidas, ... WHERE producto = :producto GROUP BY sede ...

El gráfico comparativo ha sido guardado en:
resultados/comparativa_mouse_por_sede.png
```

> **Nota:** el plan gratuito de Gemini tiene límites de peticiones por minuto y por día. Si aparece un error `429 RESOURCE_EXHAUSTED`, esperen un momento antes de volver a preguntar.