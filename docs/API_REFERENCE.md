# Chatbot AI Platform - API Reference

Complete API documentation for all microservices. The platform is built on **LangChain** and **LangGraph**, providing a unified interface for LLM interactions, tool calling, and RAG operations.

---

## Table of Contents

- [Authentication](#authentication)
- [Gateway Service (Port 8000)](#gateway-service-port-8000)
- [Chatbot Core Service (Port 8001)](#chatbot-core-service-port-8001)
- [MCP Server Service (Port 8002)](#mcp-server-service-port-8002)
- [Prompt Builder Service (Port 8003)](#prompt-builder-service-port-8003)
- [Knowledge Base Service (Port 8004)](#knowledge-base-service-port-8004)
- [Session Manager Service (Port 8005)](#session-manager-service-port-8005)
- [Error Codes](#error-codes)
- [Rate Limiting](#rate-limiting)

---

## Authentication

All API endpoints (except `/auth/*` routes) require JWT authentication.

### Headers

```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

### Token Types

| Token Type | Lifetime | Purpose | Refresh |
|------------|----------|---------|---------|
| Access Token | 15 minutes | API requests | Yes, via refresh token |
| Refresh Token | 7 days | Obtain new access token | No (must re-login) |

### Token Refresh Flow

```
1. Access token expires → API returns 401
2. Client calls POST /auth/refresh with refresh_token
3. Receive new access_token + new refresh_token
4. Old refresh_token is invalidated
```

---

## Gateway Service (Port 8000)

### Base URL
- **Local**: `http://localhost:8000`
- **Production**: `https://chatbot.your-domain.com`

### Health Check

```http
GET /health
```

**Response**:
```json
{
  "status": "healthy",
  "service": "gateway",
  "version": "1.0.0",
  "timestamp": "2025-01-21T10:30:00Z"
}
```

---

### Authentication Endpoints

#### Register User

```http
POST /auth/register
```

**Request Body**:
```json
{
  "username": "john_doe",
  "email": "john@example.com",
  "password": "SecureP@ss123",
  "full_name": "John Doe"
}
```

**Response** (201 Created):
```json
{
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "username": "john_doe",
  "email": "john@example.com",
  "full_name": "John Doe",
  "created_at": "2025-01-21T10:30:00Z"
}
```

**Validation Rules**:
- `username`: 3-50 chars, alphanumeric + underscore
- `email`: Valid email format
- `password`: Min 8 chars, at least 1 uppercase, 1 lowercase, 1 number
- `full_name`: Optional, max 100 chars

**Error Responses**:
- `400 Bad Request`: Invalid input
- `409 Conflict`: Username or email already exists

---

#### Login

```http
POST /auth/login
```

**Request Body**:
```json
{
  "username": "john_doe",
  "password": "SecureP@ss123"
}
```

**Response** (200 OK):
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "username": "john_doe",
    "email": "john@example.com"
  }
}
```

**Error Responses**:
- `401 Unauthorized`: Invalid credentials
- `429 Too Many Requests`: Rate limit exceeded (5 attempts per minute)

---

#### Refresh Token

```http
POST /auth/refresh
```

**Request Body**:
```json
{
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

**Response** (200 OK):
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 900
}
```

**Notes**:
- Old refresh token is invalidated
- Returns new access_token + new refresh_token

**Error Responses**:
- `401 Unauthorized`: Invalid or expired refresh token

---

#### Logout

```http
POST /auth/logout
```

**Headers**: Requires `Authorization: Bearer <access_token>`

**Request Body**:
```json
{
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

**Response** (200 OK):
```json
{
  "message": "Successfully logged out"
}
```

**Notes**:
- Invalidates the refresh token
- Access token remains valid until expiry (15 min)

---

### Chat Endpoints (Proxy to Chatbot Core)

#### Send Chat Message

```http
POST /chat
```

**Headers**: Requires authentication

**Request Body**:
```json
{
  "message": "Hello, what's the weather like?",
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "stream": false,
  "options": {
    "temperature": 0.7,
    "max_tokens": 1000,
    "use_rag": true,
    "tools_enabled": true
  }
}
```

**Parameters**:
- `message` (required): User message text (1-4000 chars)
- `session_id` (optional): Session UUID (creates new if not provided)
- `stream` (optional): Enable streaming (default: false)
- `options` (optional): LLM generation options

**Response** (200 OK):
```json
{
  "message_id": "789e4567-e89b-12d3-a456-426614174999",
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "role": "assistant",
  "content": "Based on the weather data, it's currently sunny with a temperature of 22°C.",
  "metadata": {
    "model": "llama3.1:8b",
    "tokens_used": 45,
    "execution_time_ms": 1234,
    "tool_calls": [
      {
        "tool": "get_weather",
        "parameters": {"location": "San Francisco"},
        "result": {"temperature": 22, "condition": "sunny"}
      }
    ],
    "rag_context": [
      {
        "document_id": "doc_123",
        "chunk_id": "chunk_456",
        "content": "Weather API documentation...",
        "score": 0.89
      }
    ]
  },
  "timestamp": "2025-01-21T10:30:00Z"
}
```

**Streaming Response** (if `stream: true`):
```
Content-Type: text/event-stream

data: {"type": "start", "session_id": "123e4567..."}

data: {"type": "token", "content": "Based"}

data: {"type": "token", "content": " on"}

data: {"type": "tool_call", "tool": "get_weather", "parameters": {...}}

data: {"type": "tool_result", "result": {...}}

data: {"type": "token", "content": " the"}

data: {"type": "end", "message_id": "789e4567..."}
```

**Error Responses**:
- `400 Bad Request`: Invalid message format
- `401 Unauthorized`: Missing or invalid auth token
- `429 Too Many Requests`: Rate limit exceeded
- `500 Internal Server Error`: LLM or service error

---

### Session Endpoints (Proxy to Session Manager)

#### List Sessions

```http
GET /sessions?limit=10&offset=0
```

**Headers**: Requires authentication

**Query Parameters**:
- `limit` (optional): Number of sessions to return (default: 10, max: 100)
- `offset` (optional): Pagination offset (default: 0)

**Response** (200 OK):
```json
{
  "sessions": [
    {
      "session_id": "123e4567-e89b-12d3-a456-426614174000",
      "created_at": "2025-01-20T10:00:00Z",
      "updated_at": "2025-01-21T10:30:00Z",
      "message_count": 15,
      "metadata": {
        "title": "Weather inquiry",
        "tags": ["weather", "tools"]
      }
    }
  ],
  "total": 42,
  "limit": 10,
  "offset": 0
}
```

---

#### Get Session

```http
GET /sessions/{session_id}
```

**Headers**: Requires authentication

**Response** (200 OK):
```json
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "created_at": "2025-01-20T10:00:00Z",
  "updated_at": "2025-01-21T10:30:00Z",
  "metadata": {
    "title": "Weather inquiry"
  },
  "messages": [
    {
      "message_id": "msg_001",
      "role": "user",
      "content": "Hello",
      "timestamp": "2025-01-20T10:00:00Z"
    },
    {
      "message_id": "msg_002",
      "role": "assistant",
      "content": "Hi! How can I help?",
      "timestamp": "2025-01-20T10:00:05Z"
    }
  ]
}
```

**Error Responses**:
- `404 Not Found`: Session not found
- `403 Forbidden`: Session belongs to another user

---

#### Delete Session

```http
DELETE /sessions/{session_id}
```

**Headers**: Requires authentication

**Response** (200 OK):
```json
{
  "message": "Session deleted successfully"
}
```

---

## Chatbot Core Service (Port 8001)

**Note**: Typically accessed via Gateway. Direct access for internal services only.

**Architecture**: Conversation orchestration powered by **LangGraph agent** with dynamic tool binding via LangChain's `@tool` decorator. The agent manages multi-turn conversations, tool invocations, and RAG context injection.

### Base URL
- **Internal**: `http://chatbot-core-service:8001`

---

### Chat

```http
POST /chat
```

**Request Body**:
```json
{
  "message": "What's the weather?",
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "options": {
    "temperature": 0.7,
    "max_tokens": 1000,
    "model": "llama3.1:8b",
    "use_rag": true,
    "tools_enabled": true
  }
}
```

**Response**: Same as Gateway `/chat` endpoint

---

### Available Tools

```http
GET /tools
```

**Response** (200 OK):
```json
{
  "tools": [
    {
      "tool_id": "tool_001",
      "name": "get_weather",
      "description": "Get current weather for a location",
      "parameters": {
        "type": "object",
        "properties": {
          "location": {
            "type": "string",
            "description": "City name"
          }
        },
        "required": ["location"]
      }
    }
  ],
  "count": 1
}
```

---

## MCP Server Service (Port 8002)

### Base URL
- **Internal**: `http://mcp-server-service:8002`

**Architecture**: Tools are created using LangChain's **@tool decorator**, which automatically generates JSON schemas from Python type hints and integrates seamlessly with LangGraph agents. The service manages tool registry, execution, and circuit breaker patterns.

---

### Register Tool

```http
POST /tools
```

**Request Body**:
```json
{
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
  "timeout_seconds": 5,
  "is_enabled": true
}
```

**Response** (201 Created):
```json
{
  "tool_id": "550e8400-e29b-41d4-a716-446655440001",
  "name": "get_weather",
  "created_at": "2025-01-21T10:30:00Z",
  "is_enabled": true
}
```

**Validation**:
- `name`: 1-100 chars, alphanumeric + underscore
- `parameters_schema`: Valid JSON Schema
- `endpoint_url`: Valid HTTP/HTTPS URL
- `http_method`: GET, POST, PUT, PATCH, DELETE
- `timeout_seconds`: 1-60 seconds

---

### List Tools

```http
GET /tools?enabled_only=true
```

**Query Parameters**:
- `enabled_only` (optional): Only return enabled tools (default: false)

**Response** (200 OK):
```json
{
  "tools": [
    {
      "tool_id": "tool_001",
      "name": "get_weather",
      "description": "Get current weather",
      "is_enabled": true,
      "created_at": "2025-01-21T10:00:00Z"
    }
  ],
  "count": 1
}
```

---

### Get Tool

```http
GET /tools/{tool_id}
```

**Response** (200 OK):
```json
{
  "tool_id": "tool_001",
  "name": "get_weather",
  "description": "Get current weather for a location",
  "parameters_schema": {...},
  "endpoint_url": "https://api.weather.com/v1/current",
  "http_method": "GET",
  "timeout_seconds": 5,
  "is_enabled": true,
  "created_at": "2025-01-21T10:00:00Z",
  "updated_at": "2025-01-21T10:00:00Z",
  "execution_stats": {
    "total_executions": 145,
    "successful_executions": 138,
    "failed_executions": 7,
    "average_execution_time_ms": 234
  }
}
```

---

### Execute Tool

```http
POST /tools/{tool_id}/execute
```

**Request Body**:
```json
{
  "parameters": {
    "location": "San Francisco",
    "units": "celsius"
  }
}
```

**Response** (200 OK):
```json
{
  "execution_id": "exec_12345",
  "tool_id": "tool_001",
  "status": "success",
  "result": {
    "temperature": 22,
    "condition": "sunny",
    "humidity": 65
  },
  "execution_time_ms": 234,
  "timestamp": "2025-01-21T10:30:00Z"
}
```

**Error Response** (Circuit Breaker Open):
```json
{
  "execution_id": "exec_12346",
  "tool_id": "tool_001",
  "status": "circuit_breaker_open",
  "error": "Circuit breaker is open due to recent failures. Will retry after 60 seconds.",
  "timestamp": "2025-01-21T10:30:00Z"
}
```

---

### Update Tool

```http
PUT /tools/{tool_id}
```

**Request Body**: Same as register (partial updates allowed)

**Response** (200 OK):
```json
{
  "tool_id": "tool_001",
  "message": "Tool updated successfully"
}
```

---

### Delete Tool

```http
DELETE /tools/{tool_id}
```

**Response** (200 OK):
```json
{
  "message": "Tool deleted successfully"
}
```

---

### Tool Execution Stats

```http
GET /tools/{tool_id}/stats
```

**Response** (200 OK):
```json
{
  "tool_id": "tool_001",
  "name": "get_weather",
  "stats": {
    "total_executions": 1000,
    "successful_executions": 950,
    "failed_executions": 50,
    "success_rate": 0.95,
    "average_execution_time_ms": 234,
    "p50_latency_ms": 210,
    "p95_latency_ms": 450,
    "p99_latency_ms": 890,
    "circuit_breaker_state": "CLOSED",
    "last_execution": "2025-01-21T10:30:00Z"
  }
}
```

---

## Prompt Builder Service (Port 8003)

### Base URL
- **Internal**: `http://prompt-builder-service:8003`

**Architecture**: Templates are compiled from Jinja2 to **ChatPromptTemplate** (LangChain), converting sections into typed message objects (SystemMessage, HumanMessage, MessagesPlaceholder) for LLM consumption. This enables type-safe prompt construction and conversation history management.

---

### Create Template

```http
POST /templates
```

**Request Body**:
```json
{
  "name": "Customer Support Agent",
  "description": "Template for customer support conversations",
  "template_string": "You are a helpful customer support agent.\n\n{{ instructions }}\n\n{% for msg in history %}\n{{ msg.role }}: {{ msg.content }}\n{% endfor %}",
  "is_active": true,
  "metadata": {
    "category": "support",
    "language": "en"
  }
}
```

**Response** (201 Created):
```json
{
  "template_id": "550e8400-e29b-41d4-a716-446655440002",
  "name": "Customer Support Agent",
  "version": 1,
  "created_at": "2025-01-21T10:30:00Z"
}
```

---

### List Templates

```http
GET /templates?active_only=true
```

**Query Parameters**:
- `active_only` (optional): Only return active templates (default: false)

**Response** (200 OK):
```json
{
  "templates": [
    {
      "template_id": "tmpl_001",
      "name": "Customer Support Agent",
      "description": "Template for customer support",
      "is_active": true,
      "version": 1,
      "created_at": "2025-01-21T10:00:00Z"
    }
  ],
  "count": 1
}
```

---

### Get Template

```http
GET /templates/{template_id}
```

**Response** (200 OK):
```json
{
  "template_id": "tmpl_001",
  "name": "Customer Support Agent",
  "description": "Template for customer support",
  "template_string": "You are a helpful...",
  "is_active": true,
  "version": 1,
  "sections": [
    {
      "section_id": "sec_001",
      "name": "instructions",
      "content": "Be polite and helpful",
      "priority": 100,
      "is_required": true
    }
  ],
  "created_at": "2025-01-21T10:00:00Z",
  "updated_at": "2025-01-21T10:00:00Z"
}
```

---

### Compile Template

```http
POST /templates/{template_id}/compile
```

**Request Body**:
```json
{
  "context": {
    "instructions": "Help the user with their order",
    "history": [
      {"role": "user", "content": "Where is my order?"},
      {"role": "assistant", "content": "Let me check..."}
    ],
    "custom_data": {
      "user_name": "John",
      "order_id": "ORD-12345"
    }
  }
}
```

**Response** (200 OK):
```json
{
  "template_id": "tmpl_001",
  "compiled_prompt": "You are a helpful customer support agent.\n\nHelp the user with their order\n\nuser: Where is my order?\nassistant: Let me check...",
  "token_count": 42,
  "cached": false,
  "compilation_time_ms": 12
}
```

**Notes**:
- Compiled prompts are cached in Redis (TTL: 1 hour)
- Token count uses tiktoken (cl100k_base encoding)

---

### Add Template Section

```http
POST /templates/{template_id}/sections
```

**Request Body**:
```json
{
  "name": "safety_guidelines",
  "content": "Never share personal information",
  "priority": 90,
  "is_required": true
}
```

**Response** (201 Created):
```json
{
  "section_id": "sec_002",
  "name": "safety_guidelines",
  "created_at": "2025-01-21T10:30:00Z"
}
```

---

### Template Statistics

```http
GET /templates/{template_id}/stats
```

**Response** (200 OK):
```json
{
  "template_id": "tmpl_001",
  "stats": {
    "total_compilations": 5000,
    "cache_hits": 4000,
    "cache_misses": 1000,
    "cache_hit_rate": 0.80,
    "average_compilation_time_ms": 15,
    "average_token_count": 450
  }
}
```

---

## Knowledge Base Service (Port 8004)

### Base URL
- **Internal**: `http://knowledge-base-service:8004`

**Architecture**: RAG implementation using LangChain's **QdrantVectorStore** for semantic search with **HuggingFaceEmbeddings** (sentence-transformers/all-MiniLM-L6-v2, 384 dimensions). Documents are chunked via **RecursiveCharacterTextSplitter** (512 chars, 50 overlap) for optimal retrieval.

**Parameter Compatibility**: The API supports both OLD format (`limit`, `min_score`) and LANGCHAIN format (`k`, `score_threshold`) for backward compatibility. Internally, all operations use LangChain's native methods.

---

### Ingest Document

```http
POST /documents
```

**Request Body**:
```json
{
  "title": "Product Documentation",
  "content": "This is a comprehensive guide to our product features...",
  "source": "docs.example.com/products",
  "metadata": {
    "category": "documentation",
    "author": "John Doe",
    "version": "2.0"
  }
}
```

**Response** (201 Created):
```json
{
  "document_id": "doc_12345",
  "title": "Product Documentation",
  "status": "indexing",
  "chunks_created": 12,
  "created_at": "2025-01-21T10:30:00Z",
  "message": "Document is being indexed. This may take a few seconds."
}
```

**Notes**:
- Document is chunked (512 chars, 50 overlap)
- Embeddings are generated asynchronously
- Status transitions: `pending` → `indexing` → `indexed`

---

### List Documents

```http
GET /documents?status=indexed&limit=10&offset=0
```

**Query Parameters**:
- `status` (optional): Filter by status (pending, indexing, indexed, failed)
- `limit` (optional): Results per page (default: 10, max: 100)
- `offset` (optional): Pagination offset (default: 0)

**Response** (200 OK):
```json
{
  "documents": [
    {
      "document_id": "doc_12345",
      "title": "Product Documentation",
      "source": "docs.example.com/products",
      "status": "indexed",
      "chunks_count": 12,
      "created_at": "2025-01-21T10:00:00Z",
      "metadata": {
        "category": "documentation"
      }
    }
  ],
  "total": 42,
  "limit": 10,
  "offset": 0
}
```

---

### Get Document

```http
GET /documents/{document_id}
```

**Response** (200 OK):
```json
{
  "document_id": "doc_12345",
  "title": "Product Documentation",
  "content": "This is a comprehensive guide...",
  "source": "docs.example.com/products",
  "status": "indexed",
  "chunks_count": 12,
  "created_at": "2025-01-21T10:00:00Z",
  "updated_at": "2025-01-21T10:00:05Z",
  "metadata": {
    "category": "documentation",
    "author": "John Doe"
  }
}
```

---

### Semantic Search

```http
POST /search
```

**Request Body**:
```json
{
  "query": "How do I reset my password?",
  "top_k": 5,
  "score_threshold": 0.7,
  "filters": {
    "category": "documentation"
  }
}
```

**Parameters**:
- `query` (required): Search query text
- `top_k` (optional): Number of results to return (default: 5, max: 20)
- `score_threshold` (optional): Minimum similarity score (default: 0.7)
- `filters` (optional): Metadata filters

**Response** (200 OK):
```json
{
  "query": "How do I reset my password?",
  "results": [
    {
      "chunk_id": "chunk_789",
      "document_id": "doc_12345",
      "content": "To reset your password, go to Settings > Security > Reset Password...",
      "score": 0.92,
      "metadata": {
        "document_title": "Product Documentation",
        "chunk_index": 5,
        "category": "documentation"
      }
    },
    {
      "chunk_id": "chunk_790",
      "document_id": "doc_12346",
      "content": "Password requirements: minimum 8 characters...",
      "score": 0.85,
      "metadata": {
        "document_title": "Security Guide",
        "chunk_index": 2
      }
    }
  ],
  "count": 2,
  "execution_time_ms": 45
}
```

---

### Bulk Ingest

```http
POST /documents/bulk
```

**Request Body**:
```json
{
  "documents": [
    {
      "title": "Doc 1",
      "content": "Content 1...",
      "source": "source1.com"
    },
    {
      "title": "Doc 2",
      "content": "Content 2...",
      "source": "source2.com"
    }
  ]
}
```

**Response** (202 Accepted):
```json
{
  "message": "Bulk ingestion started",
  "total_documents": 2,
  "job_id": "job_12345",
  "estimated_time_seconds": 15
}
```

---

### Delete Document

```http
DELETE /documents/{document_id}
```

**Response** (200 OK):
```json
{
  "message": "Document and all associated chunks deleted successfully"
}
```

**Notes**:
- Deletes document metadata from PostgreSQL
- Deletes all chunk vectors from Qdrant

---

### Collection Stats

```http
GET /stats
```

**Response** (200 OK):
```json
{
  "total_documents": 150,
  "total_chunks": 3420,
  "indexed_documents": 148,
  "pending_documents": 2,
  "failed_documents": 0,
  "storage_usage_mb": 245,
  "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
  "embedding_dimension": 384
}
```

---

## Session Manager Service (Port 8005)

### Base URL
- **Internal**: `http://session-manager-service:8005`

**Architecture**: Session storage uses **RedisChatMessageHistory** pattern from LangChain for hot storage (active sessions) with PostgreSQL cold storage (archived sessions). Messages are stored in LangChain-compatible format (HumanMessage, AIMessage, SystemMessage) for seamless agent integration.

---

### Create Session

```http
POST /sessions
```

**Request Body**:
```json
{
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "metadata": {
    "title": "Weather inquiry",
    "tags": ["weather", "tools"]
  }
}
```

**Response** (201 Created):
```json
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "created_at": "2025-01-21T10:30:00Z",
  "metadata": {
    "title": "Weather inquiry"
  }
}
```

---

### Get Session

```http
GET /sessions/{session_id}
```

**Response** (200 OK):
```json
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "created_at": "2025-01-21T10:00:00Z",
  "updated_at": "2025-01-21T10:30:00Z",
  "metadata": {
    "title": "Weather inquiry"
  },
  "messages": [
    {
      "message_id": "msg_001",
      "role": "user",
      "content": "What's the weather?",
      "timestamp": "2025-01-21T10:00:00Z"
    },
    {
      "message_id": "msg_002",
      "role": "assistant",
      "content": "Let me check...",
      "timestamp": "2025-01-21T10:00:05Z",
      "metadata": {
        "tool_calls": [...]
      }
    }
  ],
  "storage_source": "redis"
}
```

**Notes**:
- `storage_source`: "redis" (hot) or "postgres" (cold)
- Redis cache hit returns session in < 10ms
- PostgreSQL fallback takes ~50ms

---

### Add Message

```http
POST /sessions/{session_id}/messages
```

**Request Body**:
```json
{
  "role": "user",
  "content": "Hello!",
  "metadata": {
    "client_timestamp": "2025-01-21T10:30:00Z"
  }
}
```

**Response** (201 Created):
```json
{
  "message_id": "msg_003",
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "role": "user",
  "content": "Hello!",
  "timestamp": "2025-01-21T10:30:00Z"
}
```

---

### List Sessions

```http
GET /sessions?user_id=550e8400&limit=10&offset=0
```

**Query Parameters**:
- `user_id` (required): User identifier
- `limit` (optional): Results per page (default: 10, max: 100)
- `offset` (optional): Pagination offset (default: 0)

**Response** (200 OK):
```json
{
  "sessions": [
    {
      "session_id": "123e4567-e89b-12d3-a456-426614174000",
      "created_at": "2025-01-20T10:00:00Z",
      "updated_at": "2025-01-21T10:30:00Z",
      "message_count": 15,
      "metadata": {
        "title": "Weather inquiry"
      }
    }
  ],
  "total": 42,
  "limit": 10,
  "offset": 0
}
```

---

### Update Session Metadata

```http
PATCH /sessions/{session_id}
```

**Request Body**:
```json
{
  "metadata": {
    "title": "Updated title",
    "archived": true
  }
}
```

**Response** (200 OK):
```json
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "message": "Session updated successfully"
}
```

---

### Delete Session

```http
DELETE /sessions/{session_id}
```

**Response** (200 OK):
```json
{
  "message": "Session deleted successfully"
}
```

**Notes**:
- Deletes from both Redis and PostgreSQL
- Cascade deletes all associated messages

---

### Session Statistics

```http
GET /stats?user_id=550e8400
```

**Query Parameters**:
- `user_id` (optional): Filter by user

**Response** (200 OK):
```json
{
  "total_sessions": 150,
  "active_sessions": 12,
  "total_messages": 4520,
  "storage": {
    "redis_sessions": 12,
    "postgres_sessions": 150,
    "cache_hit_rate": 0.89
  }
}
```

---

## Error Codes

### Standard HTTP Status Codes

| Code | Meaning | When Used |
|------|---------|-----------|
| 200 | OK | Successful GET/PUT/PATCH/DELETE |
| 201 | Created | Successful POST (resource created) |
| 202 | Accepted | Async operation started |
| 400 | Bad Request | Invalid input/validation error |
| 401 | Unauthorized | Missing or invalid auth token |
| 403 | Forbidden | Valid token but insufficient permissions |
| 404 | Not Found | Resource doesn't exist |
| 409 | Conflict | Resource already exists (e.g., duplicate username) |
| 422 | Unprocessable Entity | Semantic validation error |
| 429 | Too Many Requests | Rate limit exceeded |
| 500 | Internal Server Error | Server-side error |
| 502 | Bad Gateway | Upstream service error |
| 503 | Service Unavailable | Service temporarily down |

### Error Response Format

All errors follow this structure:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid request parameters",
    "details": [
      {
        "field": "email",
        "issue": "Invalid email format"
      }
    ],
    "request_id": "req_12345",
    "timestamp": "2025-01-21T10:30:00Z"
  }
}
```

### Error Codes Reference

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `VALIDATION_ERROR` | 400 | Request validation failed |
| `AUTHENTICATION_FAILED` | 401 | Invalid credentials |
| `TOKEN_EXPIRED` | 401 | JWT token expired |
| `TOKEN_INVALID` | 401 | Malformed or invalid JWT |
| `INSUFFICIENT_PERMISSIONS` | 403 | User lacks required permissions |
| `RESOURCE_NOT_FOUND` | 404 | Requested resource doesn't exist |
| `RESOURCE_ALREADY_EXISTS` | 409 | Duplicate resource (username, email) |
| `RATE_LIMIT_EXCEEDED` | 429 | Too many requests |
| `LLM_ERROR` | 500 | LLM generation error |
| `DATABASE_ERROR` | 500 | Database connection/query error |
| `SERVICE_UNAVAILABLE` | 503 | Service temporarily unavailable |
| `CIRCUIT_BREAKER_OPEN` | 503 | Circuit breaker open (too many failures) |

---

## Rate Limiting

### Rate Limit Headers

All responses include rate limit information:

```http
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 87
X-RateLimit-Reset: 1640000060
```

- `X-RateLimit-Limit`: Total requests allowed per window
- `X-RateLimit-Remaining`: Requests remaining in current window
- `X-RateLimit-Reset`: Unix timestamp when window resets

### Rate Limit Response (429)

```json
{
  "error": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "Rate limit exceeded. Try again in 42 seconds.",
    "details": {
      "limit": 100,
      "window_seconds": 60,
      "retry_after_seconds": 42
    }
  }
}
```

### Rate Limits by Endpoint

| Endpoint | Limit | Window | Notes |
|----------|-------|--------|-------|
| `POST /auth/login` | 5 req | 1 minute | Per IP address |
| `POST /auth/register` | 3 req | 1 hour | Per IP address |
| `POST /chat` | 100 req | 1 minute | Per authenticated user |
| All other endpoints | 100 req | 1 minute | Per authenticated user |

---

## Pagination

All list endpoints support pagination:

### Query Parameters
- `limit`: Results per page (default: 10, max: 100)
- `offset`: Starting position (default: 0)

### Example Request
```http
GET /sessions?limit=20&offset=40
```

### Response
```json
{
  "sessions": [...],
  "total": 150,
  "limit": 20,
  "offset": 40,
  "has_more": true,
  "next_offset": 60
}
```

---

## Filtering & Sorting

### Filtering

Most list endpoints support filtering via query parameters:

```http
GET /documents?status=indexed&category=documentation
```

### Sorting

Use `sort_by` and `sort_order`:

```http
GET /sessions?sort_by=created_at&sort_order=desc
```

- `sort_order`: `asc` (ascending) or `desc` (descending)

---

## Webhooks (Future)

Future versions will support webhooks for async events:

- Session created
- Message received
- Document indexed
- Tool execution completed

---

## API Versioning

Current version: `v1` (implicit in all endpoints)

Future versions will use URL versioning:
- Current: `/auth/login`
- Future: `/v2/auth/login`

---

## Interactive API Documentation

Each service exposes interactive Swagger UI documentation:

- **Gateway**: http://localhost:8000/docs
- **Chatbot Core**: http://localhost:8001/docs
- **MCP Server**: http://localhost:8002/docs
- **Prompt Builder**: http://localhost:8003/docs
- **Knowledge Base**: http://localhost:8004/docs
- **Session Manager**: http://localhost:8005/docs

**ReDoc** (alternative UI) available at `/redoc` on each service.

---

## LangChain Integration Notes

### Unified LLM Interface (BaseChatModel)

All LLM operations use LangChain's **BaseChatModel** abstraction, providing consistent behavior across providers:

**Supported Providers**:
- **Ollama** (local development) - via `ChatOllama`
- **OpenAI API** (cloud) - via `ChatOpenAI`
- **SGLang** (DGX production) - via `ChatOpenAI` with custom base_url
- **Anthropic** (future) - via `ChatAnthropic`

**Configuration**: Set via environment variables (`LLM_PROVIDER`, `OPENAI_MODEL`, `OLLAMA_MODEL`, etc.) - see [LLM_PROVIDERS.md](LLM_PROVIDERS.md)

### Tool Schema Generation

Tools use LangChain's **@tool decorator** for automatic schema generation:

```python
from langchain.tools import tool

@tool
def get_weather(location: str, units: str = "celsius") -> dict:
    """Get weather for a location.

    Args:
        location: City name
        units: Temperature units (celsius or fahrenheit)
    """
    # Implementation
```

**Benefits**:
- Type hints → JSON Schema conversion
- Docstrings → tool descriptions for LLM
- Automatic parameter validation
- Direct binding to LangGraph agents

### RAG Parameter Compatibility

Knowledge Base API supports both OLD and LANGCHAIN parameter formats:

| OLD Format | LANGCHAIN Format | Description |
|-----------|------------------|-------------|
| `limit` | `k` | Number of results |
| `min_score` | `score_threshold` | Minimum similarity |

**Example**:
```json
// Both work (mapped internally):
{"query": "test", "limit": 5, "min_score": 0.7}
{"query": "test", "k": 5, "score_threshold": 0.7}
```

### Message Format

Session messages use LangChain message types internally:
- **User messages** → `HumanMessage`
- **Assistant messages** → `AIMessage`
- **System messages** → `SystemMessage`

The API transparently converts between REST JSON and LangChain types.

### Prompt Template Output

Prompt Builder's `/compile` endpoint can return both formats:

**Query Parameter**: `?format=langchain`

**Response**:
```json
{
  "compiled_prompt": "...",  // String (default)
  "chat_prompt_template": {  // ChatPromptTemplate (if format=langchain)
    "messages": [
      {"type": "system", "content": "..."},
      {"type": "human", "content": "{user_input}"},
      {"type": "placeholder", "variable_name": "history"}
    ]
  }
}
```

### Token Usage Tracking

LangChain's response metadata includes token usage when available (OpenAI, Anthropic):

```json
{
  "metadata": {
    "token_usage": {
      "prompt_tokens": 120,
      "completion_tokens": 45,
      "total_tokens": 165
    }
  }
}
```

### For Developers

- **Tool Development**: See [MCP_SERVER_GUIDE.md](MCP_SERVER_GUIDE.md)
- **Prompt Templates**: See [PROMPT_BUILDER_GUIDE.md](PROMPT_BUILDER_GUIDE.md)
- **RAG Implementation**: See [KNOWLEDGE_BASE_DEEP_DIVE.md](KNOWLEDGE_BASE_DEEP_DIVE.md)
- **LLM Configuration**: See [LLM_PROVIDERS.md](LLM_PROVIDERS.md)

---

**For more information, see**:
- [Architecture Documentation](ARCHITECTURE.md)
- [Deployment Guide](DEPLOYMENT.md)
- [Quick Start Guide](../QUICK_START.md)
- [Development Guide](DEVELOPMENT.md)
- [LangChain Migration Architecture](../LANGCHAIN_MIGRATION_ARCHITECTURE.md)

---

**Made with ❤️ for the Chatbot AI Platform**
