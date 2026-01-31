# Chatbot AI Platform - Architecture Documentation

## Table of Contents
- [System Overview](#system-overview)
- [Architecture Patterns](#architecture-patterns)
- [Microservices Architecture](#microservices-architecture)
- [Data Flow](#data-flow)
- [Technology Stack](#technology-stack)
- [Infrastructure Components](#infrastructure-components)
- [Security Architecture](#security-architecture)
- [Scalability & Performance](#scalability--performance)

---

## System Overview

The **Chatbot AI Platform** is a production-ready, cloud-native microservices architecture designed for scalable, intelligent conversational AI systems. **The platform is built on LangChain and LangGraph**, leveraging their powerful abstractions for LLM orchestration, tool calling, vector search, and prompt management.

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         EXTERNAL CLIENTS                             │
│                    (Web, Mobile, API Consumers)                      │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             │ HTTPS
                             │
┌────────────────────────────▼────────────────────────────────────────┐
│                      INGRESS CONTROLLER                              │
│              (NGINX, TLS Termination, Load Balancing)                │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             │
┌────────────────────────────▼────────────────────────────────────────┐
│                      GATEWAY SERVICE                                 │
│         (Authentication, Rate Limiting, Request Routing)             │
│                         Port: 8000                                   │
└──────┬──────────────────┬─────────────────┬────────────────────────┘
       │                  │                 │
       │                  │                 │
       ▼                  ▼                 ▼
┌──────────────┐  ┌────────────────┐  ┌─────────────────┐
│ CHATBOT CORE │  │ SESSION MANAGER│  │ KNOWLEDGE BASE  │
│  Port: 8001  │  │   Port: 8005   │  │   Port: 8004    │
│              │  │                │  │                 │
│ - LangGraph  │  │ - Hot Storage  │  │ - RAG Context   │
│   Agent      │  │   (Redis)      │  │ - Qdrant        │
│ - LLM Factory│  │ - Cold Storage │  │   VectorStore   │
│ - Tool Calls │  │   (Postgres)   │  │ - HuggingFace   │
└──────┬───────┘  └────────────────┘  └─────────────────┘
       │
       │ Calls
       │
       ├─────────────┬────────────────┬──────────────────┐
       │             │                │                  │
       ▼             ▼                ▼                  ▼
┌─────────────┐ ┌──────────────┐ ┌───────────────┐ ┌──────────────┐
│PROMPT       │ │ MCP SERVER   │ │ SESSION MGR   │ │ KNOWLEDGE    │
│BUILDER      │ │ Port: 8002   │ │ (Retrieve)    │ │ BASE (RAG)   │
│Port: 8003   │ │              │ │               │ │              │
│             │ │ - @tool      │ │ - Session     │ │ - Context    │
│- ChatPrompt │ │   decorator  │ │   History     │ │   Retrieval  │
│  Template   │ │ - Validation │ │ - Context     │ │ - Recursive  │
│- Caching    │ │ - Circuit    │ │               │ │   Splitter   │
│             │ │   Breaker    │ │               │ │              │
└─────────────┘ └──────────────┘ └───────────────┘ └──────────────┘
       │             │                │                  │
       │             │                │                  │
       └─────────────┴────────────────┴──────────────────┘
                             │
                             ▼
┌────────────────────────────────────────────────────────────────────┐
│                      DATA LAYER (StatefulSets)                      │
├─────────────────────┬─────────────────────┬────────────────────────┤
│   POSTGRESQL        │      REDIS          │      QDRANT            │
│   Port: 5432        │   Port: 6379        │   Port: 6333           │
│                     │                     │                        │
│ - User Accounts     │ - Session Cache     │ - Vector Embeddings    │
│ - Session History   │ - Rate Limiting     │ - Semantic Search      │
│ - Document Metadata │ - Prompt Cache      │ - Document Chunks      │
│ - Prompt Templates  │ - Hot Session Data  │                        │
│ - MCP Tool Registry │                     │                        │
│                     │                     │                        │
│ PVC: 20GB           │ PVC: 10GB           │ PVC: 50GB              │
└─────────────────────┴─────────────────────┴────────────────────────┘
                             │
                             ▼
┌────────────────────────────────────────────────────────────────────┐
│                      EXTERNAL SERVICES                              │
├─────────────────────┬─────────────────────┬────────────────────────┤
│   OLLAMA LLM        │   PROMETHEUS        │   GRAFANA              │
│   Port: 11434       │   Port: 9090        │   Port: 3000           │
│                     │                     │                        │
│ - llama3.1:8b       │ - Metrics Collection│ - Visualization        │
│ - mistral:7b        │ - Alerting          │ - Dashboards           │
└─────────────────────┴─────────────────────┴────────────────────────┘
```

### Component Summary

| Component | Port | Replicas | Auto-Scale | Purpose |
|-----------|------|----------|------------|---------|
| Gateway | 8000 | 3-10 | ✅ HPA | API Gateway, Auth, Rate Limiting |
| Chatbot Core | 8001 | 2-8 | ✅ HPA | Conversation Orchestration |
| MCP Server | 8002 | 2-6 | ✅ HPA | Tool Management & Execution |
| Prompt Builder | 8003 | 2-6 | ✅ HPA | Template Compilation & Caching |
| Knowledge Base | 8004 | 2-5 | ✅ HPA | RAG & Vector Search |
| Session Manager | 8005 | 2-6 | ✅ HPA | Session Storage & Retrieval |
| PostgreSQL | 5432 | 1 | ❌ StatefulSet | Persistent Storage |
| Redis | 6379 | 1 | ❌ StatefulSet | Cache & Rate Limiting |
| Qdrant | 6333 | 1 | ❌ StatefulSet | Vector Database |
| Ollama | 11434 | 1 | ❌ External | LLM Inference |
| Prometheus | 9090 | 1 | ❌ Monitoring | Metrics Collection |

---

## Architecture Patterns

### 1. Microservices Architecture

**Why Microservices?**
- **Independent scaling**: Each service scales based on its own load
- **Technology diversity**: Services can use different languages/frameworks
- **Fault isolation**: Failure in one service doesn't crash the system
- **Team autonomy**: Different teams can own different services
- **Deployment flexibility**: Deploy services independently

**Implementation**:
- Each service is a separate FastAPI application
- Services communicate via HTTP REST APIs
- Service discovery via Kubernetes DNS (e.g., `http://session-manager-service:8005`)
- Shared libraries in `/shared` for code reuse

### 2. API Gateway Pattern

**Gateway Service** acts as the single entry point:
- **Authentication**: JWT token validation
- **Rate Limiting**: Redis-based sliding window (100 req/min per user)
- **Request Routing**: Proxies to appropriate backend service
- **CORS Handling**: Configurable allowed origins
- **Logging & Monitoring**: Centralized request logging

**Benefits**:
- Clients don't need to know about internal service URLs
- Centralized security enforcement
- Easier to add new services without client changes
- Simplified client code

### 3. Database per Service Pattern

Each service owns its data:
- **Session Manager**: Manages session tables
- **Prompt Builder**: Manages prompt templates
- **Knowledge Base**: Manages document metadata
- **Gateway**: Manages user accounts

**Shared PostgreSQL** but logically separated tables:
```sql
-- Gateway tables
users, refresh_tokens

-- Session Manager tables
chat_sessions, chat_messages

-- Prompt Builder tables
prompt_templates, template_sections

-- Knowledge Base tables
documents, document_chunks

-- MCP Server tables
tools, tool_executions
```

**Benefits**:
- Services remain loosely coupled
- Schema changes don't affect other services
- Easier to migrate to separate databases later

### 4. Cache-Aside Pattern

**Redis caching** for performance:
- **Prompt Builder**: Caches compiled templates (~80% hit rate)
- **Session Manager**: Hot storage for active sessions
- **Knowledge Base**: Caches embedding results

**Implementation**:
```python
async def get_compiled_prompt(template_id):
    # 1. Try cache
    cached = await redis_client.get(f"prompt:{template_id}")
    if cached:
        return cached

    # 2. Cache miss - compute
    compiled = await compile_template(template_id)

    # 3. Store in cache
    await redis_client.setex(
        f"prompt:{template_id}",
        ttl=3600,
        value=compiled
    )
    return compiled
```

### 5. Circuit Breaker Pattern

**MCP Server** implements circuit breaker for tool execution:

**States**:
- **CLOSED**: Normal operation, calls go through
- **OPEN**: Too many failures, calls fail immediately
- **HALF_OPEN**: Testing if service recovered

**Configuration**:
```python
failure_threshold: int = 5        # Failures before opening
success_threshold: int = 2        # Successes to close circuit
timeout_seconds: int = 60         # Time before trying again
```

**Implementation**:
```python
class CircuitBreaker:
    async def call(self, func):
        if self.state == CircuitState.OPEN:
            if time.time() < self.next_attempt:
                raise CircuitBreakerOpenError
            self.state = CircuitState.HALF_OPEN

        try:
            result = await func()
            self.on_success()
            return result
        except Exception as e:
            self.on_failure()
            raise
```

### 6. Retry with Exponential Backoff

**Implementation** in MCP Server and Session Manager:
```python
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((HTTPException, TimeoutError))
)
async def call_external_service():
    return await http_client.get(url)
```

**Parameters**:
- **Max attempts**: 3
- **Initial wait**: 1 second
- **Max wait**: 10 seconds
- **Backoff**: Exponential (1s, 2s, 4s, 8s, 10s max)

### 7. Hot/Cold Storage Pattern

**Session Manager** implements dual storage:

**Hot Storage (Redis)**:
- Active sessions (accessed within last hour)
- Fast read/write (< 1ms)
- In-memory, volatile
- TTL-based expiration (1 hour)

**Cold Storage (PostgreSQL)**:
- All sessions (historical data)
- Persistent, durable
- Slower (~ 10ms)
- No automatic expiration

**Flow**:
```
1. Create Session → Write to both Redis + PostgreSQL
2. Get Session → Try Redis → If miss, load from PostgreSQL + cache in Redis
3. Update Session → Update both Redis + PostgreSQL
4. Cleanup → Redis auto-expires, PostgreSQL retains
```

### 8. RAG (Retrieval Augmented Generation)

**Knowledge Base** implements RAG pattern using **LangChain components**:

**Components**:
1. **Document Ingestion (LangChain)**:
   - Chunk documents via **RecursiveCharacterTextSplitter** (512 chars, 50 char overlap)
   - Generate embeddings via **HuggingFaceEmbeddings** (sentence-transformers wrapper)
   - Store in **QdrantVectorStore** (LangChain's native Qdrant integration)

2. **Context Retrieval (LangChain)**:
   - User query → Generate embedding via HuggingFaceEmbeddings
   - Vector search via QdrantVectorStore.similarity_search() (cosine similarity)
   - Retrieve top K chunks (K=5 default)
   - Automatic batching, retry logic, metadata filtering

3. **Response Generation**:
   - Inject retrieved context into LLM prompt
   - LLM generates response with context awareness via LangGraph agent

**Benefits**:
- **LangChain abstraction**: Easy to swap vector stores (Pinecone, Weaviate, etc.)
- **Type safety**: Pydantic models end-to-end
- **Reduces hallucinations**: Grounded responses
- **No fine-tuning required**
- **Easy to update knowledge base**
- **Backward compatible**: Supports both OLD and LANGCHAIN API formats

---

## Microservices Architecture

### Gateway Service (Port 8000)

**Responsibilities**:
- User authentication (JWT)
- Rate limiting (Redis sliding window)
- Request routing to backend services
- CORS handling
- API documentation (Swagger UI)

**Key Components**:
```
gateway/
├── auth/
│   ├── jwt_handler.py       # Token generation/validation
│   └── user_manager.py      # User CRUD operations
├── middleware/
│   └── auth_middleware.py   # JWT validation middleware
├── rate_limit/
│   └── limiter.py           # Redis-based rate limiting
├── routing/
│   └── proxy.py             # HTTP proxy to backend services
└── main.py                  # FastAPI app (426 lines)
```

**Endpoints**:
- `POST /auth/register` - User registration
- `POST /auth/login` - User login (returns JWT)
- `POST /auth/refresh` - Refresh access token
- `POST /auth/logout` - Logout (invalidates refresh token)
- `POST /chat` - Proxy to Chatbot Core
- `GET /sessions` - Proxy to Session Manager

**Authentication Flow**:
```
1. User → POST /auth/login (username, password)
2. Gateway → Verify credentials (PostgreSQL)
3. Gateway → Generate JWT access token (15 min) + refresh token (7 days)
4. Gateway → Store refresh token in PostgreSQL
5. Gateway → Return tokens to user
6. User → Subsequent requests include "Authorization: Bearer <token>"
7. Gateway → Validate JWT → Allow/Deny
```

**Rate Limiting**:
- **Algorithm**: Sliding window counter (Redis)
- **Limit**: 100 requests per minute per user
- **Key**: `rate_limit:{user_id}`
- **Response**: HTTP 429 Too Many Requests if exceeded

### Chatbot Core Service (Port 8001)

**Responsibilities**:
- Conversation orchestration via **LangGraph agent**
- LLM interaction through **LangChain** (ChatOllama, ChatOpenAI, ChatAnthropic)
- Multi-iteration tool calling (automatic via LangGraph)
- Response streaming
- Per-request LLM configuration (temperature, max_tokens)

**Key Components**:
```
chatbot-core/
├── llm/
│   └── factory.py           # LLM Factory (creates BaseChatModel)
├── agent/
│   └── graph.py             # LangGraph agent definition
├── orchestration/
│   └── orchestrator.py      # High-level orchestration logic
└── main.py                  # FastAPI app (323 lines)
```

**LangGraph Architecture**:
The service uses a **state graph** to model conversation flow:
- **Nodes**: Actions (retrieve history, RAG search, LLM call, tool execution)
- **Edges**: Transitions between states
- **State**: Immutable conversation state with messages, context, tools_used

**Conversation Flow (via LangGraph)**:
```
1. Receive user message
2. Retrieve session history (Session Manager)
3. Retrieve RAG context if needed (Knowledge Base)
4. Compile system prompt (Prompt Builder)
5. Initialize LangGraph agent with:
   - LLM (created via LLM Factory with optional temperature/max_tokens)
   - Tools (bound via .bind_tools() from MCP Server)
   - State: messages, context, tools_used
6. Execute agent graph:
   - LangGraph automatically manages tool calling loop
   - State transitions: LLM → Tool Node → LLM (up to 5 iterations)
   - Each tool call appends to conversation state
7. Extract final response from agent state
8. Save to session history (Session Manager)
```

**Key Advantages of LangGraph**:
- Declarative state machine vs imperative loops
- Built-in tool calling orchestration
- State persistence and checkpointing
- Easy to extend with custom nodes

**Tool Calling Loop**:
```python
max_iterations = 5
for iteration in range(max_iterations):
    response = await ollama_client.chat(messages, tools)

    if response.finish_reason == "stop":
        # No tool calls, return response
        return response.message.content

    elif response.finish_reason == "tool_calls":
        # Execute requested tools
        tool_results = await mcp_client.execute_tools(
            response.message.tool_calls
        )

        # Append tool results to messages
        messages.append({
            "role": "tool",
            "content": tool_results
        })
        # Continue to next iteration

    else:
        raise Exception(f"Unexpected finish reason: {response.finish_reason}")
```

### Session Manager Service (Port 8005)

**Responsibilities**:
- Session lifecycle management (create, retrieve, update, delete)
- Hot storage (Redis) for active sessions
- Cold storage (PostgreSQL) for all sessions
- Automatic cleanup of expired sessions

**Key Components**:
```
session-manager/
├── storage/
│   ├── redis_store.py       # Redis operations
│   └── postgres_store.py    # PostgreSQL operations
└── main.py                  # FastAPI app (397 lines)
```

**Session Schema**:
```python
class ChatSession:
    session_id: str              # UUID
    user_id: str                 # User identifier
    created_at: datetime
    updated_at: datetime
    metadata: Dict[str, Any]     # Custom metadata
    messages: List[ChatMessage]  # Conversation history

class ChatMessage:
    message_id: str              # UUID
    role: str                    # "user" | "assistant" | "system"
    content: str
    timestamp: datetime
    metadata: Dict[str, Any]     # Tool calls, reasoning, etc.
```

**Storage Strategy**:
- **Create**: Write to both Redis (TTL=1h) + PostgreSQL
- **Retrieve**: Try Redis → If miss, load from PostgreSQL → Cache in Redis
- **Update**: Update both Redis + PostgreSQL
- **Delete**: Remove from both Redis + PostgreSQL

**Background Tasks**:
```python
@app.on_event("startup")
async def start_cleanup_task():
    # Runs every hour
    schedule.every(1).hour.do(cleanup_expired_sessions)

    # Delete sessions older than 30 days
    await postgres_store.delete_old_sessions(days=30)
```

### Prompt Builder Service (Port 8003)

**Responsibilities**:
- Prompt template management (CRUD)
- Template section management (reusable components)
- Jinja2 template compilation
- Conversion to **ChatPromptTemplate** (LangChain)
- Redis caching of compiled prompts
- Tool descriptions formatting for LLM context

**Key Components**:
```
prompt-builder/
├── templates/
│   ├── manager.py           # Template CRUD
│   └── cache.py             # Redis caching
├── sections/
│   └── manager.py           # Section CRUD
├── compiler.py              # Jinja2 compilation
└── main.py                  # FastAPI app (650+ lines)
```

**Template Structure**:
```python
class PromptTemplate:
    template_id: str
    name: str
    description: str
    template_string: str        # Jinja2 template
    sections: List[TemplateSection]
    is_active: bool
    version: int

class TemplateSection:
    section_id: str
    name: str
    content: str
    priority: int              # 0-100 (higher = first)
    is_required: bool
```

**Template Compilation**:
```python
# Template with sections
template_string = """
{{ system_role }}

{% for section in sections | sort(attribute='priority', reverse=true) %}
{{ section.content }}
{% endfor %}

Current conversation:
{% for msg in history %}
{{ msg.role }}: {{ msg.content }}
{% endfor %}

User: {{ user_message }}
"""

# Compile with context
compiled = jinja_env.from_string(template_string).render(
    system_role="You are a helpful AI assistant.",
    sections=[...],
    history=[...],
    user_message="Hello!"
)
```

**Caching Strategy**:
```python
# Cache key includes template ID + version
cache_key = f"prompt:{template_id}:v{version}"

# Cache compiled templates for 1 hour
await redis.setex(cache_key, ttl=3600, value=compiled)

# Cache hit rate: ~80% (from metrics)
```

### MCP Server Service (Port 8002)

**Responsibilities**:
- Tool registration and discovery (compatible with **LangChain @tool decorator**)
- Tool parameter validation (JSON Schema auto-generated from Python type hints)
- Tool execution with circuit breaker
- Execution statistics and monitoring
- Provides tools to LangGraph agent via `.bind_tools()`

**Key Components**:
```
mcp-server/
├── registry/
│   └── tool_registry.py     # Tool CRUD + discovery
├── tools/
│   ├── validator.py         # JSON Schema validation
│   ├── executor.py          # Tool execution logic
│   └── circuit_breaker.py   # Circuit breaker pattern
└── main.py                  # FastAPI app (550+ lines)
```

**Tool Schema**:
```python
class Tool:
    tool_id: str
    name: str
    description: str
    parameters_schema: Dict[str, Any]  # JSON Schema
    endpoint_url: str
    http_method: str                   # "GET" | "POST"
    timeout_seconds: int
    is_enabled: bool

class ToolExecution:
    execution_id: str
    tool_id: str
    parameters: Dict[str, Any]
    result: Any
    status: str                        # "success" | "failure"
    execution_time_ms: float
    timestamp: datetime
```

**Tool Registration Example**:
```python
# Register a weather tool
tool = {
    "name": "get_weather",
    "description": "Get current weather for a location",
    "parameters_schema": {
        "type": "object",
        "properties": {
            "location": {
                "type": "string",
                "description": "City name"
            },
            "units": {
                "type": "string",
                "enum": ["celsius", "fahrenheit"],
                "default": "celsius"
            }
        },
        "required": ["location"]
    },
    "endpoint_url": "https://api.weather.com/v1/current",
    "http_method": "GET",
    "timeout_seconds": 5
}

tool_id = await mcp_server.register_tool(tool)
```

**Tool Execution Flow**:
```
1. Validate parameters against JSON Schema
2. Check circuit breaker state
3. If CLOSED or HALF_OPEN:
   a. Execute HTTP request to tool endpoint
   b. Record execution metrics
   c. Update circuit breaker on success/failure
4. If OPEN:
   a. Return error immediately (fail fast)
5. Return result or error
```

**Circuit Breaker Configuration**:
```python
failure_threshold: int = 5      # Open after 5 failures
success_threshold: int = 2      # Close after 2 successes in HALF_OPEN
timeout_seconds: int = 60       # Wait 60s before trying again
```

### Knowledge Base Service (Port 8004)

**Responsibilities**:
- Document ingestion and chunking via **RecursiveCharacterTextSplitter**
- Embedding generation via **HuggingFaceEmbeddings** (sentence-transformers wrapper)
- Vector storage via **QdrantVectorStore** (LangChain native integration)
- Semantic search for RAG with backward compatible API

**Key Components**:
```
knowledge-base/
├── embeddings/
│   └── generator.py         # HuggingFaceEmbeddings (LangChain)
├── vector/
│   └── store.py             # QdrantVectorStore (LangChain)
├── processing/
│   └── chunker.py           # RecursiveCharacterTextSplitter (LangChain)
├── storage/
│   └── document_store.py    # PostgreSQL metadata storage
└── main.py                  # FastAPI app (16.6 KB)
```

**LangChain Integration Benefits**:
- Unified interface for vector operations
- Automatic batching and retry logic
- Easy to swap vector stores (Pinecone, Weaviate, etc.)
- Metadata filtering support
- Parameter aliases for backward compatibility (limit→k, min_score→score_threshold)

**Document Ingestion Flow (LangChain)**:
```
1. Receive document (title, content, metadata)
2. Store metadata in PostgreSQL (status="processing")
3. Chunk document via RecursiveCharacterTextSplitter:
   - Chunk size: 512 characters
   - Overlap: 50 characters
   - Separators: ["\n\n", "\n", ". ", " ", ""] (hierarchical)
   - Preserves sentence boundaries intelligently
4. Generate embeddings via HuggingFaceEmbeddings:
   - Model: sentence-transformers/all-MiniLM-L6-v2
   - Dimension: 384
   - Batch size: 32 (automatic batching)
   - Normalize embeddings: True
5. Store vectors via QdrantVectorStore.add_documents():
   - Collection: "chatbot_knowledge"
   - Distance metric: Cosine similarity
   - Automatic metadata mapping
   - Retry logic on failures
6. Update metadata status to "indexed"
```

**Semantic Search Flow (LangChain)**:
```
1. Receive query text (accepts both OLD and LANGCHAIN parameters)
2. Generate query embedding via HuggingFaceEmbeddings
3. Vector search via QdrantVectorStore.similarity_search():
   - k=5 (top K results, also accepts 'limit' for backward compatibility)
   - score_threshold=0.7 (also accepts 'min_score')
   - Automatic metadata filtering support
   - Returns Document[] with metadata
4. Metadata already included in LangChain Document objects
5. Return ranked results with scores
   - Format supports both OLD (limit, min_score) and LANGCHAIN (k, score_threshold)
```

**Embedding Model (LangChain)**:
```python
from langchain_community.embeddings import HuggingFaceEmbeddings

# Initialize embeddings (wraps sentence-transformers)
embeddings = HuggingFaceEmbeddings(
    model_name='sentence-transformers/all-MiniLM-L6-v2',
    model_kwargs={'device': 'cpu'},
    encode_kwargs={'normalize_embeddings': True, 'batch_size': 32}
)

# Generate embeddings
texts = ["Document chunk 1", "Document chunk 2"]
vectors = embeddings.embed_documents(texts)
# vectors = List[List[float]], each inner list has 384 dimensions

# Or embed single query
query_vector = embeddings.embed_query("search query")
```

**Qdrant Vector Store (LangChain)**:
```python
from langchain_community.vectorstores import Qdrant
from langchain.docstore.document import Document
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

# Initialize Qdrant client
client = QdrantClient(url="http://localhost:6333")

# Create collection (one-time setup)
client.create_collection(
    collection_name="chatbot_knowledge",
    vectors_config=VectorParams(size=384, distance=Distance.COSINE)
)

# Initialize LangChain QdrantVectorStore
vectorstore = Qdrant(
    client=client,
    collection_name="chatbot_knowledge",
    embeddings=embeddings  # HuggingFaceEmbeddings instance
)

# Add documents (automatic embedding + storage)
documents = [
    Document(
        page_content="chunk text",
        metadata={"document_id": doc_id, "chunk_index": idx, ...}
    )
]
vectorstore.add_documents(documents)

# Search
results = vectorstore.similarity_search(
    query="search query",
    k=5,
    score_threshold=0.7
)
# Returns List[Document] with metadata
```

---

## Data Flow

### 1. User Authentication Flow

```
User                Gateway              PostgreSQL
  │                    │                    │
  │─── POST /login ───>│                    │
  │                    │─── Query user ───>│
  │                    │<── User data ──────│
  │                    │                    │
  │                    │ (Verify password)  │
  │                    │                    │
  │                    │ (Generate JWT)     │
  │                    │                    │
  │                    │─ Store refresh ──>│
  │<── JWT tokens ─────│                    │
```

### 2. Chat Request Flow (Without Tools)

```
User     Gateway   Chatbot-Core   Session-Mgr   Prompt-Builder   Ollama
  │         │            │              │               │           │
  │─ POST ─>│            │              │               │           │
  │         │─ Validate ->             │               │           │
  │         │─ Route ──>│              │               │           │
  │         │            │─ Get history ───>           │           │
  │         │            │<─ Messages ─────│           │           │
  │         │            │─ Compile prompt ────────────>│          │
  │         │            │<─ Compiled prompt ───────────│          │
  │         │            │─ LLM call ─────────────────────────────>│
  │         │            │<─ Response ──────────────────────────────│
  │         │            │─ Save message ──>           │           │
  │         │            │<─ OK ──────────│            │           │
  │         │<─ Response ─│              │               │           │
  │<─ JSON ─│            │              │               │           │
```

### 3. Chat Request Flow (With Tool Calls)

```
User   Gateway   Core   MCP   Tool-API   Ollama
  │       │       │      │       │         │
  │─ POST ───────>│      │       │         │
  │       │       │─ LLM call ───────────>│
  │       │       │<─ tool_calls ──────────│
  │       │       │      │       │         │
  │       │       │─ Validate params ─>    │         │
  │       │       │<─ OK ──────────│       │         │
  │       │       │─ Execute tool ─>│      │         │
  │       │       │      │─ HTTP ──>│      │         │
  │       │       │      │<─ Result ─│     │         │
  │       │       │<─ Tool result ──│      │         │
  │       │       │      │       │         │
  │       │       │─ LLM call (with result) ────────>│
  │       │       │<─ Final response ─────────────────│
  │       │<─ Response ─│      │       │         │
  │<─ JSON ───────│      │       │         │
```

### 4. RAG-Enhanced Chat Flow

```
User   Gateway   Core   Knowledge-Base   Qdrant   Ollama
  │       │       │            │           │        │
  │─ POST ───────>│            │           │        │
  │       │       │─ Search context ──────>│        │
  │       │       │            │─ Vector ─>│        │
  │       │       │            │<─ Chunks ─│        │
  │       │       │<─ Context chunks ──────│        │
  │       │       │ (Inject into prompt)   │        │
  │       │       │─ LLM call (with RAG) ─────────>│
  │       │       │<─ Context-aware response ──────│
  │       │<─ Response ─│            │           │        │
  │<─ JSON ───────│       │            │           │        │
```

### 5. Document Ingestion Flow

```
Admin   Gateway   Knowledge-Base   PostgreSQL   Qdrant
  │        │             │               │          │
  │─ POST doc ──────────>│               │          │
  │        │             │─ Store meta ─>│         │
  │        │             │<─ doc_id ─────│         │
  │        │             │ (Chunk doc)   │          │
  │        │             │ (Generate embeddings)    │
  │        │             │─ Insert vectors ────────>│
  │        │             │<─ OK ─────────────────────│
  │        │             │─ Update status ──>│      │
  │        │<─ Success ──│               │          │
  │<─ JSON ──────────────│               │          │
```

---

## Technology Stack

### Backend Services
| Component | Technology | Version | Purpose |
|-----------|-----------|---------|---------|
| **Application Framework** | FastAPI | 0.104+ | High-performance async Python web framework |
| **ASGI Server** | Uvicorn | 0.24+ | Production ASGI server |
| **Type Hints** | Pydantic | 2.5+ | Data validation & serialization |
| **HTTP Client** | HTTPX | 0.25+ | Async HTTP client for service-to-service calls |

### Databases
| Component | Technology | Version | Purpose |
|-----------|-----------|---------|---------|
| **Relational DB** | PostgreSQL | 16+ | User accounts, sessions, metadata |
| **Cache / Hot Storage** | Redis | 7.2+ | Session cache, rate limiting, prompt cache |
| **Vector DB** | Qdrant | 1.7+ | Embedding storage, semantic search |

### AI & ML
| Component | Technology | Version | Purpose |
|-----------|-----------|---------|---------|
| **LLM Framework** | LangChain | 0.2.0+ | LLM integration, tools, vector stores, prompts |
| **Agent Orchestration** | LangGraph | 0.1.0+ | State graph-based conversation orchestration |
| **LLM Runtime** | Ollama (ChatOllama) | Latest | Local LLM inference (llama3.1, mistral) |
| **Cloud LLMs** | ChatOpenAI, ChatAnthropic | - | Cloud LLM providers via LangChain |
| **Vector Store** | QdrantVectorStore | - | LangChain integration with Qdrant |
| **Embeddings** | HuggingFaceEmbeddings | - | LangChain wrapper for sentence-transformers |
| **Text Splitter** | RecursiveCharacterTextSplitter | - | LangChain document chunking |
| **Template Engine** | ChatPromptTemplate | - | LangChain prompt templates + Jinja2 |

### Infrastructure
| Component | Technology | Version | Purpose |
|-----------|-----------|---------|---------|
| **Container Runtime** | Docker | 24+ | Containerization |
| **Orchestration** | Kubernetes | 1.24+ | Container orchestration, auto-scaling |
| **Service Mesh** | Kubernetes Services | - | Internal networking & discovery |
| **Ingress** | NGINX Ingress | Latest | External access, TLS termination |

### Monitoring & Observability
| Component | Technology | Version | Purpose |
|-----------|-----------|---------|---------|
| **Metrics** | Prometheus | 2.47+ | Metrics collection & storage |
| **Visualization** | Grafana | 10.2+ | Metrics dashboards |
| **Logging** | Python logging | Built-in | Structured JSON logging |

### Development Tools
| Component | Technology | Version | Purpose |
|-----------|-----------|---------|---------|
| **Package Manager** | pip | 23+ | Python package management |
| **Build Tool** | Make | - | Automation (Makefile) |
| **Compose** | Docker Compose | 2.23+ | Local development orchestration |

---

## Infrastructure Components

### Kubernetes Resources

#### Namespaces
```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: chatbot-ai
  labels:
    environment: production
```

**Purpose**: Logical isolation of all chatbot resources

#### ConfigMaps
```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: chatbot-config
  namespace: chatbot-ai
data:
  # Service URLs
  GATEWAY_URL: "http://gateway-service:8000"
  CHATBOT_CORE_URL: "http://chatbot-core-service:8001"
  # ... (150+ variables)
```

**Purpose**: Centralized configuration for all services

#### Secrets
```yaml
apiVersion: v1
kind: Secret
metadata:
  name: chatbot-secrets
  namespace: chatbot-ai
type: Opaque
stringData:
  POSTGRES_PASSWORD: "your-secure-password"
  JWT_SECRET_KEY: "your-256bit-secret"
```

**Purpose**: Secure storage of sensitive credentials

#### StatefulSets (PostgreSQL, Redis, Qdrant)
```yaml
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: postgres
  namespace: chatbot-ai
spec:
  serviceName: postgres-service
  replicas: 1
  volumeClaimTemplates:
    - metadata:
        name: postgres-storage
      spec:
        accessModes: ["ReadWriteOnce"]
        resources:
          requests:
            storage: 20Gi
```

**Purpose**: Stateful services with persistent storage

**PersistentVolumeClaims**:
- **PostgreSQL**: 20GB (user data, sessions, metadata)
- **Redis**: 10GB (cache, hot storage)
- **Qdrant**: 50GB (vector embeddings)

#### Deployments (Microservices)
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: gateway
  namespace: chatbot-ai
spec:
  replicas: 3
  selector:
    matchLabels:
      app: gateway
  template:
    spec:
      containers:
        - name: gateway
          image: gateway:latest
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
              port: 8000
          readinessProbe:
            httpGet:
              path: /health
              port: 8000
```

**Purpose**: Stateless microservices with auto-scaling

#### Services (Internal Networking)
```yaml
apiVersion: v1
kind: Service
metadata:
  name: gateway-service
  namespace: chatbot-ai
spec:
  type: ClusterIP
  ports:
    - port: 8000
      targetPort: 8000
  selector:
    app: gateway
```

**Purpose**: Service discovery and load balancing

**Service DNS**:
- `gateway-service.chatbot-ai.svc.cluster.local:8000`
- `chatbot-core-service.chatbot-ai.svc.cluster.local:8001`
- Shortened: `gateway-service:8000` (within namespace)

#### Ingress (External Access)
```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: chatbot-ingress
  namespace: chatbot-ai
  annotations:
    nginx.ingress.kubernetes.io/ssl-redirect: "true"
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
spec:
  ingressClassName: nginx
  tls:
    - hosts:
        - chatbot.your-domain.com
      secretName: chatbot-tls-cert
  rules:
    - host: chatbot.your-domain.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: gateway-service
                port:
                  number: 8000
```

**Purpose**: HTTPS external access with TLS

#### HorizontalPodAutoscaler
```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: gateway-hpa
  namespace: chatbot-ai
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: gateway
  minReplicas: 3
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
    - type: Resource
      resource:
        name: memory
        target:
          type: Utilization
          averageUtilization: 80
```

**Purpose**: Automatic scaling based on CPU/Memory

**Scaling Configuration**:
| Service | Min | Max | CPU Target | Memory Target |
|---------|-----|-----|------------|---------------|
| Gateway | 3 | 10 | 70% | 80% |
| Chatbot Core | 2 | 8 | 70% | 80% |
| Session Manager | 2 | 6 | 70% | - |
| Prompt Builder | 2 | 6 | 70% | - |
| MCP Server | 2 | 6 | 70% | - |
| Knowledge Base | 2 | 5 | 70% | 80% |

---

## Security Architecture

### 1. Authentication & Authorization

**JWT-based Authentication**:
- **Access Token**: Short-lived (15 minutes), used for API requests
- **Refresh Token**: Long-lived (7 days), stored in database
- **Token Rotation**: Refresh tokens invalidated after use
- **Token Revocation**: Logout invalidates refresh token

**Token Payload**:
```json
{
  "sub": "user_id",
  "username": "john_doe",
  "exp": 1640000000,
  "iat": 1639999100,
  "type": "access"
}
```

**Password Security**:
- BCrypt hashing (cost factor: 12)
- Minimum password length: 8 characters
- No plaintext password storage

### 2. Rate Limiting

**Redis Sliding Window Algorithm**:
```python
key = f"rate_limit:{user_id}"
current_count = redis.incr(key)
if current_count == 1:
    redis.expire(key, 60)  # 60 seconds

if current_count > 100:
    raise HTTPException(status_code=429, detail="Rate limit exceeded")
```

**Limits**:
- **Authenticated users**: 100 requests/minute
- **Unauthenticated**: Not allowed (all endpoints require auth except /auth/*)

### 3. CORS Configuration

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://your-domain.com"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
```

**Production**: Only allow specific origins (no wildcards)

### 4. Input Validation

**Pydantic Models** for all requests:
```python
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = Field(None, regex=r'^[a-f0-9-]{36}$')

    @validator('message')
    def sanitize_message(cls, v):
        # Remove potential XSS payloads
        return bleach.clean(v)
```

### 5. Network Policies (Kubernetes)

**Restrict Pod-to-Pod Communication**:
```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: gateway-policy
  namespace: chatbot-ai
spec:
  podSelector:
    matchLabels:
      app: gateway
  policyTypes:
    - Ingress
    - Egress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app: ingress-controller
  egress:
    - to:
        - podSelector:
            matchLabels:
              app: chatbot-core
```

### 6. Secret Management

**Development**: Kubernetes Secrets (base64 encoded)
**Production Recommendations**:
- **Sealed Secrets**: Encrypted secrets safe for Git
- **External Secrets Operator**: Sync from external vault
- **HashiCorp Vault**: Centralized secret management
- **Cloud Provider**: AWS Secrets Manager, GCP Secret Manager

### 7. TLS/SSL

**Cert Manager** for automatic certificate management:
```yaml
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: admin@your-domain.com
    privateKeySecretRef:
      name: letsencrypt-prod
    solvers:
      - http01:
          ingress:
            class: nginx
```

**TLS Configuration**:
- TLS 1.2+ only
- Strong cipher suites
- HSTS header enabled
- Certificate auto-renewal (Let's Encrypt)

---

## Scalability & Performance

### 1. Horizontal Pod Autoscaling

**HPA Metrics**:
- **CPU Utilization**: Target 70% average
- **Memory Utilization**: Target 80% average
- **Custom Metrics**: (Future) Request rate, response time

**Scaling Behavior**:
```yaml
behavior:
  scaleDown:
    stabilizationWindowSeconds: 300  # Wait 5 min before scaling down
    policies:
      - type: Percent
        value: 50                     # Scale down by 50% max
        periodSeconds: 60
  scaleUp:
    stabilizationWindowSeconds: 60   # Wait 1 min before scaling up
    policies:
      - type: Percent
        value: 100                    # Double pods quickly
        periodSeconds: 30
```

**Example Scaling Scenario**:
```
Time    Load    Gateway Pods    Action
0:00    Low     3 (min)         -
0:30    High    3 → 6           CPU 80% → Scale up (100%)
1:00    Higher  6 → 10 (max)    CPU 85% → Scale up (capped)
2:00    Medium  10 → 10         Still high, wait
7:00    Low     10 → 5          CPU 30% → Scale down (50%)
12:00   Low     5 → 3           CPU 20% → Scale down to min
```

### 2. Caching Strategy

**Redis Caching Layers**:
1. **Prompt Builder**: Compiled templates (TTL: 1 hour)
2. **Session Manager**: Active sessions (TTL: 1 hour)
3. **Knowledge Base**: Embedding results (TTL: 24 hours)

**Cache Hit Rates** (from metrics):
- Prompt Builder: ~80%
- Session Manager: ~90%
- Knowledge Base: ~60%

**Cache Invalidation**:
- TTL-based expiration (automatic)
- Manual invalidation on update/delete
- Cache warming on service startup

### 3. Database Optimization

**PostgreSQL**:
- **Indexes**: On frequently queried columns (user_id, session_id, etc.)
- **Connection Pooling**: Max 20 connections per service
- **Prepared Statements**: For repeated queries
- **Query Optimization**: EXPLAIN ANALYZE for slow queries

**Example Index**:
```sql
CREATE INDEX idx_sessions_user_id ON chat_sessions(user_id);
CREATE INDEX idx_sessions_created_at ON chat_sessions(created_at DESC);
CREATE INDEX idx_messages_session_id ON chat_messages(session_id);
```

**Redis**:
- **Max Memory**: 2GB limit
- **Eviction Policy**: allkeys-lru (least recently used)
- **Persistence**: AOF (Append Only File) for durability

**Qdrant**:
- **HNSW Index**: Fast approximate nearest neighbor search
- **Quantization**: Reduce memory footprint (future)
- **Sharding**: Distribute across multiple nodes (future)

### 4. Asynchronous Processing

**All services use async/await**:
```python
# FastAPI with async endpoints
@app.post("/chat")
async def chat(request: ChatRequest):
    # Non-blocking I/O
    session = await session_manager.get_session(request.session_id)
    prompt = await prompt_builder.compile(template_id)
    response = await ollama_client.chat(messages)
    await session_manager.save_message(response)
    return response
```

**Benefits**:
- Handle more concurrent requests
- Lower memory usage (vs threads)
- Better resource utilization

### 5. Resource Limits

**CPU & Memory Limits** per service:
```yaml
resources:
  requests:
    memory: "256Mi"   # Guaranteed minimum
    cpu: "250m"       # 0.25 CPU cores
  limits:
    memory: "512Mi"   # Hard limit
    cpu: "1000m"      # 1 CPU core max
```

**Why Limits Matter**:
- Prevent resource starvation
- Enable proper bin-packing (more pods per node)
- Trigger OOMKilled if exceeded (vs crashing entire node)

### 6. Load Balancing

**Kubernetes Service Load Balancing**:
- Round-robin across healthy pods
- Automatic removal of unhealthy pods (readiness probes)
- Session affinity (optional, via `sessionAffinity: ClientIP`)

**NGINX Ingress Load Balancing**:
- Round-robin across Gateway pods
- Connection pooling
- Keep-alive connections

### 7. Performance Benchmarks (Estimated)

| Operation | Latency | Throughput |
|-----------|---------|------------|
| Authentication (JWT validation) | < 5ms | 10,000 req/s |
| Session retrieval (Redis cache hit) | < 10ms | 5,000 req/s |
| Session retrieval (PostgreSQL) | < 50ms | 1,000 req/s |
| Prompt compilation (cache hit) | < 5ms | 10,000 req/s |
| Prompt compilation (miss) | < 100ms | 500 req/s |
| LLM inference (llama3.1:8b) | 2-5s | 10-20 req/s (per instance) |
| Vector search (Qdrant) | < 100ms | 500 req/s |
| Tool execution (HTTP) | 100-500ms | 100 req/s |

**System Throughput** (with auto-scaling):
- **Chat requests**: 100-500 req/s (limited by LLM)
- **Authentication**: 1,000+ req/s
- **Session operations**: 1,000+ req/s

---

## Deployment Strategies

### 1. Rolling Updates

**Kubernetes Default Strategy**:
```yaml
strategy:
  type: RollingUpdate
  rollingUpdate:
    maxUnavailable: 1        # Max pods down during update
    maxSurge: 1              # Max extra pods during update
```

**Process**:
1. Create new pod with updated image
2. Wait for readiness probe to pass
3. Terminate one old pod
4. Repeat until all pods updated

**Benefits**:
- Zero downtime
- Gradual rollout
- Easy rollback

### 2. Blue/Green Deployment

**Manual Process**:
1. Deploy new version with different label (e.g., `version: v2`)
2. Test new version internally
3. Switch Service selector to new version
4. Monitor for issues
5. Delete old version or keep as backup

### 3. Canary Deployment

**Gradual Traffic Shifting**:
1. Deploy new version with 1-2 pods
2. Route 10% of traffic to new version (via Ingress weights)
3. Monitor metrics (error rate, latency)
4. Gradually increase traffic (25%, 50%, 100%)
5. Fully rollout or rollback

---

## Monitoring & Observability

### Prometheus Metrics

**Exposed Metrics** (per service):
```
# HTTP Requests
http_requests_total{method="POST", endpoint="/chat", status="200"}
http_request_duration_seconds{method="POST", endpoint="/chat"}

# Custom Metrics
chatbot_llm_calls_total{model="llama3.1"}
chatbot_tool_executions_total{tool="get_weather", status="success"}
chatbot_cache_hits_total{cache="prompt_builder"}
```

**Prometheus Scraping**:
```yaml
scrape_configs:
  - job_name: 'gateway'
    static_configs:
      - targets: ['gateway-service:9090']
  - job_name: 'chatbot-core'
    static_configs:
      - targets: ['chatbot-core-service:9090']
  # ... (all services)
```

### Grafana Dashboards

**Recommended Dashboards**:
1. **System Overview**: Request rate, latency, error rate
2. **Service Health**: CPU, memory, pod count
3. **LLM Performance**: Inference time, token usage
4. **Cache Performance**: Hit rate, evictions
5. **Database Performance**: Query time, connection pool

---

## Future Enhancements

1. **Multi-tenancy**: Support multiple organizations with data isolation
2. **Streaming Responses**: SSE for real-time LLM token streaming
3. **Advanced RAG**: Hybrid search (vector + BM25), re-ranking
4. **Fine-tuning**: Custom LLM fine-tuning pipeline
5. **A/B Testing**: Compare different prompts/models
6. **Audit Logging**: Compliance and security auditing
7. **Multi-region**: Deploy across multiple data centers
8. **Auto-tuning**: ML-based resource optimization

---

**Made with ❤️ for the Chatbot AI Platform**
