"""Template manager with PostgreSQL persistence."""

from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Boolean, DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
import uuid
import structlog

from shared.config.postgres import Base

logger = structlog.get_logger()


class PromptTemplate(Base):
    """Prompt template database model."""

    __tablename__ = "prompt_templates"

    template_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    extra_metadata: Mapped[Dict] = mapped_column("metadata", JSONB, nullable=False, default=lambda: {})
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow(), onupdate=lambda: datetime.utcnow())


class PromptSection(Base):
    """Prompt section database model."""

    __tablename__ = "prompt_sections"

    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    template_id: Mapped[str] = mapped_column(String(255), ForeignKey("prompt_templates.template_id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.utcnow())


class TemplateManager:
    """Manages prompt templates with persistence."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_template(
        self,
        template_id: str,
        name: str,
        description: Optional[str] = None,
        is_system: bool = False,
        sections: Optional[List[Dict[str, Any]]] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a new template."""
        # Check if exists
        existing = await self.get_template(template_id)
        if existing:
            logger.warning("template_already_exists", template_id=template_id)
            raise ValueError(f"Template already exists: {template_id}")

        # Create template
        template = PromptTemplate(
            template_id=template_id,
            name=name,
            description=description,
            is_system=is_system,
            extra_metadata=extra_metadata or {},
        )
        self.session.add(template)

        # Flush to ensure template is persisted before adding sections
        await self.session.flush()

        # Create sections
        if sections:
            for section_data in sections:
                section = PromptSection(
                    template_id=template_id,
                    name=section_data["name"],
                    type=section_data["type"],
                    priority=section_data.get("priority", 0),
                    content=section_data["content"],
                )
                self.session.add(section)

        await self.session.commit()
        logger.info("template_created", template_id=template_id)

        return await self.get_template(template_id)

    async def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """Get a template by ID with sections."""
        # Get template
        result = await self.session.execute(
            select(PromptTemplate).where(PromptTemplate.template_id == template_id)
        )
        template = result.scalar_one_or_none()

        if not template:
            return None

        # Get sections
        sections_result = await self.session.execute(
            select(PromptSection)
            .where(PromptSection.template_id == template_id)
            .order_by(PromptSection.priority.desc())
        )
        sections = sections_result.scalars().all()

        return {
            "template_id": template.template_id,
            "name": template.name,
            "description": template.description,
            "is_system": template.is_system,
            "sections": [
                {
                    "section_id": str(s.section_id),  # Convert UUID to string for Pydantic validation
                    "name": s.name,
                    "type": s.type,
                    "priority": s.priority,
                    "content": s.content,
                }
                for s in sections
            ],
            "metadata": template.extra_metadata,
            "created_at": template.created_at,
            "updated_at": template.updated_at,
        }

    async def update_template(
        self,
        template_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        sections: Optional[List[Dict[str, Any]]] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Update a template."""
        # Check exists
        existing = await self.get_template(template_id)
        if not existing:
            return None

        # Update template fields
        update_data = {"updated_at": datetime.utcnow()}
        if name is not None:
            update_data["name"] = name
        if description is not None:
            update_data["description"] = description
        if extra_metadata is not None:
            update_data["extra_metadata"] = extra_metadata

        await self.session.execute(
            update(PromptTemplate)
            .where(PromptTemplate.template_id == template_id)
            .values(**update_data)
        )

        # Update sections if provided
        if sections is not None:
            # Delete existing sections
            await self.session.execute(
                delete(PromptSection).where(PromptSection.template_id == template_id)
            )

            # Add new sections
            for section_data in sections:
                section = PromptSection(
                    template_id=template_id,
                    name=section_data["name"],
                    type=section_data["type"],
                    priority=section_data.get("priority", 0),
                    content=section_data["content"],
                )
                self.session.add(section)

        await self.session.commit()
        logger.info("template_updated", template_id=template_id)

        return await self.get_template(template_id)

    async def delete_template(self, template_id: str) -> bool:
        """Delete a template."""
        # Delete sections first
        await self.session.execute(
            delete(PromptSection).where(PromptSection.template_id == template_id)
        )

        # Delete template
        result = await self.session.execute(
            delete(PromptTemplate).where(PromptTemplate.template_id == template_id)
        )
        await self.session.commit()

        if result.rowcount > 0:
            logger.info("template_deleted", template_id=template_id)
            return True
        return False

    async def list_templates(self, include_system: bool = True) -> List[Dict[str, Any]]:
        """List all templates."""
        query = select(PromptTemplate)
        if not include_system:
            query = query.where(PromptTemplate.is_system == False)
        query = query.order_by(PromptTemplate.name)

        result = await self.session.execute(query)
        templates = result.scalars().all()

        # Get full templates with sections
        return [await self.get_template(t.template_id) for t in templates]
