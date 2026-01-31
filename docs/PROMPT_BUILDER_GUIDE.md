# Prompt Builder Service - Guida Completa

## Indice
- [Panoramica](#panoramica)
- [Architettura](#architettura)
- [Come Funziona](#come-funziona)
- [Struttura dei Template](#struttura-dei-template)
- [Flusso di Compilazione](#flusso-di-compilazione)
- [Template Dinamici con Jinja2](#template-dinamici-con-jinja2)
- [Sistema di Cache](#sistema-di-cache)
- [API Reference](#api-reference)
- [Esempi Pratici](#esempi-pratici)
- [Best Practices](#best-practices)

---

## Panoramica

Il **Prompt Builder** è il servizio centralizzato per la gestione, compilazione e ottimizzazione dei prompt inviati agli LLM. Separa la logica di costruzione dei prompt dalla business logic del chatbot, fornendo un sistema modulare, riutilizzabile e altamente configurabile.

**Implementazione LangChain:** Il servizio compila template Jinja2 personalizzati e li converte in **ChatPromptTemplate** di LangChain, che fornisce un'interfaccia strutturata con message roles (system, human, AI) direttamente compatibile con LangGraph agent e tutti i provider LLM supportati. Questa integrazione elimina la necessità di parsing manuale dei prompt e garantisce compatibilità con l'ecosistema LangChain.

### Funzionalità Principali

- 🎯 **Template Modulari**: Prompt strutturati in sezioni riutilizzabili
- 🔄 **Compilazione Dinamica**: Rendering con Jinja2 e conversione a ChatPromptTemplate
- 💬 **Message Roles**: SystemMessage, HumanMessage, AIMessage per struttura chiara
- ⚡ **Cache Intelligente**: Redis caching per ChatPromptTemplate già compilati
- 📊 **Token Counting**: Stima automatica dei token (tiktoken)
- 🎨 **Priorità Sezioni**: Controllo dell'ordine di rendering
- 🔌 **Context Injection**: RAG, history, preferenze utente, tools disponibili
- ✅ **Validazione Syntax**: Controllo template Jinja2
- 🔗 **LangGraph Compatible**: Output direttamente utilizzabile con agent LangGraph

### Perché Prompt Builder?

**Prima** (senza Prompt Builder):
```python
# Codice sparso, hard-coded, difficile da modificare
prompt = f"""You are a helpful assistant.
User: {message}
Assistant:"""
```

**Dopo** (con Prompt Builder + LangChain):
```python
# Template riutilizzabili, versioning, A/B testing
compiled = await prompt_builder.compile(
    template_id="customer_support_v2",
    context={"user_name": "Alice", "product": "X"},
    conversation_history=[...],
    rag_context="Product X costs €99.99"
)

# Output: ChatPromptTemplate pronto per LangGraph
# compiled["chat_prompt_template"] = ChatPromptTemplate([
#     SystemMessage(content="You are a helpful customer support agent..."),
#     HumanMessage(content="Context: Product X costs €99.99"),
#     MessagesPlaceholder(variable_name="chat_history"),
#     HumanMessage(content="{user_input}")
# ])
```

---

## Architettura

### Posizione nel Sistema

```
┌─────────────────────────────────────────────────────────┐
│                    CHATBOT CORE                          │
│                   (Orchestrator)                         │
└────────────────────┬────────────────────────────────────┘
                     │
                     │ 1. Richiesta compilazione
                     │    POST /compile
                     │    {template_id, context, history}
                     ▼
┌─────────────────────────────────────────────────────────┐
│                  PROMPT BUILDER                          │
│                    Port: 8003                            │
├─────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────┐   │
│  │          Prompt Compiler (compiler.py)           │   │
│  │  - Jinja2 Environment                            │   │
│  │  - ChatPromptTemplate Conversion ⭐             │   │
│  │  - Token Counting (tiktoken)                     │   │
│  │  - Section Rendering                             │   │
│  │  - Message Role Mapping                          │   │
│  └────────────┬─────────────────────┬─────────────────  │
│               │                     │                    │
│               ▼                     ▼                    │
│  ┌─────────────────────┐  ┌──────────────────────────┐  │
│  │ Template Manager    │  │   Prompt Cache           │  │
│  │ (templates/mgr.py)  │  │   (templates/cache.py)   │  │
│  │                     │  │                          │  │
│  │ - CRUD Templates    │  │ - Redis Cache            │  │
│  │ - Section Mgmt      │  │ - Cache Keys             │  │
│  │ - Validation        │  │ - TTL Management         │  │
│  └──────────┬──────────┘  └────────┬─────────────────┘  │
│             │                      │                     │
└─────────────┼──────────────────────┼─────────────────────┘
              │                      │
              ▼                      ▼
    ┌──────────────────┐   ┌─────────────────┐
    │   POSTGRESQL     │   │     REDIS       │
    │                  │   │                 │
    │ - prompt_        │   │ - Compiled      │
    │   templates      │   │   Prompts       │
    │ - prompt_        │   │ - TTL: 1h       │
    │   sections       │   │                 │
    └──────────────────┘   └─────────────────┘
```

### Componenti Interni

| Componente | File | Responsabilità |
|-----------|------|---------------|
| **FastAPI App** | `main.py` | Endpoints REST, lifecycle management |
| **Prompt Compiler** | `compiler.py` | Engine di compilazione, Jinja2, token counting |
| **Template Manager** | `templates/manager.py` | CRUD template/sections, PostgreSQL |
| **Prompt Cache** | `templates/cache.py` | Redis caching, invalidazione |
| **Models** | `models.py` | Pydantic models, validazione |

---

## Come Funziona

### Flusso Completo (End-to-End)

```
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 1: Utente invia messaggio                                      │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 2: Gateway → Chatbot Core                                      │
│         POST /chat/stream                                            │
│         {message: "Qual è il prezzo del prodotto X?"}                │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 3: Orchestrator prepara contesto                               │
│                                                                      │
│  A. Recupera history da Session Manager                             │
│     └─> [{"role": "user", "content": "Hello"}, ...]                 │
│                                                                      │
│  B. Recupera contesto RAG da Knowledge Base (se necessario)         │
│     └─> "Product X costs €99.99 and includes free shipping."        │
│                                                                      │
│  C. Aggiunge contesto custom                                        │
│     └─> {user_name: "Alice", product_id: "X"}                       │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 4: Chiamata Prompt Builder                                     │
│         POST http://prompt-builder:8003/compile                      │
│                                                                      │
│         Request Body:                                                │
│         {                                                            │
│           "template_id": "customer_support_v1",                      │
│           "context": {                                               │
│             "user_name": "Alice",                                    │
│             "product_id": "X",                                       │
│             "rag_context": "Product X costs €99.99..."               │
│           },                                                         │
│           "conversation_history": [                                  │
│             {"role": "user", "content": "Hello"},                    │
│             {"role": "assistant", "content": "Hi! How can I help?"}  │
│           ]                                                          │
│         }                                                            │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 5: Prompt Builder - Compilazione                               │
│                                                                      │
│  A. Check Cache Redis                                                │
│     cache_key = hash(template_id + context + sections_enabled)      │
│     └─> Cache Hit? Return cached prompt ⚡                          │
│     └─> Cache Miss? Continue to compilation                         │
│                                                                      │
│  B. Load Template da PostgreSQL                                     │
│     template = {                                                     │
│       "template_id": "customer_support_v1",                          │
│       "model": "llama3.1:8b",                                        │
│       "sections": [                                                  │
│         {                                                            │
│           "name": "system",                                          │
│           "priority": 100,                                           │
│           "enabled": true,                                           │
│           "content": "You are a helpful customer support agent."     │
│         },                                                           │
│         {                                                            │
│           "name": "rag_context",                                     │
│           "priority": 90,                                            │
│           "enabled": true,                                           │
│           "template": "Context: {{ rag_context }}"                   │
│         },                                                           │
│         {                                                            │
│           "name": "history",                                         │
│           "priority": 80,                                            │
│           "enabled": true,                                           │
│           "template": "Previous conversation:\n{{ conv_history }}"   │
│         }                                                            │
│       ]                                                              │
│     }                                                                │
│                                                                      │
│  C. Sort Sections by Priority (descending)                          │
│     [system(100), rag_context(90), history(80)]                     │
│                                                                      │
│  D. Render Each Section                                             │
│     For each enabled section:                                        │
│       - Se ha "content" → usa direttamente                          │
│       - Se ha "template" → renderizza con Jinja2                    │
│                                                                      │
│     Rendering con Jinja2:                                            │
│     template = "Context: {{ rag_context }}"                          │
│     context = {"rag_context": "Product X costs €99.99..."}          │
│     rendered = "Context: Product X costs €99.99..."                 │
│                                                                      │
│  E. Combine Sections                                                │
│     compiled_prompt = "\n\n".join([                                  │
│       "You are a helpful customer support agent.",                   │
│       "Context: Product X costs €99.99 and includes free shipping.", │
│       "Previous conversation:\nUser: Hello\nAssistant: Hi!"          │
│     ])                                                               │
│                                                                      │
│  F. Count Tokens                                                    │
│     token_count = tiktoken_encode(compiled_prompt).length            │
│     └─> 145 tokens                                                  │
│                                                                      │
│  G. Convert to ChatPromptTemplate (LangChain) ⭐                    │
│     from langchain.prompts import ChatPromptTemplate                │
│     from langchain.schema import SystemMessage, HumanMessage        │
│                                                                      │
│     messages = [                                                    │
│       SystemMessage(content=system_section_content),                │
│       HumanMessage(content=rag_context_section),                    │
│       MessagesPlaceholder(variable_name="chat_history"),            │
│       HumanMessage(content="{user_input}")                          │
│     ]                                                                │
│     chat_prompt_template = ChatPromptTemplate.from_messages(        │
│       messages                                                       │
│     )                                                                │
│                                                                      │
│  H. Save to Cache                                                   │
│     redis.set(cache_key, result, ttl=3600)                          │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 6: Response to Orchestrator                                    │
│                                                                      │
│         Response Body:                                               │
│         {                                                            │
│           "template_id": "customer_support_v1",                      │
│           "compiled_prompt": "You are a helpful...\n\nContext...",   │
│           "chat_prompt_template": ChatPromptTemplate(...),  # ⭐     │
│           "messages": [                                              │
│             {"role": "system", "content": "You are..."},             │
│             {"role": "user", "content": "Context: ..."}              │
│           ],                                                         │
│           "sections_used": ["system", "rag_context", "history"],     │
│           "token_count": 145,                                        │
│           "model": "llama3.1:8b",                                    │
│           "cached": false                                            │
│         }                                                            │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 7: Orchestrator aggiunge il messaggio corrente                 │
│                                                                      │
│         final_prompt = compiled_prompt +                             │
│                       "\n\nUser: Qual è il prezzo del prodotto X?"  │
│                       "\nAssistant:"                                 │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 8: Invio all'LLM                                               │
│         llm_provider.generate_stream(final_prompt)                   │
│                                                                      │
│         Prompt Finale Inviato:                                       │
│         ┌───────────────────────────────────────────────────────┐   │
│         │ You are a helpful customer support agent.            │   │
│         │                                                       │   │
│         │ Context: Product X costs €99.99 and includes free    │   │
│         │ shipping.                                             │   │
│         │                                                       │   │
│         │ Previous conversation:                                │   │
│         │ User: Hello                                           │   │
│         │ Assistant: Hi! How can I help?                        │   │
│         │                                                       │   │
│         │ User: Qual è il prezzo del prodotto X?               │   │
│         │ Assistant:                                            │   │
│         └───────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Struttura dei Template

### Schema Database

**Tabella: `prompt_templates`**
```sql
CREATE TABLE prompt_templates (
    template_id VARCHAR(100) PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    model VARCHAR(100) DEFAULT 'llama3.1:8b',
    metadata JSONB DEFAULT '{}',
    version INTEGER DEFAULT 1,
    enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
```

**Tabella: `prompt_sections`**
```sql
CREATE TABLE prompt_sections (
    section_id VARCHAR(100) PRIMARY KEY,
    template_id VARCHAR(100) REFERENCES prompt_templates(template_id),
    name VARCHAR(100) NOT NULL,
    section_type VARCHAR(50) NOT NULL,  -- system, context, history, rag, task, etc.
    priority INTEGER NOT NULL,          -- 0-100, higher = rendered first
    content TEXT,                       -- Static content
    template TEXT,                      -- Jinja2 template
    enabled BOOLEAN DEFAULT TRUE,
    variables JSONB DEFAULT '{}',       -- Default variables
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
```

### Tipi di Sezioni

| Tipo | Priorità Tipica | Scopo |
|------|----------------|-------|
| **SYSTEM** | 100 | Istruzioni base per l'LLM, ruolo, comportamento |
| **RAG** | 90 | Contesto recuperato dal Knowledge Base |
| **HISTORY** | 80 | Storia della conversazione |
| **CONTEXT** | 70 | Contesto aggiuntivo, dati utente |
| **CONSTRAINTS** | 60 | Vincoli, regole, limitazioni |
| **TASK** | 50 | Task specifico da eseguire |
| **OUTPUT_FORMAT** | 40 | Formato desiderato della risposta |
| **CUSTOM** | Variabile | Sezioni personalizzate |

### Esempio Template Completo

```json
{
  "template_id": "customer_support_v1",
  "name": "Customer Support Assistant",
  "description": "Template for customer support conversations with RAG",
  "model": "llama3.1:8b",
  "enabled": true,
  "sections": [
    {
      "section_id": "sect_001",
      "name": "system_role",
      "section_type": "system",
      "priority": 100,
      "enabled": true,
      "content": "You are a friendly and professional customer support agent for TechCorp. Your goal is to help customers with product information, troubleshooting, and order management."
    },
    {
      "section_id": "sect_002",
      "name": "rag_context",
      "section_type": "rag",
      "priority": 90,
      "enabled": true,
      "template": "{% if rag_context %}Relevant Information:\n{{ rag_context }}{% endif %}"
    },
    {
      "section_id": "sect_003",
      "name": "user_context",
      "section_type": "context",
      "priority": 85,
      "enabled": true,
      "template": "Customer: {{ user_name | default('Guest') }}\nTier: {{ user_tier | default('Standard') }}"
    },
    {
      "section_id": "sect_004",
      "name": "conversation_history",
      "section_type": "history",
      "priority": 80,
      "enabled": true,
      "template": "{% if conversation_history %}Previous conversation:\n{{ conversation_history }}{% endif %}"
    },
    {
      "section_id": "sect_005",
      "name": "constraints",
      "section_type": "constraints",
      "priority": 60,
      "enabled": true,
      "content": "Important rules:\n- Always be polite and professional\n- If you don't know something, say so\n- Verify customer identity before sharing sensitive info\n- Offer escalation to human agent if needed"
    },
    {
      "section_id": "sect_006",
      "name": "output_format",
      "section_type": "output_format",
      "priority": 40,
      "enabled": true,
      "content": "Format your response:\n1. Acknowledge the question\n2. Provide clear answer\n3. Ask if they need more help"
    }
  ]
}
```

---

## Flusso di Compilazione

### Codice Semplificato (compiler.py)

```python
async def compile_prompt(
    template_id: str,
    context: Dict[str, Any],
    conversation_history: List[Dict[str, str]],
    rag_context: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Compila un template in un prompt finale.
    """
    
    # 1. Check Cache
    cache_key = _build_cache_key(template_id, context)
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)  # ⚡ Cache hit
    
    # 2. Load Template
    template = await db.get_template(template_id)
    if not template or not template["enabled"]:
        raise ValueError(f"Template not found or disabled: {template_id}")
    
    # 3. Build Full Context
    full_context = {
        **context,
        "current_time": datetime.utcnow().isoformat(),
        "model": template["model"],
        "conversation_history": _format_history(conversation_history),
        "rag_context": rag_context,
    }
    
    # 4. Sort Sections by Priority
    sorted_sections = sorted(
        template["sections"],
        key=lambda s: s["priority"],
        reverse=True  # Higher priority first
    )
    
    # 5. Render Each Section
    rendered_sections = []
    for section in sorted_sections:
        if not section["enabled"]:
            continue
        
        # Static content
        if section["content"]:
            rendered_sections.append(section["content"])
            continue
        
        # Dynamic template (Jinja2)
        if section["template"]:
            jinja_template = jinja_env.from_string(section["template"])
            rendered = jinja_template.render(**full_context)
            if rendered.strip():  # Only add non-empty
                rendered_sections.append(rendered)
    
    # 6. Combine Sections
    compiled_prompt = "\n\n".join(rendered_sections)
    
    # 7. Convert to ChatPromptTemplate (LangChain)
    from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
    from langchain.schema import SystemMessage, HumanMessage

    messages = []
    for section in sorted_sections:
        if not section["enabled"]:
            continue

        # Map section type to message role
        if section["section_type"] == "system":
            messages.append(SystemMessage(content=section_content))
        elif section["section_type"] in ["rag", "context"]:
            messages.append(HumanMessage(content=section_content))
        elif section["section_type"] == "history":
            messages.append(MessagesPlaceholder(variable_name="chat_history"))

    # Add placeholder for current user input
    messages.append(HumanMessage(content="{user_input}"))

    # Create ChatPromptTemplate
    chat_prompt_template = ChatPromptTemplate.from_messages(messages)

    # 8. Count Tokens
    token_count = len(tiktoken.encode(compiled_prompt))

    # 9. Build Result
    result = {
        "template_id": template_id,
        "compiled_prompt": compiled_prompt,
        "chat_prompt_template": chat_prompt_template,  # ⭐ LangChain template
        "messages": [{"role": m.type, "content": m.content} for m in messages],
        "sections_used": [s["name"] for s in sorted_sections if s["enabled"]],
        "token_count": token_count,
        "model": template["model"],
        "cached": False,
    }

    # 10. Save to Cache (TTL: 1 hour)
    await redis.setex(cache_key, 3600, json.dumps(result))

    return result
```

### Algoritmo di Rendering Sezioni

```python
def _render_section(section: Dict, context: Dict) -> Optional[str]:
    """
    Renderizza una singola sezione.
    """
    if not section["enabled"]:
        return None
    
    # Caso 1: Contenuto statico
    if section["content"]:
        return section["content"]
    
    # Caso 2: Template dinamico (Jinja2)
    if section["template"]:
        try:
            # Merge section variables with global context
            render_context = {
                **section.get("variables", {}),
                **context
            }
            
            # Render with Jinja2
            template = jinja_env.from_string(section["template"])
            rendered = template.render(**render_context)
            
            return rendered.strip() if rendered else None
            
        except TemplateError as e:
            logger.error(f"Template error in section {section['name']}: {e}")
            raise
    
    # Sezione senza content né template
    return None
```

---

## 🔗 Conversione a ChatPromptTemplate (LangChain)

### Perché ChatPromptTemplate?

**ChatPromptTemplate** di LangChain fornisce un modo strutturato per costruire prompt con message roles espliciti:

```python
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.schema import SystemMessage, HumanMessage, AIMessage

# Invece di un singolo string monolitico:
prompt_string = "System: You are helpful.\nUser: Hello\nAssistant:"

# Usiamo message roles strutturati:
chat_prompt = ChatPromptTemplate.from_messages([
    SystemMessage(content="You are helpful."),
    HumanMessage(content="Hello"),
    AIMessage(content="Hi! How can I help?"),
    MessagesPlaceholder(variable_name="chat_history"),  # Placeholder dinamico
    HumanMessage(content="{user_input}")  # Template variable
])
```

**Vantaggi:**
- ✅ **Type-safe** - Roles espliciti (system, user, assistant)
- ✅ **LLM-native** - Formato richiesto da OpenAI function calling, Anthropic, etc.
- ✅ **Composable** - Facile aggiungere/rimuovere messaggi
- ✅ **LangGraph compatible** - Integrazione diretta con agent

### Mapping Section Type → Message Role

Il Prompt Builder mappa automaticamente i section types a message roles:

| Section Type | Message Role | LangChain Class |
|-------------|-------------|-----------------|
| `SYSTEM` | system | `SystemMessage(content=...)` |
| `RAG`, `CONTEXT` | user | `HumanMessage(content=...)` |
| `HISTORY` | - | `MessagesPlaceholder(variable_name="chat_history")` |
| `TASK`, `OUTPUT_FORMAT` | system | `SystemMessage(content=...)` |
| `CUSTOM` | user | `HumanMessage(content=...)` |

### Flow di Conversione

```python
# 1. Template Jinja2 compilato
compiled_sections = [
    {"type": "system", "content": "You are a helpful assistant."},
    {"type": "rag", "content": "Context: Product X costs €99.99"},
    {"type": "history", "placeholder": "chat_history"},
]

# 2. Conversione a Message objects
messages = []
for section in compiled_sections:
    if section["type"] == "system":
        messages.append(SystemMessage(content=section["content"]))

    elif section["type"] in ["rag", "context", "task"]:
        messages.append(HumanMessage(content=section["content"]))

    elif section["type"] == "history":
        messages.append(MessagesPlaceholder(
            variable_name=section["placeholder"]
        ))

# 3. Aggiungi placeholder per user input corrente
messages.append(HumanMessage(content="{user_input}"))

# 4. Crea ChatPromptTemplate
chat_prompt = ChatPromptTemplate.from_messages(messages)

# 5. L'orchestrator usa questo con LangGraph
agent_result = await agent.ainvoke({
    "chat_history": previous_messages,
    "user_input": "Qual è il prezzo del prodotto X?"
})
```

### Esempio Completo

**Template Sections (DB):**
```json
{
  "sections": [
    {
      "type": "system",
      "priority": 100,
      "content": "You are TechCorp customer support."
    },
    {
      "type": "rag",
      "priority": 90,
      "template": "Documentation: {{ rag_context }}"
    },
    {
      "type": "history",
      "priority": 80,
      "placeholder": "chat_history"
    }
  ]
}
```

**Dopo Compilazione e Conversione:**
```python
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.schema import SystemMessage, HumanMessage

# Jinja2 rendering ha prodotto:
compiled_rag = "Documentation: Product X costs €99.99"

# Conversione a ChatPromptTemplate:
chat_prompt = ChatPromptTemplate.from_messages([
    SystemMessage(content="You are TechCorp customer support."),
    HumanMessage(content=compiled_rag),
    MessagesPlaceholder(variable_name="chat_history"),
    HumanMessage(content="{user_input}")
])

# Uso con LangGraph agent:
agent = create_react_agent(llm, tools, prompt=chat_prompt)

result = await agent.ainvoke({
    "chat_history": [
        HumanMessage(content="Hello"),
        AIMessage(content="Hi! How can I help?")
    ],
    "user_input": "What's the price of Product X?"
})
```

### MessagesPlaceholder per History

**MessagesPlaceholder** è uno strumento potente per inserire liste dinamiche di messaggi:

```python
from langchain.prompts import MessagesPlaceholder

# Nel template
chat_prompt = ChatPromptTemplate.from_messages([
    SystemMessage(content="You are helpful."),
    MessagesPlaceholder(variable_name="chat_history"),  # Può contenere N messaggi
    HumanMessage(content="{user_input}")
])

# Runtime - chat_history può essere vuoto o contenere centinaia di messaggi
result = await llm.ainvoke(chat_prompt.format_messages(
    chat_history=[
        HumanMessage(content="What's 2+2?"),
        AIMessage(content="2+2 equals 4."),
        HumanMessage(content="And 3+3?"),
        AIMessage(content="3+3 equals 6.")
    ],
    user_input="What was my first question?"
))
```

### Format vs Invoke

**Due modi per usare ChatPromptTemplate:**

```python
# 1. format_messages() - Ritorna lista di messaggi
messages = chat_prompt.format_messages(
    chat_history=history,
    user_input="Hello"
)
# Result: [SystemMessage(...), HumanMessage(...), ...]

# 2. invoke() con LLM - Chiama direttamente LLM
result = await llm.ainvoke(
    chat_prompt.format_messages(...)
)

# 3. Con LangGraph agent - Il modo più comune
agent = create_react_agent(llm, tools, prompt=chat_prompt)
result = await agent.ainvoke({
    "chat_history": history,
    "user_input": "Hello"
})
```

---

## Template Dinamici con Jinja2

### Sintassi Base

**Variabili:**
```jinja2
Hello {{ user_name }}!
Current model: {{ model }}
```

**Condizionali:**
```jinja2
{% if rag_context %}
Relevant Information:
{{ rag_context }}
{% endif %}

{% if user_tier == "premium" %}
You have access to priority support.
{% else %}
Standard support is available.
{% endif %}
```

**Loop:**
```jinja2
{% if tools_available %}
Available tools:
{% for tool in tools_available %}
- {{ tool.name }}: {{ tool.description }}
{% endfor %}
{% endif %}
```

**Filtri:**
```jinja2
{{ long_text | truncate(100) }}
{{ timestamp | format_timestamp("%Y-%m-%d %H:%M") }}
{{ user_name | default("Guest") }}
{{ text | upper }}
```

### Filtri Personalizzati

Il Prompt Builder include filtri custom:

```python
# filters in compiler.py
jinja_env.filters["truncate_text"] = lambda text, max_len: text[:max_len] + "..."
jinja_env.filters["format_timestamp"] = lambda dt, fmt: dt.strftime(fmt)
```

**Utilizzo:**
```jinja2
Summary: {{ document_content | truncate_text(200) }}
Last updated: {{ updated_at | format_timestamp("%d/%m/%Y") }}
```

### Esempi Template Reali

**Template 1: RAG Context Conditioning**
```jinja2
{% if rag_context %}
Based on our documentation:
{{ rag_context }}

Please answer the user's question using ONLY the information provided above.
{% else %}
Note: No specific documentation was found for this query. Provide a general answer.
{% endif %}
```

**Template 2: Conversation History Formatting**
```jinja2
{% if conversation_history %}
Previous conversation:
{% for message in conversation_history[-5:] %}
{{ message.role | capitalize }}: {{ message.content }}
{% endfor %}
{% endif %}
```

**Template 3: User Tier Personalization**
```jinja2
Customer Profile:
- Name: {{ user_name | default("Guest") }}
- Tier: {{ user_tier | default("Standard") }}
{% if user_tier == "premium" %}
- Priority support enabled
- Extended response time: 24/7
{% endif %}
```

**Template 4: Tool Availability**
```jinja2
{% if enable_tools and available_tools %}
You have access to the following tools:
{% for tool in available_tools %}
- {{ tool.name }}: {{ tool.description }}
  Usage: {{ tool.usage_example }}
{% endfor %}

Use tools when needed by responding with: [USE_TOOL: tool_name, param1=value1, param2=value2]
{% endif %}
```

---

## Sistema di Cache

### Strategia di Caching

**Cache Key Format:**
```python
def _build_cache_key(
    template_id: str,
    context: Dict,
    sections_enabled: Dict[str, bool]
) -> str:
    """
    Genera cache key unica per template + context + sections.
    """
    # Sort per determinismo
    context_str = json.dumps(context, sort_keys=True)
    sections_str = json.dumps(sections_enabled, sort_keys=True)
    
    # Hash per compattezza
    hash_input = f"{template_id}:{context_str}:{sections_str}"
    cache_key = f"prompt:compiled:{hashlib.md5(hash_input.encode()).hexdigest()}"
    
    return cache_key
```

**Cache Hit Scenario:**
```python
# Richiesta 1: Compila e salva in cache
result1 = await compile_prompt(
    template_id="support_v1",
    context={"user": "Alice"},
    history=[...]
)
# Redis: SET prompt:compiled:abc123 {...} EX 3600

# Richiesta 2: Stesso template + context → Cache HIT! ⚡
result2 = await compile_prompt(
    template_id="support_v1",
    context={"user": "Alice"},
    history=[...]
)
# Redis: GET prompt:compiled:abc123 → instant return
```

### Invalidazione Cache

**Invalidazione Automatica:**
- Template modificato → invalida tutte le cache per quel template_id
- Sezione modificata → invalida tutte le cache che includono quella sezione
- TTL expiration → 1 ora (default)

**Implementazione:**
```python
async def update_template(template_id: str, updates: Dict):
    """Aggiorna template e invalida cache."""
    # Update template
    await db.update_template(template_id, updates)
    
    # Invalidate all cached prompts for this template
    pattern = f"prompt:compiled:*{template_id}*"
    cached_keys = await redis.keys(pattern)
    if cached_keys:
        await redis.delete(*cached_keys)
    
    logger.info(f"Invalidated {len(cached_keys)} cached prompts for {template_id}")
```

### Metriche Cache

Monitora l'efficacia della cache:

```python
# Prometheus metrics
cache_hits = Counter("prompt_cache_hits_total")
cache_misses = Counter("prompt_cache_misses_total")
cache_size = Gauge("prompt_cache_size_bytes")

cache_hit_rate = cache_hits / (cache_hits + cache_misses)
```

---

## API Reference

### POST /compile

Compila un template con contesto dinamico.

**Request:**
```json
POST /compile
Content-Type: application/json

{
  "template_id": "customer_support_v1",
  "context": {
    "user_name": "Alice",
    "user_tier": "premium",
    "product_id": "X123"
  },
  "conversation_history": [
    {"role": "user", "content": "Hello"},
    {"role": "assistant", "content": "Hi Alice! How can I help?"}
  ],
  "rag_context": "Product X123 costs €99.99 and includes 2-year warranty.",
  "user_preferences": {
    "language": "it",
    "verbosity": "detailed"
  },
  "override_sections": {
    "output_format": false
  }
}
```

**Response (200 OK):**
```json
{
  "template_id": "customer_support_v1",
  "compiled_prompt": "You are a friendly and professional customer support agent...\n\nRelevant Information:\nProduct X123 costs €99.99...\n\nCustomer: Alice\nTier: premium\n\nPrevious conversation:\nUser: Hello\nAssistant: Hi Alice! How can I help?\n\n",
  "sections_used": [
    "system_role",
    "rag_context",
    "user_context",
    "conversation_history",
    "constraints"
  ],
  "token_count": 187,
  "model": "llama3.1:8b",
  "cached": false,
  "compilation_timestamp": "2026-01-23T14:30:00Z"
}
```

**Errors:**
- `404 Not Found`: Template non trovato
- `400 Bad Request`: Template disabilitato o errore di rendering
- `500 Internal Server Error`: Errore di compilazione

### GET /templates

Lista tutti i template.

**Request:**
```
GET /templates?enabled=true&limit=10&offset=0
```

**Response:**
```json
{
  "templates": [
    {
      "template_id": "customer_support_v1",
      "name": "Customer Support Assistant",
      "description": "Template for customer support with RAG",
      "model": "llama3.1:8b",
      "enabled": true,
      "sections_count": 6,
      "created_at": "2026-01-15T10:00:00Z",
      "updated_at": "2026-01-20T15:30:00Z"
    }
  ],
  "total": 1,
  "limit": 10,
  "offset": 0
}
```

### POST /templates

Crea nuovo template.

**Request:**
```json
POST /templates
Content-Type: application/json

{
  "name": "Technical Support Bot",
  "description": "For technical troubleshooting",
  "model": "llama3.1:8b",
  "sections": [
    {
      "name": "system",
      "section_type": "system",
      "priority": 100,
      "content": "You are a technical support specialist.",
      "enabled": true
    },
    {
      "name": "history",
      "section_type": "history",
      "priority": 80,
      "template": "{% if conversation_history %}{{ conversation_history }}{% endif %}",
      "enabled": true
    }
  ],
  "enabled": true
}
```

**Response (201 Created):**
```json
{
  "template_id": "tmpl_xyz789",
  "name": "Technical Support Bot",
  "sections": [...],
  "created_at": "2026-01-23T14:35:00Z"
}
```

### GET /templates/{template_id}

Dettagli template completo.

### PUT /templates/{template_id}

Aggiorna template esistente.

### DELETE /templates/{template_id}

Elimina template.

### POST /templates/{template_id}/preview

Preview del rendering con sample data.

**Request:**
```json
POST /templates/customer_support_v1/preview
Content-Type: application/json

{
  "sample_context": {
    "user_name": "Bob",
    "rag_context": "Product FAQ: ..."
  }
}
```

**Response:**
```json
{
  "template_id": "customer_support_v1",
  "template_name": "Customer Support Assistant",
  "sections": [
    {
      "section_id": "sect_001",
      "name": "system_role",
      "priority": 100,
      "enabled": true,
      "rendered": "You are a friendly and professional customer support agent...",
      "token_count": 25
    },
    {
      "section_id": "sect_002",
      "name": "rag_context",
      "priority": 90,
      "enabled": true,
      "rendered": "Relevant Information:\nProduct FAQ: ...",
      "token_count": 35
    }
  ],
  "total_sections": 6,
  "preview_timestamp": "2026-01-23T14:40:00Z"
}
```

### POST /validate-syntax

Valida sintassi Jinja2.

**Request:**
```json
{
  "template_text": "Hello {{ user_name }}! {% if premium %}VIP{% endif %}"
}
```

**Response:**
```json
{
  "valid": true,
  "error": null
}
```

---

## Esempi Pratici

### Esempio 1: Customer Support con RAG

**Setup Template:**
```python
template = {
    "name": "Customer Support with RAG",
    "model": "llama3.1:8b",
    "sections": [
        {
            "name": "system",
            "priority": 100,
            "content": "You are TechCorp's customer support agent. Be helpful and professional."
        },
        {
            "name": "rag_context",
            "priority": 90,
            "template": "{% if rag_context %}Documentation:\n{{ rag_context }}\n\nAnswer based ONLY on the documentation above.{% endif %}"
        },
        {
            "name": "history",
            "priority": 80,
            "template": "{% if conversation_history %}{{ conversation_history }}{% endif %}"
        }
    ]
}
```

**Chiamata:**
```python
result = await prompt_builder.compile(
    template_id="support_rag_v1",
    context={},
    conversation_history=[
        {"role": "user", "content": "What's the return policy?"},
    ],
    rag_context="Return Policy: 30-day money-back guarantee on all products."
)
```

**Prompt Generato:**
```
You are TechCorp's customer support agent. Be helpful and professional.

Documentation:
Return Policy: 30-day money-back guarantee on all products.

Answer based ONLY on the documentation above.

Previous conversation:
User: What's the return policy?

User: Can I return after 20 days?
Assistant:
```

### Esempio 2: Personalizzazione per User Tier

**Template con Condizionali:**
```jinja2
{% if user_tier == "premium" %}
Welcome back, Premium Member {{ user_name }}!
You have access to:
- Priority support (response within 1 hour)
- Extended features
- Dedicated account manager
{% elif user_tier == "business" %}
Welcome, {{ user_name }} from {{ company_name }}!
Business tier support is available 24/7.
{% else %}
Hello {{ user_name }}!
{% endif %}
```

**Chiamata:**
```python
# Premium user
result = await prompt_builder.compile(
    template_id="tiered_support_v1",
    context={
        "user_name": "Alice",
        "user_tier": "premium"
    }
)

# Output:
# "Welcome back, Premium Member Alice!
#  You have access to:
#  - Priority support (response within 1 hour)
#  ..."
```

### Esempio 3: Tool Calling con Prompt Builder

**Template:**
```jinja2
{% if enable_tools %}
You have access to these tools:
{% for tool in available_tools %}
- {{ tool.name }}: {{ tool.description }}
{% endfor %}

To use a tool, respond with:
[USE_TOOL: tool_name, param=value]
{% endif %}
```

**Chiamata:**
```python
result = await prompt_builder.compile(
    template_id="agent_with_tools_v1",
    context={
        "enable_tools": True,
        "available_tools": [
            {"name": "search_products", "description": "Search product catalog"},
            {"name": "check_inventory", "description": "Check stock levels"},
        ]
    }
)
```

### Esempio 4: Multi-Language Support

**Template:**
```jinja2
{% if language == "it" %}
Sei un assistente virtuale. Rispondi sempre in italiano.
{% elif language == "es" %}
Eres un asistente virtual. Responde siempre en español.
{% else %}
You are a virtual assistant. Always respond in English.
{% endif %}
```

---

## Best Practices

### 1. Struttura Template

✅ **DO:**
- Usa priorità logiche (system: 100, context: 80-90, format: 40-50)
- Sezioni singole e focalizzate
- Nomi descrittivi (`customer_context`, non `sec1`)
- Template riutilizzabili

❌ **DON'T:**
- Hard-code informazioni che cambiano
- Sezioni giganti multi-purpose
- Priorità duplicate
- Template troppo specifici

### 2. Template Jinja2

✅ **DO:**
```jinja2
{% if rag_context %}
Context: {{ rag_context }}
{% endif %}

User: {{ user_name | default("Guest") }}
```

❌ **DON'T:**
```jinja2
{# Non assumere che variabili esistano sempre #}
Context: {{ rag_context }}  # ❌ Errore se None

{# Non fare logica complessa #}
{% for i in range(100) %}  # ❌ Loop pesanti
```

### 3. Gestione Context

✅ **DO:**
```python
context = {
    "user_name": user.name,
    "user_tier": user.tier,
    "current_date": datetime.now().isoformat(),
}
```

❌ **DON'T:**
```python
context = {
    "user": entire_user_object,  # ❌ Troppo pesante
    "db_session": session,        # ❌ Non serializzabile
}
```

### 4. Cache Optimization

✅ **DO:**
- Context consistente (stesse keys, stesso ordine)
- Usa `override_sections` per variazioni
- TTL appropriato (1h default)

❌ **DON'T:**
- Context con timestamp variabili (genera cache miss)
- Disabilitare cache senza motivo
- TTL troppo breve (< 5 minuti)

### 5. Token Management

✅ **DO:**
```python
# Limita history
history = conversation[-10:]  # Ultimi 10 messaggi

# Truncate RAG context
if len(rag_context) > 2000:
    rag_context = rag_context[:2000] + "..."
```

❌ **DON'T:**
```python
# Intera history (può essere enorme)
history = conversation  # ❌

# RAG context illimitato
rag_context = "\n".join(all_documents)  # ❌
```

### 6. Versioning Template

✅ **DO:**
```python
template_ids = [
    "customer_support_v1",
    "customer_support_v2",  # Nuova versione
]

# A/B testing
if user.id % 2 == 0:
    template_id = "customer_support_v2"
else:
    template_id = "customer_support_v1"
```

### 7. Error Handling

✅ **DO:**
```python
try:
    result = await prompt_builder.compile(...)
except TemplateNotFound:
    # Fallback a template default
    result = await prompt_builder.compile(
        template_id="default_fallback_v1"
    )
```

### 8. LangChain ChatPromptTemplate Best Practices

✅ **DO:**
```python
# Usa message roles appropriati
chat_prompt = ChatPromptTemplate.from_messages([
    SystemMessage(content="System instructions here"),  # Solo istruzioni sistema
    HumanMessage(content="Context: ..."),               # Context come user message
    MessagesPlaceholder(variable_name="chat_history"),  # History dinamica
    HumanMessage(content="{user_input}")                # Current user input
])

# Separa system da context
# System = comportamento LLM
# Context (HumanMessage) = dati specifici della richiesta
```

❌ **DON'T:**
```python
# Non mettere context nel SystemMessage
SystemMessage(content="You are helpful. Context: Product X costs...")  # ❌

# Non creare troppi SystemMessage
[
    SystemMessage(content="Part 1"),
    SystemMessage(content="Part 2"),  # ❌ Combina in uno solo
    SystemMessage(content="Part 3")
]

# Non usare string templates invece di MessagesPlaceholder
HumanMessage(content="History: {history}")  # ❌ Usa MessagesPlaceholder
```

### 9. Tools Integration

Quando usi tools con LangGraph, includi descrizioni nel prompt:

```python
# Template section per tools
{
    "type": "system",
    "template": """
{% if available_tools %}
You have access to these tools:
{% for tool in available_tools %}
- {{ tool.name }}: {{ tool.description }}
{% endfor %}

Use them when needed to answer the user's question.
{% endif %}
    """
}

# Il Prompt Builder fetcha tools dal MCP Server e li passa come context:
compiled = await prompt_builder.compile(
    template_id="agent_with_tools",
    context={
        "available_tools": await mcp_client.list_tools()
    }
)
```

### 10. Monitoring

✅ **DO:**
- Monitora cache hit rate (target: > 60%)
- Traccia token count medio
- Alert su template errors
- Log section usage statistics
- Track ChatPromptTemplate generation time
- Monitor message count per prompt (troppi messaggi → context overflow)

---

## Conclusione

Il **Prompt Builder** è il cuore della gestione prompt nel sistema chatbot. **L'integrazione con LangChain tramite ChatPromptTemplate** fornisce una struttura robusta e type-safe per costruire prompt complessi. Permette di:

1. **Centralizzare** la logica di prompt engineering
2. **Riutilizzare** template tra conversazioni diverse
3. **Ottimizzare** con caching intelligente
4. **Personalizzare** dinamicamente con Jinja2
5. **Strutturare** con message roles (SystemMessage, HumanMessage, AIMessage)
6. **Integrare** nativamente con LangGraph agent e LLM providers
7. **Monitorare** token usage e performance
8. **Iterare** rapidamente su nuovi template

### Vantaggi LangChain Integration

**Senza ChatPromptTemplate:**
```python
# String monolitico, difficile da gestire
prompt = "System: You are helpful.\n\nContext: ...\n\nUser: Hello\nAssistant:"
```

**Con ChatPromptTemplate:**
```python
# Strutturato, type-safe, composable
ChatPromptTemplate.from_messages([
    SystemMessage(content="You are helpful."),
    HumanMessage(content="Context: ..."),
    MessagesPlaceholder(variable_name="chat_history"),
    HumanMessage(content="{user_input}")
])
```

✅ **Type safety** - Compile-time checks su message roles
✅ **LLM compatibility** - Formato nativo per tutti i provider
✅ **Composability** - Facile aggiungere/rimuovere sezioni
✅ **LangGraph native** - Integrazione diretta senza parsing
✅ **Testing** - Mock messages per unit tests

### Quick Reference

| Operazione | Endpoint | Descrizione |
|-----------|----------|-------------|
| Compila prompt | `POST /compile` | Genera prompt da template + context |
| Crea template | `POST /templates` | Nuovo template |
| Lista templates | `GET /templates` | Tutti i template |
| Preview | `POST /templates/{id}/preview` | Anteprima con sample data |
| Valida syntax | `POST /validate-syntax` | Controllo Jinja2 |

### Link Utili

**LangChain:**
- [ChatPromptTemplate Documentation](https://python.langchain.com/docs/modules/model_io/prompts/prompt_templates/) - LangChain prompt templates
- [Message Types](https://python.langchain.com/docs/modules/model_io/prompts/message_types/) - SystemMessage, HumanMessage, AIMessage
- [MessagesPlaceholder](https://python.langchain.com/docs/modules/model_io/prompts/message_placeholders/) - Dynamic message insertion

**Altre Tecnologie:**
- [Jinja2 Documentation](https://jinja.palletsprojects.com/) - Template engine
- [tiktoken (Token Counting)](https://github.com/openai/tiktoken) - Token counting per OpenAI models

**Documentazione Progetto:**
- [ARCHITECTURE.md](ARCHITECTURE.md) - Architettura completa del sistema
- [API_REFERENCE.md](API_REFERENCE.md) - API di tutti i servizi
- [KNOWLEDGE_BASE_DEEP_DIVE.md](KNOWLEDGE_BASE_DEEP_DIVE.md) - RAG e vector search
- [MCP_SERVER_GUIDE.md](MCP_SERVER_GUIDE.md) - Tools e @tool decorator

---

**Versione Documento:** 1.0  
**Data:** 23 Gennaio 2026  
**Autore:** Chatbot AI Platform Team
