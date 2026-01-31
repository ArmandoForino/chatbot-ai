# Feature: Strict Mode - RAG & MCP Control

## Descrizione

Questa feature implementa un controllo granulare su RAG e MCP attraverso flag specifici che permettono di:
- **Whitelist degli argomenti**: Bloccare domande che non matchano documenti RAG
- **Tool requirement**: Garantire che vengano usati tool MCP quando necessario
- **Strict mode**: Applicare entrambi i controlli contemporaneamente

## Architettura

### Controlli a Due Fasi

#### **RAG Control** (Pre-LLM)
```
Query → RAG Search → Documents Found?
                    ├─ YES → Procedi con LLM
                    └─ NO  → BLOCCO (se require_rag_match=true)
```

#### **MCP Control** (Pre-LLM + Post-LLM)
```
FASE 1 (Pre-LLM):
Query → Check MCP Tools Available?
       ├─ YES → Procedi con LLM
       └─ NO  → BLOCCO (se require_mcp_usage=true)

FASE 2 (Post-LLM):
LLM Response → Tools Used?
              ├─ YES → Restituisci risposta
              └─ NO  → BLOCCO (se require_mcp_usage=true)
```

## Configurazione

### Flag Globali (config.py)

```python
# Controllo RAG
require_rag_match: bool = False
# Blocca LLM se query non matcha documenti RAG (whitelist argomenti)

# Controllo MCP
require_mcp_usage: bool = False  
# Blocca LLM se:
#   - PRE-LLM: nessun tool MCP disponibile nel sistema
#   - POST-LLM: LLM non ha utilizzato alcun tool

# Strict Mode
strict_mode: bool = False
# Attiva entrambi i controlli contemporaneamente
```

### Flag per Richiesta (ChatRequest)

```python
class ChatRequest(BaseModel):
    message: str
    require_rag_match: bool = False
    require_mcp_usage: bool = False
    strict_mode: bool = False
```

**Priorità**: Flag richiesta > Flag globale

## Scenari d'Uso

### 1. Whitelist Argomenti (Solo RAG)

**Caso d'uso**: Sistema che deve rispondere solo su argomenti specifici documentati nella KB

```json
{
  "message": "Parlami del prodotto X",
  "enable_rag": true,
  "enable_tools": false,
  "require_rag_match": true
}
```

**Comportamento**:
- ✅ Documenti trovati → LLM invocato con context RAG
- ❌ Documenti NON trovati → LLM **NON** invocato, risposta di blocco

**Risposta se bloccato**:
```json
{
  "response": "I cannot answer this question as it doesn't match any allowed topics in my knowledge base.",
  "blocked": true,
  "blocked_reason": "no_rag_match"
}
```

### 2. Tool Obbligatori (Solo MCP)

**Caso d'uso**: Sistema che deve sempre usare tool esterni (es: API, database)

```json
{
  "message": "Che tempo fa a Roma?",
  "enable_rag": false,
  "enable_tools": true,
  "require_mcp_usage": true
}
```

**Comportamento**:
- **Pre-LLM**: Verifica se esistono tool MCP nel sistema
  - ❌ Nessun tool → Blocco immediato
  - ✅ Tool disponibili → Procedi
- **LLM genera risposta**
- **Post-LLM**: Verifica se LLM ha usato tool
  - ❌ Nessun tool usato → Blocco, scarta risposta
  - ✅ Tool usati → Restituisci risposta

**Risposta se bloccato (Pre-LLM)**:
```json
{
  "response": "I cannot process this request as no tools are available in the system.",
  "blocked": true,
  "blocked_reason": "no_mcp_tools_available"
}
```

**Risposta se bloccato (Post-LLM)**:
```json
{
  "response": "I cannot answer this question as it requires tools that I did not use.",
  "blocked": true,
  "blocked_reason": "no_mcp_tools_used"
}
```

### 3. RAG + MCP Combinati

**Caso d'uso**: Rispondere solo se trova documenti rilevanti O usa tool

```json
{
  "message": "Cerca nella docs e dimmi il meteo",
  "enable_rag": true,
  "enable_tools": true,
  "require_rag_match": true,
  "require_mcp_usage": false
}
```

**Comportamento**:
- RAG trova documenti → OK, procedi
- RAG NON trova documenti → BLOCCO

### 4. Strict Mode (Entrambi Obbligatori)

**Caso d'uso**: Sistema ultra-controllato che richiede sia documenti che tool

```json
{
  "message": "Query qualsiasi",
  "strict_mode": true
}
```

