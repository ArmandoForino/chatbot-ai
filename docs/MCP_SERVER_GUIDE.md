# MCP Server - Guida Completa

## 📋 Indice
1. [Cos'è il MCP Server](#cosè-il-mcp-server)
2. [Architettura](#architettura)
3. [Come Funziona](#come-funziona)
4. [Registrare un Tool](#registrare-un-tool)
5. [Eseguire un Tool](#eseguire-un-tool)
6. [Handler Personalizzati](#handler-personalizzati)
7. [Circuit Breaker](#circuit-breaker)
8. [Esempi Pratici](#esempi-pratici)

---

## Cos'è il MCP Server

Il **MCP Server** (Model Context Protocol) è un servizio che permette all'LLM di **chiamare API esterne** per ottenere dati in tempo reale.

**Implementazione:** Il sistema utilizza il **LangChain @tool decorator** per creare tools type-safe con schema generation automatica dai Python type hints. I tools vengono poi collegati al LangGraph agent tramite `.bind_tools()`, permettendo al modello di decidere autonomamente quando invocarli.

### 🎯 Scopo
Estendere le capacità del chatbot permettendogli di:
- Cercare informazioni su web API
- Eseguire operazioni su sistemi esterni
- Ottenere dati aggiornati (meteo, notizie, database, ecc.)
- **Function calling nativo** - Il LLM chiama tools automaticamente quando necessario

### 📦 Componenti
```
mcp-server/
├── main.py                  # FastAPI app + endpoints
├── models.py                # Request/Response models
├── config.py                # Configurazione
├── registry/
│   └── tool_registry.py     # Registro tools (PostgreSQL)
├── tools/
│   ├── executor.py          # Esecuzione tools
│   ├── validator.py         # Validazione parametri
│   ├── circuit_breaker.py   # Protezione da fallimenti
│   └── rickandmorty_handler.py  # Handler custom
└── api_clients/
    └── http_client.py       # Client HTTP generico
```

---

## Architettura

```
┌─────────────────────────────────────────────────────────────┐
│                       CHATBOT CORE                          │
│  1. LangGraph Agent con tools bound via .bind_tools()      │
│  2. LLM decide tool call: get_rickandmorty_character(id=1)  │
│  3. LangGraph esegue tool automaticamente                   │
└────────────────────────┬────────────────────────────────────┘
                         │
                         │ POST /tools/execute
                         │ { tool_id, parameters }
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                       MCP SERVER                             │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 1. Tool Registry (PostgreSQL)                        │  │
│  │    • Verifica tool esistente                         │  │
│  │    • Legge configurazione (endpoint, parametri)      │  │
│  └──────────────────────────────────────────────────────┘  │
│                         │                                    │
│  ┌──────────────────────▼──────────────────────────────┐   │
│  │ 2. Parameter Validator                               │   │
│  │    • Applica valori di default                       │   │
│  │    • Valida tipi e vincoli                          │   │
│  │    • Verifica parametri obbligatori                 │   │
│  └──────────────────────────────────────────────────────┘  │
│                         │                                    │
│  ┌──────────────────────▼──────────────────────────────┐   │
│  │ 3. Circuit Breaker                                   │   │
│  │    • Controlla se tool è "sano"                     │   │
│  │    • Blocca se troppi fallimenti                    │   │
│  │    • Stati: CLOSED → OPEN → HALF_OPEN              │   │
│  └──────────────────────────────────────────────────────┘  │
│                         │                                    │
│  ┌──────────────────────▼──────────────────────────────┐   │
│  │ 4. Custom Handler (opzionale)                        │   │
│  │    • RickAndMortyHandler trasforma URL              │   │
│  │    • {id} → https://api.com/character/123          │   │
│  └──────────────────────────────────────────────────────┘  │
│                         │                                    │
│  ┌──────────────────────▼──────────────────────────────┐   │
│  │ 5. HTTP Executor                                     │   │
│  │    • Esegue chiamata HTTP                           │   │
│  │    • Gestisce retry (3 tentativi)                   │   │
│  │    • Timeout configurabile                          │   │
│  └──────────────────────────────────────────────────────┘  │
└────────────────────────┬────────────────────────────────────┘
                         │
                         │ Risposta JSON
                         ▼
┌─────────────────────────────────────────────────────────────┐
│  Rick and Morty API                                          │
│  https://rickandmortyapi.com/api/character/123               │
│                                                              │
│  Response: { "id": 123, "name": "Rick Sanchez", ... }      │
└─────────────────────────────────────────────────────────────┘
                         │
                         │ Ritorna al Chatbot
                         ▼
┌─────────────────────────────────────────────────────────────┐
│  CHATBOT CORE                                                │
│  "Ho trovato Rick Sanchez, è uno scienziato..."            │
└─────────────────────────────────────────────────────────────┘
```

---

## Come Funziona

### 🔄 Flusso Completo

#### 1. **Registrazione Tool** (Una Volta)
```http
POST http://localhost:8002/tools
Content-Type: application/json

{
  "name": "get_rickandmorty_character",
  "description": "Ottiene un personaggio di Rick and Morty",
  "endpoint": "https://rickandmortyapi.com/api/character/{id}",
  "method": "GET",
  "parameters": [
    {
      "name": "id",
      "type": "integer",
      "description": "ID del personaggio",
      "required": true
    }
  ]
}
```

Il tool viene salvato in PostgreSQL (`mcp_tools` table).

#### 2. **Esecuzione Tool** (Ogni Chiamata)
```http
POST http://localhost:8002/tools/execute
Content-Type: application/json

{
  "tool_id": "tool_abc123",
  "parameters": {
    "id": 1
  }
}
```

**Passi Interni:**

1. **Lookup Tool** → `ToolRegistry.get_tool(tool_id)`
2. **Validazione** → `ParameterValidator.validate_parameters()`
3. **Circuit Breaker Check** → `CircuitBreaker.can_execute()`
4. **Handler Custom** (se presente) → `RickAndMortyHandler.prepare_character_request()`
5. **HTTP Request** → `httpx.AsyncClient.get(url)`
6. **Retry Logic** (se fallisce, riprova 3 volte con backoff)
7. **Circuit Breaker Update** → Registra successo/fallimento
8. **Statistiche** → Aggiorna `execution_count`, `avg_duration_ms`

---

## Registrare un Tool

### Metodo 1: LangChain @tool Decorator (Raccomandato)

Il modo più semplice per creare tools è usare il **decorator @tool** di LangChain, che genera automaticamente lo schema dai type hints:

```python
from langchain.tools import tool
from typing import Optional

@tool
def get_rickandmorty_character(character_id: int) -> dict:
    """Ottiene informazioni su un personaggio di Rick and Morty.

    Args:
        character_id: ID del personaggio (1-826)

    Returns:
        Dizionario con nome, status, specie, genere, origine
    """
    import httpx
    response = httpx.get(f"https://rickandmortyapi.com/api/character/{character_id}")
    return response.json()

@tool
def get_current_weather(city: str, units: str = "metric") -> dict:
    """Ottiene il meteo attuale per una città.

    Args:
        city: Nome della città (es: "Milano")
        units: Unità di misura - "metric", "imperial", o "standard"

    Returns:
        Temperatura, umidità, descrizione meteo
    """
    # Implementation...
    pass
```

**Vantaggi:**
- ✅ **Type-safe** - Errori catturati a compile-time
- ✅ **Schema automatico** - Generato dai type hints e docstring
- ✅ **Validazione automatica** - Pydantic valida parametri
- ✅ **Integration diretta** - Funziona con `.bind_tools()` di LangChain

**Binding con LangGraph Agent:**
```python
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

# Crea tools
tools = [get_rickandmorty_character, get_current_weather]

# Bind tools al LLM
llm = ChatOpenAI(model="gpt-4")
agent = create_react_agent(llm, tools)

# Il LLM ora può chiamare questi tools automaticamente!
```

### Metodo 2: API REST (Per External Tools)

Per tools che eseguono HTTP requests a servizi esterni, puoi registrarli via REST API:

### Schema Tool

```python
{
  "name": str,              # Nome univoco (es: "get_weather")
  "description": str,       # Descrizione per LLM
  "category": str,          # Categoria (opzionale)
  "endpoint": str,          # URL API (con {placeholders})
  "method": str,            # GET, POST, PUT, DELETE
  "parameters": [           # Lista parametri
    {
      "name": str,          # Nome parametro
      "type": str,          # string, integer, number, boolean, array, object
      "description": str,   # Descrizione
      "required": bool,     # Obbligatorio?
      "default": any,       # Valore default (opzionale)
      "min_value": float,   # Minimo (numeri)
      "max_value": float,   # Massimo (numeri)
      "pattern": str,       # Regex (stringhe)
      "enum": [...]         # Valori ammessi
    }
  ],
  "timeout_seconds": int,   # Timeout custom (default: 30)
  "rate_limit_per_minute": int,  # Rate limit (default: 60)
  "requires_auth": bool,    # Richiede autenticazione?
  "auth_header": str,       # Nome header auth (es: "X-API-Key")
  "metadata": {},           # Metadati aggiuntivi
  "enabled": bool           # Tool abilitato?
}
```

### 🔧 LangChain Schema Generation

Il decorator `@tool` genera automaticamente uno schema JSON compatibile con OpenAI function calling:

**Codice Python:**
```python
from langchain.tools import tool
from typing import Literal

@tool
def get_weather(
    city: str,
    units: Literal["metric", "imperial", "standard"] = "metric"
) -> dict:
    """Ottiene il meteo attuale per una città.

    Args:
        city: Nome della città (minimo 2 caratteri)
        units: Unità di misura temperatura
    """
    pass
```

**Schema Generato Automaticamente:**
```json
{
  "name": "get_weather",
  "description": "Ottiene il meteo attuale per una città.",
  "parameters": {
    "type": "object",
    "properties": {
      "city": {
        "type": "string",
        "description": "Nome della città (minimo 2 caratteri)"
      },
      "units": {
        "type": "string",
        "enum": ["metric", "imperial", "standard"],
        "default": "metric",
        "description": "Unità di misura temperatura"
      }
    },
    "required": ["city"]
  }
}
```

**Type Mapping:**
- `str` → `"type": "string"`
- `int` → `"type": "integer"`
- `float` → `"type": "number"`
- `bool` → `"type": "boolean"`
- `List[T]` → `"type": "array"`
- `Dict[K, V]` → `"type": "object"`
- `Literal["a", "b"]` → `"enum": ["a", "b"]`
- `Optional[T]` → not required, nullable
- Default values → `"default": value`

### Esempio: Tool Meteo (REST API)

```json
{
  "name": "get_current_weather",
  "description": "Ottiene il meteo attuale per una città",
  "category": "weather",
  "endpoint": "https://api.openweathermap.org/data/2.5/weather",
  "method": "GET",
  "parameters": [
    {
      "name": "city",
      "type": "string",
      "description": "Nome della città",
      "required": true,
      "min_length": 2
    },
    {
      "name": "units",
      "type": "string",
      "description": "Unità di misura (metric, imperial)",
      "required": false,
      "default": "metric",
      "enum": ["metric", "imperial", "standard"]
    }
  ],
  "timeout_seconds": 10,
  "requires_auth": true,
  "auth_header": "X-API-Key",
  "metadata": {
    "provider": "OpenWeatherMap",
    "version": "2.5"
  }
}
```

---

## Eseguire un Tool

### Da API

```http
POST http://localhost:8002/tools/execute
Content-Type: application/json

{
  "tool_id": "tool_weather123",
  "parameters": {
    "city": "Milano",
    "units": "metric"
  },
  "context": {
    "user_id": "user_456",
    "session_id": "sess_789"
  }
}
```

### Risposta

```json
{
  "execution_id": "exec_abc123",
  "tool_id": "tool_weather123",
  "tool_name": "get_current_weather",
  "status": "success",
  "result": {
    "temp": 15.2,
    "humidity": 65,
    "description": "Partly cloudy"
  },
  "duration_ms": 234.5,
  "started_at": "2026-01-23T15:30:00Z",
  "completed_at": "2026-01-23T15:30:00.234Z"
}
```

### Da Chatbot (LangGraph Automatic Tool Calling)

Con **LangGraph**, il LLM chiama automaticamente i tools quando necessario grazie al **function calling** nativo:

```
User: "Che tempo fa a Milano?"

LangGraph Agent:
  1. LLM analizza query: "Serve il tool get_current_weather"
  2. LLM genera tool call: {
       "name": "get_current_weather",
       "arguments": {"city": "Milano", "units": "metric"}
     }
  3. LangGraph esegue tool automaticamente
  4. Tool ritorna: {"temp": 15.2, "humidity": 65, "description": "Partly cloudy"}
  5. LLM riceve risultato e genera risposta finale

LLM Response: "A Milano fa 15°C con cielo parzialmente nuvoloso e umidità al 65%."
```

**Flow Interno (LangChain/LangGraph):**
```python
# Il LangGraph agent gestisce tutto automaticamente:
result = await agent.ainvoke({"messages": [HumanMessage(content="Che tempo fa a Milano?")]})

# Dietro le quinte:
# 1. LLM vede tools disponibili via .bind_tools()
# 2. LLM decide di chiamare get_current_weather
# 3. LangGraph esegue tool
# 4. LLM riceve risultato
# 5. LLM genera risposta finale

# Nessun parsing di pattern [TOOL:...] necessario!
```

**Supporto Multi-Turn:**
```
User: "Chi è Rick Sanchez?"

LLM: *chiama get_rickandmorty_character(id=1)*
Result: {"name": "Rick Sanchez", "species": "Human", "origin": "Earth (C-137)"}

LLM: "Rick Sanchez è un umano proveniente dalla Terra C-137."

User: "E Morty?"

LLM: *chiama get_rickandmorty_character(id=2)*
Result: {"name": "Morty Smith", "species": "Human"}

LLM: "Morty Smith è anche lui un umano, il nipote di Rick."
```

---

## Handler Personalizzati

### Approccio LangChain: StructuredTool

Per tools complessi, puoi usare **StructuredTool** con handler custom:

```python
from langchain.tools import StructuredTool
from pydantic import BaseModel, Field
import httpx

class CharacterInput(BaseModel):
    """Input schema per get_character."""
    character_id: int = Field(..., ge=1, le=826, description="ID del personaggio")

async def get_character_handler(character_id: int) -> dict:
    """Handler con logica custom."""
    async with httpx.AsyncClient() as client:
        # Custom transformation
        url = f"https://rickandmortyapi.com/api/character/{character_id}"
        response = await client.get(url, timeout=10.0)
        response.raise_for_status()

        # Custom processing
        data = response.json()
        return {
            "name": data["name"],
            "status": data["status"],
            "species": data["species"],
            "summary": f"{data['name']} is a {data['status'].lower()} {data['species'].lower()}"
        }

# Create tool con handler custom
get_character = StructuredTool.from_function(
    func=get_character_handler,
    name="get_rickandmorty_character",
    description="Ottiene informazioni su un personaggio di Rick and Morty",
    args_schema=CharacterInput,
    return_direct=False
)
```

**Vantaggi:**
- ✅ **Schema validation** automatica con Pydantic
- ✅ **Async support** nativo
- ✅ **Error handling** custom
- ✅ **Response transformation** prima di ritornare al LLM

### Approccio Legacy: BaseHandler Pattern

Alcuni tool richiedono **trasformazioni custom** prima dell'esecuzione per REST API.

### Esempio: Rick and Morty Handler

**Problema:** L'endpoint ha placeholder `{id}` ma httpx non li sostituisce automaticamente.

**Soluzione:** Handler custom che trasforma l'endpoint.

```python
# tools/rickandmorty_handler.py

class RickAndMortyHandler:
    def prepare_character_request(self, tool, parameters):
        """Trasforma endpoint con ID."""
        char_id = parameters["id"]
        
        return {
            "url": f"https://rickandmortyapi.com/api/character/{char_id}",
            "params": {}
        }
```

**Uso nell'Executor:**

```python
# tools/executor.py

class ToolExecutor:
    def __init__(self, config, circuit_breaker_manager):
        self.rickandmorty_handler = RickAndMortyHandler()
    
    async def _execute_once(self, tool, parameters):
        # Controlla se tool ha handler custom
        if "rickandmorty" in tool["name"]:
            request_data = self.rickandmorty_handler.prepare_character_request(
                tool, parameters
            )
            url = request_data["url"]
            params = request_data["params"]
        else:
            # Handler generico
            url = tool["endpoint"]
            params = parameters
        
        response = await self.http_client.get(url, params=params)
        return response.json()
```

### Creare un Handler Custom

1. **Crea file** in `tools/my_handler.py`:

```python
class MyAPIHandler:
    def prepare_request(self, tool, parameters):
        # Trasforma parametri/URL
        return {
            "url": "https://api.example.com/endpoint",
            "params": {...},
            "headers": {...},
            "body": {...}
        }
```

2. **Registra nell'Executor** (`tools/executor.py`):

```python
from tools.my_handler import MyAPIHandler

class ToolExecutor:
    def __init__(self, config, circuit_breaker_manager):
        self.my_handler = MyAPIHandler()
        
    async def _execute_once(self, ...):
        if "myapi" in tool["name"]:
            request_data = self.my_handler.prepare_request(tool, parameters)
            # usa request_data...
```

---

## Circuit Breaker

Il **Circuit Breaker** protegge da tool che falliscono ripetutamente.

### Stati

```
CLOSED (normale) ──────┐
  ↑                     │ Troppi fallimenti
  │                     │ (threshold raggiunta)
  │ Success threshold   ↓
  │                  OPEN (bloccato)
  │                     │
  │                     │ Timeout recovery
  └─ HALF_OPEN ←────────┘
     (test healing)
```

### Configurazione

In `config.py`:

```python
circuit_breaker_failure_threshold: int = 5      # Fallimenti per aprire
circuit_breaker_recovery_timeout: int = 60      # Secondi prima di testare
circuit_breaker_success_threshold: int = 2      # Successi per chiudere
```

### Esempio

```
Tool: get_weather

Tentativi:
1. ❌ Timeout → failure_count = 1
2. ❌ 500 Error → failure_count = 2
3. ❌ Network error → failure_count = 3
4. ❌ Timeout → failure_count = 4
5. ❌ 500 Error → failure_count = 5 → CIRCUIT OPEN 🔴

Ora per 60 secondi:
  - Tutte le richieste vengono bloccate immediatamente
  - Response: "circuit_open"

Dopo 60 secondi → HALF_OPEN 🟡:
  - Permette 1 richiesta di test
  - Se succede → failure_count = 0, CIRCUIT CLOSED ✅
  - Se fallisce → rimane OPEN per altri 60s
```

### Monitoraggio

```http
GET http://localhost:8002/tools/{tool_id}/circuit-breaker

Response:
{
  "tool_id": "tool_123",
  "state": "open",
  "failure_count": 5,
  "last_failure_time": "2026-01-23T15:30:00Z",
  "can_execute": false,
  "reason": "Circuit breaker is open due to 5 consecutive failures"
}
```

---

## Esempi Pratici

### 1. Rick and Morty: Cerca Personaggio

**Registrazione:**
```json
POST /tools
{
  "name": "get_rickandmorty_character",
  "description": "Ottiene informazioni su un personaggio",
  "endpoint": "https://rickandmortyapi.com/api/character/{id}",
  "method": "GET",
  "parameters": [{
    "name": "id",
    "type": "integer",
    "required": true
  }]
}
```

**Esecuzione:**
```json
POST /tools/execute
{
  "tool_id": "tool_rm_char",
  "parameters": { "id": 1 }
}
```

**Risposta:**
```json
{
  "status": "success",
  "result": {
    "id": 1,
    "name": "Rick Sanchez",
    "status": "Alive",
    "species": "Human",
    "gender": "Male",
    "origin": {
      "name": "Earth (C-137)"
    }
  }
}
```

### 2. Weather API con Auth

**Registrazione:**
```json
{
  "name": "get_weather",
  "endpoint": "https://api.openweathermap.org/data/2.5/weather",
  "method": "GET",
  "parameters": [{
    "name": "q",
    "type": "string",
    "description": "City name",
    "required": true
  }, {
    "name": "appid",
    "type": "string",
    "description": "API key",
    "required": true
  }],
  "requires_auth": true,
  "auth_header": "X-API-Key"
}
```

**Esecuzione:**
```json
{
  "tool_id": "tool_weather",
  "parameters": {
    "q": "Milan,IT",
    "appid": "YOUR_API_KEY"
  }
}
```

### 3. POST con Body

**Registrazione:**
```json
{
  "name": "create_user",
  "endpoint": "https://api.example.com/users",
  "method": "POST",
  "parameters": [{
    "name": "email",
    "type": "string",
    "pattern": "^[\\w.-]+@[\\w.-]+\\.\\w+$",
    "required": true
  }, {
    "name": "name",
    "type": "string",
    "required": true
  }]
}
```

**Esecuzione:**
```json
{
  "tool_id": "tool_create_user",
  "parameters": {
    "email": "user@example.com",
    "name": "Mario Rossi"
  }
}
```

---

## API Reference

### Endpoints

| Metodo | Path | Descrizione |
|--------|------|-------------|
| `POST` | `/tools` | Registra nuovo tool |
| `GET` | `/tools` | Lista tutti i tools |
| `GET` | `/tools/{tool_id}` | Ottieni tool specifico |
| `PUT` | `/tools/{tool_id}` | Aggiorna tool |
| `DELETE` | `/tools/{tool_id}` | Elimina tool |
| `POST` | `/tools/execute` | Esegui tool |
| `GET` | `/tools/{tool_id}/stats` | Statistiche tool |
| `GET` | `/tools/{tool_id}/circuit-breaker` | Stato circuit breaker |
| `POST` | `/tools/{tool_id}/circuit-breaker/reset` | Reset circuit breaker |

### Statistiche

```http
GET /tools/{tool_id}/stats

Response:
{
  "tool_id": "tool_123",
  "execution_count": 1523,
  "success_count": 1498,
  "failure_count": 25,
  "success_rate": 98.4,
  "avg_duration_ms": 145.7,
  "p95_duration_ms": 320.0,
  "p99_duration_ms": 520.0
}
```

---

## Troubleshooting

### Tool non viene eseguito

1. **Verifica tool sia registrato:**
   ```bash
   curl http://localhost:8002/tools
   ```

2. **Controlla tool sia abilitato:**
   ```json
   { "enabled": true }
   ```

3. **Verifica parametri:**
   ```bash
   # Tool richiede "city" ma passi "location"
   ```

### Circuit Breaker sempre aperto

1. **Controlla stato:**
   ```bash
   curl http://localhost:8002/tools/{tool_id}/circuit-breaker
   ```

2. **Reset manuale:**
   ```bash
   curl -X POST http://localhost:8002/tools/{tool_id}/circuit-breaker/reset
   ```

3. **Aumenta threshold:**
   ```bash
   CIRCUIT_BREAKER_FAILURE_THRESHOLD=10
   ```

### Timeout frequenti

1. **Aumenta timeout tool:**
   ```json
   { "timeout_seconds": 60 }
   ```

2. **Aumenta timeout globale:**
   ```bash
   HTTP_TIMEOUT=120
   ```

### Errori di validazione

```
ValidationError: Parameter 'id' must be an integer
```

**Soluzione:** Controlla tipo parametro nel tool schema.

---

## Best Practices

### 1. **LangChain Type Hints (Raccomandato)**
```python
from typing import Literal, Optional, List
from langchain.tools import tool

@tool
def search_users(
    query: str,                                    # Required string
    role: Optional[Literal["admin", "user"]] = None,  # Optional enum
    limit: int = 10,                              # Default value
    include_deleted: bool = False                 # Boolean flag
) -> List[dict]:
    """Cerca utenti nel sistema.

    Args:
        query: Testo di ricerca (minimo 3 caratteri)
        role: Filtra per ruolo specifico
        limit: Numero massimo risultati (1-100)
        include_deleted: Includi utenti eliminati
    """
    pass

# ✅ Schema generato automaticamente con validazione completa
# ✅ Type-safe a compile-time
# ✅ Docstring diventa description per LLM
```

### 2. **Naming Convention**
```
get_resource_name    # GET operations
search_resources     # Search/list
create_resource      # POST
update_resource      # PUT
delete_resource      # DELETE
```

### 3. **Docstrings Dettagliate (Per LLM)**
Il LLM usa docstrings per capire quando usare il tool:

```python
@tool
def get_weather(city: str, units: str = "metric") -> dict:
    """Ottiene il meteo attuale per una città italiana.

    Usa questo tool quando l'utente chiede:
    - "Che tempo fa a [città]?"
    - "Meteo attuale"
    - "Temperatura a [città]"

    Args:
        city: Nome della città italiana (es: "Milano", "Roma", "Napoli")
        units: Unità temperatura - "metric" (°C), "imperial" (°F)

    Returns:
        Temperatura, umidità, descrizione meteo, velocità vento

    Examples:
        >>> get_weather("Milano")
        {"temp": 15.2, "humidity": 65, "description": "Partly cloudy"}
    """
    pass

# ✅ Docstring completa aiuta il LLM a:
#    - Capire QUANDO usare il tool
#    - Capire COME passare i parametri
#    - Capire COSA aspettarsi come risultato
```

**Bad Example:**
```python
@tool
def get_weather(city: str) -> dict:
    """Weather API"""  # ❌ Troppo generico, LLM non sa quando usarlo
    pass
```

### 4. **Pydantic Validation (StructuredTool)**
Per validazione complessa, usa Pydantic:

```python
from pydantic import BaseModel, Field, validator
from langchain.tools import StructuredTool

class WeatherInput(BaseModel):
    city: str = Field(..., min_length=2, max_length=100,
                      description="Nome città")
    units: Literal["metric", "imperial"] = Field(default="metric",
                                                   description="Unità temperatura")

    @validator("city")
    def validate_city(cls, v):
        if not v.replace(" ", "").isalpha():
            raise ValueError("City name must contain only letters")
        return v.title()  # Capitalize

async def get_weather_handler(city: str, units: str) -> dict:
    """Implementation..."""
    pass

weather_tool = StructuredTool.from_function(
    func=get_weather_handler,
    name="get_weather",
    description="Ottiene meteo attuale",
    args_schema=WeatherInput,  # Schema con validazione custom
)

# ✅ Automatic validation prima dell'esecuzione
# ✅ Custom validators per business logic
# ✅ Error messages chiari per il LLM
```

### 5. **Error Handling**
```python
from langchain.tools import tool

@tool
async def get_weather(city: str) -> dict:
    """Ottiene meteo per città."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://api.weather.com/data/{city}",
                timeout=10.0
            )
            response.raise_for_status()
            return response.json()

    except httpx.TimeoutException:
        return {"error": "Timeout raggiunto", "retry": True}

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": f"Città '{city}' non trovata"}
        return {"error": f"Errore API: {e.response.status_code}"}

    except Exception as e:
        return {"error": f"Errore imprevisto: {str(e)}"}

# ✅ Return structured errors invece di raise
# ✅ LLM può comunicare errori all'utente
# ✅ Differenzia errori retry-able da quelli finali
```

### 6. **Parametri con Default**
```python
from typing import Literal

@tool
def get_weather(
    city: str,
    units: Literal["metric", "imperial"] = "metric",  # Default + enum
    include_forecast: bool = False  # Boolean flag
) -> dict:
    """Ottiene meteo."""
    pass
```

### 7. **Async Tools (Performance)**
```python
from langchain.tools import tool
import httpx

@tool
async def fetch_data(url: str) -> dict:  # ← async def
    """Scarica dati da URL.

    IMPORTANTE: Usa async def per I/O-bound operations (HTTP, DB, file)
    """
    async with httpx.AsyncClient() as client:
        response = await client.get(url, timeout=30.0)
        return response.json()

# ✅ Non blocca event loop
# ✅ Migliori performance con tool multipli
# ✅ LangGraph supporta async natively
```

### 8. **Tool Metadata (Per Categorization)**
```python
@tool
def get_weather(city: str) -> dict:
    """Ottiene meteo."""
    pass

# Aggiungi metadata dopo la creazione
get_weather.metadata = {
    "category": "weather",
    "provider": "OpenWeatherMap",
    "api_version": "2.5",
    "rate_limit_per_minute": 30,
    "requires_api_key": True
}

# Utile per:
# - Filtering tools per categoria
# - Monitoring per provider
# - Rate limiting
```

---

## 🔗 Integrazione con LangGraph Agent

### Setup Completo

```python
from langchain_openai import ChatOpenAI
from langchain.tools import tool
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.memory import MemorySaver

# 1. Definisci tools con @tool decorator
@tool
async def get_weather(city: str) -> dict:
    """Ottiene meteo attuale."""
    # Implementation...
    return {"temp": 15.2, "description": "Partly cloudy"}

@tool
async def search_knowledge(query: str, limit: int = 5) -> list:
    """Cerca nella knowledge base."""
    # Implementation...
    return [{"title": "Doc 1", "content": "..."}]

# 2. Crea lista tools
tools = [get_weather, search_knowledge]

# 3. Inizializza LLM
llm = ChatOpenAI(
    model="gpt-4",
    temperature=0.7,
    streaming=True
)

# 4. Crea LangGraph agent con tools
memory = MemorySaver()  # Checkpointing per stato conversazione
agent = create_react_agent(
    llm,
    tools,
    checkpointer=memory
)

# 5. Usa agent
config = {"configurable": {"thread_id": "session_123"}}

async for chunk in agent.astream(
    {"messages": [("user", "Che tempo fa a Milano?")]},
    config
):
    # Stream response chunks
    print(chunk)
```

### Tool Calling Flow

```
1. User Input
   ↓
2. LangGraph Agent riceve messaggio
   ↓
3. LLM analizza input con schema tools disponibili
   ↓
4. LLM decide tool call:
   {
     "name": "get_weather",
     "arguments": {"city": "Milano"}
   }
   ↓
5. LangGraph esegue tool automaticamente
   ↓
6. Tool result aggiunto al message history
   ↓
7. LLM genera risposta finale usando result
   ↓
8. Stream response al client
```

### Conditional Tool Execution

```python
from langchain.tools import tool
from typing import Optional

@tool
async def search_with_fallback(
    query: str,
    use_rag: bool = True
) -> dict:
    """Cerca con fallback a web search se RAG non trova risultati.

    Args:
        query: Query di ricerca
        use_rag: Prova prima con RAG (default: True)
    """
    result = None

    if use_rag:
        # Try RAG first
        result = await rag_search(query)

    if not result or not result.get("results"):
        # Fallback to web search
        result = await web_search(query)

    return result

# Il tool gestisce la logica di fallback internamente
# Il LLM chiama solo search_with_fallback()
```

### Multi-Tool Coordination

```python
from langchain.tools import tool

@tool
async def analyze_sentiment_and_translate(text: str, target_lang: str = "it") -> dict:
    """Analizza sentiment E traduce testo.

    Combina due operazioni in un singolo tool call.
    """
    # 1. Sentiment analysis
    sentiment = await analyze_sentiment(text)

    # 2. Translation
    translated = await translate(text, target_lang)

    return {
        "original": text,
        "sentiment": sentiment,
        "translated": translated,
        "target_language": target_lang
    }

# ✅ Un tool può orchestrare multiple operazioni
# ✅ Riduce numero di tool calls necessari
# ✅ Migliori performance
```

### Tool Selection Strategy

```python
from langchain.tools import tool

# Strategia: Tool specifici > Tool generici

@tool
async def get_weather_milan() -> dict:
    """Ottiene meteo per Milano, Italia."""
    return await get_weather("Milan", "IT")

@tool
async def get_weather_rome() -> dict:
    """Ottiene meteo per Roma, Italia."""
    return await get_weather("Rome", "IT")

@tool
async def get_weather_generic(city: str, country: str = "IT") -> dict:
    """Ottiene meteo per qualsiasi città."""
    return await get_weather(city, country)

# LLM preferirà tools specifici quando applicabili
# Fallback a generic tool per altre città
```

### Debugging Tool Calls

```python
from langchain.callbacks import StdOutCallbackHandler

# Callback per vedere tool calls in tempo reale
callback = StdOutCallbackHandler()

agent = create_react_agent(llm, tools, callbacks=[callback])

# Output durante esecuzione:
# > Entering new AgentExecutor chain...
# Thought: User is asking about weather in Milan
# Action: get_weather
# Action Input: {"city": "Milan"}
# Observation: {"temp": 15.2, "description": "Partly cloudy"}
# Thought: I now know the weather
# Final Answer: A Milano fa 15°C con cielo parzialmente nuvoloso.
```

### Performance Tips

1. **Usa async tools** per I/O operations
2. **Combina tools correlati** per ridurre round-trips
3. **Cache results** per query ripetute
4. **Tool descriptions concise** - LLM più veloce a decidere
5. **Limit tool count** - Max 10-15 tools per agent (performance)

---

## Prossimi Sviluppi

### Infrastructure
- [ ] **Caching** risposte tool (Redis)
- [ ] **Webhooks** per tool asincroni
- [ ] **Rate limiting** avanzato (per IP/user)
- [ ] **Analytics dashboard** (Grafana)

### LangChain Advanced Features
- [ ] **Tool composition** con LangGraph subgraphs
- [ ] **Parallel tool execution** (multiple tools in una volta)
- [ ] **Conditional edges** per tool routing dinamico
- [ ] **Human-in-the-loop** per tool che richiedono approval
- [ ] **Tool result validation** con Pydantic
- [ ] **Streaming tool results** per tools long-running
- [ ] **Tool versioning** (v1, v2) con backward compatibility

### Coming in LangChain 0.3+
- [ ] **ToolMessage** type per typed tool responses
- [ ] **Tool calling optimization** - reduce token usage
- [ ] **Automatic tool documentation** generation
- [ ] **Multi-modal tools** (vision, audio input)
