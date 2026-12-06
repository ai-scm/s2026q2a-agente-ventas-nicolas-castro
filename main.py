"""
Punto de entrada: interfaz de consola del agente de ventas.

Uso:
    uv run main.py
"""

import asyncio

from src.agente import crear_agente, preguntar


async def main() -> None:
    print("Iniciando agente...")
    async with crear_agente() as agente:
        print("\nAgente de ventas listo. Escribe 'salir' para terminar.\n")

        while True:
            try:
                pregunta = input("> ").strip()
            except (EOFError, KeyboardInterrupt):  # Ctrl+D / Ctrl+C
                break
            if not pregunta:
                continue
            if pregunta.lower() in ("salir", "exit", "quit"):
                break

            try:
                respuesta, consultas = await preguntar(agente, pregunta)
            except Exception as error:
                print(f"\nError: {error}\n")
                continue

            for sql in consultas:
                print(f"\n[SQL] {sql}")
            print(f"\n{respuesta}\n")

    print("\nHasta luego.")


if __name__ == "__main__":
    asyncio.run(main())