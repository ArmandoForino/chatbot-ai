# Chatbot AI Platform - Spiegazione Semplificata

## 🏗️ Architettura del Sistema

### 📦 **I 6 Microservizi + Infrastruttura**

```
                          🌐 UTENTE
                               ↓
                    ┌──────────────────────┐
                    │   🚪 GATEWAY (8000)  │
                    │   • Autentica (JWT)  │
                    │   • Rate limiting    │
                    │   • Routing          │
                    └──────────┬───────────┘
                               ↓
                    ┌──────────────────────┐
                    │   🧠 CHATBOT-CORE    │
                    │      (8001)          │
                    │   Orchestra tutto    │
                    └──────────┬───────────┘
                               ↓
        ┌──────────────────────┼──────────────────────┐
        ↓                      ↓                      ↓
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│📝 SESSION    │    │🔧 MCP-SERVER │    │📚 KNOWLEDGE  │
│   MANAGER    │    │    (8002)    │    │   BASE       │
│   (8005)     │    │              │    │   (8004)     │
│              │    │              │    │              │
│• Salva chat  │    │• Tools esterni│    │• Documenti   │
│• Recupera    │    │• APIs        │    │• RAG search  │
│  cronologia  │    │• Validazione │    │• Embeddings  │
└──────────────┘    └──────────────┘    └──────────────┘
        ↓                      ↓                      ↓
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│💾 POSTGRES   │    │⚡ REDIS      │    │🔍 QDRANT     │
│   (5432)     │    │  (6379)      │    │  (6333)      │
│              │    │              │    │              │
│• Persistenza │    │• Cache veloce│    │• Vettori     │
│• Storico     │    │• Sessioni hot│    │• Ricerca     │
└──────────────┘    └──────────────┘    └──────────────┘

                    ┌──────────────┐
                    │🤖 OLLAMA     │
                    │  (11434)     │
                    │  LLM Engine  │
                    └──────────────┘

                    ┌──────────────┐
                    │🎨 PROMPT     │
                    │  BUILDER     │
                    │  (8003)      │
                    │• Template    │
                    │• Compile     │
                    └──────────────┘
```

---

## 🔄 **Flusso di una Conversazione**

### **Esempio: Utente chiede "Che tempo fa oggi?"**

1. **🚪 GATEWAY (8000)**
   - Verifica JWT token dell'utente
   - Controlla rate limit (max 100 richieste/minuto)
   - Inoltra al Chatbot Core ✅

2. **🧠 CHATBOT-CORE (8001)**
   - Riceve la domanda
   - Chiede la cronologia al **Session Manager** → "Cosa abbiamo detto prima?"
   - Chiede contesto alla **Knowledge Base** → "Ci sono documenti rilevanti?"
   - Chiede il prompt al **Prompt Builder** → "Come devo comportarmi?"

3. **📝 SESSION MANAGER (8005)**
   - Recupera ultimi 10 messaggi da **Redis** (veloce!)
   - Se non in cache, prende da **PostgreSQL**
   - Ritorna: "5 minuti fa hai chiesto del traffico"

4. **📚 KNOWLEDGE BASE (8004)**
   - Cerca in **Qdrant** documenti simili a "tempo meteo"
   - Trova: "Guida servizi meteo disponibili"
   - Ritorna il contesto rilevante

5. **🎨 PROMPT BUILDER (8003)**
   - Prende template "chatbot-assistente"
   - Compila con variabili: nome utente, data, contesto
   - Ritorna prompt completo (con cache se già usato)

6. **🧠 CHATBOT-CORE decide**
   - Ha tutto: cronologia, contesto, prompt
   - Invia a **Ollama**: "Ho bisogno di uno strumento per il meteo"

7. **🤖 OLLAMA (11434)**
   - Analizza la richiesta
   - Risponde: "USA lo strumento `get_weather(città='Roma')`"

8. **🔧 MCP-SERVER (8002)**
   - Chatbot Core chiede di eseguire `get_weather`
   - Valida parametri con JSON schema
   - Chiama API meteo esterna → "Roma: 18°C, sereno"
   - Ritorna risultato

9. **🧠 CHATBOT-CORE richiama Ollama**
   - Passa risultato: "Lo strumento meteo dice 18°C"
   - Ollama genera risposta: "A Roma oggi ci sono 18 gradi e cielo sereno! 🌤️"

10. **📝 SESSION MANAGER salva**
    - Salva domanda utente + risposta in **PostgreSQL**
    - Cachea in **Redis** per accesso veloce
    - Aggiorna timestamp sessione

11. **🚪 GATEWAY ritorna all'utente**
    - "A Roma oggi ci sono 18 gradi e cielo sereno! 🌤️"

---

## 💾 **Database e Cache - Chi fa cosa**

