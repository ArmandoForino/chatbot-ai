# ChatbotAI LangChain Platform - Documentation Index

[![API Compatibility](https://img.shields.io/badge/API%20Compatibility-95%25%2B-brightgreen)](../COMPATIBILITY_CHANGELOG.md)
[![LangChain](https://img.shields.io/badge/LangChain-0.2.0-purple)](https://python.langchain.com/)
[![Status](https://img.shields.io/badge/Status-Production%20Ready-green)]()

Complete documentation overview and quick navigation guide for the **LangChain-powered** microservices implementation.

---

## 🎯 Documentation Structure

### 🆕 LangChain Migration & Compatibility

1. **[LANGCHAIN_MIGRATION_ARCHITECTURE.md](../LANGCHAIN_MIGRATION_ARCHITECTURE.md)** - LangChain Architecture (2,200+ lines) ⭐
   - Complete microservices architecture with LangChain/LangGraph
   - API Compatibility Status (95%+)
   - LangChain implementation details (LangGraph, @tool, QdrantVectorStore, etc.)
   - Backward compatibility strategy
   - Testing & Validation
   - Performance metrics

2. **[COMPATIBILITY_CHANGELOG.md](../COMPATIBILITY_CHANGELOG.md)** - Compatibility Guide (500+ lines) ⭐
   - Service-by-service compatibility fixes
   - OLD vs LANGCHAIN format examples
   - Backward compatibility principles
   - Testing results
   - Migration timeline

3. **[API_COMPATIBILITY_ANALYSIS.md](../API_COMPATIBILITY_ANALYSIS.md)** - Compatibility Analysis
   - Detailed comparison OLD vs LANGCHAIN APIs
   - Gaps identified and resolved
   - Service compatibility matrix

4. **[COMPATIBILITY_FIXES.md](../COMPATIBILITY_FIXES.md)** - Quick Fix Guide
   - Priority fixes for 95% compatibility
   - Implementation examples
   - Code snippets

### Getting Started

5. **[README.md](../README.md)** - Project overview
   - Quick introduction
   - Technology stack (LangChain + LangGraph + FastAPI)
   - System architecture diagram
   - API Compatibility badges
   - Quick start instructions
   - Postman Collections guide

6. **[OVERVIEW.md](OVERVIEW.md)** - Narrative overview
   - Discursive explanation of the entire platform
   - How LangChain/LangGraph orchestrate conversations
   - Clear, accessible language
   - Perfect for non-technical stakeholders

7. **[QUICK_START.md](../QUICK_START.md)** - Setup guide
   - Prerequisites (Docker, Python 3.11+, optional Ollama)
   - Environment setup
   - First deployment (Docker Compose)
   - Testing endpoints (Postman Collections included!)
   - Development workflow

### Core Documentation

8. **[ARCHITECTURE.md](ARCHITECTURE.md)** - System design (60+ pages)
   - High-level architecture (6 microservices)
   - LangChain/LangGraph integration points
   - Microservices detailed design
   - Data flow diagrams
   - Database schemas (PostgreSQL + Redis + Qdrant)
   - Technology decisions rationale
   - Scalability patterns
   - Security architecture

9. **[API_REFERENCE.md](API_REFERENCE.md)** - Complete API docs
   - All endpoints for 6 services (fully backward compatible!)
   - Request/response schemas (OLD + LANGCHAIN formats)
   - Authentication flows (JWT)
   - Error codes reference
   - Rate limiting details
   - Pagination & filtering
   - Code examples (curl + Python)

10. **[DEPLOYMENT.md](DEPLOYMENT.md)** - Production deployment
    - Environment configuration
    - Docker Compose deployment
    - Kubernetes deployment (infrastructure/kubernetes/)
    - Post-deployment verification
    - Monitoring setup (Prometheus + Grafana)
    - Backup & recovery
    - Scaling strategies (HPA, autoscaling)
    - Security hardening

11. **[DEVELOPMENT.md](DEVELOPMENT.md)** - Developer guide
    - Development environment setup
    - Project structure explained (shared/ + services/)
    - Code standards & style guide (Pydantic, type hints)
    - Adding new LangChain tools (@tool decorator)
    - Adding features to services
    - Testing strategies (pytest, Postman Collections)
    - Git workflow
    - Release process

12. **[TROUBLESHOOTING.md](TROUBLESHOOTING.md)** - Problem solving
    - Quick diagnostics (health checks)
    - Service-specific issues
    - LangChain/LangGraph debugging
    - Database problems (PostgreSQL, Redis, Qdrant)
    - Networking issues
    - Performance troubleshooting
    - Kubernetes-specific issues
    - FAQ

### Deep Dive Documentation

13. **[PROMPT_BUILDER_GUIDE.md](PROMPT_BUILDER_GUIDE.md)** - Prompt Builder Service
    - Come funziona il Prompt Builder con **ChatPromptTemplate** di LangChain
    - Flusso di compilazione end-to-end
    - Struttura dei template e sezioni
    - Template dinamici con Jinja2
    - Sistema di cache Redis e ottimizzazioni
    - API reference completa (Section CRUD, preview, validation)
    - Esempi pratici e best practices

14. **[KNOWLEDGE_BASE_DEEP_DIVE.md](KNOWLEDGE_BASE_DEEP_DIVE.md)** - Knowledge Base & RAG
    - Vector embeddings con **HuggingFaceEmbeddings**
    - Semantic search con **QdrantVectorStore** di LangChain
    - Document processing e chunking (**RecursiveCharacterTextSplitter**)
    - Qdrant integration nativa LangChain
    - Parameter compatibility (limit/k, min_score/score_threshold)

15. **[MCP_SERVER_GUIDE.md](MCP_SERVER_GUIDE.md)** - MCP Server & Tools 🔧
    - Model Context Protocol overview
    - LangChain **@tool** decorator integration
    - Architettura completa con diagrammi
    - Come registrare ed eseguire tools
    - Handler personalizzati (BaseHandler pattern)
    - Circuit breaker pattern (fault tolerance)
    - Comprehensive model extensions (20+ fields)
    - Esempi pratici (Rick and Morty API)
    - Troubleshooting e best practices

16. **[LLM_PROVIDERS.md](LLM_PROVIDERS.md)** - LLM Integration via LangChain
    - Ollama setup (ChatOllama)
    - OpenAI integration (ChatOpenAI)
    - Anthropic integration (ChatAnthropic)
    - Provider comparison
    - Model selection guide
    - Per-request configuration (temperature, max_tokens)

### Project Status

13. **[PROJECT_STATUS.md](../PROJECT_STATUS.md)** - Development status
   - Complete implementation status
   - Service-by-service breakdown
   - File structure
   - Completion percentages
   - Next steps

14. **[CHANGELOG.md](../CHANGELOG.md)** - Version history
   - Release notes
   - Breaking changes
   - New features
   - Bug fixes

---

## 📋 Quick Navigation by Topic

### For New Users

Start here if you're new to the project:

1. [README.md](../README.md) - Understand what the project does
2. [OVERVIEW.md](OVERVIEW.md) - Read the narrative explanation (highly recommended!)
3. [QUICK_START.md](../QUICK_START.md) - Get it running locally
4. [API_REFERENCE.md](API_REFERENCE.md) - Learn the API endpoints
5. [TROUBLESHOOTING.md](TROUBLESHOOTING.md) - Fix common issues

### For Developers

Contributing to the project:

1. [DEVELOPMENT.md](DEVELOPMENT.md) - Setup dev environment
2. [ARCHITECTURE.md](ARCHITECTURE.md) - Understand the design
3. [Code Standards in DEVELOPMENT.md](DEVELOPMENT.md#code-standards) - Follow conventions
4. [Testing in DEVELOPMENT.md](DEVELOPMENT.md#testing) - Write tests
5. [Git Workflow in DEVELOPMENT.md](DEVELOPMENT.md#git-workflow) - Branching strategy

### For DevOps/SRE

Deploying and operating the system:

1. [DEPLOYMENT.md](DEPLOYMENT.md) - Full deployment guide
2. [Kubernetes section](DEPLOYMENT.md#kubernetes-production-deployment) - K8s setup
3. [Monitoring section](DEPLOYMENT.md#monitoring-setup) - Prometheus + Grafana
4. [Backup section](DEPLOYMENT.md#backup--recovery) - Data backup strategies
5. [Scaling section](DEPLOYMENT.md#scaling-strategies) - Handle load
6. [Security section](DEPLOYMENT.md#security-hardening) - Production security
7. [TROUBLESHOOTING.md](TROUBLESHOOTING.md) - Fix production issues

### For Architects

Understanding system design:

1. [ARCHITECTURE.md](ARCHITECTURE.md) - Complete architecture
2. [Microservices section](ARCHITECTURE.md#microservices-architecture) - Service design
3. [Architecture Patterns section](ARCHITECTURE.md#architecture-patterns) - Design patterns
4. [Data Flow section](ARCHITECTURE.md#data-flow) - Request flows
5. [Scalability section](ARCHITECTURE.md#scalability--performance) - Performance design

### For API Consumers

Integrating with the platform:

1. [API_REFERENCE.md](API_REFERENCE.md) - Complete API docs
2. [Authentication section](API_REFERENCE.md#authentication) - Auth flows
3. [Gateway Service section](API_REFERENCE.md#gateway-service-port-8000) - Main API
4. [Error Codes section](API_REFERENCE.md#error-codes) - Error handling
5. [Rate Limiting section](API_REFERENCE.md#rate-limiting) - Usage limits

---

## 📊 Documentation by Service

### Gateway Service (Port 8000)

- [Service README](../services/gateway/README.md)
- [API Endpoints](API_REFERENCE.md#gateway-service-port-8000)
- [Architecture Details](ARCHITECTURE.md#gateway-service-port-8000)
- [Deployment Config](DEPLOYMENT.md#gateway-service)

**Key Features**: Authentication, Rate Limiting, Request Routing

### Chatbot Core Service (Port 8001)

- [Service README](../services/chatbot-core/README.md)
- [API Endpoints](API_REFERENCE.md#chatbot-core-service-port-8001)
- [Architecture Details](ARCHITECTURE.md#chatbot-core-service-port-8001)

**Key Features**: Conversation Orchestration, LLM Integration, Tool Calling

### MCP Server Service (Port 8002)

- [Service README](../services/mcp-server/README.md)
- [API Endpoints](API_REFERENCE.md#mcp-server-service-port-8002)
- [Architecture Details](ARCHITECTURE.md#mcp-server-service-port-8002)

**Key Features**: Tool Registry, Circuit Breaker, Execution Stats

### Prompt Builder Service (Port 8003)

- [Service README](../services/prompt-builder/README.md)
- [API Endpoints](API_REFERENCE.md#prompt-builder-service-port-8003)
- [Architecture Details](ARCHITECTURE.md#prompt-builder-service-port-8003)

**Key Features**: Template Management, Jinja2 Compilation, Redis Caching

### Knowledge Base Service (Port 8004)

- [Service README](../services/knowledge-base/README.md)
- [API Endpoints](API_REFERENCE.md#knowledge-base-service-port-8004)
- [Architecture Details](ARCHITECTURE.md#knowledge-base-service-port-8004)

**Key Features**: RAG, Vector Search, Document Ingestion, Embeddings

### Session Manager Service (Port 8005)

- [Service README](../services/session-manager/README.md)
- [API Endpoints](API_REFERENCE.md#session-manager-service-port-8005)
- [Architecture Details](ARCHITECTURE.md#session-manager-service-port-8005)

**Key Features**: Hot/Cold Storage, Session History, Cleanup

---

## 🔍 Search by Keyword

### Authentication & Security
- [JWT Authentication](API_REFERENCE.md#authentication)
- [Rate Limiting](API_REFERENCE.md#rate-limiting)
- [Security Hardening](DEPLOYMENT.md#security-hardening)
- [Secret Management](DEPLOYMENT.md#security-hardening)

### LLM & AI
- [Ollama Integration](ARCHITECTURE.md#chatbot-core-service-port-8001)
- [Tool Calling](ARCHITECTURE.md#mcp-server-service-port-8002)
- [RAG Implementation](ARCHITECTURE.md#knowledge-base-service-port-8004)
- [Prompt Templates](ARCHITECTURE.md#prompt-builder-service-port-8003)

### Infrastructure
- [Docker Compose](DEPLOYMENT.md#docker-compose-production-deployment)
- [Kubernetes](DEPLOYMENT.md#kubernetes-production-deployment)
- [Monitoring](DEPLOYMENT.md#monitoring-setup)
- [Scaling](DEPLOYMENT.md#scaling-strategies)

### Databases
- [PostgreSQL Setup](DEPLOYMENT.md#postgresql)
- [Redis Caching](ARCHITECTURE.md#cache-aside-pattern)
- [Qdrant Vector DB](ARCHITECTURE.md#knowledge-base-service-port-8004)
- [Backup & Recovery](DEPLOYMENT.md#backup--recovery)

### Development
- [Environment Setup](DEVELOPMENT.md#development-environment-setup)
- [Code Standards](DEVELOPMENT.md#code-standards)
- [Testing](DEVELOPMENT.md#testing)
- [Adding Services](DEVELOPMENT.md#adding-a-new-service)

### Troubleshooting
- [Quick Diagnostics](TROUBLESHOOTING.md#quick-diagnostics)
- [Service Issues](TROUBLESHOOTING.md#service-specific-issues)
- [Database Problems](TROUBLESHOOTING.md#database-issues)
- [Performance](TROUBLESHOOTING.md#performance-issues)

---

## 📈 Documentation Statistics

| Document | Pages | Words | Topics Covered |
|----------|-------|-------|----------------|
| ARCHITECTURE.md | 60+ | 15,000+ | System design, patterns, data flow |
| API_REFERENCE.md | 50+ | 12,000+ | All endpoints, schemas, examples |
| DEPLOYMENT.md | 40+ | 10,000+ | Docker, K8s, monitoring, backup |
| DEVELOPMENT.md | 35+ | 9,000+ | Dev setup, standards, workflow |
| TROUBLESHOOTING.md | 30+ | 8,000+ | Common issues, solutions, FAQ |
| **Total** | **215+** | **54,000+** | **Complete platform documentation** |

---

## 🎓 Learning Paths

### Beginner Path (Getting Started)

1. Read [README.md](../README.md) overview
2. Follow [QUICK_START.md](../QUICK_START.md) tutorial
3. Explore [API_REFERENCE.md](API_REFERENCE.md) basics
4. Try example requests
5. Check [TROUBLESHOOTING.md](TROUBLESHOOTING.md) if stuck

**Time**: 1-2 hours

### Intermediate Path (Development)

1. Complete Beginner Path
2. Read [ARCHITECTURE.md](ARCHITECTURE.md) overview
3. Study [DEVELOPMENT.md](DEVELOPMENT.md) guide
4. Set up local development environment
5. Add a simple feature
6. Write tests

**Time**: 4-6 hours

### Advanced Path (Production Deployment)

1. Complete Intermediate Path
2. Deep dive into [ARCHITECTURE.md](ARCHITECTURE.md)
3. Study [DEPLOYMENT.md](DEPLOYMENT.md) completely
4. Deploy to staging environment
5. Set up monitoring
6. Perform load testing
7. Implement security hardening

**Time**: 1-2 days

### Expert Path (Contribution & Scaling)

1. Complete Advanced Path
2. Master all documentation
3. Contribute features
4. Optimize performance
5. Design new services
6. Mentor other developers

**Time**: Ongoing

---

## 📝 Documentation Maintenance

### Last Updated
- **2026-01-30**: LangChain migration documentation complete (95%+ API compatibility) ⭐
- 2026-01-21: Initial comprehensive documentation release

### Version
- **Platform Version**: 2.0.0 (LangChain)
- **LangChain**: 0.2.0+
- **LangGraph**: 0.1.0+
- **API Compatibility**: 95%+ with OLD system

### Documentation Quality Standards

All documentation follows these principles:

1. **Clarity**: Clear, concise language
2. **Completeness**: Cover all aspects thoroughly
3. **Examples**: Include code examples and commands
4. **Accuracy**: Keep synchronized with code
5. **Accessibility**: Easy to navigate and search
6. **Maintenance**: Regular updates with code changes

### Contributing to Documentation

See [DEVELOPMENT.md](DEVELOPMENT.md) for contribution guidelines.

When updating documentation:
- Update relevant docs when changing code
- Follow existing formatting and style
- Include examples where helpful
- Test all commands and code snippets
- Update this INDEX.md if adding new docs

---

## 🔗 External Resources

### Core Technologies

- **[LangChain Documentation](https://python.langchain.com/)** - LLM framework ⭐
- **[LangGraph Documentation](https://langchain-ai.github.io/langgraph/)** - Agent orchestration ⭐
- **[LangChain Integrations](https://python.langchain.com/docs/integrations/platforms/)** - Vector stores, LLMs, tools
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Pydantic Documentation](https://docs.pydantic.dev/)

### Infrastructure

- [Docker Documentation](https://docs.docker.com/)
- [Kubernetes Documentation](https://kubernetes.io/docs/)
- [Prometheus Documentation](https://prometheus.io/docs/)
- [Grafana Documentation](https://grafana.com/docs/)

### AI & Vector Databases

- [Ollama Documentation](https://ollama.ai/docs)
- [OpenAI API Documentation](https://platform.openai.com/docs/)
- [Anthropic API Documentation](https://docs.anthropic.com/)
- [Qdrant Documentation](https://qdrant.tech/documentation/)
- [HuggingFace Transformers](https://huggingface.co/docs/transformers/)

### Best Practices References

- [12-Factor App](https://12factor.net/)
- [REST API Design](https://restfulapi.net/)
- [Python Type Hints](https://docs.python.org/3/library/typing.html)
- [Kubernetes Best Practices](https://kubernetes.io/docs/concepts/configuration/overview/)

---

## 🆘 Need Help?

If you can't find what you're looking for:

1. **Search**: Use Ctrl+F to search within documents
2. **FAQ**: Check [TROUBLESHOOTING.md FAQ](TROUBLESHOOTING.md#faq)
3. **Issues**: Open a GitHub issue
4. **Status**: Check [PROJECT_STATUS.md](../PROJECT_STATUS.md)

---

**Documentation Navigation Tip**: Use your IDE's "Go to File" (Ctrl+P) to quickly open any documentation file by name.

---

**Made with ❤️ for the Chatbot AI Platform**
