# 🔧 LLM Provider Configuration

Il sistema supporta provider LLM multipli tramite **LangChain**, che fornisce un'interfaccia unificata attraverso la classe `BaseChatModel`. Tutti i provider (Ollama, OpenAI, Anthropic) sono accessibili attraverso le loro rispettive integrazioni LangChain: `ChatOllama`, `ChatOpenAI`, `ChatAnthropic`.

Questa architettura basata su LangChain offre:
- **Interfaccia unificata** - Lo stesso codice funziona con tutti i provider
- **Type safety** - Type hints completi per tutti i parametri
- **Streaming nativo** - Supporto SSE integrato
- **Configurazione dinamica** - Parametri come `temperature` e `max_tokens` configurabili per-request
- **Estendibilità** - Facile aggiungere nuovi provider supportati da LangChain

## Provider Supportati

### ✅ SGLang su DGX (Raccomandato per Produzione)
```bash
# docker-compose.sglang.yml
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://192.168.9.10:3000/v1
OPENAI_API_KEY=EMPTY  # SGLang non richiede API key
OPENAI_MODEL=default  # O il nome del modello caricato in SGLang
OPENAI_TEMPERATURE=0.7
OPENAI_MAX_TOKENS=2048
OPENAI_TIMEOUT=120
```

### ✅ Ollama (Sviluppo Locale)
```bash
# docker-compose.dev.yml
LLM_PROVIDER=ollama
OLLAMA_HOST=http://ollama
OLLAMA_PORT=11434
OLLAMA_MODEL=gemma2:2b           # Modello primario
OLLAMA_FALLBACK_MODEL=gemma2:2b  # Modello di fallback
OLLAMA_TEMPERATURE=0.7
OLLAMA_TIMEOUT=120
```

### ✅ OpenAI API (Cloud)
```bash
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4
OPENAI_TEMPERATURE=0.7
```

### 🔜 Anthropic (Coming Soon)
```bash
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-3-opus-20240229
ANTHROPIC_TEMPERATURE=0.7
```

## Configurazione SGLang su DGX

### Setup SGLang
Sul tuo server DGX, SGLang espone un'API compatibile OpenAI:
```bash
# Sul DGX, avvia SGLang con il tuo modello
python -m sglang.launch_server \
  --model-path meta-llama/Llama-2-70b-chat-hf \
  --host 0.0.0.0 \
  --port 3000
```

### Scoprire Modelli Disponibili
```bash
# Controllare quale modello è caricato in SGLang
curl http://192.168.9.10:3000/v1/models

# Risposta esempio:
# {
#   "object": "list",
#   "data": [
#     {
#       "id": "meta-llama/Llama-2-70b-chat-hf",
#       "object": "model",
#       "created": 1234567890,
#       "owned_by": "sglang"
#     }
#   ]
# }
```

### Configurare il Chatbot
```bash
# Avviare con configurazione SGLang
docker-compose -f docker-compose.sglang.yml up -d

# Verificare connessione
docker exec -it chatbot-core-dev curl http://192.168.9.10:3000/v1/models

# Controllare health
curl http://localhost:8001/health
```

### Networking Docker → DGX

**Windows/Mac (Docker Desktop):**
```yaml
OPENAI_BASE_URL: http://host.docker.internal:3000/v1
```

**Linux:**
```yaml
OPENAI_BASE_URL: http://192.168.9.10:3000/v1
```

**Kubernetes:**
```yaml
OPENAI_BASE_URL: http://sglang-service.sglang-ns.svc.cluster.local/v1
```

### Performance Tuning
```yaml
# Per modelli grandi o risposte complesse
OPENAI_TIMEOUT: 300
OPENAI_MAX_TOKENS: 4096

# Per risposte deterministiche
OPENAI_TEMPERATURE: 0.1
```

## Configurazione Modelli Ollama

### Modelli Disponibili su Ollama
- **gemma2:2b** - Google Gemma 2 (2.6B parametri, veloce)
- **llama3.1:8b** - Meta Llama 3.1 (8B parametri, bilanciato)
- **mistral:7b** - Mistral AI (7B parametri, efficiente)
- **qwen2.5:7b** - Alibaba Qwen 2.5 (7B parametri, multilingua)

### Installare Nuovi Modelli
```bash
# Entrare nel container Ollama
docker exec -it ollama-dev /bin/bash

# Installare un modello
ollama pull llama3.1:8b
ollama pull mistral:7b
ollama pull qwen2.5:7b

# Verificare modelli installati
ollama list
```

### Cambiare Modello
```bash
# Editare docker-compose.dev.yml
OLLAMA_MODEL=llama3.1:8b
OLLAMA_FALLBACK_MODEL=mistral:7b

# Riavviare il servizio
docker-compose -f docker-compose.dev.yml restart chatbot-core
```

## Architettura Multi-Provider (LangChain-Based)

```
┌─────────────────────────────┐
│   Chatbot Core              │
│   LangGraph Agent           │
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│   LLM Factory               │
│   (creates BaseChatModel)   │
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│   BaseChatModel             │ ◄─── LangChain Abstract Base Class
│   (LangChain Interface)     │
└──────────┬──────────────────┘
           │
     ┌─────┴─────────────────┬──────────────┐
     ▼                       ▼              ▼
┌──────────────┐   ┌──────────────┐  ┌─────────────────┐
│ ChatOllama   │   │ ChatOpenAI   │  │ ChatAnthropic   │
│ ✅            │   │ ✅            │  │ ✅               │
│ (LangChain)  │   │ (LangChain)  │  │ (LangChain)     │
└──────┬───────┘   └──────┬───────┘  └──────┬──────────┘
       │                  │                 │
       │                  ├─ OpenAI API (Cloud)
       │                  ├─ SGLang (DGX) ⭐
       │                  └─ vLLM (On-Premise)
       │
       └─ Ollama (Local Dev)
```