**Equivalente a**:
```json
{
  "require_rag_match": true,
  "require_mcp_usage": true
}
```

**Comportamento**:
- Documenti RAG NON trovati → BLOCCO
- Tool MCP non disponibili → BLOCCO  
- Tool MCP non usati → BLOCCO
- Procedi solo se TUTTE le condizioni sono soddisfatte

## Response Format

### Non-Streaming

**Successo**:
```json
{
  "session_id": "sess_123",
  "message_id": "msg_456",
  "response": "Ecco la risposta...",
  "tools_used": [...],
  "rag_used": true,
  "rag_sources": ["doc1", "doc2"],
  "duration_ms": 850.5
}
```

**Bloccato**:
```json
{
  "response": "I cannot answer...",
  "tools_used": [],
  "rag_used": false,
  "rag_sources": [],
  "duration_ms": 150.5,
  "blocked": true,
  "blocked_reason": "no_rag_match | no_mcp_tools_available | no_mcp_tools_used",
  "message": "Descrizione dettagliata del blocco"
}
```

### Streaming

**Bloccato**:
```json
{
  "type": "error",
  "content": "I cannot answer this question...",
  "blocked": true,
  "blocked_reason": "no_rag_match"
}
```

Seguito da:
```json
{
  "type": "done",
  "tools_used": [],
  "rag_used": false,
  "rag_sources": [],
  "duration_ms": 150.5,
  "blocked": true
}
```

## Logging

### RAG Match Check (Pre-LLM)
```
rag_match_check_passed:
  rag_sources_count: 3

blocking_llm_no_rag_match:
  rag_used: false
  rag_sources_count: 0
  require_rag_match: true
```

### MCP Tools Check (Pre-LLM)
```
mcp_tools_available_check_passed:
  mcp_tools_available: true

blocking_llm_no_mcp_tools:
  mcp_tools_available: false
  require_mcp_usage: true
```

### MCP Usage Check (Post-LLM)
```
mcp_tools_usage_check_passed:
  tools_used_count: 2

blocking_llm_no_mcp_tools_used:
  tools_used_count: 0
  require_mcp_usage: true
```

## Variabili d'Ambiente

```bash
# Configurazione globale
REQUIRE_RAG_MATCH=true
REQUIRE_MCP_USAGE=true
STRICT_MODE=true
```

## Implementazione Tecnica

### Metodo: `_check_mcp_tools_available()`

Verifica tool MCP disponibili chiamando:
```
GET /tools?enabled_only=true&page_size=1
```

Restituisce `True` se `total > 0`

### Flusso di Controllo

1. **Pre-LLM RAG Check**: Dopo retrieval, prima di compile_prompt
2. **Pre-LLM MCP Check**: Dopo compile_prompt, prima di generate_response
3. **LLM Invocation**: Solo se tutti i check passano
4. **Post-LLM MCP Check**: Dopo tool execution, prima di save_message

## Best Practices

### ✅ Quando Usare `require_rag_match`
- KB contiene solo argomenti permessi
- Vuoi prevenire risposte su topic non autorizzati
- Sistema domain-specific (es: solo prodotti aziendali)

### ✅ Quando Usare `require_mcp_usage`
- Risposte devono sempre essere basate su dati esterni
- Prevenire allucinazioni LLM
- Sistema transazionale (es: booking, ordini)

### ✅ Quando Usare `strict_mode`
- Massima sicurezza richiesta
- Sistema regulated/compliance
- Combinazione di whitelist topics + mandatory tools

### ❌ Quando NON Usare
- Chatbot conversazionale generico
- Small talk permesso
- Sistema esplorativo/creativo

## Esempi di Configurazione

### Sistema Customer Support (Solo Prodotti Documentati)
```python
enable_rag = True
enable_tools = False
require_rag_match = True
require_mcp_usage = False
```

### Sistema Booking (Tool Obbligatori)
```python
enable_rag = False
enable_tools = True
require_rag_match = False
require_mcp_usage = True
```

### Sistema Compliance (Strict)
```python
enable_rag = True
enable_tools = True
strict_mode = True
```

## Note Importanti

1. **No Token Consumption**: Quando bloccato pre-LLM, l'LLM non viene invocato → nessun costo token
2. **Early Exit**: Controlli pre-LLM bloccano prima della generazione
3. **Post-LLM Waste**: Se require_mcp_usage blocca post-LLM, i token LLM sono comunque consumati
4. **Streaming**: I controlli funzionano anche in modalità streaming
5. **Override**: Flag per richiesta sovrascrivono configurazione globale