### **🔴 Redis (Veloce, Volatile)**
- ⚡ Sessioni attive (ultima ora)
- 🚦 Rate limiting (contatori richieste)
- 🎨 Prompt compilati (cache)
- ⏱️ Tutto scade dopo 1 ora se non usato

### **🔵 PostgreSQL (Persistente, Affidabile)**
- 👤 Utenti e credenziali
- 💬 Cronologia completa conversazioni
- 📄 Metadati documenti
- 🔧 Registro tools MCP
- 🎨 Template prompt

### **🟢 Qdrant (Vettoriale, Semantico)**
- 📊 Embeddings documenti (vettori numerici)
- 🔍 Ricerca semantica ("tempo" → trova "meteo", "clima")
- 📚 Chunks di documenti per RAG

---

## 🛡️ **Sicurezza a Strati**

```
1️⃣ HTTPS/TLS         → Comunicazione criptata
2️⃣ JWT Token         → Autenticazione (scade dopo 15 min)
3️⃣ Rate Limiting     → Max 100 req/min per utente
4️⃣ Input Validation  → Sanitizzazione parametri
5️⃣ Circuit Breaker   → Protegge da servizi esterni down
```

---

## 📊 **Pattern Architetturali Chiave**

### **1. Hot/Cold Storage (Session Manager)**
- 🔥 Hot (Redis): Sessioni recenti, accesso < 1ms
- ❄️ Cold (Postgres): Cronologia completa, accesso < 100ms

### **2. Circuit Breaker (MCP Server)**
- ✅ CLOSED: Tool funziona normalmente
- ❌ OPEN: Tool fallito 5 volte → blocca chiamate (fail fast)
- 🔄 HALF-OPEN: Dopo 60s, prova 2 richieste test

### **3. RAG - Retrieval Augmented Generation (Knowledge Base)**
- Invece di "allucinare", il LLM riceve documenti reali
- Vettorizza domanda → cerca simili in Qdrant → passa contesto a Ollama

### **4. Template Modulari (Prompt Builder)**
- Sezioni riutilizzabili con priorità
- Esempio: `base + supporto-clienti + etica`
- Versioning: rollback se prompt nuovo rompe qualcosa

---

## 🎯 **Perché questa architettura?**

✅ **Scalabilità**: Chatbot Core riceve 1000 req/s? Aggiungi repliche solo a lui  
✅ **Resilienza**: Gateway down? Gli altri servizi funzionano  
✅ **Manutenibilità**: Aggiorna Prompt Builder senza toccare altro  
✅ **Performance**: Async + cache = risponde in < 2 secondi  
✅ **Sicurezza**: Autenticazione centralizzata + validazione everywhere  

---

## 🚀 **Tecnologie Usate**

| Componente | Tecnologia | Perché |
|------------|-----------|--------|
| **Backend** | FastAPI + Python 3.11 | Async, veloce, type-safe |
| **ORM** | SQLAlchemy 2.x | Async, potente |
| **Validazione** | Pydantic 2.5 | Type checking runtime |
| **LLM** | Ollama | Open source, local |
| **Cache** | Redis 7 | In-memory, velocissimo |
| **DB** | PostgreSQL 15 | ACID, affidabile |
| **Vector DB** | Qdrant | Ricerca semantica |
| **Orchestrazione** | Docker Compose (dev) / Kubernetes (prod) | Containerizzazione |
| **Monitoring** | Prometheus + Grafana | Metriche e alerting |

---

## 🔧 **Ambiente di Sviluppo**

### **Docker Compose Development Mode**
- Hot-reload attivo su tutti i servizi
- Volume mounts per sviluppo live
- Redis Commander (8081) per debug cache
- Tutti i servizi loggano in DEBUG mode

### **Porte Servizi**
- **8000**: Gateway (autenticazione + routing)
- **8001**: Chatbot Core (orchestrazione)
- **8002**: MCP Server (tools esterni)
- **8003**: Prompt Builder (template)
- **8004**: Knowledge Base (RAG + embeddings)
- **8005**: Session Manager (conversazioni)
- **5432**: PostgreSQL
- **6379**: Redis
- **6333**: Qdrant
- **11434**: Ollama
- **8081**: Redis Commander (dev only)

---

## 📚 **Risorse Aggiuntive**

- [ARCHITECTURE.md](ARCHITECTURE.md) - Documentazione tecnica completa
- [OVERVIEW.md](OVERVIEW.md) - Panoramica dettagliata e narrativa
- [API_REFERENCE.md](API_REFERENCE.md) - Riferimento API completo
- [DEVELOPMENT.md](DEVELOPMENT.md) - Guida sviluppo e debugging
- [DEPLOYMENT.md](DEPLOYMENT.md) - Deploy in produzione (Kubernetes)
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) - Risoluzione problemi comuni
