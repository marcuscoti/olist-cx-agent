"""
Visualization utilities for Claude Agent SDK conversations.

This module is the PUBLIC API for all display functions in notebooks:
- Real-time activity tracking (print_activity)
- Conversation timelines (visualize_conversation)
- Final result display (print_final_result)
- Styled HTML card display (display_agent_response)

Example usage::

    from utils.agent_visualizer import (
        print_activity,
        reset_activity_context,
        visualize_conversation,
        display_agent_response,
    )

    # Track activity during agent execution
    reset_activity_context()
    messages = []
    async for msg in agent.receive_response():
        print_activity(msg)
        messages.append(msg)

    # Display results (auto-detects Jupyter vs terminal)
    visualize_conversation(messages)
    display_agent_response(messages)
"""

from typing import Any

from utils.html_renderer import (
    _final_assistant_text,
    display_agent_response,
    visualize_conversation_html,
)

__all__ = [
    "display_agent_response",
    "print_activity",
    "print_final_result",
    "reset_activity_context",
    "visualize_conversation",
]


def _is_jupyter() -> bool:
    """
    Detect if running in a Jupyter notebook environment.

    Returns True for Jupyter notebook/lab, False for terminal/scripts.
    """
    try:
        from IPython import get_ipython

        shell = get_ipython()
        if shell is None:
            return False
        return bool(shell.__class__.__name__ == "ZMQInteractiveShell")
    except ImportError:
        return False
    except Exception:
        return False


# Box-drawing configuration constants
BOX_WIDTH = 58  # Width for main conversation boxes
SUBAGENT_WIDTH = 54  # Width for subagent delegation blocks (slightly narrower for visual hierarchy)

# Box-drawing characters for clean visual formatting
BOX_TOP = "╭" + "─" * BOX_WIDTH + "╮"
BOX_BOTTOM = "╰" + "─" * BOX_WIDTH + "╯"
BOX_DIVIDER = "├" + "─" * BOX_WIDTH + "┤"
BOX_SIDE = "│"
SUBAGENT_TOP = "┌" + "─" * SUBAGENT_WIDTH + "┐"
SUBAGENT_BOTTOM = "└" + "─" * SUBAGENT_WIDTH + "┘"
SUBAGENT_SIDE = "│"


def extract_model_from_messages(messages: list[Any]) -> str | None:
    """
    Extract the model identifier from a list of messages.

    Looks for model information in SystemMessage or ResultMessage.

    Args:
        messages: List of conversation messages

    Returns:
        Model identifier string or None if not found
    """
    for msg in messages:
        msg_type = msg.__class__.__name__

        # Check SystemMessage for model info
        if msg_type == "SystemMessage":
            if hasattr(msg, "data") and isinstance(msg.data, dict):
                if "model" in msg.data:
                    return str(msg.data["model"])

        # Check ResultMessage for model info
        if msg_type == "ResultMessage":
            if hasattr(msg, "model"):
                return str(msg.model)

    return None


# Subagents started so far: id of the "Agent" tool call -> subagent name.
# Messages carry that id in parent_tool_use_id, so attribution does not depend on order.
_subagents: dict[str, str] = {}


def _subagent_name(tool_input: dict | None) -> str:
    return (tool_input or {}).get("subagent_type") or "unknown"


def _message_owner(msg: Any, subagents: dict[str, str]) -> str | None:
    """Return the name of the subagent that produced a message, or None for the main agent."""
    parent_id = getattr(msg, "parent_tool_use_id", None)
    return subagents.get(parent_id, "unknown") if parent_id else None


def _tool_results(msg: Any) -> list[Any]:
    """Return the tool result blocks of a user message."""
    content = getattr(msg, "content", None)
    return [b for b in content if hasattr(b, "tool_use_id")] if isinstance(content, list) else []


def _is_background_launch(msg: Any) -> bool:
    """A background subagent returns a result right away, before doing its work."""
    result = getattr(msg, "tool_use_result", None)
    return isinstance(result, dict) and result.get("status") == "async_launched"


def print_activity(msg: Any) -> None:
    """
    Print activity with enhanced subagent visibility.

    Shows:
    - Main agent tool usage with 🤖
    - Subagent invocations with 🚀 and subagent name
    - Subagent tool usage with indented 📎

    Example::

        async for msg in agent.receive_response():
            print_activity(msg)  # Prints: 🤖 Using: WebSearch()
            messages.append(msg)

    Args:
        msg: A message object from the Claude Agent SDK response stream
    """
    owner = _message_owner(msg, _subagents)
    indent = "   " if owner else ""
    prefix = f"{indent}📎 [{owner}]" if owner else "🤖"

    if "Assistant" in msg.__class__.__name__:
        blocks = getattr(msg, "content", None) or []
        tools = [block for block in blocks if hasattr(block, "name")]

        if len(tools) < len(blocks) or not blocks:
            print(f"{prefix} Thinking...")

        for block in tools:
            if block.name in ("Agent", "Task"):  # subagent tool ("Task" before SDK 0.2)
                tool_input = getattr(block, "input", None) or {}
                name = _subagent_name(tool_input)
                _subagents[block.id] = name
                print(f"{indent}🚀 Delegating to subagent: {name}")
                if tool_input.get("description"):
                    print(f"{indent}   └─ Task: {tool_input['description']}")
            else:
                print(f"{prefix} Using: {block.name}()")

    elif "User" in msg.__class__.__name__:
        for result in _tool_results(msg):
            name = _subagents.get(result.tool_use_id)
            if name is None:
                print(f"{indent}✓ Tool completed")
            elif _is_background_launch(msg):
                print(f"{indent}⏳ Subagent [{name}] running in background")
            else:
                print(f"{indent}✅ Subagent [{name}] completed")


