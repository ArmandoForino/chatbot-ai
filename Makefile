.PHONY: help setup install dev infra up down logs clean test lint format health db-shell redis-cli ps restart

# Default target
help:
	@echo "🤖 ChatbotAI LangChain - Makefile Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make setup        Initial project setup (create .env, venv)"
	@echo "  make install      Install dependencies"
	@echo "  make dev          Install dev dependencies"
	@echo ""
	@echo "Infrastructure:"
	@echo "  make infra        Start infrastructure (Postgres, Redis, Qdrant)"
	@echo "  make infra-down   Stop infrastructure"
	@echo ""
	@echo "Docker:"
	@echo "  make up           Start all services with Docker Compose"
	@echo "  make down         Stop all services"
	@echo "  make build        Build Docker images"
	@echo "  make rebuild      Rebuild Docker images"
	@echo "  make restart      Restart all services"
	@echo "  make ps           Show container status"
	@echo ""
	@echo "Monitoring:"
	@echo "  make logs         View logs"
	@echo "  make logs-f       Follow logs in real-time"
	@echo "  make health       Check health of all services"
	@echo ""
	@echo "Database:"
	@echo "  make db-shell     Connect to PostgreSQL shell"
	@echo "  make redis-cli    Connect to Redis CLI"
	@echo ""
	@echo "Development:"
	@echo "  make gateway      Run Gateway service locally"
	@echo "  make chatbot      Run Chatbot Core service locally"
	@echo "  make mcp          Run MCP Server service locally"
	@echo "  make prompt       Run Prompt Builder service locally"
	@echo "  make knowledge    Run Knowledge Base service locally"
	@echo "  make session      Run Session Manager service locally"
	@echo ""
	@echo "Testing:"
	@echo "  make test         Run tests"
	@echo "  make lint         Run linter"
	@echo "  make format       Format code"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean        Clean up Docker resources"
	@echo "  make clean-all    Clean everything including volumes"

# ===========================================
# SETUP
# ===========================================

setup:
	@echo "🔧 Initial setup..."
	@if not exist .env copy .env.example .env
	@echo "✅ .env file created (modify configurations as needed)"
	@echo ""
	@echo "📝 Next steps:"
	@echo "  1. Edit .env with your configurations"
	@echo "  2. Run: make up"
	@echo "  3. Wait for all services to be ready"
	@echo "  4. Visit: http://localhost:8000/docs"

install:
	@echo "📦 Installing dependencies..."
	pip install --upgrade pip
	pip install -r shared/requirements.txt
	@echo "✅ Dependencies installed"

dev:
	pip install -e ".[dev]"

# ===========================================
# INFRASTRUCTURE
# ===========================================

infra:
	docker compose -f docker-compose.dev.yml up -d

infra-down:
	docker compose -f docker-compose.dev.yml down

# ===========================================
# DOCKER
# ===========================================

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

rebuild:
	docker compose build --no-cache

restart:
	@echo "🔄 Restarting services..."
	docker compose restart
	@echo "✅ Services restarted"

ps:
	docker compose ps

logs:
	docker compose logs

logs-f:
	docker compose logs -f

logs-gateway:
	docker compose logs -f gateway

logs-chatbot:
	docker compose logs -f chatbot-core

logs-mcp:
	docker compose logs -f mcp-server

logs-prompt:
	docker compose logs -f prompt-builder

logs-knowledge:
	docker compose logs -f knowledge-base

logs-session:
	docker compose logs -f session-manager

# ===========================================
# LOCAL DEVELOPMENT
# ===========================================

gateway:
	cd services/gateway && uvicorn main:app --host 0.0.0.0 --port 8000 --reload

chatbot:
	cd services/chatbot-core && uvicorn main:app --host 0.0.0.0 --port 8001 --reload

mcp:
	cd services/mcp-server && uvicorn main:app --host 0.0.0.0 --port 8002 --reload

prompt:
	cd services/prompt-builder && uvicorn main:app --host 0.0.0.0 --port 8003 --reload

knowledge:
	cd services/knowledge-base && uvicorn main:app --host 0.0.0.0 --port 8004 --reload

session:
	cd services/session-manager && uvicorn main:app --host 0.0.0.0 --port 8005 --reload

# ===========================================
# TESTING
# ===========================================

test:
	pytest tests/ -v --cov=services --cov=shared

test-unit:
	pytest tests/unit -v

test-integration:
	pytest tests/integration -v

test-e2e:
	pytest tests/e2e -v

# ===========================================
# LINTING & FORMATTING
# ===========================================

lint:
	ruff check services/ shared/

format:
	black services/ shared/
	ruff check --fix services/ shared/

type-check:
	mypy services/ shared/

# ===========================================
# MONITORING
# ===========================================

health:
	@echo "🏥 Checking service health..."
	@echo ""
	@echo "Gateway (8000):"
	@curl -s http://localhost:8000/health | python -m json.tool || echo "❌ Not available"
	@echo ""
	@echo "Chatbot Core (8001):"
	@curl -s http://localhost:8001/health | python -m json.tool || echo "❌ Not available"
	@echo ""
	@echo "MCP Server (8002):"
	@curl -s http://localhost:8002/health | python -m json.tool || echo "❌ Not available"
	@echo ""
	@echo "Prompt Builder (8003):"
	@curl -s http://localhost:8003/health | python -m json.tool || echo "❌ Not available"
	@echo ""
	@echo "Knowledge Base (8004):"
	@curl -s http://localhost:8004/health | python -m json.tool || echo "❌ Not available"
	@echo ""
	@echo "Session Manager (8005):"
	@curl -s http://localhost:8005/health | python -m json.tool || echo "❌ Not available"

# ===========================================
# DATABASE
# ===========================================

db-shell:
	@echo "🐘 Connecting to PostgreSQL..."
	docker compose exec postgres psql -U postgres -d chatbot_platform

redis-cli:
	@echo "📦 Connecting to Redis..."
	docker compose exec redis redis-cli

# ===========================================
# CLEANUP
# ===========================================

clean:
	@echo "🧹 Cleaning Docker resources..."
	docker compose down -v --remove-orphans
	docker system prune -f
	@echo "✅ Cleanup complete"

clean-all:
	@echo "🧹 Cleaning everything including volumes..."
	@echo "⚠️  WARNING: This will delete all data!"
	docker compose down -v --remove-orphans
	docker system prune -af
	docker volume prune -f
	@echo "✅ Deep cleanup complete"