**Key Features:**
- Tutti i provider ereditano da `BaseChatModel` di LangChain
- Interfaccia Python identica per tutti: `invoke()`, `ainvoke()`, `stream()`, `astream()`
- Supporto nativo per `temperature`, `max_tokens`, `streaming`, `callbacks`
- Integrazione diretta con LangGraph agent senza adapter layer

## Confronto Provider

| Provider | Latenza | Costo | Scalabilità | Use Case |
|----------|---------|-------|-------------|----------|
| **SGLang (DGX)** | ~50-200ms | Hardware proprietario | Alta (GPU cluster) | **Produzione enterprise** ⭐ |
| **Ollama** | ~100-500ms | Gratis | Limitata (CPU/GPU singola) | **Sviluppo locale** |
| **OpenAI API** | ~200-1000ms | $$ per token | Illimitata (cloud) | **Prototipazione rapida** |
| **vLLM** | ~50-200ms | Hardware proprietario | Alta (GPU cluster) | **Produzione on-premise** |

## Aggiungere un Nuovo Provider

Grazie a LangChain, aggiungere un nuovo provider è estremamente semplice:

### 1. Verificare se LangChain lo supporta già
Controlla la [documentazione LangChain Integrations](https://python.langchain.com/docs/integrations/chat/).
Provider supportati includono: OpenAI, Anthropic, Cohere, HuggingFace, Google VertexAI, Azure OpenAI, e molti altri.

### 2. Aggiungere al factory in `llm/factory.py`:
```python
from langchain_community.chat_models import ChatNewProvider

def create_llm(
    provider: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    streaming: bool = False,
    **kwargs
) -> BaseChatModel:
    # ... existing providers ...

    elif provider == "newprovider":
        return ChatNewProvider(
            model=model or config.newprovider_model,
            temperature=temperature if temperature is not None else config.newprovider_temperature,
            max_tokens=max_tokens or config.newprovider_max_tokens,
            api_key=config.newprovider_api_key,
            streaming=streaming,
            **kwargs
        )
```

### 3. Aggiungere configurazione in `config.py`:
```python
# New Provider Configuration
newprovider_api_key: str = Field(default="", env="NEWPROVIDER_API_KEY")
newprovider_model: str = Field(default="model-name", env="NEWPROVIDER_MODEL")
newprovider_temperature: float = Field(default=0.7, env="NEWPROVIDER_TEMPERATURE")
newprovider_max_tokens: int = Field(default=2048, env="NEWPROVIDER_MAX_TOKENS")
```

### 4. Aggiungere dipendenza in `requirements.txt`:
```txt
langchain-newprovider==x.y.z
```

### 5. Documentare nel README!

**Nota:** Se LangChain non supporta ancora il tuo provider, puoi creare un custom `BaseChatModel` wrapper seguendo la [guida LangChain per custom chat models](https://python.langchain.com/docs/modules/model_io/chat/custom_chat_model/).

## Esempi d'Uso

### Deploy con Ollama Locale
```yaml
# docker-compose.dev.yml
chatbot-core:
  environment:
    LLM_PROVIDER: ollama
    OLLAMA_HOST: http://ollama
    OLLAMA_MODEL: gemma2:2b
```

### Deploy con OpenAI (futuro)
```yaml
chatbot-core:
  environment:
    LLM_PROVIDER: openai
    OPENAI_API_KEY: ${OPENAI_API_KEY}
    OPENAI_MODEL: gpt-4
```

### Switching Dinamico
**Grazie all'interfaccia unificata di LangChain (`BaseChatModel`), cambiare provider non richiede modifiche al codice dell'agent**.

Il provider viene scelto all'avvio basandosi su `LLM_PROVIDER`:
1. Modificare `LLM_PROVIDER` in docker-compose
2. Riavviare il servizio: `docker-compose restart chatbot-core`

L'agent LangGraph continuerà a funzionare identicamente perché tutti i provider espongono gli stessi metodi:
- `invoke()` / `ainvoke()` - Chiamata sincrona/asincrona
- `stream()` / `astream()` - Streaming di token
- `.bind_tools()` - Tool binding per function calling
- Tutti supportano `temperature`, `max_tokens`, callbacks

**Esempio:** Passare da Ollama locale a OpenAI in produzione senza cambiare una riga di codice nell'agent.

## Testing

```bash
# Test con Ollama
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Hello!",
    "user_id": "test_user"
  }'

# Health check mostra provider attivo
curl http://localhost:8001/health
# Response:
# {
#   "status": "healthy",
#   "dependencies": {
#     "ollama": "healthy"  # O "openai", "anthropic"
#   }
# }
```

## Note Importanti

1. **Inizializzazione Pulita**: Lo schema PostgreSQL è completo in `init.sql`, funziona da 0
2. **Configurazione via ENV**: Tutti i parametri configurabili tramite variabili d'ambiente
3. **Fallback**: Ollama supporta modelli di fallback, altri provider potrebbero implementarlo diversamente
4. **Performance**: Ollama locale è più veloce ma richiede GPU, provider cloud hanno latenza ma scalano facilmente

## Risoluzione Problemi

### Modello Ollama Non Trovato (404)
```bash
# Verificare modelli installati
docker exec ollama-dev ollama list

# Installare modello
docker exec ollama-dev ollama pull gemma2:2b

# Verificare configurazione
docker exec chatbot-core-dev env | grep OLLAMA
```

### Provider Non Supportato
```
ValueError: Unsupported LLM provider: xyz
```
Verifica `LLM_PROVIDER` in docker-compose.dev.yml sia uno tra: `ollama`, `openai`, `anthropic`