def reset_activity_context() -> None:
    """
    Reset the subagent tracking context.

    Call before starting a new query to ensure clean state for subagent tracking.

    Example::

        # Before each new query
        reset_activity_context()
        await agent.query("New research question")
        async for msg in agent.receive_response():
            print_activity(msg)
    """
    _subagents.clear()


def print_final_result(messages: list[Any], model: str | None = None) -> None:
    """
    Print the final agent result and cost information.

    Args:
        messages: List of conversation messages
        model: Optional model identifier for cost calculation.
               If not provided, will attempt to extract from messages.
    """
    if not messages:
        return

    # Get the result message (last message)
    result_msg = messages[-1]

    # Try to extract model from messages if not provided
    if model is None:
        model = extract_model_from_messages(messages)

    final_text = _final_assistant_text(messages)
    if final_text:
        print(f"\n📝 Final Result:\n{final_text}")

    # Print cost (use reported cost from SDK - it's authoritative)
    # Note: total_cost_usd is model-aware and calculated by the API
    reported_cost = getattr(result_msg, "total_cost_usd", None)
    num_turns = getattr(result_msg, "num_turns", 1)

    if reported_cost is not None:
        print(f"\n📊 Cost: ${reported_cost:.2f}")
        if num_turns and num_turns > 1:
            avg_cost = reported_cost / num_turns
            print(f"   ({num_turns} turns, avg ${avg_cost:.4f}/turn)")

    # Show model info
    if model:
        print(f"   Model: {model}")

    # Print duration if available
    if hasattr(result_msg, "duration_ms"):
        print(f"⏱️  Duration: {result_msg.duration_ms / 1000:.2f}s")


def _format_tool_info(tool_name: str, tool_input: dict) -> str:
    """Format tool information with relevant parameters."""
    info_parts = [tool_name]

    if tool_input:
        if tool_name == "WebSearch" and "query" in tool_input:
            info_parts.append(f'→ "{tool_input["query"]}"')
        elif tool_name == "Bash" and "command" in tool_input:
            cmd = tool_input["command"]
            info_parts.append(f"→ {cmd}")
        elif tool_name == "Read" and "file_path" in tool_input:
            path = tool_input["file_path"]
            # Show just filename for readability
            filename = path.split("/")[-1] if "/" in path else path
            info_parts.append(f"→ {filename}")
        elif tool_name == "Write" and "file_path" in tool_input:
            path = tool_input["file_path"]
            filename = path.split("/")[-1] if "/" in path else path
            info_parts.append(f"→ {filename}")

    return " ".join(info_parts)


def _format_subagent_completion_line(subagent_name: str | None) -> str:
    """
    Format a subagent completion line with safe handling of None and long names.

    Args:
        subagent_name: Name of the subagent (may be None)

    Returns:
        Formatted completion line string
    """
    name = (subagent_name or "unknown").upper()
    # Calculate padding, ensuring it's never negative
    padding = max(0, 30 - len(name))
    return f"   {SUBAGENT_SIDE}  ✅ SUBAGENT [{name}] COMPLETE" + " " * padding + SUBAGENT_SIDE


