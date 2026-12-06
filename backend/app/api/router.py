from fastapi import APIRouter

from app.api.endpoints import (
    artifacts,
    browser,
    browser_extension,
    dashboard,
    export,
    live_agent,
    mcp_command,
    memory,
    notifications,
    permissions,
    planner,
)

api_router = APIRouter()

api_router.include_router(planner.router, prefix="/planner", tags=["planner"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(
    permissions.router, prefix="/permissions", tags=["permissions"]
)
api_router.include_router(
    notifications.router, prefix="/notifications", tags=["notifications"]
)
api_router.include_router(browser.router, prefix="/browser", tags=["browser"])
api_router.include_router(
    browser_extension.router, prefix="/browser-extension", tags=["browser-extension"]
)
api_router.include_router(
    mcp_command.router, prefix="/mcp/commands", tags=["mcp-commands"]
)
api_router.include_router(export.router, prefix="/export", tags=["export"])
api_router.include_router(artifacts.router, prefix="/artifacts", tags=["artifacts"])
api_router.include_router(live_agent.router, prefix="/live-agent", tags=["live-agent"])
api_router.include_router(memory.router, prefix="/memory", tags=["memory"])
