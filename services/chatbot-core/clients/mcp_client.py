"""MCP Server service client."""

from typing import Optional, Dict, Any, List, Type
from langchain_core.tools import BaseTool, tool
from shared.utils.http_client import ServiceClient
from pydantic import BaseModel, Field, create_model
import structlog

logger = structlog.get_logger()


def create_args_schema(tool_name: str, parameters: Dict[str, Any]) -> Type[BaseModel]:
    """
    Create a Pydantic model dynamically from tool parameters.

    Args:
        tool_name: Name of the tool
        parameters: Tool parameters in JSON Schema format

    Returns:
        Pydantic model class
    """
    properties = parameters.get("properties", {})
    required = parameters.get("required", [])

    fields = {}
    for prop_name, prop_schema in properties.items():
        prop_type = prop_schema.get("type", "string")
        prop_desc = prop_schema.get("description", "")

        # Map JSON Schema types to Python types
        type_mapping = {
            "string": str,
            "integer": int,
            "number": float,
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        python_type = type_mapping.get(prop_type, str)

        # Make optional if not required
        if prop_name in required:
            fields[prop_name] = (python_type, Field(description=prop_desc))
        else:
            fields[prop_name] = (Optional[python_type], Field(default=None, description=prop_desc))

    # Create model with unique name
    model_name = f"{tool_name.title().replace('_', '')}Args"
    return create_model(model_name, **fields)


class MCPClient(ServiceClient):
    """Client for MCP Server service."""

    async def get_tools(self) -> List[Dict[str, Any]]:
        """Get all registered tools."""
        try:
            return await self.get("/tools")
        except Exception as e:
            logger.warning("get_tools_failed", error=str(e))
            return []

    async def execute_tool(
        self,
        tool_name: str,
        parameters: Optional[Dict[str, Any]] = None,
        timeout_seconds: int = 30,
    ) -> Dict[str, Any]:
        """Execute a tool."""
        data = {
            "tool_name": tool_name,
            "parameters": parameters or {},
            "timeout_seconds": timeout_seconds,
        }
        try:
            return await self.post("/execute", data)
        except Exception as e:
            logger.error("execute_tool_failed", tool_name=tool_name, error=str(e))
            return {"success": False, "error": str(e)}

    async def get_langchain_tools(self) -> List[BaseTool]:
        """Get tools as LangChain tool objects."""
        tools_data = await self.get_tools()
        langchain_tools = []

        for tool_data in tools_data:
            try:
                lc_tool = self._create_langchain_tool(tool_data)
                if lc_tool:
                    langchain_tools.append(lc_tool)
            except Exception as e:
                logger.warning(
                    "failed_to_create_tool",
                    tool_name=tool_data.get("name"),
                    error=str(e),
                )

        return langchain_tools

    def _create_langchain_tool(self, tool_data: Dict[str, Any]) -> Optional[BaseTool]:
        """Create a LangChain tool from tool data with proper args schema."""
        name = tool_data.get("name")
        description = tool_data.get("description", "")
        parameters = tool_data.get("parameters", {})

        if not name:
            return None

        # Create a closure to capture the client and tool name
        client = self

        # Create args schema from parameters
        args_schema = None
        if parameters and parameters.get("properties"):
            try:
                args_schema = create_args_schema(name, parameters)
                logger.debug("created_args_schema", tool=name, schema=str(args_schema))
            except Exception as e:
                logger.warning("failed_to_create_args_schema", tool=name, error=str(e))

        async def tool_func(**kwargs) -> str:
            """Execute the tool via MCP server."""
            logger.info("tool_func_called", tool=name, kwargs=kwargs)
            result = await client.execute_tool(name, kwargs)
            logger.info("tool_func_result", tool=name, success=result.get("success"), has_result=bool(result.get("result")))
            if result.get("success"):
                return result.get("result", "")
            else:
                return f"Error: {result.get('error', 'Unknown error')}"

        # Create the tool with the @tool decorator dynamically
        tool_func.__name__ = name
        tool_func.__doc__ = description

        from langchain_core.tools import StructuredTool

        tool_kwargs = {
            "func": tool_func,
            "name": name,
            "description": description,
            "coroutine": tool_func,
        }

        # Add args_schema if created successfully
        if args_schema:
            tool_kwargs["args_schema"] = args_schema

        return StructuredTool.from_function(**tool_kwargs)

    async def get_circuit_breaker_status(self) -> List[Dict[str, Any]]:
        """Get circuit breaker status for all tools."""
        try:
            return await self.get("/circuit-breakers")
        except Exception as e:
            logger.warning("get_circuit_breakers_failed", error=str(e))
            return []
