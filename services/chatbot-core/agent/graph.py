"""LangGraph Agent for conversation orchestration."""

from typing import Annotated, TypedDict, Sequence, Optional, List
import operator

from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver
import structlog

from llm.factory import create_llm_from_config
from typing import Dict, Any

logger = structlog.get_logger()


class AgentState(TypedDict):
    """State for the LangGraph agent."""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    context: Optional[str]
    tools_used: List[str]


def create_agent_graph(
    model_config: Dict[str, Any],
    tools: Optional[List] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None
):
    """
    Create the LangGraph for conversational agent.

    Args:
        model_config: Configuration dict from model-config service
        tools: List of LangChain tools to use
        temperature: LLM temperature override (0.0-2.0)
        max_tokens: Maximum tokens override

    Returns:
        Compiled LangGraph
    """
    llm = create_llm_from_config(
        model_config=model_config,
        streaming=True,
        temperature=temperature,
        max_tokens=max_tokens
    )

    if tools:
        llm_with_tools = llm.bind_tools(tools)
    else:
        llm_with_tools = llm

    async def call_model(state: AgentState) -> AgentState:
        """Node to call the LLM model."""
        messages = list(state["messages"])

        # Add RAG context if present
        if state.get("context"):
            context_msg = SystemMessage(
                content=f"Relevant context from knowledge base:\n{state['context']}"
            )
            # Insert after system message if present
            if messages and isinstance(messages[0], SystemMessage):
                messages.insert(1, context_msg)
            else:
                messages.insert(0, context_msg)

        logger.debug("calling_llm", message_count=len(messages))

        response = await llm_with_tools.ainvoke(messages)

        return {
            "messages": [response],
            "context": state.get("context"),
            "tools_used": state.get("tools_used", [])
        }

    def should_continue(state: AgentState) -> str:
        """Decide whether to continue with tools or end."""
        last_message = state["messages"][-1]

        # Check if there are tool calls
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            logger.debug("has_tool_calls", count=len(last_message.tool_calls))
            return "tools"
        return "end"

    def record_tool_use(state: AgentState) -> AgentState:
        """Record tool usage."""
        last_message = state["messages"][-1]
        tools_used = list(state.get("tools_used", []))

        if hasattr(last_message, "tool_calls"):
            for tc in last_message.tool_calls or []:
                tool_name = tc.get("name", "unknown")
                tools_used.append(tool_name)
                logger.info("tool_called", tool=tool_name)

        return {
            "tools_used": tools_used,
            "messages": [],
            "context": state.get("context")
        }

    # Build the graph
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("agent", call_model)

    if tools:
        workflow.add_node("tools", ToolNode(tools))
        workflow.add_node("record", record_tool_use)

    # Entry point
    workflow.set_entry_point("agent")

    # Edges
    if tools:
        workflow.add_conditional_edges(
            "agent",
            should_continue,
            {"tools": "record", "end": END}
        )
        workflow.add_edge("record", "tools")
        workflow.add_edge("tools", "agent")
    else:
        workflow.add_edge("agent", END)

    # Compile with memory checkpoint
    memory = MemorySaver()

    logger.info("agent_graph_created", has_tools=bool(tools))

    return workflow.compile(checkpointer=memory)
