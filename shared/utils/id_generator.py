"""ID generators."""

import uuid


def generate_session_id() -> str:
    """Generate a unique session ID."""
    return f"sess_{uuid.uuid4().hex[:12]}"


def generate_message_id() -> str:
    """Generate a unique message ID."""
    return f"msg_{uuid.uuid4().hex[:12]}"


def generate_document_id() -> str:
    """Generate a unique document ID."""
    return f"doc_{uuid.uuid4().hex[:12]}"


def generate_tool_id() -> str:
    """Generate a unique tool ID."""
    return f"tool_{uuid.uuid4().hex[:12]}"


def generate_template_id() -> str:
    """Generate a unique template ID."""
    return f"tmpl_{uuid.uuid4().hex[:12]}"
