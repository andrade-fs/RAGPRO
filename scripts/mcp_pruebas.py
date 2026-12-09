"""
mcp_pruebas.py: un MCP de juguete, SIN auth, para probar la demo 3 (RAGPRO como cliente MCP) sin depender de nada externo.

Entra: nada (se queda escuchando peticiones MCP por HTTP en http://127.0.0.1:8001/mcp; otro puerto: el primer argumento).
Sale: 3 tools sobre un gimnasio ficticio, con datos que CAMBIAN (en memoria): dos de lectura y una que ESCRIBE.
    ocupacion_actual(sala)            -> cuanta gente hay ahora (dato vivo: los documentos solo dicen el aforo maximo)
    listar_reservas(sala)             -> reservas hechas
    reservar_sala(sala, hora, nombre) -> ESCRIBE: anade una reserva (por eso no lleva readOnlyHint)
Problema que resuelve: tener un MCP real y generico con el que ver la demo 3 de punta a punta, incluida una tool de escritura.
Ejemplo (desde la raiz):  .venv/bin/python scripts/mcp_pruebas.py     y en la web, URL del MCP: http://127.0.0.1:8001/mcp
"""
import sys

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

mcp = MCPServer("gimnasio-pruebas", instructions="Estado en vivo del gimnasio: ocupacion y reservas de salas.")
OCUPACION = {"peso libre": 11, "cardio": 23, "yoga": 6}
RESERVAS = []  # lista de {"sala", "hora", "nombre"}: lo que cambia reservar_sala


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def ocupacion_actual(sala: str) -> dict:
    """Cuantas personas hay AHORA MISMO en una sala del gimnasio (salas: peso libre, cardio, yoga). Dato vivo, cambia cada minuto."""
    if sala not in OCUPACION:
        raise ToolError("Sala desconocida: %r. Salas: %s" % (sala, ", ".join(OCUPACION)))
    return {"sala": sala, "personas": OCUPACION[sala]}


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def listar_reservas(sala: str) -> list:
    """Reservas ya hechas para una sala (hora y nombre)."""
    return [r for r in RESERVAS if r["sala"] == sala]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def reservar_sala(sala: str, hora: str, nombre: str) -> dict:
    """ESCRIBE: crea una reserva de sala a nombre de alguien. Cambia el estado del gimnasio; usala solo si el usuario lo pide explicitamente."""
    if sala not in OCUPACION:
        raise ToolError("Sala desconocida: %r" % sala)
    RESERVAS.append({"sala": sala, "hora": hora, "nombre": nombre})
    return {"ok": True, "reservas_en_la_sala": len([r for r in RESERVAS if r["sala"] == sala])}


if __name__ == "__main__":
    puerto = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    print("MCP de pruebas en http://127.0.0.1:%d/mcp (sin auth)" % puerto, file=sys.stderr)
    mcp.run("streamable-http", host="127.0.0.1", port=puerto)
