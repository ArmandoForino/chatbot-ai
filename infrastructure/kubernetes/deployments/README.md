# Kubernetes Deployments

Deployment manifests per tutti i microservizi della piattaforma ChatbotAI LangChain.

## 📁 Struttura

```
deployments/
├── gateway.yaml           # API Gateway (porta 8000)
├── chatbot-core.yaml      # Core conversazionale (porta 8001)
├── mcp-server.yaml        # Tool registry (porta 8002)
├── prompt-builder.yaml    # Template manager (porta 8003)
├── knowledge-base.yaml    # Vector store (porta 8004)
├── session-manager.yaml   # Session storage (porta 8005)
└── all-services.yaml      # [LEGACY] Tutti insieme (usa i file separati)
```

## 🚀 Deployment

### Opzione 1: Deploy Singolo Servizio

```bash
# Deploy un servizio specifico
kubectl apply -f gateway.yaml

# Verifica
kubectl get pods -l app=gateway -n chatbotai-langchain
kubectl logs -f deployment/gateway -n chatbotai-langchain
```

### Opzione 2: Deploy Tutti i Servizi

```bash
# Deploy tutti i servizi in ordine
kubectl apply -f gateway.yaml
kubectl apply -f session-manager.yaml
kubectl apply -f prompt-builder.yaml
kubectl apply -f mcp-server.yaml
kubectl apply -f knowledge-base.yaml
kubectl apply -f chatbot-core.yaml

# Oppure tutti insieme
kubectl apply -f .
```

### Opzione 3: Deploy con Kustomize

Creare un `kustomization.yaml`:
```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization

namespace: chatbotai-langchain

resources:
  - gateway.yaml
  - chatbot-core.yaml
  - mcp-server.yaml
  - prompt-builder.yaml
  - knowledge-base.yaml
  - session-manager.yaml
```

Poi:
```bash
kubectl apply -k .
```

## 🔍 Verifica Deployment

```bash
# Verifica tutti i pod
kubectl get pods -n chatbotai-langchain

# Verifica tutti i servizi
kubectl get svc -n chatbotai-langchain

# Health check di un servizio
kubectl port-forward -n chatbotai-langchain svc/gateway 8000:8000
curl http://localhost:8000/health

# Metrics check
curl http://localhost:8000/metrics
```

## 📊 Caratteristiche per Servizio

### Gateway (porta 8000, 9090)
- **Replicas**: 2
- **Resources**: 256Mi-1Gi, 250m-1000m CPU
- **Secrets**: POSTGRES_PASSWORD, REDIS_PASSWORD, JWT_SECRET_KEY
- **Funzione**: API Gateway, autenticazione, rate limiting

### Chatbot-Core (porta 8001, 9090)
- **Replicas**: 3 (highest traffic)
- **Resources**: 512Mi-2Gi, 500m-2000m CPU
- **Secrets**: POSTGRES_PASSWORD
- **Funzione**: Orchestrazione conversazioni, LangGraph agent

### MCP-Server (porta 8002, 9090)
- **Replicas**: 2
- **Resources**: 256Mi-1Gi, 250m-1000m CPU
- **Secrets**: POSTGRES_PASSWORD
- **Funzione**: Tool registry, circuit breaker

### Prompt-Builder (porta 8003, 9090)
- **Replicas**: 2
- **Resources**: 256Mi-1Gi, 250m-1000m CPU
- **Secrets**: POSTGRES_PASSWORD, REDIS_PASSWORD
- **Funzione**: Template compilation, caching

### Knowledge-Base (porta 8004, 9090)
- **Replicas**: 2
- **Resources**: 1Gi-4Gi, 500m-2000m CPU (resource intensive)
- **Secrets**: POSTGRES_PASSWORD, QDRANT_API_KEY
- **Funzione**: Vector search, document indexing

### Session-Manager (porta 8005, 9090)
- **Replicas**: 2
- **Resources**: 256Mi-1Gi, 250m-1000m CPU
- **Secrets**: POSTGRES_PASSWORD, REDIS_PASSWORD
- **Funzione**: Session persistence, hot/cold storage

## 🎯 Prometheus Integration

Tutti i servizi espongono metriche su porta **9090** con annotations:
```yaml
annotations:
  prometheus.io/scrape: "true"
  prometheus.io/port: "9090"
  prometheus.io/path: "/metrics"
```

Prometheus scrapera automaticamente le metriche se configurato con service discovery.

## 🔧 Scaling

```bash
# Scale manuale
kubectl scale deployment gateway -n chatbotai-langchain --replicas=5

# Verifica HPA (se abilitato)
kubectl get hpa -n chatbotai-langchain

# Autoscaling automatico via HPA (vedi ../hpa.yaml)
kubectl apply -f ../hpa.yaml
```

## 🐛 Troubleshooting

```bash
# Pod non parte
kubectl describe pod <pod-name> -n chatbotai-langchain

# Errori nei log
kubectl logs -f <pod-name> -n chatbotai-langchain

# Events del namespace
kubectl get events -n chatbotai-langchain --sort-by='.lastTimestamp'

# Shell dentro un pod
kubectl exec -it <pod-name> -n chatbotai-langchain -- /bin/sh

# Health check manuale
kubectl port-forward <pod-name> 8000:8000 -n chatbotai-langchain
curl http://localhost:8000/health
```

## 🔄 Update Strategy

Tutti i deployment usano `RollingUpdate` strategy:
- Zero downtime durante gli update
- Rollback automatico se health check falliscono
- Graduale sostituzione dei pod

```bash
# Update image
kubectl set image deployment/gateway gateway=chatbot-gateway:v2.1.0 -n chatbotai-langchain

# Rollout status
kubectl rollout status deployment/gateway -n chatbotai-langchain

# Rollback
kubectl rollout undo deployment/gateway -n chatbotai-langchain
```

## 📝 Note

- **Namespace**: Tutti i servizi devono essere nel namespace `chatbotai-langchain`
- **ConfigMap**: Richiede `chatbotai-config` (vedi `../configmap.yaml`)
- **Secrets**: Richiede `chatbotai-secrets` (vedi `../secrets.yaml`)
- **Dependencies**: Assicurati che postgres, redis, qdrant siano running prima di deployare i servizi
- **Order**: Idealmente: Gateway → Session → Prompt → MCP → Knowledge → Core

## 🔗 Collegamenti

- [ConfigMap](../configmap.yaml) - Configurazione globale
- [Secrets](../secrets.yaml) - Secrets (da configurare!)
- [StatefulSets](../statefulsets/) - Databases
- [HPA](../hpa.yaml) - Autoscaling
- [Ingress](../ingress.yaml) - External routing
