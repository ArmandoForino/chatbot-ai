# Prompt Classifier Service - Guida Tecnica

## Abstract

Il presente documento descrive l'architettura, l'implementazione e l'integrazione del servizio **Prompt Classifier** all'interno della piattaforma ChatbotAI. Il servizio implementa un sistema di riformulazione e classificazione dei prompt utente basato su Large Language Model (LLM), con l'obiettivo di ottimizzare le query per sistemi di Retrieval-Augmented Generation (RAG). L'approccio proposto migliora significativamente la precisione del recupero semantico attraverso la trasformazione dei prompt in linguaggio naturale in termini di ricerca ottimizzati per embedding vettoriali.

---

## Indice

- [1. Introduzione](#1-introduzione)
- [2. Fondamenti Teorici](#2-fondamenti-teorici)
- [3. Architettura del Sistema](#3-architettura-del-sistema)
- [4. Metodologia di Classificazione](#4-metodologia-di-classificazione)
- [5. Integrazione con RAG Pipeline](#5-integrazione-con-rag-pipeline)
- [6. API Reference](#6-api-reference)
- [7. Configurazione e Deployment](#7-configurazione-e-deployment)
- [8. Valutazione e Metriche](#8-valutazione-e-metriche)
- [9. Limitazioni e Sviluppi Futuri](#9-limitazioni-e-sviluppi-futuri)
- [10. Conclusioni](#10-conclusioni)

---

## 1. Introduzione

### 1.1 Problema Affrontato

I sistemi RAG (Retrieval-Augmented Generation) basano la loro efficacia sulla qualita del recupero di documenti rilevanti. Tuttavia, le query formulate in linguaggio naturale presentano caratteristiche che ne limitano l'efficacia nella ricerca semantica:

1. **Ridondanza Lessicale**: Parole di cortesia, riempitivi e formule idiomatiche che non contribuiscono al significato semantico
2. **Ambiguita Sintattica**: Strutture frasali complesse che disperdono l'intento informativo
3. **Gap Terminologico**: Discrepanza tra il vocabolario dell'utente e quello dei documenti indicizzati
4. **Mancanza di Struttura**: Assenza di termini chiave isolati ottimali per la ricerca vettoriale

### 1.2 Soluzione Proposta

Il Prompt Classifier implementa un processo di **Query Reformulation** basato su LLM che trasforma i prompt utente in query ottimizzate per la ricerca semantica. Il sistema opera secondo il seguente paradigma:

```
Query Originale → [LLM Processing] → Query Riformulata + Metadati
```

**Esempio Concreto:**

| Componente | Valore |
|-----------|--------|
| **Input** | "Scusa, potresti dirmi come funziona la macchina del caffe per favore?" |
| **Output** | "macchina caffe funzionamento preparazione utilizzo" |
| **Keywords** | ["macchina", "caffe", "funzionamento", "preparazione"] |
| **Query Type** | procedural |
| **Confidence** | 0.92 |

### 1.3 Contributi del Servizio

Il Prompt Classifier offre i seguenti contributi:

- **Ottimizzazione Semantica**: Riduzione del rumore lessicale per migliorare la similarita coseno con i documenti rilevanti
- **Estrazione di Keywords**: Identificazione automatica dei termini chiave per analisi e monitoring
- **Classificazione Intent**: Categorizzazione del tipo di query per strategie di risposta differenziate
- **Degradazione Graceful**: Fallback robusto in caso di errori del modello

---

## 2. Fondamenti Teorici

### 2.1 Query Reformulation in Information Retrieval

La riformulazione delle query e una tecnica consolidata nell'Information Retrieval che mira a colmare il **vocabulary mismatch** tra utenti e documenti. Nel contesto dei sistemi RAG con embedding vettoriali, il problema assume nuove dimensioni:

```
┌─────────────────────────────────────────────────────────────────┐
│                    SPAZIO VETTORIALE                            │
│                                                                 │
│   Query Originale: "come funziona?"                            │
│         │                                                       │
│         ▼                                                       │
│   Embedding: [0.12, -0.34, ...]  ────┐                         │
│                                      │ Distanza                │
│                                      │ elevata                 │
│   Documento: "procedura operativa"   │                         │
│   Embedding: [0.78, 0.21, ...]  ◄────┘                         │
│                                                                 │
│   ─────────────────────────────────────────────────────────    │
│                                                                 │
│   Query Riformulata: "funzionamento procedura operativa"       │
│         │                                                       │
│         ▼                                                       │
│   Embedding: [0.71, 0.19, ...]  ────┐                         │
│                                      │ Distanza                │
│                                      │ ridotta                 │
│   Documento: "procedura operativa"   │                         │
│   Embedding: [0.78, 0.21, ...]  ◄────┘                         │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 Tassonomia delle Query

Il sistema classifica le query in base all'intento informativo secondo la seguente tassonomia:

| Tipo Query | Descrizione | Esempio |
|-----------|-------------|---------|
| **informative** | Richiesta di informazioni generali | "Quali sono i prodotti disponibili?" |
| **procedural** | Come eseguire un'operazione | "Come configuro il sistema?" |
| **comparative** | Confronto tra opzioni | "Qual e la differenza tra A e B?" |
| **definitional** | Definizione di un termine | "Cos'e un embedding?" |
| **troubleshooting** | Risoluzione di problemi | "Perche non funziona?" |
| **conversational** | Interazione sociale | "Ciao, come stai?" |
| **unknown** | Non classificabile | - |

### 2.3 Principi di Riformulazione

Il processo di riformulazione segue principi consolidati:

1. **Rimozione Stop Words Contestuali**: Eliminazione di parole funzionali
2. **Espansione Terminologica**: Aggiunta di sinonimi pertinenti
3. **Normalizzazione**: Conversione in termini di ricerca standardizzati
4. **Preservazione Semantica**: Mantenimento dell'intento originale

---

## 3. Architettura del Sistema

### 3.1 Posizione nell'Ecosistema

```
┌─────────────────────────────────────────────────────────────────────┐
│                         CHATBOT CORE                                 │
│                        (Orchestrator)                                │
└─────────────────────┬───────────────────────────────────────────────┘
                      │
      ┌───────────────┼───────────────┐
      │               │               │
      ▼               ▼               ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│   PROMPT     │ │  KNOWLEDGE   │ │    MODEL     │
│  CLASSIFIER  │ │    BASE      │ │   CONFIG     │
│   :8007      │ │    :8004     │ │    :8006     │
└──────────────┘ └──────────────┘ └──────────────┘
      │               ▲
      │               │
      └───────────────┘
       Query Ottimizzata
```

### 3.2 Componenti Interni

```
services/prompt-classifier/
├── main.py                         # FastAPI application, endpoints
├── config.py                       # BaseSettings configuration
├── models.py                       # Pydantic request/response models
├── requirements.txt                # Python dependencies
├── Dockerfile                      # Container definition
└── classifier/
    ├── __init__.py
    └── prompt_classifier.py        # Core classification logic
```

### 3.3 Diagramma di Flusso

```
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 1: Ricezione Request                                            │
│         POST /classify                                               │
│         {"prompt": "come funziona la macchina del caffe?"}          │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 2: Recupero Configurazione LLM                                  │
│                                                                      │
│  A. Query a model-config service (porta 8006)                       │
│  B. Recupero credenziali e parametri del modello                    │
│  C. Creazione istanza LLM via LLMFactory                            │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 3: Costruzione Prompt di Sistema                                │
│                                                                      │
│  SystemMessage: Istruzioni per riformulazione                       │
│  ├─ Regole di trasformazione                                        │
│  ├─ Formato output JSON atteso                                      │
│  └─ Tassonomia query types                                          │
│                                                                      │
│  HumanMessage: "Prompt da riformulare: {user_prompt}"               │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 4: Invocazione LLM                                              │
│                                                                      │
│  llm.ainvoke([SystemMessage, HumanMessage])                         │
│                                                                      │
│  Response JSON:                                                      │
│  {                                                                   │
│    "reformulated": "macchina caffe funzionamento",                  │
│    "keywords": ["macchina", "caffe", "funzionamento"],              │
│    "query_type": "procedural",                                      │
│    "confidence": 0.92                                               │
│  }                                                                   │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 5: Parsing e Validazione Response                               │
│                                                                      │
│  A. Estrazione JSON dalla risposta LLM                              │
│  B. Validazione campi obbligatori                                   │
│  C. Fallback a estrazione keywords euristica se parsing fallisce   │
└────────────────────┬────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│ STEP 6: Risposta al Client                                           │
│                                                                      │
│  ClassifyResponse:                                                   │
│  {                                                                   │
│    "original_prompt": "come funziona la macchina del caffe?",       │
│    "reformulated_prompt": "macchina caffe funzionamento",           │
│    "keywords": ["macchina", "caffe", "funzionamento"],              │
│    "query_type": "procedural",                                      │
│    "confidence": 0.92,                                              │
│    "processing_time_ms": 234.5                                      │
│  }                                                                   │
└─────────────────────────────────────────────────────────────────────┘
```

### 3.4 Dipendenze

| Dipendenza | Servizio | Scopo |
|-----------|----------|-------|
| **model-config** | :8006 | Configurazione LLM (provider, API key, parametri) |
| **LLMFactory** | chatbot-core | Factory per istanze LangChain LLM |

---

## 4. Metodologia di Classificazione

### 4.1 System Prompt

Il cuore del sistema e il prompt di sistema che istruisce l'LLM sul processo di riformulazione:

```python
CLASSIFIER_SYSTEM_PROMPT = """Sei un assistente specializzato nel riformulare
le domande degli utenti per ottimizzarle per la ricerca semantica in un
sistema RAG (Retrieval-Augmented Generation).

Il tuo compito e:
1. RIFORMULARE il prompt in modo che sia piu adatto per la ricerca vettoriale
2. ESTRARRE le parole chiave principali
3. CLASSIFICARE il tipo di query

Regole per la riformulazione:
- Rimuovi parole di cortesia e riempitivi ("per favore", "potresti", "vorrei sapere")
- Espandi acronimi se comuni nel dominio
- Usa sinonimi rilevanti per aumentare la copertura semantica
- Mantieni il focus sull'intento principale
- Output in formato termini di ricerca separati da spazi (NO frasi complete)

Tipi di query:
- informative: richiesta di informazioni generali
- procedural: come fare qualcosa (step-by-step)
- comparative: confronto tra opzioni
- definitional: definizione di un termine
- troubleshooting: risoluzione problemi
- conversational: chiacchierata generica
- unknown: non classificabile

IMPORTANTE: Rispondi SOLO con JSON valido nel seguente formato:
{
    "reformulated": "parole chiave ottimizzate per ricerca",
    "keywords": ["keyword1", "keyword2", "keyword3"],
    "query_type": "informative|procedural|...",
    "confidence": 0.95
}
"""
```

### 4.2 Algoritmo di Parsing

Il parsing della risposta LLM segue un approccio fault-tolerant:

```python
def _parse_llm_response(self, response_text: str, original_prompt: str) -> Dict:
    """
    Parsing con fallback multipli:

    1. Tentativo: Estrazione JSON via regex
    2. Fallback: Uso testo grezzo come reformulated_prompt
    3. Keywords: Estrazione euristica se non presenti
    """
    try:
        # Regex per estrarre JSON embedded
        json_match = re.search(r'\{[^{}]*\}', response_text, re.DOTALL)
        if json_match:
            data = json.loads(json_match.group())
            return {
                "reformulated_prompt": data.get("reformulated", original_prompt),
                "keywords": data.get("keywords", []),
                "query_type": data.get("query_type", "unknown"),
                "confidence": data.get("confidence", 0.5)
            }
    except json.JSONDecodeError:
        pass

    # Fallback: estrazione euristica keywords
    return {
        "reformulated_prompt": response_text.strip() or original_prompt,
        "keywords": self._extract_keywords_fallback(original_prompt),
        "query_type": "unknown",
        "confidence": 0.0
    }
```

### 4.3 Estrazione Keywords Euristica (Fallback)

In caso di fallimento del parsing JSON, il sistema applica un'estrazione basata su stop words:

```python
def _extract_keywords_fallback(self, text: str) -> List[str]:
    """
    Estrazione keywords mediante rimozione stop words.

    Supporta italiano e inglese.
    Restituisce max 10 keywords uniche.
    """
    stop_words = {
        # Italian
        "il", "lo", "la", "i", "gli", "le", "un", "uno", "una",
        "di", "a", "da", "in", "con", "su", "per", "tra", "fra",
        "e", "o", "ma", "se", "che", "come", "quando", "dove",
        # English
        "the", "a", "an", "is", "are", "was", "were", "be",
        "to", "of", "in", "for", "on", "with", "at", "by",
        # ... (lista completa nel codice)
    }

    words = re.findall(r'\b\w+\b', text.lower())
    keywords = [w for w in words if len(w) > 2 and w not in stop_words]
    return list(dict.fromkeys(keywords))[:10]
```

---

## 5. Integrazione con RAG Pipeline

### 5.1 Flusso di Integrazione

L'integrazione con il chatbot-core avviene tramite il `PromptClassifierClient`:

```
┌─────────────────────────────────────────────────────────────────────┐
│                    ORCHESTRATOR (chatbot-core)                       │
│                                                                      │
│  1. Ricezione messaggio utente                                      │
│  2. Check: enable_classification == true && enable_rag == true      │
│  3. Check: _classifier_available == true (modello configurato)      │
│                                                                      │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │ if should_classify:                                           │  │
│  │     classification = await classifier_client.classify(        │  │
│  │         prompt=user_message,                                  │  │
│  │         include_classification=True                           │  │
│  │     )                                                         │  │
│  │     search_query = classification["reformulated_prompt"]      │  │
│  │ else:                                                         │  │
│  │     search_query = user_message                               │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  4. RAG Search con search_query (riformulata)                       │
│  5. LLM response con documenti recuperati                           │
│  6. Risposta con classification_result nei metadati                 │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### 5.2 Parametri di Controllo

| Parametro | Tipo | Default | Descrizione |
|-----------|------|---------|-------------|
| `enable_classification` | bool | false | Abilita la classificazione del prompt |
| `enable_rag` | bool | true | Abilita la ricerca RAG |
| `rag_relevance_threshold` | float | 0.6 | Soglia minima di rilevanza documenti |

**Nota**: La classificazione viene eseguita **solo** quando entrambi `enable_classification` e `enable_rag` sono `true`. Questo perche la riformulazione e specificamente progettata per ottimizzare la ricerca semantica.

### 5.3 Gestione Degradazione Graceful

Il sistema implementa una strategia di degradazione graceful:

```python
# Durante connect() dell'orchestrator
try:
    classifier_config = await self.classifier_client.get("/config")
    if classifier_config and classifier_config.get("default_model"):
        self._classifier_available = True
    else:
        self._classifier_available = False
        logger.warning("classifier_not_configured")
except Exception:
    self._classifier_available = False

# Durante process_message()
if should_classify and enable_rag and not self._classifier_available:
    logger.info("classification_skipped_no_model")
    # Procede con prompt originale
```

### 5.4 Esempio di Risposta con Classificazione

```json
{
  "response": "La macchina del caffe funziona attraverso...",
  "session_id": "sess_abc123",
  "rag_used": true,
  "rag_context": "Documento: Guida Macchina Caffe...",
  "classification_used": true,
  "classification_result": {
    "original_prompt": "come funziona la macchina del caffe?",
    "reformulated_prompt": "macchina caffe funzionamento procedura",
    "keywords": ["macchina", "caffe", "funzionamento"],
    "query_type": "procedural",
    "confidence": 0.89
  }
}
```

---

## 6. API Reference

### 6.1 POST /classify

Classifica e riformula un singolo prompt.

**Request:**
```json
POST /classify
Content-Type: application/json

{
  "prompt": "Potresti dirmi come funziona la macchina del caffe per favore?",
  "model_name": "classifier",
  "include_classification": true,
  "language": "it",
  "context": "Contesto opzionale per guidare la riformulazione"
}
```

**Response (200 OK):**
```json
{
  "original_prompt": "Potresti dirmi come funziona la macchina del caffe per favore?",
  "reformulated_prompt": "macchina caffe funzionamento utilizzo preparazione",
  "keywords": ["macchina", "caffe", "funzionamento", "utilizzo", "preparazione"],
  "query_type": "procedural",
  "confidence": 0.92,
  "model_name": "classifier",
  "processing_time_ms": 245.67,
  "timestamp": "2026-01-31T10:30:00Z"
}
```

**Errors:**
| Status | Descrizione |
|--------|-------------|
| 400 | Prompt vuoto o modello non trovato |
| 500 | Errore interno di classificazione |

### 6.2 POST /classify/batch

Classifica multipli prompt in batch.

**Request:**
```json
POST /classify/batch
Content-Type: application/json

{
  "prompts": [
    "come funziona la macchina del caffe?",
    "quali sono i prezzi dei prodotti?",
    "dov'e l'ufficio assistenza?"
  ],
  "model_name": "classifier",
  "include_classification": true
}
```

**Response (200 OK):**
```json
{
  "results": [
    {
      "original_prompt": "come funziona la macchina del caffe?",
      "reformulated_prompt": "macchina caffe funzionamento",
      "keywords": ["macchina", "caffe", "funzionamento"],
      "query_type": "procedural",
      "confidence": 0.91,
      "processing_time_ms": 234.5
    },
    // ... altri risultati
  ],
  "total": 3,
  "successful": 3,
  "failed": 0
}
```

### 6.3 GET /config

Recupera la configurazione corrente del servizio.

**Response (200 OK):**
```json
{
  "default_model": "classifier",
  "temperature": 0.3,
  "max_tokens": 256,
  "available_models": ["classifier", "gpt-4o", "llama3.1:8b"]
}
```

### 6.4 PATCH /config

Aggiorna la configurazione del servizio a runtime.

**Request:**
```json
PATCH /config
Content-Type: application/json

{
  "default_model": "gpt-4o",
  "temperature": 0.5,
  "max_tokens": 512
}
```

### 6.5 GET /health

Health check con stato delle dipendenze.

**Response (200 OK):**
```json
{
  "status": "healthy",
  "service": "prompt-classifier",
  "timestamp": "2026-01-31T10:30:00Z",
  "dependencies": {
    "model_config": {"status": "healthy"},
    "classifier_model": {
      "status": "healthy",
      "model": "classifier"
    }
  }
}
```

---

## 7. Configurazione e Deployment

### 7.1 Variabili d'Ambiente

| Variabile | Default | Descrizione |
|-----------|---------|-------------|
| `SERVICE_PORT` | 8007 | Porta del servizio |
| `MODEL_CONFIG_URL` | http://model-config:8006 | URL del servizio model-config |
| `MODEL_CONFIG_INTERNAL_TOKEN` | - | Token di autenticazione inter-servizi |
| `DEFAULT_CLASSIFIER_MODEL` | default | Nome configurazione modello default |
| `DEFAULT_TEMPERATURE` | 0.3 | Temperatura LLM |
| `DEFAULT_MAX_TOKENS` | 256 | Max tokens risposta |
| `LOG_LEVEL` | INFO | Livello di logging |

### 7.2 Docker Compose

```yaml
prompt-classifier:
  build:
    context: .
    dockerfile: services/prompt-classifier/Dockerfile
  ports:
    - "8007:8007"
    - "9097:9090"  # Prometheus metrics
  extra_hosts:
    - "sglang.dgx:192.168.9.10"  # Per modelli locali
  environment:
    - PYTHONPATH=/app
    - LOG_LEVEL=INFO
    - MODEL_CONFIG_URL=http://model-config:8006
    - MODEL_CONFIG_INTERNAL_TOKEN=${INTERNAL_SERVICE_TOKEN:-change-me}
    - DEFAULT_CLASSIFIER_MODEL=${DEFAULT_CLASSIFIER_MODEL:-default}
  depends_on:
    model-config:
      condition: service_healthy
  healthcheck:
    test: ["CMD", "curl", "-f", "http://localhost:8007/health"]
    interval: 30s
    timeout: 10s
    start_period: 40s
    retries: 3
```

### 7.3 Configurazione Modello in model-config

Prima di utilizzare il servizio, e necessario creare una configurazione modello nel servizio `model-config`:

```json
POST http://localhost:8006/models
Content-Type: application/json
X-Internal-Token: {token}

{
  "name": "classifier",
  "display_name": "Prompt Classifier Model",
  "provider_type": "openai",
  "model_id": "gpt-4o-mini",
  "api_key": "${OPENAI_API_KEY}",
  "endpoint": "https://api.openai.com/v1",
  "is_active": true,
  "metadata": {
    "purpose": "prompt-classification",
    "recommended_temperature": 0.3
  }
}
```

---

## 8. Valutazione e Metriche

### 8.1 Metriche Prometheus

Il servizio espone metriche Prometheus sulla porta 9090 (mappata su 9097 in Docker):

| Metrica | Tipo | Descrizione |
|---------|------|-------------|
| `prompt_classifier_requests_total` | Counter | Totale richieste |
| `prompt_classifier_request_duration_seconds` | Histogram | Latenza richieste |
| `prompt_classifier_classification_success_total` | Counter | Classificazioni riuscite |
| `prompt_classifier_classification_failure_total` | Counter | Classificazioni fallite |

### 8.2 Indicatori di Qualita

La qualita della classificazione puo essere valutata attraverso:

1. **Confidence Score**: Confidenza auto-riportata dal modello (0.0-1.0)
2. **Downstream RAG Performance**: Miglioramento nella rilevanza dei documenti recuperati
3. **Processing Time**: Latenza della classificazione (target: < 500ms)

### 8.3 Analisi delle Keywords

Le keywords estratte possono essere utilizzate per:

- Costruzione di indici di ricerca
- Analisi dei pattern di query degli utenti
- Ottimizzazione della knowledge base
- Monitoring dei topic trend

---

## 9. Limitazioni e Sviluppi Futuri

### 9.1 Limitazioni Correnti

1. **Dipendenza da LLM Esterno**: Richiede un modello LLM configurato e disponibile
2. **Latenza**: Aggiunge latenza al flusso di chat (200-500ms tipicamente)
3. **Costi**: Consuma token del modello LLM per ogni classificazione
4. **Single Language Focus**: Ottimizzato principalmente per italiano

### 9.2 Sviluppi Futuri

1. **Caching delle Classificazioni**: Implementare cache Redis per query simili
2. **Modello Locale Dedicato**: Fine-tuning di un modello locale specifico per classificazione
3. **Multi-Language Enhancement**: Miglior supporto per lingue multiple
4. **Query Expansion**: Tecniche di espansione query basate su thesaurus
5. **Learning from Feedback**: Apprendimento dai risultati della ricerca RAG

---

## 10. Conclusioni

Il servizio Prompt Classifier rappresenta un componente chiave per l'ottimizzazione dei sistemi RAG nella piattaforma ChatbotAI. Attraverso l'utilizzo di LLM per la riformulazione delle query, il sistema migliora significativamente la precisione del recupero semantico, permettendo al chatbot di fornire risposte piu pertinenti e accurate.

L'architettura modulare e la strategia di degradazione graceful garantiscono che il sistema rimanga operativo anche in condizioni non ottimali, mentre le API RESTful standard facilitano l'integrazione con altri componenti della piattaforma.

### Quick Reference

| Endpoint | Metodo | Descrizione |
|----------|--------|-------------|
| `/classify` | POST | Classifica singolo prompt |
| `/classify/batch` | POST | Classifica batch di prompt |
| `/config` | GET | Recupera configurazione |
| `/config` | PATCH | Aggiorna configurazione |
| `/health` | GET | Health check |
| `/metrics` | GET | Metriche Prometheus |

### Riferimenti

**Documentazione Interna:**
- [ARCHITECTURE.md](ARCHITECTURE.md) - Architettura generale del sistema
- [PROMPT_BUILDER_GUIDE.md](PROMPT_BUILDER_GUIDE.md) - Gestione template prompt
- [KNOWLEDGE_BASE_DEEP_DIVE.md](KNOWLEDGE_BASE_DEEP_DIVE.md) - Sistema RAG e vector search

**Letteratura:**
- Robertson, S. & Zaragoza, H. (2009). *The Probabilistic Relevance Framework: BM25 and Beyond*
- Lewis, P. et al. (2020). *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*
- Gao, L. et al. (2023). *Precise Zero-Shot Dense Retrieval without Relevance Labels*

---

**Versione Documento:** 1.0
**Data:** 31 Gennaio 2026
**Autore:** ChatbotAI Platform Team
