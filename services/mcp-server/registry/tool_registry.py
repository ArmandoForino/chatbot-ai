"""Tool registry with PostgreSQL persistence."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Boolean, DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
import uuid
import structlog

from shared.config.postgres import Base

logger = structlog.get_logger()


class Tool(Base):
    """Tool database model."""

    __tablename__ = "tools"

    tool_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handler: Mapped[str] = mapped_column(String(255), nullable=False)
    parameters: Mapped[Dict] = mapped_column(JSONB, nullable=False, default=lambda: {})
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    execution_count: Mapped[int] = mapped_column(Integer, default=0)
    last_execution: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())


class ToolRegistry:
    """Registry for managing tools with persistence."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def register_tool(
        self,
        name: str,
        description: str,
        handler: str,
        parameters: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Register a new tool."""
        # Check if tool exists
        existing = await self.session.execute(
            select(Tool).where(Tool.name == name)
        )
        tool = existing.scalar_one_or_none()

        if tool:
            # Update existing tool
            tool.description = description
            tool.handler = handler
            tool.parameters = parameters
            tool.is_active = True
            await self.session.commit()
            logger.info("tool_updated", name=name)
        else:
            # Create new tool
            tool = Tool(
                name=name,
                description=description,
                handler=handler,
                parameters=parameters,
            )
            self.session.add(tool)
            await self.session.commit()
            await self.session.refresh(tool)
            logger.info("tool_registered", name=name, tool_id=tool.tool_id)

        return self._tool_to_dict(tool)

    async def get_tool(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a tool by name."""
        result = await self.session.execute(
            select(Tool).where(Tool.name == name)
        )
        tool = result.scalar_one_or_none()
        return self._tool_to_dict(tool) if tool else None

    async def get_tool_by_id(self, tool_id: str) -> Optional[Dict[str, Any]]:
        """Get a tool by ID."""
        result = await self.session.execute(
            select(Tool).where(Tool.tool_id == tool_id)
        )
        tool = result.scalar_one_or_none()
        return self._tool_to_dict(tool) if tool else None

    async def list_tools(self, active_only: bool = True) -> List[Dict[str, Any]]:
        """List all tools."""
        query = select(Tool)
        if active_only:
            query = query.where(Tool.is_active == True)
        query = query.order_by(Tool.name)

        result = await self.session.execute(query)
        tools = result.scalars().all()

        return [self._tool_to_dict(tool) for tool in tools]

    async def deactivate_tool(self, name: str) -> bool:
        """Deactivate a tool."""
        result = await self.session.execute(
            update(Tool)
            .where(Tool.name == name)
            .values(is_active=False)
        )
        await self.session.commit()

        if result.rowcount > 0:
            logger.info("tool_deactivated", name=name)
            return True
        return False

    async def record_execution(self, name: str):
        """Record a tool execution."""
        await self.session.execute(
            update(Tool)
            .where(Tool.name == name)
            .values(
                execution_count=Tool.execution_count + 1,
                last_execution=datetime.utcnow(),
            )
        )
        await self.session.commit()

    def _tool_to_dict(self, tool: Tool) -> Dict[str, Any]:
        """Convert tool to dictionary."""
        return {
            "tool_id": str(tool.tool_id),
            "name": tool.name,
            "description": tool.description,
            "handler": tool.handler,
            "parameters": tool.parameters,
            "is_active": tool.is_active,
            "execution_count": tool.execution_count,
            "last_execution": tool.last_execution,
            "created_at": tool.created_at,
        }
