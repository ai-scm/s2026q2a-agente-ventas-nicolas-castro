"""
Agente de análisis de ventas.

Une tres piezas:
  1. Un LLM (Google Gemini, plan gratuito) que interpreta la pregunta y decide qué hacer.
  2. Un servidor MCP preexistente (mcp-alchemy) que da acceso SQL a data/ventas.db.
  3. Las herramientas propias de src/herramientas.py (gráficos y archivos).

El agente se construye con create_agent de LangChain (que corre sobre
LangGraph) y guarda la memoria de la conversación con un checkpointer, lo
que permite iterar sobre resultados anteriores ("ahora solo en Bogotá",
"guárdalo en Excel").
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver

from src.herramientas import HERRAMIENTAS

load_dotenv()

RUTA_DB = Path(__file__).resolve().parent.parent / "data" / "ventas.db"
MODELO = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

# Conexión al servidor MCP. "mode=ro" abre la base en solo lectura:
# el agente puede consultar pero nunca modificar los datos.
CONFIG_MCP = {
    "sql": {
        "transport": "stdio",
        "command": "uvx",
        "args": ["mcp-alchemy"],
        "env": {**os.environ, "DB_URL": f"sqlite:///file:{RUTA_DB}?mode=ro&uri=true"},
    }
}

PROMPT_SISTEMA = """Eres un analista de ventas. Respondes en español preguntas sobre la tabla `ventas` de una base SQLite.

## Esquema
ventas(id, vendedor, sede, producto, cantidad, precio, fecha)
- precio: precio unitario en pesos colombianos (COP).
- fecha: texto con formato YYYY-MM-DD (usa strftime para agrupar por mes o año).
- Monto vendido = cantidad * precio.
- "Productos más vendidos" se mide en unidades: SUM(cantidad).
- "Ventas" de un vendedor o sede se mide en dinero: SUM(cantidad * precio), salvo que pidan unidades.

## Valores existentes (escríbelos EXACTAMENTE así en el SQL, con tildes)
{valores}

## Cómo trabajar
1. Traduce la pregunta a SQL y ejecútala con la herramienta `execute_query`. Solo consultas SELECT.
   Si la consulta da error, corrígela y vuelve a intentarlo.
2. Decide el formato de la respuesta según la INTENCIÓN del usuario, aunque no use palabras exactas:
   - Quiere ver los datos o un listado -> muéstralos como tabla de texto.
   - Pregunta por un dato puntual (quién, cuánto, cuál) -> responde con una frase.
   - Quiere verlo de forma visual, comparar visualmente o ver una tendencia -> usa `generar_grafico`.
   - Quiere conservar, exportar, descargar o guardar los resultados -> usa `guardar_archivo`.
   Puedes combinar formatos (por ejemplo, tabla + gráfico).
3. Al usar `generar_grafico` o `guardar_archivo`, pásales TODAS las filas obtenidas en la consulta,
   con los mismos nombres de columna, como texto JSON (lista de objetos).
4. El usuario puede referirse a resultados anteriores ("eso", "ahora en Bogotá", "ponlo en Excel").
   Usa el historial de la conversación para entender a qué se refiere.

## Estilo
- Respuestas breves y claras. Montos en COP con separador de miles (ej: $1.250.000).
- Nunca inventes datos: todo sale de las consultas.
- Si generaste un archivo o gráfico, indica la ruta donde quedó.
"""


def _texto(resultado) -> str:
    """Extrae el texto de la respuesta de una herramienta MCP."""
    if isinstance(resultado, str):
        return resultado
    return "\n".join(bloque.get("text", "") for bloque in resultado if isinstance(bloque, dict))


async def _valores_existentes(ejecutar_consulta) -> str:
    """Consulta (vía MCP) los valores reales de sedes, productos, vendedores y fechas."""
    resultado = await ejecutar_consulta.ainvoke({
        "query": """
            SELECT
                (SELECT GROUP_CONCAT(DISTINCT sede) FROM ventas)     AS sedes,
                (SELECT GROUP_CONCAT(DISTINCT producto) FROM ventas) AS productos,
                (SELECT GROUP_CONCAT(DISTINCT vendedor) FROM ventas) AS vendedores,
                MIN(fecha) AS fecha_minima,
                MAX(fecha) AS fecha_maxima
            FROM ventas
        """
    })
    # La respuesta viene como "1. row\nsedes: ...\n...\nResult: 1 rows": nos quedamos con las líneas de datos
    lineas = _texto(resultado).strip().splitlines()
    return "\n".join(f"- {linea}" for linea in lineas if ":" in linea and not linea.startswith("Result"))


@asynccontextmanager
async def crear_agente():
    """Abre la conexión con el servidor MCP y entrega el agente listo para usar.

    Uso:
        async with crear_agente() as agente:
            respuesta, consultas = await preguntar(agente, "...")
    """
    cliente = MultiServerMCPClient(CONFIG_MCP)
    async with cliente.session("sql") as sesion:
        herramientas_sql = await load_mcp_tools(sesion)
        ejecutar_consulta = next(h for h in herramientas_sql if h.name == "execute_query")

        prompt = PROMPT_SISTEMA.format(valores=await _valores_existentes(ejecutar_consulta))
        modelo = ChatGoogleGenerativeAI(model=MODELO)  # lee la key de GOOGLE_API_KEY

        yield create_agent(
            model=modelo,
            tools=herramientas_sql + HERRAMIENTAS,
            system_prompt=prompt,
            checkpointer=InMemorySaver(),  # memoria de la conversación
        )


async def preguntar(agente, pregunta: str, conversacion: str = "consola") -> tuple[str, list[str]]:
    """Envía una pregunta al agente.

    Args:
        agente: el agente creado con crear_agente().
        pregunta: texto del usuario en lenguaje natural.
        conversacion: identificador de la conversación; misma conversación = misma memoria.

    Returns:
        (respuesta final del agente, lista de consultas SQL que ejecutó en este turno)
    """
    config = {"configurable": {"thread_id": conversacion}}
    estado = await agente.ainvoke({"messages": [HumanMessage(pregunta)]}, config)
    mensajes = estado["messages"]

    # Mensajes de este turno: desde la última pregunta del usuario en adelante
    inicio = max(i for i, m in enumerate(mensajes) if isinstance(m, HumanMessage))
    consultas = [
        llamada["args"].get("query", "").strip()
        for m in mensajes[inicio:]
        if isinstance(m, AIMessage)
        for llamada in m.tool_calls
        if llamada["name"] == "execute_query"
    ]
    return mensajes[-1].text, consultas