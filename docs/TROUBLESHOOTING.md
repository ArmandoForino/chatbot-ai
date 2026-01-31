# Chatbot AI Platform - Troubleshooting Guide

Common issues, solutions, and debugging strategies for the **LangChain-powered** platform.

---

## Table of Contents

- [Quick Diagnostics](#quick-diagnostics)
- [Service-Specific Issues](#service-specific-issues)
- [Database Issues](#database-issues)
- [Networking Issues](#networking-issues)
- [Performance Issues](#performance-issues)
- [Authentication Issues](#authentication-issues)
- [LLM & AI Issues](#llm--ai-issues)
- [LangChain & LangGraph Debugging](#langchain--langgraph-debugging)
- [Kubernetes Specific Issues](#kubernetes-specific-issues)
- [Monitoring & Debugging](#monitoring--debugging)
- [FAQ](#faq)

---

## Quick Diagnostics

### Health Check All Services

```bash
# Docker Compose
make health

# Kubernetes
kubectl get pods -n chatbot-ai
kubectl get svc -n chatbot-ai
```

### Check Logs

```bash
# Docker Compose - All services
docker-compose logs -f

# Docker Compose - Specific service
docker-compose logs -f gateway

# Kubernetes - All pods
kubectl logs -f -l app=gateway -n chatbot-ai

# Kubernetes - Specific pod
kubectl logs -f gateway-abc123-xyz -n chatbot-ai

# Previous crashed pod
kubectl logs --previous gateway-abc123-xyz -n chatbot-ai
```

### Check Resource Usage

```bash
# Docker
docker stats

# Kubernetes
kubectl top nodes
kubectl top pods -n chatbot-ai
```

### Quick Restart

```bash
# Docker Compose
docker-compose restart gateway

# Kubernetes
kubectl rollout restart deployment/gateway -n chatbot-ai
```

---

## Service-Specific Issues

### Gateway Service (Port 8000)

#### Issue: Gateway not starting

**Symptoms**:
- Container keeps restarting
- Health check fails
- Logs show connection errors

**Check logs**:
```bash
docker-compose logs gateway
```

**Common causes**:

1. **PostgreSQL not ready**:
   ```
   Error: FATAL: the database system is starting up
   ```
   **Solution**: Wait for PostgreSQL to fully start (30-60 seconds)
   ```bash
   docker-compose logs postgres
   # Wait for: "database system is ready to accept connections"
   ```

2. **Redis not ready**:
   ```
   Error: Error 111 connecting to redis:6379. Connection refused.
   ```
   **Solution**: Ensure Redis is running
   ```bash
   docker-compose ps redis
   docker-compose restart redis
   ```

3. **Port already in use**:
   ```
   Error: [Errno 98] Address already in use
   ```
   **Solution**: Stop conflicting process or change port
   ```bash
   # Find process using port 8000
   lsof -i :8000
   # Kill process or change GATEWAY_PORT in .env
   ```

4. **Invalid JWT secret**:
   ```
   Error: JWT_SECRET_KEY must be set
   ```
   **Solution**: Set JWT_SECRET_KEY in .env
   ```bash
   echo "JWT_SECRET_KEY=$(openssl rand -base64 32)" >> .env
   docker-compose restart gateway
   ```

#### Issue: Authentication fails

**Symptoms**:
- Login returns 401
- Token validation fails

**Debug steps**:

1. **Check admin user creation**:
   ```bash
   docker exec postgres psql -U postgres -d chatbot_platform \
     -c "SELECT username, email FROM users;"
   ```

2. **Verify JWT secret consistency**:
   - Ensure JWT_SECRET_KEY is same across restarts
   - Don't change JWT_SECRET_KEY without invalidating tokens

3. **Check token expiry**:
   ```bash
   # Decode JWT (requires jwt-cli or jwt.io)
   jwt decode <your-token>
   # Check 'exp' field
   ```

4. **Test with fresh login**:
   ```bash
   curl -X POST http://localhost:8000/auth/login \
     -H "Content-Type: application/json" \
     -d '{"username": "admin", "password": "admin123"}'
   ```

#### Issue: Rate limiting too aggressive

**Symptoms**:
- Frequent 429 errors
- Can't make requests

**Solution**: Adjust rate limits in .env
```env
RATE_LIMIT_REQUESTS=200  # Increase from 100
RATE_LIMIT_WINDOW=60
```

**Reset rate limit for user**:
```bash
docker exec redis redis-cli DEL "rate_limit:user_<user_id>"
```

---

### Chatbot Core Service (Port 8001)

#### Issue: LLM not responding

**Symptoms**:
- Chat requests hang
- Timeout errors after 60s

**Check Ollama**:
```bash
# Verify Ollama is running
curl http://localhost:11434/api/tags

# Expected response: List of models
```

**Common causes**:

1. **Model not downloaded**:
   ```bash
   docker exec ollama ollama list
   # If llama3.1:8b not present:
   docker exec ollama ollama pull llama3.1:8b
   ```

2. **Ollama out of memory**:
   ```bash
   docker stats ollama
   # If memory usage at limit, increase in docker-compose.yml:
   ```
   ```yaml
   ollama:
     deploy:
       resources:
         limits:
           memory: 16G  # Increase from 8G
   ```

3. **Wrong Ollama URL**:
   Check .env:
   ```env
   OLLAMA_HOST=http://ollama:11434  # Inside Docker network
   # NOT http://localhost:11434
   ```

#### Issue: Tool calls not working

**Check MCP Server**:
```bash
curl http://localhost:8002/health
curl http://localhost:8002/tools
```

**Debug tool execution**:
```bash
# Check MCP Server logs
docker-compose logs mcp-server

# Look for:
# - Tool registration errors
# - Execution failures
# - Circuit breaker state
```

---

### Session Manager Service (Port 8005)

#### Issue: Sessions not persisting

**Check PostgreSQL connection**:
```bash
docker exec postgres psql -U postgres -d chatbot_platform \
  -c "SELECT COUNT(*) FROM chat_sessions;"
```

**Check Redis connection**:
```bash
docker exec redis redis-cli PING
# Expected: PONG

docker exec redis redis-cli KEYS "session:*"
# Should show session keys
```

**Verify session creation**:
```bash
curl -X POST http://localhost:8005/sessions \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test_user", "metadata": {}}'
```

#### Issue: Sessions expiring too quickly

**Check Redis TTL**:
```bash
docker exec redis redis-cli TTL "session:<session_id>"
# Returns remaining seconds
```

**Adjust TTL** in .env:
```env
SESSION_TTL_SECONDS=7200  # Increase from 3600 (2 hours)
```

---

### Prompt Builder Service (Port 8003)

#### Issue: Templates not compiling

**Check template syntax**:
```bash
# Get template
curl http://localhost:8003/templates/<template_id>

# Compile with debug
curl -X POST http://localhost:8003/templates/<template_id>/compile \
  -H "Content-Type: application/json" \
  -d '{"context": {...}}'
```

**Common Jinja2 errors**:

1. **Undefined variable**:
   ```
   Error: 'instructions' is undefined
   ```
   **Solution**: Provide all required variables in context
   ```json
   {
     "context": {
       "instructions": "...",
       "history": [...]
     }
   }
   ```

2. **Syntax error**:
   ```
   Error: unexpected 'end of template'
   ```
   **Solution**: Check for unclosed {% %} blocks

#### Issue: Cache not working

**Check Redis**:
```bash
docker exec redis redis-cli KEYS "prompt:*"
# Should show cached prompts

docker exec redis redis-cli GET "prompt:<template_id>:v<version>"
```

**Clear cache**:
```bash
docker exec redis redis-cli FLUSHDB
```

---

### Knowledge Base Service (Port 8004)

#### Issue: Documents not indexing

**Check Qdrant**:
```bash
curl http://localhost:6333/collections/chatbot_knowledge
```

**Check document status**:
```bash
curl http://localhost:8004/documents
# Look for "status": "failed"

curl http://localhost:8004/documents/<doc_id>
```

**Check logs**:
```bash
docker-compose logs knowledge-base

# Look for:
# - Embedding generation errors
# - Qdrant connection errors
# - Memory errors
```

**Common causes**:

1. **Qdrant collection not created**:
   ```bash
   curl -X PUT http://localhost:6333/collections/chatbot_knowledge \
     -H "Content-Type: application/json" \
     -d '{
       "vectors": {
         "size": 384,
         "distance": "Cosine"
       }
     }'
   ```

2. **Embedding model not loaded**:
   ```
   Error: Model 'sentence-transformers/all-MiniLM-L6-v2' not found
   ```
   **Solution**: Model downloads on first use, wait 1-2 minutes

3. **Document too large**:
   **Solution**: Split into smaller documents (< 100 chunks)

#### Issue: Search returns no results

**Check collection stats**:
```bash
curl http://localhost:8004/stats
# Check "total_chunks" > 0
```

**Test search**:
```bash
curl -X POST http://localhost:8004/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "test query",
    "top_k": 5,
    "score_threshold": 0.5
  }'
```

**Lower score threshold**:
```json
{
  "score_threshold": 0.3  // Lower from 0.7
}
```

---

### MCP Server Service (Port 8002)

#### Issue: Circuit breaker open

**Symptoms**:
- Tool executions fail immediately
- Error: "Circuit breaker is open"

**Check circuit breaker state**:
```bash
curl http://localhost:8002/tools/<tool_id>/stats
# Look for "circuit_breaker_state": "OPEN"
```

**Solution**: Wait for timeout (default 60s) or reset manually

**Reset circuit breaker** (requires restart):
```bash
docker-compose restart mcp-server
```

**Adjust circuit breaker thresholds** in code:
```python
# mcp-server/config.py
failure_threshold: int = 10  # Increase from 5
timeout_seconds: int = 30    # Decrease from 60
```

#### Issue: Tool execution timeout

**Increase timeout**:
```bash
# Update tool
curl -X PUT http://localhost:8002/tools/<tool_id> \
  -H "Content-Type: application/json" \
  -d '{"timeout_seconds": 10}'  # Increase from 5
```

---

## Database Issues

### PostgreSQL

#### Issue: Connection refused

```bash
# Check if running
docker-compose ps postgres

# Check logs
docker-compose logs postgres

# Restart
docker-compose restart postgres
```

#### Issue: Database not initialized

**Symptoms**:
- Tables don't exist
- Error: relation "users" does not exist

**Solution**: Run init script
```bash
docker exec postgres psql -U postgres -d chatbot_platform \
  -f /docker-entrypoint-initdb.d/init.sql
```

#### Issue: Slow queries

**Check active connections**:
```sql
SELECT * FROM pg_stat_activity;
```

**Check slow queries**:
```sql
SELECT pid, now() - pg_stat_activity.query_start AS duration, query
FROM pg_stat_activity
WHERE (now() - pg_stat_activity.query_start) > interval '5 seconds';
```

**Kill slow query**:
```sql
SELECT pg_terminate_backend(<pid>);
```

**Create missing indexes**:
```sql
CREATE INDEX idx_sessions_user_id ON chat_sessions(user_id);
CREATE INDEX idx_messages_session_id ON chat_messages(session_id);
```

#### Issue: Disk full

**Check disk usage**:
```bash
docker exec postgres df -h /var/lib/postgresql/data
```

**Vacuum database**:
```bash
docker exec postgres psql -U postgres -d chatbot_platform -c "VACUUM FULL;"
```

### Redis

#### Issue: Out of memory

**Check memory usage**:
```bash
docker exec redis redis-cli INFO memory
```

**Solution 1**: Increase max memory
```yaml
# docker-compose.yml
redis:
  command: redis-server --maxmemory 4gb --maxmemory-policy allkeys-lru
```

**Solution 2**: Clear old keys
```bash
docker exec redis redis-cli FLUSHDB
```

**Solution 3**: Adjust eviction policy
```bash
docker exec redis redis-cli CONFIG SET maxmemory-policy allkeys-lru
```

#### Issue: Connection pool exhausted

**Check connections**:
```bash
docker exec redis redis-cli CLIENT LIST
```

**Increase max connections** in .env:
```env
REDIS_MAX_CONNECTIONS=100  # Increase from 50
```

### Qdrant

#### Issue: Collection not found

**List collections**:
```bash
curl http://localhost:6333/collections
```

**Create collection**:
```bash
curl -X PUT http://localhost:6333/collections/chatbot_knowledge \
  -H "Content-Type: application/json" \
  -d '{
    "vectors": {
      "size": 384,
      "distance": "Cosine"
    }
  }'
```

#### Issue: Vector dimension mismatch

**Error**: "Wrong vector dimension: expected 384, got 768"

**Solution**: Recreate collection with correct dimension
```bash
curl -X DELETE http://localhost:6333/collections/chatbot_knowledge

curl -X PUT http://localhost:6333/collections/chatbot_knowledge \
  -H "Content-Type: application/json" \
  -d '{
    "vectors": {
      "size": 384,
      "distance": "Cosine"
    }
  }'
```

---

## Networking Issues

### Docker Compose

#### Issue: Services can't communicate

**Check network**:
```bash
docker network ls
docker network inspect chatbotai_default
```

**Verify service names**:
- Use service names from docker-compose.yml (e.g., `postgres`, not `localhost`)
- Example: `http://gateway:8000`, not `http://localhost:8000`

**Test connectivity**:
```bash
docker exec gateway ping postgres
docker exec gateway curl http://chatbot-core:8001/health
```

#### Issue: Port conflicts

**Error**: "Bind for 0.0.0.0:8000 failed: port is already allocated"

**Solution 1**: Find and kill process
```bash
lsof -i :8000
kill -9 <PID>
```

**Solution 2**: Change port in .env
```env
GATEWAY_PORT=8080  # Change from 8000
```

### Kubernetes

#### Issue: Service not resolving

**Check DNS**:
```bash
kubectl exec -it gateway-<pod> -n chatbot-ai -- nslookup chatbot-core-service
```

**Check service endpoints**:
```bash
kubectl get endpoints -n chatbot-ai
# Should show pod IPs for each service
```

**Check network policies**:
```bash
kubectl get networkpolicy -n chatbot-ai
# Ensure not blocking traffic
```

#### Issue: Pods can't reach internet

**Check egress rules**:
```bash
kubectl describe networkpolicy -n chatbot-ai
```

**Test external connectivity**:
```bash
kubectl exec -it gateway-<pod> -n chatbot-ai -- curl https://google.com
```

---

## Performance Issues

### High Latency

**Measure request time**:
```bash
curl -w "\nTotal time: %{time_total}s\n" \
  -X POST http://localhost:8000/chat \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello"}'
```

**Check bottlenecks**:

1. **LLM inference** (slowest, expected 2-5s):
   - Use faster model (mistral:7b)
   - Reduce max_tokens
   - Enable streaming

2. **Database queries**:
   ```bash
   # Check slow queries
   docker exec postgres psql -U postgres -d chatbot_platform \
     -c "SELECT query, calls, mean_exec_time FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 10;"
   ```

3. **Cache misses**:
   ```bash
   # Check cache hit rate
   curl http://localhost:8003/templates/<template_id>/stats
   # Look for cache_hit_rate
   ```

4. **Network latency**:
   ```bash
   # Test internal service latency
   docker exec gateway time curl http://chatbot-core:8001/health
   ```

### High CPU Usage

**Check per-service CPU**:
```bash
docker stats --no-stream

# Kubernetes
kubectl top pods -n chatbot-ai
```

**Common causes**:

1. **LLM inference**: Expected during chat requests
2. **Embedding generation**: Expected during document ingestion
3. **Infinite loops**: Check logs for errors
4. **Too many requests**: Scale up replicas

**Solutions**:
- Increase CPU limits
- Scale horizontally
- Optimize code (profiling)

### High Memory Usage

**Check memory**:
```bash
docker stats --no-stream

# Kubernetes
kubectl top pods -n chatbot-ai
```

**Common causes**:

1. **Ollama**: LLM models are large (4-8GB)
2. **Embedding models**: ~400MB
3. **Memory leaks**: Restart service, monitor again

**Solutions**:
- Increase memory limits
- Use smaller models
- Enable model unloading (Ollama)

### Database Performance

**Enable query logging**:
```sql
ALTER DATABASE chatbot_platform SET log_min_duration_statement = 1000;  -- Log queries > 1s
```

**Check for missing indexes**:
```sql
SELECT schemaname, tablename, attname, n_distinct, correlation
FROM pg_stats
WHERE schemaname = 'public'
ORDER BY n_distinct DESC;
```

**Analyze tables**:
```sql
ANALYZE chat_sessions;
ANALYZE chat_messages;
```

---

## Authentication Issues

### Issue: JWT token invalid

**Decode token**:
```bash
# Online: https://jwt.io
# CLI: npm install -g jwt-cli
jwt decode <your-token>
```

**Check expiry**:
```json
{
  "exp": 1640000000  // Unix timestamp
}
```

**Verify signature**:
- Ensure JWT_SECRET_KEY hasn't changed
- Check JWT_ALGORITHM (should be HS256)

### Issue: Refresh token not working

**Check if refresh token exists**:
```bash
docker exec postgres psql -U postgres -d chatbot_platform \
  -c "SELECT token, expires_at FROM refresh_tokens WHERE user_id='<user_id>';"
```

**Common causes**:
- Token already used (single use)
- Token expired
- Token revoked (logout)

**Solution**: Login again to get new tokens

---

## LLM & AI Issues

### Ollama

#### Issue: Model not found

```bash
# List models
docker exec ollama ollama list

# Pull model
docker exec ollama ollama pull llama3.1:8b
```

#### Issue: Generation too slow

**Use faster model**:
```env
OLLAMA_MODEL=mistral:7b  # Faster than llama3.1:8b
```

**Reduce quality for speed**:
```json
{
  "options": {
    "temperature": 0.7,
    "top_p": 0.9,
    "top_k": 40,
    "num_predict": 512  // Reduce max tokens
  }
}
```

**Enable GPU** (if available):
```yaml
ollama:
  deploy:
    resources:
      reservations:
        devices:
          - driver: nvidia
            count: 1
            capabilities: [gpu]
```

#### Issue: Out of memory

**Symptoms**:
- Ollama crashes
- OOMKilled events (Kubernetes)

**Solutions**:
1. Use smaller model (mistral:7b instead of llama3.1:8b)
2. Increase memory limit
3. Reduce context window

### Embeddings

#### Issue: Embedding generation slow

**Use batch processing**:
```python
# Already implemented in knowledge-base
batch_size = 32  # Process 32 chunks at once
```

**Use GPU** (if available):
```python
# sentence-transformers automatically uses CUDA if available
model = SentenceTransformer('...', device='cuda')
```

### RAG

#### Issue: Poor context retrieval

**Lower similarity threshold**:
```json
{
  "score_threshold": 0.5  // Lower from 0.7
}
```

**Increase top_k**:
```json
{
  "top_k": 10  // Increase from 5
}
```

**Re-chunk documents**:
- Smaller chunks (256 chars instead of 512)
- Larger overlap (100 chars instead of 50)

---

## LangChain & LangGraph Debugging

This section covers troubleshooting specific to **LangChain** and **LangGraph** components.

### LangGraph Agent Issues

#### Issue: Agent not invoking tools

**Symptoms**:
- Tools registered but never called
- Agent responds without using available tools
- `tools_used` array is empty in response

**Debug steps**:

1. **Verify tool binding**:
   ```python
   # Check tools are bound to LLM
   from services.chatbot-core.llm.factory import create_llm
   from services.mcp-server.tools.registry import get_all_tools

   llm = create_llm()
   tools = get_all_tools()
   agent = create_react_agent(llm, tools)  # Tools must be passed here
   ```

2. **Check tool schemas**:
   ```bash
   # Verify tools have valid schemas
   curl http://localhost:8002/tools
   # Each tool should have complete parameters_schema
   ```

3. **Enable LangChain debug logging**:
   ```python
   import langchain
   langchain.debug = True  # Shows tool selection reasoning
   ```

4. **Test with explicit tool request**:
   ```bash
   curl -X POST http://localhost:8001/chat \
     -H "Content-Type: application/json" \
     -d '{"message": "Use get_weather tool for London"}'
   ```

**Common causes**:
- Tool schemas missing descriptions
- LLM doesn't understand when to use tool
- Tool names not descriptive enough
- Model too small (use larger model for better tool use)

#### Issue: Agent infinite loop

**Symptoms**:
- Request times out after several minutes
- Agent keeps calling same tool repeatedly
- Logs show repetitive tool invocations

**Debug**:
```bash
# Check chatbot-core logs for repeated patterns
docker-compose logs chatbot-core | grep -A 5 "tool_call"
```

**Solutions**:

1. **Add max iterations**:
   ```python
   # In orchestrator.py
   agent = create_react_agent(
       llm,
       tools,
       max_iterations=10  # Stop after 10 steps
   )
   ```

2. **Improve tool error handling**:
   ```python
   @tool
   def my_tool(param: str) -> dict:
       """..."""
       try:
           result = external_api_call(param)
           return {"success": True, "data": result}
       except Exception as e:
           return {"success": False, "error": str(e)}
   ```

3. **Add retry logic to agent**:
   - LangGraph automatically retries on tool errors
   - Limit retries to avoid infinite loops

#### Issue: Agent state corruption

**Symptoms**:
- Conversation history mixed between users
- Agent "remembers" previous unrelated conversations

**Check session isolation**:
```bash
# Verify session_id is unique per conversation
curl http://localhost:8005/sessions/<session_id>
# Should only contain messages for that session
```

**Solution**: Ensure `session_id` is passed consistently:
```python
# Always include session_id in chat requests
result = await agent.ainvoke({
    "messages": messages,
    "session_id": session_id  # Critical for isolation
})
```

### Tool Execution Issues (@tool decorator)

#### Issue: Tool schema not generated

**Symptoms**:
- Tool registered but has empty schema
- Agent sees tool but doesn't know parameters

**Verify type hints**:
```python
# BAD - No type hints
@tool
def my_tool(param):  # Missing type hint!
    """..."""
    return {}

# GOOD - Complete type hints
@tool
def my_tool(param: str, count: int = 5) -> dict:
    """..."""
    return {}
```

**Check schema generation**:
```python
from my_tool import my_tool
print(my_tool.args_schema.schema())  # Should show complete JSON schema
```

#### Issue: Tool parameter validation failing

**Symptoms**:
- Error: "ValidationError: 1 validation error for ToolInput"
- Tool not executing despite being called

**Debug validation**:
```python
from pydantic import ValidationError

try:
    result = my_tool.invoke({"param": "test"})
except ValidationError as e:
    print(e.errors())  # Shows exactly what's invalid
```

**Common causes**:
- Parameter name mismatch (snake_case vs camelCase)
- Missing required parameters
- Wrong parameter types

**Solution - Use Pydantic for complex inputs**:
```python
from pydantic import BaseModel, Field
from langchain.tools import StructuredTool

class MyToolInput(BaseModel):
    param: str = Field(..., description="Parameter description")
    count: int = Field(default=5, ge=1, le=100)

def my_tool_func(param: str, count: int) -> dict:
    return {"param": param, "count": count}

my_tool = StructuredTool.from_function(
    func=my_tool_func,
    name="my_tool",
    description="Tool description",
    args_schema=MyToolInput
)
```

#### Issue: Async tool not awaited

**Error**: "coroutine 'my_tool' was never awaited"

**Solution**: Use `ainvoke` for async tools:
```python
# Async tool definition
@tool
async def async_weather(location: str) -> dict:
    """Get weather asynchronously."""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"https://api.weather.com/{location}")
        return response.json()

# Invocation
result = await async_weather.ainvoke({"location": "London"})  # Must use ainvoke
```

### Vector Store Issues (QdrantVectorStore)

#### Issue: QdrantVectorStore connection failed

**Error**: "Could not connect to Qdrant at localhost:6333"

**Check Qdrant status**:
```bash
curl http://localhost:6333/collections
docker-compose ps qdrant
```

**Verify connection config**:
```python
# In knowledge-base service
from qdrant_client import QdrantClient

client = QdrantClient(
    host=config.qdrant_host,  # Should be "qdrant" in Docker, not "localhost"
    port=config.qdrant_port
)
```

#### Issue: Vector dimension mismatch

**Error**: "Wrong vector dimension: expected 384, got 768"

**Cause**: Embedding model changed or collection created with wrong dimension

**Solution**: Recreate collection with correct dimension
```python
from langchain_community.embeddings import HuggingFaceEmbeddings

embeddings = HuggingFaceEmbeddings(
    model_name='sentence-transformers/all-MiniLM-L6-v2'  # 384 dimensions
)
print(len(embeddings.embed_query("test")))  # Should output 384

# Recreate Qdrant collection
curl -X DELETE http://localhost:6333/collections/chatbot_knowledge
# Then reingest documents
```

#### Issue: Similarity search returns no results

**Debug search**:
```python
from langchain_community.vectorstores import Qdrant

# Check collection has vectors
collection_info = vectorstore.client.get_collection("chatbot_knowledge")
print(f"Vectors count: {collection_info.vectors_count}")

# Test search with very low threshold
results = vectorstore.similarity_search(
    query="test",
    k=10,
    score_threshold=0.0  # Accept any score
)
print(f"Results: {len(results)}")
```

**Common causes**:
- Empty collection (no documents ingested)
- Score threshold too high
- Query embedding mismatch (different model)

#### Issue: RecursiveCharacterTextSplitter creates too many chunks

**Symptoms**:
- Document creates 100+ chunks
- Search retrieves irrelevant chunks

**Adjust chunking parameters**:
```python
from langchain.text_splitter import RecursiveCharacterTextSplitter

splitter = RecursiveCharacterTextSplitter(
    chunk_size=1024,      # Increase from 512 (larger chunks)
    chunk_overlap=100,    # Increase overlap for context
    separators=["\n\n", "\n", ". ", " ", ""],  # Respect structure
    length_function=len
)
```

### Prompt Template Issues (ChatPromptTemplate)

#### Issue: ChatPromptTemplate variable not replaced

**Error**: "KeyError: 'user_input'"

**Debug template**:
```python
from langchain.prompts import ChatPromptTemplate

template = ChatPromptTemplate.from_messages([
    ("system", "You are helpful."),
    ("human", "{user_input}")  # Placeholder
])

# Must provide all variables
formatted = template.format_messages(
    user_input="Hello"  # This key must match placeholder
)
```

#### Issue: MessagesPlaceholder not working

**Symptoms**:
- Conversation history not included
- Agent doesn't remember previous messages

**Verify placeholder usage**:
```python
from langchain.prompts import MessagesPlaceholder

template = ChatPromptTemplate.from_messages([
    ("system", "You are helpful."),
    MessagesPlaceholder(variable_name="chat_history"),  # Variable name
    ("human", "{user_input}")
])

# Pass chat_history as list of messages
from langchain.schema import HumanMessage, AIMessage
formatted = template.format_messages(
    chat_history=[
        HumanMessage(content="Hi"),
        AIMessage(content="Hello!")
    ],
    user_input="How are you?"
)
```

#### Issue: Jinja2 template conversion failed

**Error**: "Template compilation error: unexpected token"

**Check template syntax**:
```python
# In Prompt Builder service logs
# Look for Jinja2 syntax errors

# Test template manually
from jinja2 import Template
template_str = "Your template here..."
template = Template(template_str)
result = template.render(context={"key": "value"})
```

### LLM Provider Issues (BaseChatModel)

#### Issue: Provider not found

**Error**: "ValueError: Unsupported LLM provider: xyz"

**Check configuration**:
```bash
# Verify LLM_PROVIDER in .env
cat .env | grep LLM_PROVIDER
# Should be: ollama, openai, or anthropic
```

**Available providers**:
```python
# In llm/factory.py
SUPPORTED_PROVIDERS = ["ollama", "openai", "anthropic"]
```

#### Issue: OpenAI API calls failing (SGLang)

**Error**: "Connection refused to 192.168.9.10:3000"

**Check SGLang server**:
```bash
# Test connectivity
curl http://192.168.9.10:3000/v1/models

# Check if model is loaded
curl http://192.168.9.10:3000/v1/models | jq '.data[].id'
```

**Verify configuration**:
```env
# For SGLang on DGX
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://192.168.9.10:3000/v1  # Custom base URL
OPENAI_API_KEY=EMPTY  # SGLang doesn't need key
OPENAI_MODEL=default  # Or actual model name from SGLang
```

#### Issue: Model output format incompatible

**Symptoms**:
- Response format unexpected
- Missing tool_calls or metadata

**Debug LLM response**:
```python
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(base_url="...", model="...")
response = llm.invoke("Test message")

print(type(response))  # Should be AIMessage
print(response.content)  # Message content
print(response.response_metadata)  # Metadata (token usage, etc.)
print(response.tool_calls)  # Tool calls if any
```

### Session Storage Issues (RedisChatMessageHistory)

#### Issue: Session history not persisting

**Check Redis storage**:
```bash
# List session keys
docker exec redis redis-cli KEYS "session:*"

# Get session content
docker exec redis redis-cli GET "session:<session_id>"
```

**Verify RedisChatMessageHistory usage**:
```python
from langchain.memory import RedisChatMessageHistory

history = RedisChatMessageHistory(
    session_id=session_id,
    url=f"redis://{config.redis_host}:{config.redis_port}"
)

# Add message
history.add_user_message("Hello")
history.add_ai_message("Hi!")

# Retrieve
messages = history.messages
print(len(messages))  # Should be 2
```

#### Issue: Message format incompatible

**Error**: "TypeError: Object of type HumanMessage is not JSON serializable"

**Solution**: Use LangChain's built-in serialization
```python
from langchain.schema import messages_to_dict, messages_from_dict

# Serialize
messages_dict = messages_to_dict(messages)
redis.set(key, json.dumps(messages_dict))

# Deserialize
messages_dict = json.loads(redis.get(key))
messages = messages_from_dict(messages_dict)
```

### Debugging Best Practices

**Enable LangChain debug mode**:
```python
import langchain
langchain.debug = True  # Shows all LangChain internals
langchain.verbose = True  # Verbose output
```

**Use LangSmith (optional)**:
```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=<your-key>
LANGCHAIN_PROJECT=chatbot-ai
```

**Check component versions**:
```bash
pip list | grep langchain
# Ensure consistent versions across services
```

**Test components in isolation**:
```python
# Test tool separately
from my_tool import my_tool
result = my_tool.invoke({"param": "test"})

# Test LLM separately
from langchain_openai import ChatOpenAI
llm = ChatOpenAI()
response = llm.invoke("Hello")

# Test vector store separately
from langchain_community.vectorstores import Qdrant
results = vectorstore.similarity_search("test")
```

---

## Kubernetes Specific Issues

### Pods Not Starting

#### ImagePullBackOff

**Check image exists**:
```bash
docker pull your-registry/gateway:v1.0.0
```

**Check image pull secret** (if using private registry):
```bash
kubectl get secret regcred -n chatbot-ai
```

**Create image pull secret**:
```bash
kubectl create secret docker-registry regcred \
  --docker-server=your-registry \
  --docker-username=<username> \
  --docker-password=<password> \
  -n chatbot-ai
```

**Add to deployment**:
```yaml
spec:
  template:
    spec:
      imagePullSecrets:
        - name: regcred
```

#### CrashLoopBackOff

**Check pod logs**:
```bash
kubectl logs gateway-<pod> -n chatbot-ai
kubectl logs --previous gateway-<pod> -n chatbot-ai
```

**Check events**:
```bash
kubectl describe pod gateway-<pod> -n chatbot-ai
```

**Common causes**:
- Application error (check logs)
- Missing config/secrets
- Dependency not ready (PostgreSQL, Redis)

#### Pending

**Check node resources**:
```bash
kubectl describe nodes
# Look for "Insufficient cpu" or "Insufficient memory"
```

**Check PVC status**:
```bash
kubectl get pvc -n chatbot-ai
# Status should be "Bound", not "Pending"
```

**Solutions**:
- Add more nodes to cluster
- Reduce resource requests
- Use cluster autoscaler

### Service Not Accessible

#### From Outside Cluster

**Check Ingress**:
```bash
kubectl get ingress -n chatbot-ai
kubectl describe ingress chatbot-ingress -n chatbot-ai
```

**Check Ingress Controller**:
```bash
kubectl get pods -n ingress-nginx
kubectl logs -f -n ingress-nginx <ingress-controller-pod>
```

**Check LoadBalancer IP**:
```bash
kubectl get svc -n ingress-nginx
# Should have EXTERNAL-IP assigned
```

#### Between Pods

**Check Service**:
```bash
kubectl get svc -n chatbot-ai
kubectl describe svc gateway-service -n chatbot-ai
```

**Check Endpoints**:
```bash
kubectl get endpoints gateway-service -n chatbot-ai
# Should show pod IPs
```

**Test from pod**:
```bash
kubectl exec -it gateway-<pod> -n chatbot-ai -- curl http://chatbot-core-service:8001/health
```

### HPA Not Scaling

**Check metrics-server**:
```bash
kubectl top nodes
kubectl top pods -n chatbot-ai
```

**If metrics not available**:
```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
```

**Check HPA status**:
```bash
kubectl get hpa -n chatbot-ai
kubectl describe hpa gateway-hpa -n chatbot-ai
```

**Common issues**:
- Metrics server not running
- Resource requests not set
- CPU/Memory below threshold

---

## Monitoring & Debugging

### Enable Debug Logging

**Docker Compose** (.env):
```env
LOG_LEVEL=DEBUG
```

**Kubernetes** (configmap.yaml):
```yaml
data:
  LOG_LEVEL: "DEBUG"
```

### Collect Diagnostics

```bash
#!/bin/bash
# diagnostics.sh

echo "=== System Info ==="
docker version
docker-compose version

echo "=== Running Services ==="
docker-compose ps

echo "=== Health Checks ==="
for port in 8000 8001 8002 8003 8004 8005; do
  echo "Port $port:"
  curl -s http://localhost:$port/health | jq
done

echo "=== Resource Usage ==="
docker stats --no-stream

echo "=== Recent Logs ==="
docker-compose logs --tail=50

echo "=== Database Status ==="
docker exec postgres psql -U postgres -d chatbot_platform \
  -c "SELECT COUNT(*) FROM users;"
docker exec postgres psql -U postgres -d chatbot_platform \
  -c "SELECT COUNT(*) FROM chat_sessions;"

echo "=== Redis Status ==="
docker exec redis redis-cli PING
docker exec redis redis-cli INFO stats

echo "=== Qdrant Status ==="
curl -s http://localhost:6333/collections/chatbot_knowledge | jq
```

### Debug Container

```bash
# Run debug container in same network
docker run -it --rm --network chatbotai_default \
  alpine sh

# Inside container:
apk add curl
curl http://gateway:8000/health
```

---

## FAQ

### Q: How do I reset everything?

```bash
# WARNING: This deletes all data

# Docker Compose
make clean
docker-compose down -v
docker-compose up -d

# Kubernetes
kubectl delete namespace chatbot-ai
kubectl apply -f infrastructure/kubernetes/
```

### Q: How do I change the admin password?

```bash
docker exec postgres psql -U postgres -d chatbot_platform \
  -c "UPDATE users SET password_hash='<new-bcrypt-hash>' WHERE username='admin';"
```

### Q: How do I add a new LLM model?

```bash
# Pull model
docker exec ollama ollama pull codellama:7b

# Update .env
OLLAMA_MODEL=codellama:7b
```

### Q: How do I backup before upgrading?

```bash
# Backup PostgreSQL
docker exec postgres pg_dump -U postgres chatbot_platform > backup.sql

# Backup Redis
docker exec redis redis-cli SAVE
docker cp redis:/data/dump.rdb backup.rdb

# Backup Qdrant
curl -X POST http://localhost:6333/collections/chatbot_knowledge/snapshots
```

### Q: Service X is slow, how do I debug?

1. Check resource usage: `docker stats`
2. Check logs: `docker-compose logs X`
3. Enable debug logging: `LOG_LEVEL=DEBUG`
4. Profile endpoint: `time curl http://localhost:XXXX/endpoint`
5. Check dependencies (DB, Redis, Ollama)

### Q: How do I migrate to Kubernetes?

See [DEPLOYMENT.md](DEPLOYMENT.md#kubernetes-production-deployment)

---

## Getting Help

### Check Documentation
- [README.md](../README.md) - Overview
- [QUICK_START.md](../QUICK_START.md) - Setup
- [ARCHITECTURE.md](ARCHITECTURE.md) - System design
- [API_REFERENCE.md](API_REFERENCE.md) - API docs
- [DEPLOYMENT.md](DEPLOYMENT.md) - Deployment guide

### Collect Information

When reporting issues, provide:
1. **Environment**: Docker Compose or Kubernetes
2. **Version**: Git commit or release version
3. **Logs**: Relevant service logs
4. **Configuration**: .env file (without secrets)
5. **Steps to reproduce**: Clear reproduction steps
6. **Expected vs actual behavior**

### Open an Issue

GitHub Issues: https://github.com/your-org/chatbot-ai/issues

---

**Made with ❤️ for the Chatbot AI Platform**
