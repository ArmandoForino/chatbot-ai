# Chatbot AI Platform - Deployment Guide

Complete production deployment guide for the **LangChain-powered** platform. Covers Docker Compose and Kubernetes deployments with multi-provider LLM support.

---

## Table of Contents

- [Prerequisites](#prerequisites)
- [Environment Configuration](#environment-configuration)
- [Local Development Deployment](#local-development-deployment)
- [Docker Compose Production Deployment](#docker-compose-production-deployment)
- [Kubernetes Production Deployment](#kubernetes-production-deployment)
- [Post-Deployment Verification](#post-deployment-verification)
- [Monitoring Setup](#monitoring-setup)
- [Backup & Recovery](#backup--recovery)
- [Scaling Strategies](#scaling-strategies)
- [Security Hardening](#security-hardening)
- [Troubleshooting](#troubleshooting)

---

## Prerequisites

### Software Requirements

| Tool | Version | Purpose |
|------|---------|---------|
| **Docker** | 24.0+ | Container runtime |
| **Docker Compose** | 2.23+ | Local orchestration |
| **Make** | Any | Build automation |
| **kubectl** | 1.24+ | Kubernetes CLI (for K8s deployment) |
| **Ollama** | Latest | LLM runtime (local dev) |
| **Python** | 3.11+ | Runtime for services |
| **LangChain** | 0.2.0+ | LLM framework (installed in containers) |
| **LangGraph** | 0.1.0+ | Agent orchestration (installed in containers) |

### Hardware Requirements

#### Minimum (Development)
- **CPU**: 4 cores
- **RAM**: 8 GB
- **Storage**: 50 GB

#### Recommended (Production)
- **CPU**: 16 cores
- **RAM**: 32 GB
- **Storage**: 200 GB SSD
- **Network**: 1 Gbps

#### Kubernetes Cluster (Production)
- **Nodes**: 3+ worker nodes
- **CPU per node**: 4+ cores
- **RAM per node**: 8+ GB
- **Total cluster**: 12+ cores, 24+ GB RAM

---

## Environment Configuration

### 1. Create Environment File

```bash
cp .env.example .env
```

### 2. Required Configuration

**Security** (MUST CHANGE):
```env
# PostgreSQL
POSTGRES_PASSWORD=your-secure-password-here

# JWT Authentication
JWT_SECRET_KEY=your-random-256bit-secret-key
JWT_ALGORITHM=HS256

# Admin User
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your-admin-password-here
```

**Generate secure secrets**:
```bash
# Generate JWT secret (256-bit)
openssl rand -base64 32

# Generate PostgreSQL password
openssl rand -base64 24
```

### 3. LLM Provider Configuration

The platform supports multiple LLM providers via **LangChain**. Choose one based on your deployment environment:

**Option A: Ollama (Local Development)**:
```env
LLM_PROVIDER=ollama
OLLAMA_HOST=http://ollama:11434
OLLAMA_MODEL=gemma2:2b  # or llama3.1:8b, mistral:7b
OLLAMA_FALLBACK_MODEL=gemma2:2b
OLLAMA_TEMPERATURE=0.7
OLLAMA_TIMEOUT=120
```

**Option B: SGLang on DGX (Production Recommended)**:
```env
LLM_PROVIDER=openai  # SGLang exposes OpenAI-compatible API
OPENAI_BASE_URL=http://192.168.9.10:3000/v1  # Your SGLang server
OPENAI_API_KEY=EMPTY  # SGLang doesn't require API key
OPENAI_MODEL=default  # Or model name loaded in SGLang
OPENAI_TEMPERATURE=0.7
OPENAI_MAX_TOKENS=2048
OPENAI_TIMEOUT=120
```

**Option C: OpenAI API (Cloud)**:
```env
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=sk-...  # Your OpenAI API key
OPENAI_MODEL=gpt-4
OPENAI_TEMPERATURE=0.7
OPENAI_MAX_TOKENS=2048
```

**Option D: Anthropic (Future)**:
```env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-3-opus-20240229
ANTHROPIC_TEMPERATURE=0.7
```

**See [LLM_PROVIDERS.md](LLM_PROVIDERS.md) for detailed configuration guide.**

### 4. Database Configuration

**PostgreSQL**:
```env
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=chatbot_platform
POSTGRES_USER=postgres
POSTGRES_PASSWORD=<your-password>
```

**Redis**:
```env
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_PASSWORD=
REDIS_DB=0
REDIS_MAX_CONNECTIONS=50
```

**Qdrant** (Vector DB for LangChain QdrantVectorStore):
```env
QDRANT_HOST=qdrant
QDRANT_PORT=6333
QDRANT_COLLECTION_NAME=chatbot_knowledge
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2  # HuggingFaceEmbeddings
EMBEDDING_DIMENSION=384  # Must match model output
```

### 5. Optional Features

**Rate Limiting**:
```env
RATE_LIMIT_ENABLED=true
RATE_LIMIT_REQUESTS=100
RATE_LIMIT_WINDOW=60
```

**CORS**:
```env
CORS_ALLOW_ORIGINS=https://your-domain.com
```

**Monitoring**:
```env
METRICS_ENABLED=true
METRICS_PORT=9090
```

---

## Local Development Deployment

### Quick Start

```bash
# 1. Start dependencies only (recommended for development)
make dev

# 2. Run services individually in separate terminals
cd services/gateway && uvicorn main:app --reload --port 8000
cd services/chatbot-core && uvicorn main:app --reload --port 8001
# ... etc

# Or use the development script
make run-dev
```

### Development Mode Features

- **Hot reload**: Code changes automatically reload services
- **Debug logging**: All logs set to DEBUG level
- **No resource limits**: Full CPU/memory access
- **Local volumes**: Code mounted for live editing

### Development Workflow

```bash
# Start dependencies
make dev

# Check logs
make logs

# Stop everything
make down

# Clean up volumes
make clean
```

---

## Docker Compose Production Deployment

### 1. Build Images

```bash
# Build all service images
make build

# Or build individually
docker build -t gateway:latest services/gateway/
docker build -t chatbot-core:latest services/chatbot-core/
# ... etc
```

### 2. Deploy All Services

```bash
# Start all services
make up

# Or use docker-compose directly
docker-compose up -d
```

### 3. Verify Deployment

```bash
# Check running containers
docker-compose ps

# Expected output:
# NAME                STATUS
# gateway             Up (healthy)
# chatbot-core        Up (healthy)
# session-manager     Up (healthy)
# prompt-builder      Up (healthy)
# mcp-server          Up (healthy)
# knowledge-base      Up (healthy)
# postgres            Up (healthy)
# redis               Up (healthy)
# qdrant              Up (healthy)
# ollama              Up (healthy)
# prometheus          Up
```

### 4. Health Check

```bash
# Check all services health
make health

# Or manually
curl http://localhost:8000/health  # Gateway
curl http://localhost:8001/health  # Chatbot Core
curl http://localhost:8002/health  # MCP Server
curl http://localhost:8003/health  # Prompt Builder
curl http://localhost:8004/health  # Knowledge Base
curl http://localhost:8005/health  # Session Manager
```

### 5. View Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f gateway

# Last 100 lines
docker-compose logs --tail=100 chatbot-core
```

### 6. Docker Compose Production Configuration

**Resource Limits**:
```yaml
services:
  gateway:
    deploy:
      resources:
        limits:
          cpus: '1.0'
          memory: 512M
        reservations:
          cpus: '0.25'
          memory: 256M
```

**Health Checks**:
```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
  interval: 30s
  timeout: 10s
  retries: 3
  start_period: 40s
```

**Restart Policies**:
```yaml
restart: unless-stopped
```

### 7. Scaling Services

```bash
# Scale Gateway to 3 instances
docker-compose up -d --scale gateway=3

# Scale Chatbot Core to 2 instances
docker-compose up -d --scale chatbot-core=2
```

---

## Kubernetes Production Deployment

### Prerequisites

1. **Kubernetes Cluster** (v1.24+)
   - Minikube (local testing)
   - GKE, EKS, AKS (cloud)
   - Self-hosted (kubeadm, k3s)

2. **kubectl** configured and connected to cluster

3. **Ingress Controller** installed:
   ```bash
   kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/cloud/deploy.yaml
   ```

4. **Metrics Server** (for HPA):
   ```bash
   kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
   ```

5. **Docker Images** pushed to registry:
   ```bash
   # Tag images
   docker tag gateway:latest your-registry/gateway:v1.0.0
   docker tag chatbot-core:latest your-registry/chatbot-core:v1.0.0
   # ... etc

   # Push to registry
   docker push your-registry/gateway:v1.0.0
   docker push your-registry/chatbot-core:v1.0.0
   # ... etc
   ```

### Deployment Methods

#### Method 1: Automated Script (Recommended)

```bash
cd infrastructure/kubernetes

# Deploy everything
./deploy.sh deploy

# Check status
./deploy.sh status

# Cleanup (WARNING: Deletes all resources)
./deploy.sh cleanup
```

#### Method 2: Manual Step-by-Step

##### Step 1: Update Configuration

**Edit secrets.yaml**:
```bash
vi infrastructure/kubernetes/secrets.yaml
```

Change default values:
```yaml
stringData:
  POSTGRES_PASSWORD: "your-secure-password"
  JWT_SECRET_KEY: "your-random-256bit-key"
  ADMIN_PASSWORD: "your-admin-password"
```

**Edit configmap.yaml** (including LangChain LLM provider):
```yaml
data:
  CORS_ALLOW_ORIGINS: "https://your-domain.com"

  # LangChain LLM Provider Configuration
  LLM_PROVIDER: "openai"  # or "ollama", "anthropic"

  # For SGLang (DGX Production)
  OPENAI_BASE_URL: "http://192.168.9.10:3000/v1"
  OPENAI_API_KEY: "EMPTY"
  OPENAI_MODEL: "default"

  # For Ollama (Development)
  # OLLAMA_HOST: "http://ollama-service:11434"
  # OLLAMA_MODEL: "gemma2:2b"

  # Vector Store (QdrantVectorStore)
  QDRANT_HOST: "qdrant-service"
  QDRANT_PORT: "6333"
  EMBEDDING_MODEL: "sentence-transformers/all-MiniLM-L6-v2"
```

**Edit ingress.yaml**:
```yaml
spec:
  tls:
    - hosts:
        - chatbot.your-domain.com  # Change to your domain
      secretName: chatbot-tls-cert
  rules:
    - host: chatbot.your-domain.com  # Change to your domain
```

**Edit deployment YAMLs** (if using private registry):
```yaml
spec:
  template:
    spec:
      containers:
        - name: gateway
          image: your-registry/gateway:v1.0.0  # Update registry
```

##### Step 2: Create Namespace

```bash
kubectl apply -f infrastructure/kubernetes/namespace.yaml

# Verify
kubectl get namespace chatbot-ai
```

##### Step 3: Deploy Configuration

```bash
kubectl apply -f infrastructure/kubernetes/configmap.yaml
kubectl apply -f infrastructure/kubernetes/secrets.yaml

# Verify
kubectl get configmap -n chatbot-ai
kubectl get secret -n chatbot-ai
```

##### Step 4: Deploy StatefulSets

```bash
kubectl apply -f infrastructure/kubernetes/statefulsets/

# Wait for StatefulSets to be ready
kubectl wait --for=condition=ready pod -l app=postgres -n chatbot-ai --timeout=300s
kubectl wait --for=condition=ready pod -l app=redis -n chatbot-ai --timeout=300s
kubectl wait --for=condition=ready pod -l app=qdrant -n chatbot-ai --timeout=300s

# Verify
kubectl get statefulset -n chatbot-ai
kubectl get pvc -n chatbot-ai
```

##### Step 5: Deploy Microservices

```bash
kubectl apply -f infrastructure/kubernetes/deployments/

# Wait for deployments
kubectl wait --for=condition=available deployment --all -n chatbot-ai --timeout=300s

# Verify
kubectl get deployment -n chatbot-ai
kubectl get pods -n chatbot-ai
```

##### Step 6: Deploy Ingress

```bash
kubectl apply -f infrastructure/kubernetes/ingress.yaml

# Verify
kubectl get ingress -n chatbot-ai
```

##### Step 7: Deploy HPA (Auto-Scaling)

```bash
kubectl apply -f infrastructure/kubernetes/hpa.yaml

# Verify
kubectl get hpa -n chatbot-ai
```

### Verify Kubernetes Deployment

```bash
# Check all resources
kubectl get all -n chatbot-ai

# Check pods
kubectl get pods -n chatbot-ai

# Expected output:
# NAME                              READY   STATUS    RESTARTS   AGE
# gateway-5d8f7b9c4d-abcde          1/1     Running   0          2m
# gateway-5d8f7b9c4d-fghij          1/1     Running   0          2m
# gateway-5d8f7b9c4d-klmno          1/1     Running   0          2m
# chatbot-core-6b9c8d7e5f-pqrst     1/1     Running   0          2m
# chatbot-core-6b9c8d7e5f-uvwxy     1/1     Running   0          2m
# session-manager-7c8d9e6f5g-12345  1/1     Running   0          2m
# prompt-builder-8d9e7f6g5h-67890   1/1     Running   0          2m
# mcp-server-9e8f7g6h5i-abcde       1/1     Running   0          2m
# knowledge-base-1f9g8h7i6j-fghij   1/1     Running   0          2m
# postgres-0                        1/1     Running   0          3m
# redis-0                           1/1     Running   0          3m
# qdrant-0                          1/1     Running   0          3m

# Check services
kubectl get svc -n chatbot-ai

# Check ingress
kubectl get ingress -n chatbot-ai
kubectl describe ingress chatbot-ingress -n chatbot-ai

# Check HPA
kubectl get hpa -n chatbot-ai

# Check PVCs
kubectl get pvc -n chatbot-ai
```

### Access Application

#### Option 1: Port Forward (Development/Testing)

```bash
# Forward Gateway service
kubectl port-forward -n chatbot-ai svc/gateway-service 8000:8000

# Access at http://localhost:8000
```

#### Option 2: LoadBalancer IP (Cloud)

```bash
# Get LoadBalancer IP
kubectl get svc gateway-service -n chatbot-ai -o jsonpath='{.status.loadBalancer.ingress[0].ip}'

# Access at http://<LoadBalancer-IP>:8000
```

#### Option 3: Ingress (Production)

```bash
# Get Ingress host
kubectl get ingress chatbot-ingress -n chatbot-ai -o jsonpath='{.spec.rules[0].host}'

# Access at https://chatbot.your-domain.com
```

**Note**: Ensure DNS is configured to point to Ingress Controller IP.

### TLS/SSL Configuration

#### Option 1: Cert Manager (Recommended)

```bash
# Install Cert Manager
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/latest/download/cert-manager.yaml

# Create ClusterIssuer
cat <<EOF | kubectl apply -f -
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: admin@your-domain.com
    privateKeySecretRef:
      name: letsencrypt-prod
    solvers:
      - http01:
          ingress:
            class: nginx
EOF

# Certificate will be auto-provisioned by Cert Manager
```

#### Option 2: Manual Certificate

```bash
# Create TLS secret
kubectl create secret tls chatbot-tls-cert \
  --cert=path/to/cert.pem \
  --key=path/to/key.pem \
  -n chatbot-ai
```

---

## Post-Deployment Verification

### 1. Health Checks

```bash
# All services
for port in 8000 8001 8002 8003 8004 8005; do
  echo "Checking port $port..."
  curl -f http://localhost:$port/health || echo "FAILED"
done
```

### 2. Create Test User

```bash
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "email": "test@example.com",
    "password": "TestPass123",
    "full_name": "Test User"
  }'
```

### 3. Login

```bash
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "TestPass123"
  }'

# Save access_token from response
export ACCESS_TOKEN="<your-access-token>"
```

### 4. Test Chat

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -d '{
    "message": "Hello, how are you?"
  }'
```

### 5. Check Prometheus Metrics

```bash
# Access Prometheus
open http://localhost:9090

# Query examples:
# - http_requests_total
# - http_request_duration_seconds
# - chatbot_llm_calls_total
```

### 6. Check Grafana (if configured)

```bash
# Access Grafana
open http://localhost:3000

# Default credentials:
# Username: admin
# Password: admin
```

---

## Monitoring Setup

### Prometheus Configuration

**Already included** in `infrastructure/monitoring/prometheus.yml`:
```yaml
scrape_configs:
  - job_name: 'gateway'
    static_configs:
      - targets: ['gateway-service:9090']
  # ... (all services)
```

### Grafana Setup

1. **Install Grafana** (if not using docker-compose):
   ```bash
   docker run -d --name=grafana -p 3000:3000 grafana/grafana
   ```

2. **Add Prometheus Data Source**:
   - URL: `http://prometheus:9090`
   - Access: Server

3. **Import Dashboards**:
   - FastAPI Dashboard: ID 16663
   - Kubernetes Dashboard: ID 15760

### Key Metrics to Monitor

| Metric | Alert Threshold | Action |
|--------|-----------------|--------|
| CPU Usage | > 80% | Scale up |
| Memory Usage | > 85% | Scale up |
| Request Latency (p99) | > 5s | Investigate |
| Error Rate | > 1% | Investigate |
| LLM Response Time | > 10s | Check Ollama |
| Cache Hit Rate | < 60% | Increase TTL |

### Alerting Rules (Prometheus)

```yaml
groups:
  - name: chatbot_alerts
    rules:
      - alert: HighErrorRate
        expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.01
        for: 5m
        annotations:
          summary: "High error rate detected"

      - alert: HighLatency
        expr: histogram_quantile(0.99, http_request_duration_seconds_bucket) > 5
        for: 5m
        annotations:
          summary: "High request latency"
```

---

## Backup & Recovery

### PostgreSQL Backup

#### Automated Backup (Recommended)

```bash
# Create backup script
cat > /usr/local/bin/backup-postgres.sh <<'EOF'
#!/bin/bash
BACKUP_DIR="/backups/postgres"
DATE=$(date +%Y%m%d_%H%M%S)
mkdir -p $BACKUP_DIR

# Backup
docker exec postgres pg_dump -U postgres chatbot_platform > $BACKUP_DIR/backup_$DATE.sql

# Compress
gzip $BACKUP_DIR/backup_$DATE.sql

# Delete backups older than 30 days
find $BACKUP_DIR -name "*.sql.gz" -mtime +30 -delete
EOF

chmod +x /usr/local/bin/backup-postgres.sh

# Add to cron (daily at 2 AM)
echo "0 2 * * * /usr/local/bin/backup-postgres.sh" | crontab -
```

#### Manual Backup

```bash
# Docker Compose
docker exec postgres pg_dump -U postgres chatbot_platform > backup.sql

# Kubernetes
kubectl exec -it postgres-0 -n chatbot-ai -- pg_dump -U postgres chatbot_platform > backup.sql
```

#### Restore

```bash
# Docker Compose
cat backup.sql | docker exec -i postgres psql -U postgres -d chatbot_platform

# Kubernetes
cat backup.sql | kubectl exec -i postgres-0 -n chatbot-ai -- psql -U postgres -d chatbot_platform
```

### Redis Backup

```bash
# Trigger save
docker exec redis redis-cli SAVE

# Copy RDB file
docker cp redis:/data/dump.rdb ./redis-backup.rdb

# Restore (stop Redis, copy file, start Redis)
docker stop redis
docker cp ./redis-backup.rdb redis:/data/dump.rdb
docker start redis
```

### Qdrant Backup

```bash
# Qdrant provides snapshot API
curl -X POST http://localhost:6333/collections/chatbot_knowledge/snapshots

# Download snapshot
curl http://localhost:6333/collections/chatbot_knowledge/snapshots/<snapshot-name> \
  --output qdrant-backup.snapshot

# Restore
curl -X PUT http://localhost:6333/collections/chatbot_knowledge/snapshots/upload \
  --form file=@qdrant-backup.snapshot
```

---

## Scaling Strategies

### Horizontal Scaling (More Instances)

#### Docker Compose

```bash
docker-compose up -d --scale gateway=5
docker-compose up -d --scale chatbot-core=3
```

#### Kubernetes (Manual)

```bash
kubectl scale deployment gateway --replicas=5 -n chatbot-ai
kubectl scale deployment chatbot-core --replicas=3 -n chatbot-ai
```

#### Kubernetes (Auto-Scaling with HPA)

**Already configured** in `infrastructure/kubernetes/hpa.yaml`:
- Gateway: 3-10 replicas (CPU: 70%, Memory: 80%)
- Chatbot Core: 2-8 replicas (CPU: 70%, Memory: 80%)
- Other services: 2-6 replicas (CPU: 70%)

**Monitor HPA**:
```bash
kubectl get hpa -n chatbot-ai -w
```

### Vertical Scaling (More Resources)

**Update resource limits**:
```yaml
# infrastructure/kubernetes/deployments/gateway.yaml
resources:
  requests:
    memory: "512Mi"    # Increased from 256Mi
    cpu: "500m"        # Increased from 250m
  limits:
    memory: "1Gi"      # Increased from 512Mi
    cpu: "2000m"       # Increased from 1000m
```

**Apply changes**:
```bash
kubectl apply -f infrastructure/kubernetes/deployments/gateway.yaml
```

### Database Scaling

#### PostgreSQL

**Option 1**: Vertical scaling (larger instance)
**Option 2**: Read replicas (future)
**Option 3**: Managed database (RDS, Cloud SQL)

#### Redis

**Option 1**: Redis Cluster (sharding)
**Option 2**: Redis Sentinel (high availability)
**Option 3**: Managed Redis (ElastiCache, MemoryStore)

#### Qdrant

**Option 1**: Increase resources
**Option 2**: Qdrant Cluster (future)

---

## Security Hardening

### 1. Change Default Credentials

```bash
# PostgreSQL
ALTER USER postgres WITH PASSWORD 'new-secure-password';

# Admin user
curl -X POST http://localhost:8000/auth/change-password \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -d '{"old_password": "admin123", "new_password": "NewSecurePass123"}'
```

### 2. Use Secret Management

**Option 1**: Kubernetes External Secrets
```bash
kubectl apply -f https://raw.githubusercontent.com/external-secrets/external-secrets/main/deploy/crds/bundle.yaml
```

**Option 2**: HashiCorp Vault
**Option 3**: Cloud Provider (AWS Secrets Manager, GCP Secret Manager)

### 3. Network Policies

```yaml
# infrastructure/kubernetes/network-policy.yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: gateway-policy
  namespace: chatbot-ai
spec:
  podSelector:
    matchLabels:
      app: gateway
  policyTypes:
    - Ingress
    - Egress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app: ingress-nginx
  egress:
    - to:
        - podSelector:
            matchLabels:
              app: chatbot-core
```

### 4. Enable RBAC (Kubernetes)

```bash
# Create service account
kubectl create serviceaccount chatbot-deployer -n chatbot-ai

# Create role
kubectl create role chatbot-deployer-role \
  --verb=get,list,watch,create,update,patch,delete \
  --resource=deployments,services,pods \
  -n chatbot-ai

# Bind role
kubectl create rolebinding chatbot-deployer-binding \
  --role=chatbot-deployer-role \
  --serviceaccount=chatbot-ai:chatbot-deployer \
  -n chatbot-ai
```

### 5. TLS Everywhere

- ✅ Ingress → Gateway (TLS)
- ✅ Client → Ingress (TLS)
- ⬜ Service-to-Service (mTLS with service mesh) - Future

### 6. Image Scanning

```bash
# Scan images for vulnerabilities
docker scan gateway:latest
docker scan chatbot-core:latest
```

### 7. Pod Security Standards

```yaml
# Enforce restricted security
apiVersion: v1
kind: Namespace
metadata:
  name: chatbot-ai
  labels:
    pod-security.kubernetes.io/enforce: restricted
```

---

## LangChain Deployment Considerations

### LangChain Package Versions

Ensure consistent LangChain versions across all services:

**requirements.txt** (in each service):
```txt
langchain==0.2.0
langchain-community==0.2.0
langchain-openai==0.1.7      # If using OpenAI/SGLang
langchain-anthropic==0.1.4   # If using Anthropic (future)
langgraph==0.1.0
```

**Version Compatibility**:
- LangChain 0.2.x is required for this platform
- LangGraph 0.1.x for agent orchestration
- Keep versions synchronized across services to avoid compatibility issues

### LLM Provider Deployment

#### Ollama (Development/On-Premise)

**Docker Compose**:
```yaml
ollama:
  image: ollama/ollama:latest
  container_name: ollama-dev
  ports:
    - "11434:11434"
  volumes:
    - ollama-data:/root/.ollama
  deploy:
    resources:
      limits:
        memory: 8G  # Adjust based on model size
```

**Pre-pull models in Dockerfile**:
```dockerfile
# In ollama service
FROM ollama/ollama:latest
RUN ollama pull gemma2:2b  # Pre-download model
```

#### SGLang (DGX Production)

**Requirements**:
- SGLang server running externally (not in Docker)
- Network connectivity from containers to DGX server
- OpenAI-compatible API endpoint

**Test connectivity before deployment**:
```bash
# From deployment machine
curl http://192.168.9.10:3000/v1/models

# From inside container
docker run --rm curlimages/curl curl http://192.168.9.10:3000/v1/models
```

**Kubernetes network policy**:
```yaml
# Allow egress to SGLang server
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-sglang-egress
  namespace: chatbot-ai
spec:
  podSelector:
    matchLabels:
      app: chatbot-core
  policyTypes:
    - Egress
  egress:
    - to:
        - ipBlock:
            cidr: 192.168.9.10/32  # SGLang server IP
      ports:
        - protocol: TCP
          port: 3000
```

#### OpenAI API (Cloud)

**Store API key as Kubernetes secret**:
```bash
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-... \
  -n chatbot-ai
```

**Reference in deployment**:
```yaml
env:
  - name: OPENAI_API_KEY
    valueFrom:
      secretKeyRef:
        name: openai-secret
        key: OPENAI_API_KEY
```

### Vector Store Deployment (Qdrant)

**Memory requirements for embeddings**:
- HuggingFaceEmbeddings model: ~400MB RAM
- Qdrant vectors: ~1KB per document chunk
- Example: 10,000 chunks = ~10MB vectors + 400MB model

**Kubernetes resources**:
```yaml
knowledge-base:
  resources:
    requests:
      memory: "1Gi"  # 400MB model + 600MB overhead
      cpu: "500m"
    limits:
      memory: "2Gi"
      cpu: "2000m"
```

**Persistent storage for Qdrant**:
```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: qdrant-data
  namespace: chatbot-ai
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 10Gi  # Adjust based on data volume
```

### Tool Registry Deployment (MCP Server)

**Pre-register tools at startup**:

Create init script:
```bash
#!/bin/bash
# init-tools.sh

# Wait for MCP server to be ready
until curl -f http://localhost:8002/health; do
  sleep 2
done

# Register tools
curl -X POST http://localhost:8002/tools \
  -H "Content-Type: application/json" \
  -d @tools/weather.json

curl -X POST http://localhost:8002/tools \
  -H "Content-Type: application/json" \
  -d @tools/knowledge_search.json
```

**Add to deployment**:
```yaml
spec:
  containers:
    - name: mcp-server
      lifecycle:
        postStart:
          exec:
            command: ["/bin/sh", "/scripts/init-tools.sh"]
```

### Session Storage (RedisChatMessageHistory)

**Redis persistence for session history**:
```yaml
redis:
  command: redis-server --save 60 1 --loglevel warning
  volumes:
    - redis-data:/data  # Persist to disk
```

**Memory policy**:
```yaml
# Evict old sessions when memory full
redis:
  command: redis-server --maxmemory 2gb --maxmemory-policy allkeys-lru
```

### Environment-Specific Configurations

**Development (.env.dev)**:
```env
LLM_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=gemma2:2b
LOG_LEVEL=DEBUG
LANGCHAIN_TRACING_V2=true  # Enable LangSmith tracing
```

**Staging (.env.staging)**:
```env
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://sglang-staging:3000/v1
OPENAI_MODEL=default
LOG_LEVEL=INFO
```

**Production (.env.prod)**:
```env
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://192.168.9.10:3000/v1
OPENAI_MODEL=production-model
LOG_LEVEL=WARNING
LANGCHAIN_TRACING_V2=false  # Disable in production for performance
```

### Health Checks for LangChain Components

**Verify LLM provider connectivity**:
```python
# In chatbot-core health endpoint
async def health_check():
    try:
        llm = create_llm()
        response = await llm.ainvoke("test")
        llm_status = "healthy"
    except Exception as e:
        llm_status = "unhealthy"

    return {
        "status": llm_status,
        "provider": config.llm_provider,
        "model": config.llm_model
    }
```

**Verify Qdrant connection**:
```python
# In knowledge-base health endpoint
async def health_check():
    try:
        collection_info = vectorstore.client.get_collection("chatbot_knowledge")
        vectors_count = collection_info.vectors_count
        qdrant_status = "healthy"
    except Exception as e:
        qdrant_status = "unhealthy"
        vectors_count = 0

    return {
        "status": qdrant_status,
        "vectors_count": vectors_count
    }
```

### Monitoring LangChain Operations

**Add Prometheus metrics for LangChain operations**:
```python
from prometheus_client import Counter, Histogram

# LLM metrics
llm_requests = Counter('llm_requests_total', 'Total LLM requests', ['provider', 'model'])
llm_tokens = Counter('llm_tokens_total', 'Total tokens consumed', ['type'])
llm_latency = Histogram('llm_latency_seconds', 'LLM request latency')

# Tool metrics
tool_calls = Counter('tool_calls_total', 'Total tool calls', ['tool_name', 'status'])
tool_latency = Histogram('tool_latency_seconds', 'Tool execution latency', ['tool_name'])

# RAG metrics
rag_searches = Counter('rag_searches_total', 'Total RAG searches')
rag_hits = Counter('rag_cache_hits_total', 'RAG cache hits')
```

**Grafana dashboard for LangChain metrics**:
- LLM request rate and latency
- Tool invocation success rate
- Vector search performance
- Token usage trends

### Migration from OLD to LANGCHAIN

**Backward compatibility ensured**:
- API endpoints remain unchanged
- Request/response formats compatible (95%+)
- Parameter aliases supported (limit→k, min_score→score_threshold)
- Existing clients work without modifications

**Deployment strategy**:
1. Deploy LANGCHAIN version alongside OLD
2. Gradually migrate traffic (canary deployment)
3. Monitor metrics and error rates
4. Rollback if issues detected
5. Decommission OLD when stable

---

## Troubleshooting

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for detailed troubleshooting guide.

### Quick Checks

```bash
# Check logs
kubectl logs -f deployment/gateway -n chatbot-ai

# Check events
kubectl get events -n chatbot-ai --sort-by='.lastTimestamp'

# Check resource usage
kubectl top pods -n chatbot-ai

# Restart pod
kubectl rollout restart deployment/gateway -n chatbot-ai

# Shell into pod
kubectl exec -it gateway-<pod-id> -n chatbot-ai -- /bin/sh
```

---

## Rollback

### Docker Compose

```bash
# Stop current version
docker-compose down

# Pull previous version
docker-compose -f docker-compose.previous.yml up -d
```

### Kubernetes

```bash
# Rollback deployment
kubectl rollout undo deployment/gateway -n chatbot-ai

# Rollback to specific revision
kubectl rollout undo deployment/gateway --to-revision=2 -n chatbot-ai

# Check rollout history
kubectl rollout history deployment/gateway -n chatbot-ai
```

---

## Maintenance

### Update Services

```bash
# Build new images
make build

# Tag with version
docker tag gateway:latest gateway:v1.1.0

# Push to registry
docker push your-registry/gateway:v1.1.0

# Update Kubernetes
kubectl set image deployment/gateway gateway=your-registry/gateway:v1.1.0 -n chatbot-ai

# Watch rollout
kubectl rollout status deployment/gateway -n chatbot-ai
```

### Database Migrations

```bash
# Run migrations
kubectl exec -it postgres-0 -n chatbot-ai -- psql -U postgres -d chatbot_platform -f /migrations/001_add_column.sql
```

### Cleanup Old Resources

```bash
# Remove old ReplicaSets
kubectl delete replicaset -l app=gateway -n chatbot-ai --field-selector='status.replicas=0'

# Prune unused Docker images
docker image prune -a
```

---

**For more information**:
- [Architecture Documentation](ARCHITECTURE.md)
- [API Reference](API_REFERENCE.md)
- [Troubleshooting Guide](TROUBLESHOOTING.md)

---

**Made with ❤️ for the Chatbot AI Platform**
