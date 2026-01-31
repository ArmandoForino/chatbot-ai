# Chatbot AI Platform - Development Guide

Complete guide for developers contributing to the **LangChain-powered** chatbot platform.

---

## Table of Contents

- [Getting Started](#getting-started)
- [Development Environment Setup](#development-environment-setup)
- [Project Structure](#project-structure)
- [Code Standards](#code-standards)
- [Adding a New Service](#adding-a-new-service)
- [Adding Features](#adding-features)
- [Testing](#testing)
- [Debugging](#debugging)
- [Git Workflow](#git-workflow)
- [Release Process](#release-process)

---

## Getting Started

### Prerequisites

- **Python**: 3.11+
- **Docker**: 24.0+
- **Docker Compose**: 2.23+
- **Make**: Any recent version
- **Git**: 2.30+
- **VS Code** (recommended) or preferred IDE
- **Knowledge of LangChain/LangGraph** (recommended) - See [LangChain docs](https://python.langchain.com/)

### Quick Setup

```bash
# Clone repository
git clone https://github.com/your-org/chatbot-ai.git
cd chatbot-ai

# Create environment file
cp .env.example .env

# Generate secrets
export JWT_SECRET=$(openssl rand -base64 32)
export POSTGRES_PASSWORD=$(openssl rand -base64 24)

# Update .env with generated secrets
sed -i "s/JWT_SECRET_KEY=.*/JWT_SECRET_KEY=$JWT_SECRET/" .env
sed -i "s/POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$POSTGRES_PASSWORD/" .env

# Start dependencies only
make dev

# Install development dependencies
pip install -r requirements-dev.txt
```

---

## Development Environment Setup

### Python Virtual Environment

```bash
# Create virtual environment
python -m venv venv

# Activate (Linux/Mac)
source venv/bin/activate

# Activate (Windows)
venv\Scripts\activate

# Install shared dependencies
pip install -r shared/requirements.txt

# Install dev dependencies
pip install -r requirements-dev.txt
```

### VS Code Setup

**Recommended Extensions**:
- Python (Microsoft)
- Pylance (Microsoft)
- Docker (Microsoft)
- YAML (Red Hat)
- GitLens
- Better Comments
- REST Client

**Settings** (.vscode/settings.json):
```json
{
  "python.linting.enabled": true,
  "python.linting.pylintEnabled": false,
  "python.linting.flake8Enabled": true,
  "python.linting.mypyEnabled": true,
  "python.formatting.provider": "black",
  "python.formatting.blackArgs": ["--line-length", "100"],
  "[python]": {
    "editor.formatOnSave": true,
    "editor.codeActionsOnSave": {
      "source.organizeImports": true
    }
  },
  "files.exclude": {
    "**/__pycache__": true,
    "**/*.pyc": true,
    "**/.pytest_cache": true,
    "**/.mypy_cache": true
  }
}
```

**Launch Configuration** (.vscode/launch.json):
```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Gateway Service",
      "type": "python",
      "request": "launch",
      "module": "uvicorn",
      "args": ["main:app", "--reload", "--port", "8000"],
      "cwd": "${workspaceFolder}/services/gateway",
      "env": {
        "PYTHONPATH": "${workspaceFolder}"
      }
    },
    {
      "name": "Chatbot Core Service",
      "type": "python",
      "request": "launch",
      "module": "uvicorn",
      "args": ["main:app", "--reload", "--port", "8001"],
      "cwd": "${workspaceFolder}/services/chatbot-core",
      "env": {
        "PYTHONPATH": "${workspaceFolder}"
      }
    }
  ]
}
```

### Pre-commit Hooks

```bash
# Install pre-commit
pip install pre-commit

# Install git hooks
pre-commit install
```

**.pre-commit-config.yaml**:
```yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-added-large-files
        args: ['--maxkb=1000']
      - id: check-merge-conflict

  - repo: https://github.com/psf/black
    rev: 23.12.1
    hooks:
      - id: black
        language_version: python3.11
        args: ['--line-length=100']

  - repo: https://github.com/PyCQA/flake8
    rev: 7.0.0
    hooks:
      - id: flake8
        args: ['--max-line-length=100', '--ignore=E203,W503']

  - repo: https://github.com/PyCQA/isort
    rev: 5.13.2
    hooks:
      - id: isort
        args: ['--profile=black', '--line-length=100']

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.8.0
    hooks:
      - id: mypy
        additional_dependencies: [pydantic, types-requests]
```

---

## Project Structure

```
chatbotAI/
├── services/                  # Microservices
│   ├── gateway/              # API Gateway (8000)
│   ├── chatbot-core/         # Conversation orchestrator via LangGraph agent (8001)
│   ├── mcp-server/           # Tool management with @tool decorator (8002)
│   ├── prompt-builder/       # ChatPromptTemplate compilation (8003)
│   ├── knowledge-base/       # RAG with QdrantVectorStore & HuggingFaceEmbeddings (8004)
│   └── session-manager/      # Session storage with RedisChatMessageHistory (8005)
├── shared/                   # Shared libraries
│   ├── config/               # Configuration management
│   ├── middleware/           # FastAPI middleware
│   ├── models/               # Pydantic models
│   └── utils/                # Utilities (logging, ID gen, retry)
├── infrastructure/           # Deployment configs
│   ├── kubernetes/           # K8s manifests
│   ├── monitoring/           # Prometheus, Grafana
│   └── postgres/             # Database schema
├── docs/                     # Documentation
├── tests/                    # Tests (unit, integration, e2e)
├── .archive/                 # Archived files
├── docker-compose.yml        # Production compose
├── docker-compose.dev.yml    # Development compose
├── Makefile                  # Automation
├── .env.example              # Environment template
└── README.md                 # Project overview
```

### Service Structure

Each service follows this pattern:

```
services/<service-name>/
├── main.py               # FastAPI app entry point
├── config.py             # Service configuration
├── models.py             # Pydantic request/response models
├── <feature>/            # Feature modules
│   ├── __init__.py
│   ├── <module>.py
│   └── tests/
├── Dockerfile            # Container image
├── requirements.txt      # Python dependencies
└── README.md             # Service documentation
```

---

## Code Standards

### Python Style Guide

Follow **PEP 8** with these modifications:
- **Line length**: 100 characters (not 79)
- **String quotes**: Double quotes preferred
- **Imports**: Organized by isort (stdlib, third-party, local)

### Type Hints

**Always use type hints**:
```python
from typing import List, Optional, Dict, Any
from pydantic import BaseModel

def get_user(user_id: str) -> Optional[Dict[str, Any]]:
    """Get user by ID."""
    pass

async def create_session(
    user_id: str,
    metadata: Dict[str, Any]
) -> str:
    """Create new session and return session_id."""
    pass
```

### Docstrings

Use **Google-style docstrings**:
```python
def process_document(
    content: str,
    chunk_size: int = 512
) -> List[str]:
    """Process document into chunks.

    Args:
        content: Document text content
        chunk_size: Size of each chunk in characters

    Returns:
        List of document chunks

    Raises:
        ValueError: If content is empty
    """
    if not content:
        raise ValueError("Content cannot be empty")
    # Implementation
```

### Error Handling

**Use specific exceptions**:
```python
from fastapi import HTTPException, status

# Good
raise HTTPException(
    status_code=status.HTTP_404_NOT_FOUND,
    detail="User not found"
)

# Bad
raise Exception("User not found")
```

**Provide context**:
```python
try:
    result = await dangerous_operation()
except OperationError as e:
    logger.error(f"Operation failed: {e}", extra={"user_id": user_id})
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"Operation failed: {str(e)}"
    )
```

### Logging

**Use structured logging**:
```python
from shared.utils.logging import get_logger

logger = get_logger(__name__)

logger.info(
    "User logged in",
    extra={"user_id": user_id, "ip_address": request.client.host}
)

logger.error(
    "Database connection failed",
    extra={"error": str(e), "retry_count": retry_count},
    exc_info=True
)
```

### Configuration

**Use Pydantic Settings**:
```python
from pydantic_settings import BaseSettings
from pydantic import Field

class ServiceConfig(BaseSettings):
    service_name: str = Field(default="my-service")
    service_port: int = Field(default=8000)
    database_url: str = Field(...)  # Required

    class Config:
        env_file = ".env"
        case_sensitive = False

config = ServiceConfig()
```

### Async/Await

**Use async for I/O operations**:
```python
# Good
async def get_user(user_id: str) -> User:
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM users WHERE id = $1", user_id)
        return User(**row)

# Bad (blocking)
def get_user(user_id: str) -> User:
    with psycopg2.connect(...) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        return User(**cursor.fetchone())
```

### LangChain Development Patterns

This platform is built on **LangChain** and **LangGraph**. Follow these patterns when working with LangChain components:

#### Creating Tools with @tool Decorator

**Use the @tool decorator for type-safe tools**:
```python
from langchain.tools import tool
from typing import Literal

@tool
def get_weather(
    location: str,
    units: Literal["celsius", "fahrenheit"] = "celsius"
) -> dict:
    """Get weather for a location.

    Args:
        location: City name (e.g., "London", "New York")
        units: Temperature units (celsius or fahrenheit)

    Returns:
        Weather information including temperature, conditions, humidity
    """
    # Implementation
    return {
        "location": location,
        "temperature": 22,
        "units": units,
        "conditions": "sunny"
    }
```

**Key benefits:**
- Automatic schema generation from type hints
- Pydantic validation built-in
- Docstring becomes tool description
- Direct integration with LangGraph agents

#### Working with LangGraph Agents

**Creating an agent with tools**:
```python
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

# Initialize LLM (via factory for multi-provider support)
from services.chatbot-core.llm.factory import create_llm
llm = create_llm(provider="ollama", model="gemma2:2b")

# Bind tools to agent
tools = [get_weather, search_knowledge_base, call_external_api]
agent = create_react_agent(llm, tools)

# Invoke agent
result = await agent.ainvoke({
    "messages": [HumanMessage(content="What's the weather in London?")]
})
```

#### Using Vector Stores (RAG)

**QdrantVectorStore pattern**:
```python
from langchain_community.vectorstores import Qdrant
from langchain_community.embeddings import HuggingFaceEmbeddings
from qdrant_client import QdrantClient

# Initialize embeddings
embeddings = HuggingFaceEmbeddings(
    model_name='sentence-transformers/all-MiniLM-L6-v2'
)

# Create vector store
client = QdrantClient(host=config.qdrant_host, port=config.qdrant_port)
vectorstore = Qdrant(
    client=client,
    collection_name="my_collection",
    embeddings=embeddings
)

# Add documents
from langchain.text_splitter import RecursiveCharacterTextSplitter
splitter = RecursiveCharacterTextSplitter(chunk_size=512, chunk_overlap=50)
docs = splitter.create_documents([text_content])
vectorstore.add_documents(docs)

# Search
results = vectorstore.similarity_search(
    query="user query",
    k=5,
    score_threshold=0.7
)
```

#### Building Prompts with ChatPromptTemplate

**Use ChatPromptTemplate instead of f-strings**:
```python
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.schema import SystemMessage, HumanMessage

# Define template
messages = [
    SystemMessage(content="You are a helpful assistant."),
    HumanMessage(content="Context: {context}"),
    MessagesPlaceholder(variable_name="chat_history"),
    HumanMessage(content="{user_input}")
]

chat_prompt = ChatPromptTemplate.from_messages(messages)

# Format prompt
formatted = chat_prompt.format_messages(
    context="Relevant context here",
    chat_history=[],
    user_input="What's the weather?"
)

# Or invoke with LLM
result = await llm.ainvoke(formatted)
```

#### LLM Provider Abstraction

**Use factory pattern for multi-provider support**:
```python
# Good - supports Ollama, OpenAI, Anthropic via BaseChatModel
from services.chatbot-core.llm.factory import create_llm

llm = create_llm(
    provider=config.llm_provider,  # "ollama", "openai", "anthropic"
    model=config.model,
    temperature=0.7,
    max_tokens=2048,
    streaming=True
)

# All providers expose same interface:
# - invoke() / ainvoke()
# - stream() / astream()
# - bind_tools()
```

#### Testing LangChain Components

**Unit test for tools**:
```python
import pytest
from my_tools import get_weather

def test_get_weather_tool():
    """Test weather tool."""
    result = get_weather.invoke({"location": "London", "units": "celsius"})

    assert result["location"] == "London"
    assert result["units"] == "celsius"
    assert "temperature" in result

    # Test schema generation
    schema = get_weather.args_schema.schema()
    assert "location" in schema["properties"]
    assert schema["properties"]["units"]["enum"] == ["celsius", "fahrenheit"]
```

**Integration test for agent**:
```python
@pytest.mark.asyncio
async def test_agent_with_tools():
    """Test agent invokes tools correctly."""
    from langchain.schema import HumanMessage
    from my_agent import create_my_agent

    agent = create_my_agent()

    result = await agent.ainvoke({
        "messages": [HumanMessage(content="What's the weather in London?")]
    })

    # Verify tool was called
    messages = result["messages"]
    tool_calls = [m for m in messages if hasattr(m, "tool_calls") and m.tool_calls]
    assert len(tool_calls) > 0
    assert any("get_weather" in str(tc) for tc in tool_calls)
```

#### Best Practices

1. **Always use type hints** - LangChain generates schemas from them
2. **Write descriptive docstrings** - They become tool descriptions for LLM
3. **Use async methods** - `ainvoke()`, `astream()` for better performance
4. **Leverage Pydantic** - For input validation in StructuredTool
5. **Test tools independently** - Before binding to agents
6. **Use factories** - For provider-agnostic code
7. **Follow LangChain patterns** - Refer to [LangChain docs](https://python.langchain.com/)

---

## Adding a New Service

### Step 1: Create Service Directory

```bash
mkdir -p services/my-service
cd services/my-service
```

### Step 2: Create Files

**main.py**:
```python
from fastapi import FastAPI, Depends
from shared.middleware.logging import LoggingMiddleware
from shared.middleware.error_handler import ErrorHandlerMiddleware
from shared.utils.logging import get_logger
from .config import Config

logger = get_logger(__name__)
config = Config()

app = FastAPI(
    title="My Service",
    description="Service description",
    version="1.0.0"
)

# Add middleware
app.add_middleware(LoggingMiddleware)
app.add_middleware(ErrorHandlerMiddleware)

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "my-service",
        "version": "1.0.0"
    }

@app.on_event("startup")
async def startup_event():
    """Initialize resources on startup."""
    logger.info("My Service starting up")
    # Initialize DB connections, caches, etc.

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup resources on shutdown."""
    logger.info("My Service shutting down")
    # Close DB connections, etc.

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=config.service_port)
```

**config.py**:
```python
from pydantic_settings import BaseSettings
from pydantic import Field

class Config(BaseSettings):
    # Service config
    service_name: str = Field(default="my-service")
    service_port: int = Field(default=8010)
    log_level: str = Field(default="INFO")

    # Database
    postgres_host: str = Field(default="postgres")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="chatbot_platform")
    postgres_user: str = Field(default="postgres")
    postgres_password: str = Field(...)

    # Redis
    redis_host: str = Field(default="redis")
    redis_port: int = Field(default=6379)

    class Config:
        env_file = ".env"
        case_sensitive = False

config = Config()
```

**models.py**:
```python
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime

class MyRequest(BaseModel):
    """Request model."""
    data: str = Field(..., min_length=1, max_length=1000)
    metadata: Optional[Dict[str, Any]] = None

class MyResponse(BaseModel):
    """Response model."""
    id: str
    data: str
    timestamp: datetime
    metadata: Dict[str, Any] = {}
```

**Dockerfile**:
```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Copy shared dependencies
COPY shared/ /app/shared/

# Copy service files
COPY services/my-service/ /app/

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Expose port
EXPOSE 8010

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD curl -f http://localhost:8010/health || exit 1

# Run service
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]
```

**requirements.txt**:
```
fastapi==0.104.1
uvicorn[standard]==0.24.0
pydantic==2.5.0
pydantic-settings==2.1.0
httpx==0.25.2

# LangChain dependencies (if service uses LangChain)
langchain==0.2.0
langchain-community==0.2.0
langchain-openai==0.1.7  # If using OpenAI/SGLang
```

### Step 3: Add to Docker Compose

**docker-compose.yml**:
```yaml
  my-service:
    build:
      context: .
      dockerfile: services/my-service/Dockerfile
    container_name: my-service
    ports:
      - "8010:8010"
    environment:
      SERVICE_PORT: 8010
      POSTGRES_HOST: postgres
      REDIS_HOST: redis
    env_file:
      - .env
    depends_on:
      - postgres
      - redis
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8010/health"]
      interval: 30s
      timeout: 10s
      retries: 3
```

### Step 4: Create Kubernetes Manifests

**infrastructure/kubernetes/deployments/my-service.yaml**:
```yaml
---
apiVersion: v1
kind: Service
metadata:
  name: my-service-service
  namespace: chatbot-ai
spec:
  type: ClusterIP
  ports:
    - port: 8010
      targetPort: 8010
  selector:
    app: my-service

---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: my-service
  namespace: chatbot-ai
spec:
  replicas: 2
  selector:
    matchLabels:
      app: my-service
  template:
    metadata:
      labels:
        app: my-service
    spec:
      containers:
        - name: my-service
          image: my-service:latest
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 8010
          envFrom:
            - configMapRef:
                name: chatbot-config
          env:
            - name: POSTGRES_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: chatbot-secrets
                  key: POSTGRES_PASSWORD
          resources:
            requests:
              memory: "256Mi"
              cpu: "250m"
            limits:
              memory: "512Mi"
              cpu: "1000m"
          livenessProbe:
            httpGet:
              path: /health
              port: 8010
            initialDelaySeconds: 30
            periodSeconds: 10
          readinessProbe:
            httpGet:
              path: /health
              port: 8010
            initialDelaySeconds: 10
            periodSeconds: 5
```

### Step 5: Add HPA (Optional)

**infrastructure/kubernetes/hpa.yaml**:
```yaml
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: my-service-hpa
  namespace: chatbot-ai
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: my-service
  minReplicas: 2
  maxReplicas: 6
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
```

### Step 6: Add Prometheus Metrics

**main.py**:
```python
from prometheus_client import Counter, Histogram, generate_latest
from fastapi import Response

# Metrics
requests_total = Counter(
    'my_service_requests_total',
    'Total requests',
    ['method', 'endpoint', 'status']
)

request_duration = Histogram(
    'my_service_request_duration_seconds',
    'Request duration',
    ['method', 'endpoint']
)

@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type="text/plain"
    )
```

### Step 7: Write Tests

**tests/test_main.py**:
```python
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health_check():
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_create_item():
    """Test item creation."""
    response = client.post(
        "/items",
        json={"data": "test data"}
    )
    assert response.status_code == 201
    assert "id" in response.json()
```

---

## Adding Features

### Step 1: Create Feature Branch

```bash
git checkout -b feature/my-awesome-feature
```

### Step 2: Implement Feature

Follow code standards and add:
- Feature implementation
- Unit tests
- Integration tests (if applicable)
- Documentation (docstrings, README updates)

#### Adding a New LangChain Tool

If your feature involves adding a new tool for the agent:

**Step 2a: Create tool file**:
```python
# services/mcp-server/tools/my_new_tool.py
from langchain.tools import tool
from typing import Optional
import httpx

@tool
async def my_new_tool(
    param1: str,
    param2: Optional[int] = None
) -> dict:
    """Brief description of what this tool does.

    Args:
        param1: Description of param1
        param2: Description of param2 (optional)

    Returns:
        Dictionary with result data
    """
    # Implementation
    async with httpx.AsyncClient() as client:
        response = await client.get(f"https://api.example.com/{param1}")
        return response.json()
```

**Step 2b: Register tool in registry**:
```python
# services/mcp-server/tools/registry.py
from .my_new_tool import my_new_tool

AVAILABLE_TOOLS = {
    "weather": get_weather,
    "knowledge_search": search_knowledge,
    "my_new_tool": my_new_tool,  # Add here
}
```

**Step 2c: Add tool metadata to database**:
```sql
-- Infrastructure/postgres/migrations/00X_add_my_tool.sql
INSERT INTO mcp_tools (
    tool_name,
    description,
    handler,
    enabled,
    parameters_schema
) VALUES (
    'my_new_tool',
    'Brief description',
    'tools.my_new_tool',
    true,
    '{"type": "object", "properties": {...}}'::jsonb
);
```

**Step 2d: Write tool tests**:
```python
# services/mcp-server/tools/tests/test_my_new_tool.py
import pytest
from tools.my_new_tool import my_new_tool

@pytest.mark.asyncio
async def test_my_new_tool():
    """Test my_new_tool returns expected data."""
    result = await my_new_tool.ainvoke({
        "param1": "test_value",
        "param2": 42
    })

    assert "expected_field" in result
    assert result["expected_field"] == "expected_value"

def test_my_new_tool_schema():
    """Test schema generation."""
    schema = my_new_tool.args_schema.schema()

    assert "param1" in schema["properties"]
    assert schema["properties"]["param1"]["type"] == "string"
    assert schema["required"] == ["param1"]
```

### Step 3: Add Database Schema (if needed)

**infrastructure/postgres/migrations/002_add_my_table.sql**:
```sql
-- Add new table
CREATE TABLE IF NOT EXISTS my_table (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    data TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Add indexes
CREATE INDEX idx_my_table_created_at ON my_table(created_at DESC);
```

### Step 4: Update Configuration

Add new config variables to:
- `.env.example`
- `infrastructure/kubernetes/configmap.yaml`
- Service `config.py`

### Step 5: Update Documentation

- Update service README
- Update API_REFERENCE.md (if adding endpoints)
- Update ARCHITECTURE.md (if changing architecture)

### Step 6: Test Locally

```bash
# Start dependencies
make dev

# Run service
cd services/my-service
uvicorn main:app --reload --port 8010

# Test endpoint
curl http://localhost:8010/health
```

### Step 7: Run Tests

```bash
# Unit tests
pytest services/my-service/tests/

# Integration tests
pytest tests/integration/

# Code quality
make lint
make type-check
```

### Step 8: Commit & Push

```bash
git add .
git commit -m "feat: Add my awesome feature"
git push origin feature/my-awesome-feature
```

### Step 9: Create Pull Request

- Describe changes clearly
- Link related issues
- Add screenshots/examples
- Request review

---

## Testing

### Unit Tests

**Location**: `services/<service>/tests/`

**Run tests**:
```bash
pytest services/gateway/tests/
pytest services/chatbot-core/tests/
```

**Example**:
```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from main import app
from fastapi.testclient import TestClient

client = TestClient(app)

@pytest.fixture
def mock_db():
    """Mock database connection."""
    return AsyncMock()

def test_create_user(mock_db):
    """Test user creation."""
    mock_db.execute.return_value = "user_123"

    response = client.post(
        "/users",
        json={"username": "testuser", "email": "test@example.com"}
    )

    assert response.status_code == 201
    assert response.json()["user_id"] == "user_123"

@pytest.mark.asyncio
async def test_async_operation():
    """Test async operation."""
    result = await some_async_function()
    assert result == expected_value
```

### Integration Tests

**Location**: `tests/integration/`

**Run tests**:
```bash
pytest tests/integration/
```

**Example**:
```python
import pytest
import httpx

BASE_URL = "http://localhost:8000"

@pytest.mark.integration
def test_full_chat_flow():
    """Test complete chat flow."""
    # 1. Register user
    response = httpx.post(
        f"{BASE_URL}/auth/register",
        json={"username": "testuser", "password": "TestPass123"}
    )
    assert response.status_code == 201

    # 2. Login
    response = httpx.post(
        f"{BASE_URL}/auth/login",
        json={"username": "testuser", "password": "TestPass123"}
    )
    assert response.status_code == 200
    access_token = response.json()["access_token"]

    # 3. Send chat message
    response = httpx.post(
        f"{BASE_URL}/chat",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"message": "Hello"}
    )
    assert response.status_code == 200
    assert "session_id" in response.json()
```

### E2E Tests

**Location**: `tests/e2e/`

**Run tests**:
```bash
pytest tests/e2e/
```

### LangChain Component Tests

#### Testing LangChain Tools

**Test tool invocation**:
```python
import pytest
from langchain.tools import tool

@tool
def sample_tool(query: str) -> str:
    """Sample tool for testing."""
    return f"Result for {query}"

def test_tool_invoke():
    """Test tool can be invoked."""
    result = sample_tool.invoke({"query": "test"})
    assert result == "Result for test"

def test_tool_schema():
    """Test tool schema generation."""
    schema = sample_tool.args_schema.schema()
    assert "query" in schema["properties"]
    assert schema["properties"]["query"]["type"] == "string"
```

#### Testing LangGraph Agents

**Mock LLM responses**:
```python
import pytest
from unittest.mock import AsyncMock, patch
from langchain.schema import AIMessage, HumanMessage
from langgraph.prebuilt import create_react_agent

@pytest.mark.asyncio
async def test_agent_with_mocked_llm():
    """Test agent with mocked LLM."""
    mock_llm = AsyncMock()
    mock_llm.ainvoke.return_value = AIMessage(
        content="The weather is sunny",
        tool_calls=[]
    )

    agent = create_react_agent(mock_llm, tools=[])

    result = await agent.ainvoke({
        "messages": [HumanMessage(content="What's the weather?")]
    })

    assert len(result["messages"]) > 0
    assert "sunny" in result["messages"][-1].content.lower()
```

#### Testing Vector Stores

**Test embeddings and search**:
```python
import pytest
from langchain_community.vectorstores import Qdrant
from langchain_community.embeddings import HuggingFaceEmbeddings
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

@pytest.fixture
def mock_vectorstore():
    """Create in-memory vector store for testing."""
    embeddings = HuggingFaceEmbeddings(
        model_name='sentence-transformers/all-MiniLM-L6-v2'
    )

    client = QdrantClient(location=":memory:")
    client.create_collection(
        collection_name="test_collection",
        vectors_config=qmodels.VectorParams(size=384, distance=qmodels.Distance.COSINE)
    )

    return Qdrant(
        client=client,
        collection_name="test_collection",
        embeddings=embeddings
    )

@pytest.mark.asyncio
async def test_vectorstore_search(mock_vectorstore):
    """Test vector search."""
    from langchain.schema import Document

    # Add documents
    docs = [
        Document(page_content="Python is a programming language"),
        Document(page_content="JavaScript is used for web development")
    ]
    mock_vectorstore.add_documents(docs)

    # Search
    results = mock_vectorstore.similarity_search("programming", k=1)

    assert len(results) == 1
    assert "Python" in results[0].page_content
```

#### Testing ChatPromptTemplate

**Test template formatting**:
```python
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.schema import SystemMessage, HumanMessage, AIMessage

def test_chat_prompt_template():
    """Test ChatPromptTemplate formatting."""
    messages = [
        SystemMessage(content="You are helpful."),
        MessagesPlaceholder(variable_name="history"),
        HumanMessage(content="{user_input}")
    ]

    template = ChatPromptTemplate.from_messages(messages)

    formatted = template.format_messages(
        history=[
            HumanMessage(content="Hello"),
            AIMessage(content="Hi there!")
        ],
        user_input="What's the weather?"
    )

    assert len(formatted) == 4  # system + 2 history + user
    assert formatted[0].content == "You are helpful."
    assert formatted[-1].content == "What's the weather?"
```

---

## Debugging

### VS Code Debugging

1. Set breakpoint in code
2. Select "Gateway Service" from debug dropdown
3. Press F5 to start debugging

### Print Debugging

```python
import pdb; pdb.set_trace()  # Set breakpoint

# Interactive debugging:
# n - next line
# s - step into
# c - continue
# p variable - print variable
# q - quit
```

### Remote Debugging (Docker)

**Install debugpy in container**:
```dockerfile
RUN pip install debugpy
```

**Start with debugpy**:
```python
# main.py
import debugpy

if __name__ == "__main__":
    debugpy.listen(("0.0.0.0", 5678))
    print("Waiting for debugger attach...")
    debugpy.wait_for_client()

    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

**VS Code launch.json**:
```json
{
  "name": "Attach to Docker",
  "type": "python",
  "request": "attach",
  "connect": {
    "host": "localhost",
    "port": 5678
  },
  "pathMappings": [
    {
      "localRoot": "${workspaceFolder}/services/gateway",
      "remoteRoot": "/app"
    }
  ]
}
```

---

## Git Workflow

### Commit Messages

Follow **Conventional Commits**:
```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types**:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation
- `style`: Code style (formatting)
- `refactor`: Code refactoring
- `perf`: Performance improvement
- `test`: Add tests
- `chore`: Maintenance

**Examples**:
```
feat(gateway): Add JWT refresh token endpoint

Implements refresh token rotation for improved security.
Refresh tokens are single-use and expire after 7 days.

Closes #123

fix(chatbot-core): Handle LLM timeout gracefully

Previously, timeouts would crash the service.
Now returns 503 with retry-after header.

docs: Update API reference with new endpoints

refactor(session-manager): Extract Redis logic to separate module
```

### Branching Strategy

**Branches**:
- `main`: Production-ready code
- `develop`: Integration branch
- `feature/*`: New features
- `fix/*`: Bug fixes
- `release/*`: Release preparation

**Workflow**:
```bash
# Create feature branch from develop
git checkout develop
git pull
git checkout -b feature/my-feature

# Make changes
git add .
git commit -m "feat: Add my feature"

# Push and create PR
git push origin feature/my-feature
```

### Pull Request Checklist

- [ ] Tests pass (`make test`)
- [ ] Code formatted (`make format`)
- [ ] Type checks pass (`make type-check`)
- [ ] Documentation updated
- [ ] CHANGELOG.md updated
- [ ] No merge conflicts
- [ ] Reviewed by at least one person

---

## Release Process

### Version Numbering

Follow **Semantic Versioning** (SemVer):
- **MAJOR**: Breaking changes (1.0.0 → 2.0.0)
- **MINOR**: New features (1.0.0 → 1.1.0)
- **PATCH**: Bug fixes (1.0.0 → 1.0.1)

### Release Steps

1. **Create release branch**:
   ```bash
   git checkout develop
   git pull
   git checkout -b release/v1.2.0
   ```

2. **Update version**:
   - Update version in `main.py` files
   - Update `CHANGELOG.md`
   - Update documentation

3. **Test thoroughly**:
   ```bash
   make test
   make integration-test
   ```

4. **Merge to main**:
   ```bash
   git checkout main
   git merge release/v1.2.0
   git tag -a v1.2.0 -m "Release version 1.2.0"
   git push origin main --tags
   ```

5. **Merge back to develop**:
   ```bash
   git checkout develop
   git merge main
   git push origin develop
   ```

6. **Build and push images**:
   ```bash
   make build
   docker tag gateway:latest your-registry/gateway:v1.2.0
   docker push your-registry/gateway:v1.2.0
   ```

7. **Deploy to production**:
   ```bash
   kubectl set image deployment/gateway gateway=your-registry/gateway:v1.2.0 -n chatbot-ai
   ```

---

## LangChain Development Resources

### Official Documentation

- **[LangChain Python Docs](https://python.langchain.com/)** - Main documentation
- **[LangGraph Docs](https://langchain-ai.github.io/langgraph/)** - Agent orchestration
- **[LangChain Integrations](https://python.langchain.com/docs/integrations/)** - Vector stores, LLMs, tools
- **[LangChain API Reference](https://api.python.langchain.com/)** - Complete API docs

### Key Concepts

- **[Tools](https://python.langchain.com/docs/modules/agents/tools/)** - Creating and using tools with @tool
- **[Agents](https://python.langchain.com/docs/modules/agents/)** - Agent types and patterns
- **[Prompts](https://python.langchain.com/docs/modules/model_io/prompts/)** - ChatPromptTemplate usage
- **[Vector Stores](https://python.langchain.com/docs/integrations/vectorstores/)** - Qdrant and other vector DBs
- **[Embeddings](https://python.langchain.com/docs/integrations/text_embedding/)** - HuggingFace and other embeddings
- **[Chat Models](https://python.langchain.com/docs/integrations/chat/)** - LLM integrations (Ollama, OpenAI, Anthropic)

### Platform-Specific Guides

- **[LLM_PROVIDERS.md](LLM_PROVIDERS.md)** - Multi-provider LLM configuration
- **[MCP_SERVER_GUIDE.md](MCP_SERVER_GUIDE.md)** - Tool creation and management
- **[PROMPT_BUILDER_GUIDE.md](PROMPT_BUILDER_GUIDE.md)** - ChatPromptTemplate patterns
- **[KNOWLEDGE_BASE_DEEP_DIVE.md](KNOWLEDGE_BASE_DEEP_DIVE.md)** - RAG implementation
- **[LANGCHAIN_MIGRATION_ARCHITECTURE.md](../LANGCHAIN_MIGRATION_ARCHITECTURE.md)** - Migration architecture

### Examples in Codebase

**Tool Creation**:
- `services/mcp-server/tools/` - Example tools with @tool decorator

**Agent Usage**:
- `services/chatbot-core/orchestration/orchestrator.py` - LangGraph agent setup

**Vector Store**:
- `services/knowledge-base/vectorstore/` - QdrantVectorStore implementation

**Prompt Templates**:
- `services/prompt-builder/compiler/` - ChatPromptTemplate conversion

**LLM Factory**:
- `services/chatbot-core/llm/factory.py` - Multi-provider LLM creation

---

**For more information**:
- [Architecture](ARCHITECTURE.md)
- [API Reference](API_REFERENCE.md)
- [Deployment](DEPLOYMENT.md)
- [Troubleshooting](TROUBLESHOOTING.md)

---

**Made with ❤️ for the Chatbot AI Platform**
