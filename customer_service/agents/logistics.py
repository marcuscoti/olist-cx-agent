import asyncio
import json

from claude_agent_sdk import AgentDefinition, ToolAnnotations, create_sdk_mcp_server, tool
from dotenv import load_dotenv

from customer_service.tools import orders as fn

load_dotenv()


async def _run(func, *args) -> dict:
    """Call a blocking function and wrap its result in the format the SDK expects."""
    try:
        result = await asyncio.to_thread(func, *args)
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}
    except Exception as exc:
        # The agent learns that the lookup failed, without internal details.
        print(f"[tool error] {type(exc).__name__}: {exc}")
        message = {"ok": False, "error": "lookup_failed", "message": "The lookup failed due to an internal error"}
        return {"content": [{"type": "text", "text": json.dumps(message)}], "is_error": True}


@tool(
    "get_order",                        
    "Get information about a specific order. "
    "Use it when the user asks about an order.",
    {"order_id": str},
    annotations=ToolAnnotations(readOnlyHint=True),
)
async def get_order(args: dict):
    return await _run(fn.get_order, args["order_id"])


@tool(
    "track_delivery",
    "Track the delivery status of a specific order. "
    "Use it when the user asks about the delivery status.",
    {"order_id": str},
    annotations=ToolAnnotations(readOnlyHint=True),
)
async def track_delivery(args: dict):
    return await _run(fn.track_delivery, args["order_id"])


LOGISTICS_PROMPT = """You are a helpful assistant that can answer questions about order information and delivery status.
You have access to the following tools: get_order and track_delivery. Use these tools to provide accurate information to the user.
When the user asks about an order, use the get_order tool with the order_id parameter.
When the user asks about the delivery status, use the track_delivery tool with the order_id parameter.
"""

logistics_mcp_server = create_sdk_mcp_server(name="logistics_mcp", tools=[get_order, track_delivery])

logistics_agent = AgentDefinition(
    description="Logistics specialist. Use for order and delivery status questions.",  # lido pelo orquestrador
    prompt=LOGISTICS_PROMPT,                                                         # lido pelo especialista
    tools=["mcp__logistics__get_order", "mcp__logistics__track_delivery"],
    model="sonnet",
)