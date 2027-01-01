"""The Desktop panel's door to the plugin.

The panel has no chat session, and the gateway runs a slash command only inside one, so the panel
calls the same /peak handler through this route (``ctx.rest('/command')``).
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from hermes_cli.plugins import get_plugin_command_handler

router = APIRouter()


class Command(BaseModel):
    arg: str = ""


@router.post("/command")
def command(body: Command) -> dict:
    handler = get_plugin_command_handler("peak")
    if handler is None:
        raise HTTPException(status_code=503, detail="peak-switch is not loaded")
    return {"output": str(handler(body.arg) or "")}
