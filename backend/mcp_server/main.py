"""Internal MCP tool server. The tools, the `mcp` library and user-context JWT checks arrive in M4
(ARCHITECTURE section 4, PRD F13). F1: a Starlette app with /health, so Compose can start and check it.
"""

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


app = Starlette(routes=[Route("/health", health)])
