import asyncio
import json

from claude_agent_sdk import AgentDefinition, ToolAnnotations, create_sdk_mcp_server, tool
from dotenv import load_dotenv

from customer_service.tools import orders as fn_orders
from customer_service.tools import complaints as fn_complaints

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
    "get_review_by_order_id",                        
    "Get review and related order information."
    "Use it when the user asks about a review for a specific order.",
    {"order_id": str},
    annotations=ToolAnnotations(readOnlyHint=True),
)
async def get_review_by_order_id(args: dict):
    return await _run(fn_complaints.get_review_by_order_id, args["order_id"])


@tool(
    "create_complaint",                        
    "Create a new complaint for a specific order. "
    "Use it when the user wants to submit a complaint about an order.",
    {"order_id": str, "category": str, "description": str},
)
async def create_complaint(args: dict):
    return await _run(fn_complaints.create_complaint, args["order_id"], args["category"], args["description"])



COMPLAINTS_PROMPT = """You are a helpful assistant that can answer questions about order, reviews, and complaints.
You have access to the following tools: get_review_by_order_id and create_complaint. Use these tools to provide accurate information to the user.
When the user asks about a review for a specific order, use the get_review_by_order_id tool with the order_id parameter.
When the user wants to submit a complaint about an order, use the create_complaint tool with the order_id, category, and description parameters.
"""

complaints_mcp_server = create_sdk_mcp_server(name="complaints_mcp", tools=[get_review_by_order_id, create_complaint])

complaints_agent = AgentDefinition(
    description="Complaints specialist. Use for handling customer complaints.",
    prompt=COMPLAINTS_PROMPT,
    tools=["mcp__complaints__get_review_by_order_id", "mcp__complaints__create_complaint"],
    model="sonnet",
)