def visualize_conversation(messages: list[Any]) -> None:
    """
    Create a clean, professional visualization of the agent conversation.

    Auto-detects environment:
    - Jupyter notebooks: Renders styled HTML timeline with color-coded message blocks
    - Terminal/scripts: Falls back to box-drawing character visualization

    Features (both modes):
    - Grouped tool calls
    - Clear subagent delegation sections
    - Model-aware cost breakdown

    Example::

        messages = []
        async for msg in agent.receive_response():
            messages.append(msg)

        # Renders HTML in Jupyter, box-drawing in terminal
        visualize_conversation(messages)

    Args:
        messages: List of message objects from the agent response
    """
    # Auto-detect: use HTML in Jupyter, terminal fallback elsewhere
    if _is_jupyter():
        visualize_conversation_html(messages)
        return

    # Terminal fallback: box-drawing visualization
    # Extract model info for cost calculations
    model = extract_model_from_messages(messages)

    # Header
    print()
    print(BOX_TOP)
    print(f"{BOX_SIDE}  🤖 AGENT CONVERSATION TIMELINE" + " " * 25 + BOX_SIDE)
    print(BOX_BOTTOM)
    print()
    print(f"📝 Model: {model or 'unknown'}")

    # Track state
    subagents: dict[str, str] = {}  # "Agent" tool call id -> subagent name
    owner: str | None = None  # Subagent that produced the current message
    pending_tools: list[str] = []  # Collect consecutive tool calls

    def flush_pending_tools(indent: str = "") -> None:
        """Print accumulated tool calls in a compact format."""
        nonlocal pending_tools
        if pending_tools:
            if len(pending_tools) == 1:
                print(f"{indent}   🔧 {pending_tools[0]}")
            else:
                print(f"{indent}   🔧 Tools: {', '.join(pending_tools)}")
            pending_tools = []

    for msg in messages:
        msg_type = msg.__class__.__name__

        msg_owner = _message_owner(msg, subagents)
        if msg_owner != owner:
            flush_pending_tools("   " if owner else "")
            owner = msg_owner

        if msg_type == "SystemMessage":
            session_id = ""
            if hasattr(msg, "data") and "session_id" in msg.data:
                session_id = f" (Session: {msg.data['session_id'][:8]}...)"
            print(f"⚙️  System Initialized{session_id}")

        elif msg_type == "AssistantMessage":
            if not msg.content:
                continue

            for block in msg.content:
                if hasattr(block, "text"):
                    # Flush any pending tools before text
                    flush_pending_tools("   " if owner else "")

                    text = block.text

                    if owner:
                        print(f"\n   📎 [{owner}] Response:")
                        # Indent the text nicely
                        for line in text.split("\n"):
                            if line.strip():
                                print(f"      {line.strip()}")
                    else:
                        print("\n🤖 Assistant:")
                        # Indent the text nicely
                        for line in text.split("\n"):
                            if line.strip():
                                print(f"   {line.strip()}")

                elif hasattr(block, "name"):
                    tool_name = block.name
                    tool_input = block.input if hasattr(block, "input") else {}

                    if tool_name in ("Agent", "Task"):  # subagent tool ("Task" before SDK 0.2)
                        # Flush pending tools
                        flush_pending_tools("   " if owner else "")

                        # Subagent delegation - create clear visual block
                        subagent_type = _subagent_name(tool_input)
                        subagents[block.id] = subagent_type
                        description = tool_input.get("description", "") if tool_input else ""
                        prompt = tool_input.get("prompt", "") if tool_input else ""

                        print()
                        print(f"   {SUBAGENT_TOP}")
                        print(
                            f"   {SUBAGENT_SIDE}  🚀 DELEGATING TO: {subagent_type.upper():<36} {SUBAGENT_SIDE}"
                        )
                        if description:
                            print(f"   {SUBAGENT_SIDE}     📋 {description:<45} {SUBAGENT_SIDE}")
                        print(f"   {SUBAGENT_BOTTOM}")

                        if prompt:
                            print(f"   📝 Prompt: {prompt}")

                        print()

                    else:
                        # Regular tool - accumulate for grouped display
                        tool_info = _format_tool_info(tool_name, tool_input)
                        pending_tools.append(tool_info)

        elif msg_type == "UserMessage":
            flush_pending_tools("   " if owner else "")

            for result in _tool_results(msg):
                # Regular tool results don't need individual display
                name = subagents.get(result.tool_use_id)
                if name is None or _is_background_launch(msg):
                    continue

                print()
                print(f"   {SUBAGENT_TOP}")
                print(_format_subagent_completion_line(name))
                print(f"   {SUBAGENT_BOTTOM}")

                content = result.content or ""
                if isinstance(content, list):
                    content = "\n".join(part.get("text", "") for part in content)
                lines = [line.strip() for line in content.split("\n") if line.strip()]
                if lines:
                    print("   📊 Result:")
                    for line in lines:
                        print(f"      {line}")
                print()

        elif msg_type == "ResultMessage":
            # Flush any remaining pending tools
            flush_pending_tools("   " if owner else "")

            # Final stats
            print()
            print("─" * 60)
            stats_parts = []
            num_turns = getattr(msg, "num_turns", 1)
            if num_turns:
                stats_parts.append(f"Turns: {num_turns}")

            # Extract token usage (note: this is cumulative across all turns)
            input_tokens = 0
            output_tokens = 0
            if hasattr(msg, "usage") and msg.usage:
                input_tokens = msg.usage.get("input_tokens", 0)
                output_tokens = msg.usage.get("output_tokens", 0)
                total_tokens = input_tokens + output_tokens
                stats_parts.append(f"Tokens: {total_tokens:,}")

            # Show cost (use reported cost from SDK - it's authoritative)
            reported_cost = getattr(msg, "total_cost_usd", None)
            if reported_cost:
                stats_parts.append(f"Cost: ${reported_cost:.2f}")

            if hasattr(msg, "duration_ms"):
                stats_parts.append(f"Duration: {msg.duration_ms / 1000:.1f}s")

            print(f"✅ Complete │ {' │ '.join(stats_parts)}")

            # Show model info
            if model:
                print(f"📊 Model: {model}")

            print("─" * 60)

    print()