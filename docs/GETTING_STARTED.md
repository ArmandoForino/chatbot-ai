# ChatbotAI Platform - Guida Completa

## Indice

- [1. Getting Started](#1-getting-started)
- [2. Architettura](#2-architettura)
- [3. API Gateway (porta 8000)](#3-api-gateway-porta-8000)
- [4. Chatbot Core (porta 8001)](#4-chatbot-core-porta-8001)
- [5. MCP Server (porta 8002)](#5-mcp-server-porta-8002)
- [6. Prompt Builder (porta 8003)](#6-prompt-builder-porta-8003)
- [7. Knowledge Base (porta 8004)](#7-knowledge-base-porta-8004)
- [8. Session Manager (porta 8005)](#8-session-manager-porta-8005)
- [9. Model Config (porta 8006)](#9-model-config-porta-8006)
- [10. Prompt Classifier (porta 8007)](#10-prompt-classifier-porta-8007)
- [11. Workflow di Utilizzo](#11-workflow-di-utilizzo)
- [12. Esempi Pratici](#12-esempi-pratici)

---

## 1. Getting Started

### 1.1 Prerequisiti

- **Docker** e **Docker Compose** installati
- **Python 3.11+** (per sviluppo locale)
- **Git** per clonare il repository
- Un LLM provider configurato (Ollama, OpenAI, SGLang, etc.)

### 1.2 Quick Start

```bash
# 1. Clona il repository
git clone <repository-url>
cd chatbotAI-langchain

# 2. Crea il file .env (opzionale, per configurazioni custom)
cp .env.example .env

# 3. Avvia tutti i servizi
docker-compose up -d

# 4. Verifica che tutti i servizi siano attivi
docker-compose ps
```

### 1.3 Verifica Health Check

```bash
# Gateway
curl http://localhost:8000/health

# Chatbot Core
curl http://localhost:8001/health

# Altri servizi
curl http://localhost:8002/health  # MCP Server
curl http://localhost:8003/health  # Prompt Builder
curl http://localhost:8004/health  # Knowledge Base
curl http://localhost:8005/health  # Session Manager
curl http://localhost:8006/health  # Model Config
curl http://localhost:8007/health  # Prompt Classifier
```

### 1.4 Primo Utilizzo - Checklist

1. **Registra un utente** (o usa admin/admin123 di default)
2. **Crea una configurazione modello** in Model Config
3. **Crea una sessione**
4. **Invia un messaggio** al chatbot

---

## 2. Architettura

### 2.1 Mappa dei Servizi

```
┌─────────────────────────────────────────────────────────────────────┐
│                         CLIENT                                       │
└─────────────────────────────┬───────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    API GATEWAY (:8000)                               │
│              Auth, Rate Limiting, Routing                            │
└─────────────────────────────┬───────────────────────────────────────┘
                              │
         ┌────────────────────┼────────────────────┐
         │                    │                    │
         ▼                    ▼                    ▼
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
│  CHATBOT CORE   │  │ SESSION MANAGER │  │  KNOWLEDGE BASE │
│     :8001       │  │     :8005       │  │     :8004       │
└────────┬────────┘  └─────────────────┘  └─────────────────┘
         │
    ┌────┼────┬────────────┬─────────────┐
    │    │    │            │             │
    ▼    ▼    ▼            ▼             ▼
┌──────┐┌──────┐┌───────────┐┌───────────┐┌──────────────┐
│ MCP  ││PROMPT││  MODEL    ││  PROMPT   ││  KNOWLEDGE   │
│SERVER││BUILDƐR││  CONFIG   ││ CLASSIFIER││    BASE      │
│:8002 ││:8003 ││  :8006    ││   :8007   ││   :8004      │
└──────┘└──────┘└───────────┘└───────────┘└──────────────┘
```

### 2.2 Porte dei Servizi

| Servizio | Porta | Descrizione |
|----------|-------|-------------|
| Gateway | 8000 | Entry point, autenticazione, rate limiting |
| Chatbot Core | 8001 | Orchestrazione conversazioni, LLM |
| MCP Server | 8002 | Tool calling, plugin |
| Prompt Builder | 8003 | Template prompt, compilazione |
| Knowledge Base | 8004 | RAG, vector search |
| Session Manager | 8005 | Gestione sessioni e history |
| Model Config | 8006 | Configurazioni modelli LLM |
| Prompt Classifier | 8007 | Classificazione e riformulazione prompt |

---

## 3. API Gateway (porta 8000)

Il Gateway e l'unico punto di accesso esterno. Gestisce autenticazione JWT, rate limiting e routing.

### 3.1 Autenticazione

#### POST /auth/register

Registra un nuovo utente.

**Request:**
```json
{
  "username": "string (3-50 caratteri)",
  "password": "string (min 8 caratteri)",
  "email": "string (opzionale, formato email)"
}
```

**Response (201):**
```json
{
  "user_id": "usr_abc123",
  "username": "testuser",
  "email": "test@example.com",
  "role": "user",
  "is_active": true,
  "created_at": "2026-01-31T10:00:00Z"
}
```

---

#### POST /auth/login

Autenticazione utente.

**Request:**
```json
{
  "username": "string",
  "password": "string"
}
```

**Response (200):**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

---

#### POST /auth/refresh

Rinnova access token.

**Request:**
```json
{
  "refresh_token": "string"
}
```

---

### 3.2 Chat via Gateway

#### POST /api/chat

Invia un messaggio al chatbot (richiede autenticazione).

**Headers:**
```
Authorization: Bearer {access_token}
Content-Type: application/json
```

**Request Body - Tutti i Parametri:**

| Parametro | Tipo | Default | Descrizione |
|-----------|------|---------|-------------|
| `message` | string | **required** | Messaggio utente (1-10000 caratteri) |
| `session_id` | string | auto-generated | ID sessione esistente o nuovo |
| `user_id` | string | from token | ID utente (override) |
| `model_name` | string | config default | Nome configurazione modello (da model-config) |
| `enable_rag` | bool | `true` | Abilita ricerca RAG |
| `enable_tools` | bool | `true` | Abilita tool calling MCP |
| `enable_classification` | bool | `false` | Abilita classificazione prompt per RAG |
| `template_id` | string | `"default_chatbot"` | ID template prompt |
| `temperature` | float | model default | Temperatura LLM (0.0-2.0) |
| `max_tokens` | int | model default | Max token risposta (1-32000) |
| `rag_relevance_threshold` | float | `0.5` | Soglia minima rilevanza RAG (0.0-1.0) |
| `require_rag_match` | bool | `false` | Blocca se nessun documento RAG trovato |
| `require_mcp_usage` | bool | `false` | Blocca se nessun tool MCP usato |
| `strict_mode` | bool | `false` | Abilita entrambi require_rag_match e require_mcp_usage |
| `streaming` | bool | `false` | Abilita streaming SSE |
| `context` | object | `{}` | Contesto aggiuntivo per il prompt |

**Esempio Request Completo:**
```json
{
  "message": "Come funziona la macchina del caffe?",
  "session_id": "sess_abc123",
  "model_name": "gpt-4o",
  "enable_rag": true,
  "enable_tools": true,
  "enable_classification": true,
  "template_id": "custom_assistant",
  "temperature": 0.7,
  "max_tokens": 2048,
  "rag_relevance_threshold": 0.6,
  "require_rag_match": false,
  "require_mcp_usage": false,
  "strict_mode": false,
  "context": {
    "user_tier": "premium",
    "language": "it"
  }
}
```

**Response (200):**
```json
{
  "response": "La macchina del caffe funziona...",
  "session_id": "sess_abc123",
  "message_id": "msg_xyz789",
  "model_name": "gpt-4o",
  "tools_used": [
    {
      "tool_name": "search_products",
      "parameters": {"query": "coffee machine"},
      "result": {...},
      "error": null,
      "duration_ms": 120.5
    }
  ],
  "rag_used": true,
  "rag_sources": [
    {
      "document_id": "doc_123",
      "title": "Guida Macchina Caffe",
      "score": 0.89,
      "content": "..."
    }
  ],
  "classification_used": true,
  "classification_result": {
    "original_prompt": "Come funziona la macchina del caffe?",
    "reformulated_prompt": "macchina caffe funzionamento utilizzo",
    "keywords": ["macchina", "caffe", "funzionamento"],
    "query_type": "procedural",
    "confidence": 0.92
  },
  "token_usage": {
    "prompt_tokens": 450,
    "completion_tokens": 280,
    "total_tokens": 730
  },
  "processing_time_ms": 2340.5,
  "timestamp": "2026-01-31T10:30:00Z"
}
```

---

#### POST /api/chat/stream

Chat con streaming SSE.

Stessi parametri di `/api/chat` con `streaming: true` implicito.

**Response:** Server-Sent Events

```
data: {"type": "token", "content": "La"}
data: {"type": "token", "content": " macchina"}
data: {"type": "tool_start", "tool_name": "search_products"}
data: {"type": "tool_end", "tool_name": "search_products", "result": {...}}
data: {"type": "done", "response": "...", "tools_used": [...]}
```

---

### 3.3 Sessioni via Gateway

#### POST /api/sessions

Crea nuova sessione.

**Request:**
```json
{
  "user_id": "string (opzionale)"
}
```

**Response (201):**
```json
{
  "session_id": "sess_abc123",
  "user_id": "user_xyz",
  "created_at": "2026-01-31T10:00:00Z"
}
```

---

#### GET /api/sessions/{session_id}

Ottieni dettagli sessione.

---

#### GET /api/sessions/{session_id}/history

Ottieni history conversazione.

**Response:**
```json
{
  "session_id": "sess_abc123",
  "messages": [
    {"role": "user", "content": "Ciao", "timestamp": "..."},
    {"role": "assistant", "content": "Ciao! Come posso aiutarti?", "timestamp": "..."}
  ],
  "total": 2
}
```

---

#### DELETE /api/sessions/{session_id}

Elimina sessione.

---

## 4. Chatbot Core (porta 8001)

Il cuore del sistema. Orchestrazione conversazioni, integrazione LLM, RAG e tools.

### 4.1 Health Check

#### GET /health

**Response:**
```json
{
  "status": "healthy|degraded|unhealthy",
  "service": "chatbot-core",
  "timestamp": "2026-01-31T10:00:00Z",
  "dependencies": {
    "session_manager": {"status": "healthy"},
    "prompt_builder": {"status": "healthy"},
    "knowledge_base": {"status": "healthy"},
    "mcp_server": {"status": "healthy"},
    "model_config": {"status": "healthy"},
    "prompt_classifier": {"status": "healthy"}
  }
}
```

### 4.2 Chat Diretto (bypass Gateway)

#### POST /chat

Stessi parametri di Gateway `/api/chat`, ma senza autenticazione.

### 4.3 Conversation History

#### GET /conversations/{session_id}

Ottieni history conversazione da chatbot-core diretto.

---

## 5. MCP Server (porta 8002)

Model Context Protocol server per tool calling.

### 5.1 List Tools

#### GET /tools

**Query Parameters:**

| Parametro | Tipo | Default | Descrizione |
|-----------|------|---------|-------------|
| `enabled_only` | bool | `false` | Solo tool abilitati |
| `category` | string | null | Filtra per categoria |
| `page` | int | `1` | Pagina |
| `page_size` | int | `50` | Elementi per pagina |

**Esempio:**
```
GET /tools?enabled_only=true&category=rickandmorty&page_size=100
```

**Response:**
```json
{
  "tools": [
    {
      "tool_id": "tool_123",
      "name": "search_rickandmorty_characters",
      "description": "Cerca personaggi Rick and Morty",
      "category": "rickandmorty",
      "parameters": {
        "type": "object",
        "properties": {
          "name": {"type": "string", "description": "Nome da cercare"}
        },
        "required": ["name"]
      },
      "enabled": true
    }
  ],
  "total": 4,
  "page": 1,
  "page_size": 100
}
```

### 5.2 Execute Tool

#### POST /execute

**Request:**
```json
{
  "tool_name": "string (required)",
  "parameters": {
    "param1": "value1",
    "param2": "value2"
  }
}
```

**Response:**
```json
{
  "success": true,
  "result": {...},
  "execution_time_ms": 150.5,
  "error": null
}
```

### 5.3 Tool Statistics

#### GET /tools/stats

**Response:**
```json
{
  "total_tools": 15,
  "enabled_tools": 12,
  "categories": ["general", "rickandmorty", "weather"],
  "executions_today": 150
}
```

---

## 6. Prompt Builder (porta 8003)

Gestione template prompt con supporto Jinja2.

### 6.1 List Templates

#### GET /templates

**Query Parameters:**

| Parametro | Tipo | Default | Descrizione |
|-----------|------|---------|-------------|
| `page` | int | `1` | Pagina |
| `page_size` | int | `20` | Elementi per pagina |
| `enabled` | bool | null | Filtra per stato |

**Response:**
```json
{
  "templates": [
    {
      "template_id": "default_chatbot",
      "name": "Default Chatbot",
      "description": "Template di default",
      "enabled": true,
      "is_system": true,
      "sections_count": 4,
      "created_at": "2026-01-01T00:00:00Z"
    }
  ],
  "total": 5,
  "page": 1,
  "page_size": 20
}
```

### 6.2 Create Template

#### POST /templates

**Request:**
```json
{
  "template_id": "string (optional, auto-generated)",
  "name": "string (required)",
  "description": "string",
  "is_system": false,
  "sections": [
    {
      "name": "system",
      "type": "system|context|history|human",
      "priority": 100,
      "content": "Static content here",
      "enabled": true
    },
    {
      "name": "rag",
      "type": "context",
      "priority": 90,
      "template": "{% if rag_context %}{{ rag_context }}{% endif %}",
      "enabled": true
    }
  ],
  "metadata": {
    "model": "gpt-4",
    "custom_key": "custom_value"
  }
}
```

### 6.3 Get Template

#### GET /templates/{template_id}

### 6.4 Update Template

#### PATCH /templates/{template_id}

**Request (partial update):**
```json
{
  "description": "Updated description",
  "enabled": true,
  "sections": [...]
}
```

### 6.5 Delete Template

#### DELETE /templates/{template_id}

### 6.6 Compile Prompt

#### POST /compile

Compila un template con contesto dinamico.

**Request:**
```json
{
  "template_id": "string (required)",
  "context": {
    "user_message": "Hello",
    "rag_context": "Relevant documents...",
    "user_name": "Alice"
  },
  "include_tools": true
}
```

**Response:**
```json
{
  "template_id": "default_chatbot",
  "compiled_prompt": "You are a helpful assistant...",
  "sections_used": ["system", "rag", "history", "user"],
  "token_count": 245,
  "tools": [...],
  "cached": false
}
```

### 6.7 Preview Template

#### GET /templates/{template_id}/preview

Anteprima del template senza compilazione.

### 6.8 Validate Template Syntax

#### POST /validate-template

**Request (raw text):**
```
{% if user_message %}User: {{ user_message }}{% endif %}
```

**Response:**
```json
{
  "valid": true,
  "error": null
}
```

### 6.9 Count Tokens

#### POST /count-tokens

**Request:**
```json
{
  "text": "Text to count tokens for"
}
```

**Response:**
```json
{
  "token_count": 7
}
```

### 6.10 Section Management

#### POST /templates/{template_id}/sections

Aggiungi sezione al template.

**Request:**
```json
{
  "name": "custom_section",
  "type": "context",
  "priority": 85,
  "content": "Section content",
  "enabled": true
}
```

#### PATCH /sections/{section_id}

Aggiorna sezione.

#### DELETE /sections/{section_id}

Elimina sezione.

### 6.11 Cache Management

#### DELETE /cache

Svuota cache prompt compilati.

---

## 7. Knowledge Base (porta 8004)

Sistema RAG con vector search.

### 7.1 Add Document

#### POST /api/documents

**Request:**
```json
{
  "title": "string (required)",
  "content": "string (required)",
  "metadata": {
    "category": "string",
    "source": "string",
    "language": "string",
    "custom_field": "any"
  }
}
```

**Response (201):**
```json
{
  "document_id": "doc_abc123",
  "title": "Document Title",
  "chunk_count": 3,
  "created_at": "2026-01-31T10:00:00Z"
}
```

### 7.2 List Documents

#### GET /api/documents

**Query Parameters:**

| Parametro | Tipo | Default | Descrizione |
|-----------|------|---------|-------------|
| `page` | int | `1` | Pagina |
| `page_size` | int | `20` | Elementi per pagina |
| `category` | string | null | Filtra per categoria |

### 7.3 Get Document

#### GET /api/documents/{document_id}

### 7.4 Delete Document

#### DELETE /api/documents/{document_id}

### 7.5 Search Documents (RAG)

#### POST /api/search

**Request:**
```json
{
  "query": "string (required)",
  "limit": 5,
  "score_threshold": 0.5,
  "filter": {
    "category": "string",
    "metadata_key": "value"
  }
}
```

**Response:**
```json
{
  "results": [
    {
      "document_id": "doc_123",
      "chunk_id": "chunk_456",
      "title": "Document Title",
      "content": "Relevant content...",
      "score": 0.89,
      "metadata": {...}
    }
  ],
  "total": 3,
  "query": "original query"
}
```

---

## 8. Session Manager (porta 8005)

Gestione sessioni e history conversazioni.

### 8.1 Create Session

#### POST /sessions

**Request:**
```json
{
  "user_id": "string (optional)"
}
```

**Response (201):**
```json
{
  "session_id": "sess_abc123",
  "user_id": "user_xyz",
  "created_at": "2026-01-31T10:00:00Z",
  "title": null
}
```

### 8.2 Get Session

#### GET /sessions/{session_id}

### 8.3 Update Session

#### PATCH /sessions/{session_id}

**Request:**
```json
{
  "title": "New Session Title"
}
```

### 8.4 Delete Session

#### DELETE /sessions/{session_id}

### 8.5 Add Message

#### POST /sessions/{session_id}/messages

**Request:**
```json
{
  "role": "user|assistant|system",
  "content": "string"
}
```

### 8.6 Get Messages

#### GET /sessions/{session_id}/messages

**Query Parameters:**

| Parametro | Tipo | Default | Descrizione |
|-----------|------|---------|-------------|
| `limit` | int | `50` | Max messaggi da ritornare |
| `before` | datetime | null | Messaggi prima di questa data |

### 8.7 List User Sessions

#### GET /users/{user_id}/sessions

---

## 9. Model Config (porta 8006)

Gestione configurazioni modelli LLM.

### 9.1 Create Config

#### POST /configs

**Request - Tutti i Parametri:**

| Parametro | Tipo | Required | Descrizione |
|-----------|------|----------|-------------|
| `name` | string | Yes | Nome univoco configurazione |
| `provider_type` | string | Yes | `"ollama"`, `"openai"`, `"anthropic"`, `"custom"` |
| `model_name` | string | Yes | Nome modello (es: `"llama3.1:8b"`, `"gpt-4"`) |
| `base_url` | string | No* | URL base API (*required per ollama/custom) |
| `api_key` | string | No* | API key (*required per openai/anthropic) |
| `temperature` | float | No | Default: 0.7 |
| `max_tokens` | int | No | Default: 4096 |
| `is_active` | bool | No | Default: true |
| `extra_config` | object | No | Configurazioni extra |

**Esempio Ollama:**
```json
{
  "name": "ollama-local",
  "provider_type": "ollama",
  "base_url": "http://localhost:11434",
  "model_name": "llama3.1:8b",
  "temperature": 0.7,
  "max_tokens": 4096,
  "is_active": true
}
```

**Esempio OpenAI:**
```json
{
  "name": "openai-gpt4",
  "provider_type": "openai",
  "api_key": "sk-...",
  "model_name": "gpt-4",
  "temperature": 0.7,
  "max_tokens": 4096,
  "is_active": true
}
```

**Esempio SGLang/Custom:**
```json
{
  "name": "sglang-dgx",
  "provider_type": "custom",
  "base_url": "http://sglang.dgx:30000/v1",
  "model_name": "meta-llama/Llama-3.1-8B-Instruct",
  "temperature": 0.7,
  "max_tokens": 4096,
  "is_active": true,
  "extra_config": {
    "api_type": "openai_compatible"
  }
}
```

### 9.2 List Configs

#### GET /configs

**Query Parameters:**

| Parametro | Tipo | Default | Descrizione |
|-----------|------|---------|-------------|
| `active_only` | bool | `false` | Solo configurazioni attive |

### 9.3 Get Config

#### GET /configs/{name}

### 9.4 Update Config

#### PATCH /configs/{name}

**Request (partial update):**
```json
{
  "temperature": 0.8,
  "max_tokens": 8192,
  "is_active": true
}
```

### 9.5 Delete Config

#### DELETE /configs/{name}

### 9.6 Test Connection

#### POST /configs/{name}/test

Testa la connessione al modello.

**Request:**
```json
{
  "test_prompt": "Say hello in one word."
}
```

**Response:**
```json
{
  "success": true,
  "response": "Hello!",
  "latency_ms": 450,
  "error": null
}
```

---

## 10. Prompt Classifier (porta 8007)

Classificazione e riformulazione prompt per ottimizzare RAG.

### 10.1 Get Config

#### GET /config

**Response:**
```json
{
  "default_model": "classifier",
  "temperature": 0.3,
  "max_tokens": 256,
  "available_models": ["classifier", "gpt-4o", "llama3.1:8b"]
}
```

### 10.2 Update Config

#### PATCH /config

**Request:**
```json
{
  "default_model": "string (optional)",
  "temperature": 0.3,
  "max_tokens": 256
}
```

### 10.3 Classify Prompt

#### POST /classify

**Request - Tutti i Parametri:**

| Parametro | Tipo | Default | Descrizione |
|-----------|------|---------|-------------|
| `prompt` | string | **required** | Prompt da classificare (1-10000 caratteri) |
| `model_name` | string | config default | Modello da usare |
| `include_classification` | bool | `true` | Include query_type e confidence |
| `language` | string | `"it"` | Lingua (`"it"`, `"en"`, etc.) |
| `context` | string | null | Contesto aggiuntivo |

**Esempio:**
```json
{
  "prompt": "Come funziona la macchina del caffe?",
  "model_name": "classifier",
  "include_classification": true,
  "language": "it",
  "context": "L'utente sta cercando informazioni su apparecchi domestici"
}
```

**Response:**
```json
{
  "original_prompt": "Come funziona la macchina del caffe?",
  "reformulated_prompt": "macchina caffe funzionamento utilizzo preparazione",
  "keywords": ["macchina", "caffe", "funzionamento", "utilizzo"],
  "query_type": "procedural",
  "confidence": 0.92,
  "model_name": "classifier",
  "processing_time_ms": 245.7,
  "timestamp": "2026-01-31T10:30:00Z"
}
```

**Query Types:**
- `informative` - Richiesta informazioni generali
- `procedural` - Come fare qualcosa
- `comparative` - Confronto tra opzioni
- `definitional` - Definizione di un termine
- `troubleshooting` - Risoluzione problemi
- `conversational` - Chiacchierata generica
- `unknown` - Non classificabile

### 10.4 Classify Batch

#### POST /classify/batch

**Request:**
```json
{
  "prompts": [
    "Come funziona il sistema?",
    "Quali sono i prezzi?",
    "Come posso contattare il supporto?"
  ],
  "model_name": "classifier",
  "include_classification": true
}
```

**Response:**
```json
{
  "results": [
    {
      "original_prompt": "...",
      "reformulated_prompt": "...",
      "keywords": [...],
      "query_type": "...",
      "confidence": 0.9,
      "processing_time_ms": 200
    }
  ],
  "total": 3,
  "successful": 3,
  "failed": 0
}
```

---

## 11. Workflow di Utilizzo

### 11.1 Setup Iniziale

```bash
# 1. Login
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'

# Salva l'access_token dalla risposta

# 2. Crea configurazione modello (se non esiste)
curl -X POST http://localhost:8006/configs \
  -H "Content-Type: application/json" \
  -d '{
    "name": "default",
    "provider_type": "ollama",
    "base_url": "http://localhost:11434",
    "model_name": "llama3.1:8b",
    "temperature": 0.7,
    "max_tokens": 4096,
    "is_active": true
  }'

# 3. Crea sessione
curl -X POST http://localhost:8000/api/sessions \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "my_user"}'

# Salva session_id dalla risposta
```

### 11.2 Chat Standard

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "{session_id}",
    "message": "Ciao, come stai?",
    "model_name": "default",
    "enable_rag": false,
    "enable_tools": false
  }'
```

### 11.3 Chat con RAG

```bash
# Prima aggiungi documenti alla knowledge base
curl -X POST http://localhost:8004/api/documents \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Guida Prodotto",
    "content": "Il nostro prodotto funziona...",
    "metadata": {"category": "products"}
  }'

# Poi fai la chat con RAG
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "{session_id}",
    "message": "Come funziona il prodotto?",
    "model_name": "default",
    "enable_rag": true,
    "enable_tools": false,
    "rag_relevance_threshold": 0.5
  }'
```

### 11.4 Chat con RAG + Classification

```bash
# Configura il classifier prima
curl -X PATCH http://localhost:8007/config \
  -H "Content-Type: application/json" \
  -d '{"default_model": "default"}'

# Chat con classificazione
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "{session_id}",
    "message": "Mi puoi spiegare come funziona la macchina del caffe?",
    "model_name": "default",
    "enable_rag": true,
    "enable_tools": false,
    "enable_classification": true,
    "rag_relevance_threshold": 0.5
  }'
```

### 11.5 Chat con Tool Calling

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "{session_id}",
    "message": "Cerca il personaggio Rick Sanchez",
    "model_name": "default",
    "enable_rag": false,
    "enable_tools": true
  }'
```

### 11.6 Chat Completo (RAG + Tools + Classification)

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "{session_id}",
    "message": "Dammi tutte le informazioni su Rick Sanchez",
    "model_name": "default",
    "enable_rag": true,
    "enable_tools": true,
    "enable_classification": true,
    "rag_relevance_threshold": 0.5
  }'
```

### 11.7 Strict Mode

```bash
# Richiede che ci siano documenti RAG rilevanti
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {access_token}" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "{session_id}",
    "message": "Parlami del prodotto X",
    "model_name": "default",
    "enable_rag": true,
    "enable_tools": false,
    "require_rag_match": true,
    "rag_relevance_threshold": 0.6
  }'

# Se nessun documento ha score >= 0.6, risposta:
# {"blocked": true, "blocked_reason": "no_rag_match", ...}
```

---

## 12. Esempi Pratici

### 12.1 Postman Collections

Il progetto include due collection Postman complete:

1. **postman_collection.json** - Collection generale con tutti gli endpoint
2. **postman_rickandmorty_collection.json** - Esempio pratico con Rick & Morty API

**Variabili Collection:**

| Variabile | Default | Descrizione |
|-----------|---------|-------------|
| `gateway_url` | `http://localhost:8000` | URL Gateway |
| `chatbot_core_url` | `http://localhost:8001` | URL Chatbot Core |
| `mcp_server_url` | `http://localhost:8002` | URL MCP Server |
| `prompt_builder_url` | `http://localhost:8003` | URL Prompt Builder |
| `knowledge_base_url` | `http://localhost:8004` | URL Knowledge Base |
| `session_manager_url` | `http://localhost:8005` | URL Session Manager |
| `model_config_url` | `http://localhost:8006` | URL Model Config |
| `prompt_classifier_url` | `http://localhost:8007` | URL Prompt Classifier |
| `model_name` | `` | Nome modello da usare |
| `access_token` | `` | JWT token (auto-filled dopo login) |
| `session_id` | `` | Session ID (auto-filled) |

### 12.2 Workflow Rick & Morty

```bash
# 1. Setup
# - Login
# - Crea sessione
# - Carica documento Rick & Morty nella KB
# - Crea template custom

# 2. Test RAG Only
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {token}" \
  -d '{
    "session_id": "{session_id}",
    "message": "Chi e Rick Sanchez?",
    "enable_rag": true,
    "enable_tools": false
  }'

# 3. Test MCP Only
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {token}" \
  -d '{
    "session_id": "{session_id}",
    "message": "Cerca il personaggio Morty nell API",
    "enable_rag": false,
    "enable_tools": true
  }'

# 4. Test RAG + MCP + Classification
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer {token}" \
  -d '{
    "session_id": "{session_id}",
    "message": "Vorrei sapere tutto su Jerry Smith",
    "enable_rag": true,
    "enable_tools": true,
    "enable_classification": true,
    "rag_relevance_threshold": 0.4
  }'
```

---

## Appendice: Codici di Errore

| Codice | Descrizione |
|--------|-------------|
| 400 | Bad Request - Parametri invalidi |
| 401 | Unauthorized - Token mancante o invalido |
| 403 | Forbidden - Permessi insufficienti |
| 404 | Not Found - Risorsa non trovata |
| 422 | Unprocessable Entity - Validazione fallita |
| 429 | Too Many Requests - Rate limit superato |
| 500 | Internal Server Error - Errore interno |
| 503 | Service Unavailable - Servizio non disponibile |

---

## Appendice: Variabili d'Ambiente

### Gateway
```env
JWT_SECRET_KEY=change-me-in-production
UPSTREAM_TIMEOUT_SECONDS=30
RATE_LIMIT_PER_USER_REQUESTS=100
RATE_LIMIT_GLOBAL_REQUESTS=1000
```

### Chatbot Core
```env
DEFAULT_MODEL_CONFIG_NAME=default
ENABLE_CLASSIFICATION_DEFAULT=false
PROMPT_CLASSIFIER_URL=http://prompt-classifier:8007
```

### Prompt Classifier
```env
DEFAULT_CLASSIFIER_MODEL=default
DEFAULT_TEMPERATURE=0.3
DEFAULT_MAX_TOKENS=256
```

### Knowledge Base
```env
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
EMBEDDING_DEVICE=cpu
```

---

**Versione Documento:** 1.0
**Data:** 31 Gennaio 2026
**Autore:** ChatbotAI Platform Team
