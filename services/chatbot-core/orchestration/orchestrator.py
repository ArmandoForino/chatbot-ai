"""Orchestrator that coordinates all services."""

from typing import Dict, Any, Optional, AsyncGenerator, List, Tuple
import structlog
import time
import re
import json
from datetime import datetime
from fastapi import HTTPException

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from agent.graph import create_agent_graph, AgentState
from clients.session_client import SessionClient
from clients.prompt_client import PromptClient
from clients.knowledge_client import KnowledgeClient
from clients.mcp_client import MCPClient
from clients.model_config_client import ModelConfigClient
from clients.prompt_classifier_client import PromptClassifierClient
from config import config
from models import ToolCall
from shared.utils.id_generator import generate_session_id, generate_message_id

logger = structlog.get_logger()

# Regex patterns for tool call extraction (fallback for models without native function calling)
# Pattern 1: [TOOL:tool_name(param1=value1, param2=value2)]
TOOL_PATTERN_SIMPLE = r"\[TOOL:(\w+)\((.*?)\)\]"
# Pattern 2: SGLang format: <|channel|>commentary to=tool_name <|message|>{json}<|call|>
TOOL_PATTERN_SGLANG = r'<\|channel\|>commentary\s+to=([\w.:_-]+).*?<\|message\|>(\{.*?\})<\|call\|>'
# Pattern 3: Alternative SGLang without <|channel|>: <|start|>assistant...<|constrain|>json<|message|>{json}<|call|>
TOOL_PATTERN_SGLANG_ALT = r'to=([\w.:_-]+)\s*<\|constrain\|>json<\|message\|>(\{.*?\})<\|call\|>'


class ConversationOrchestrator:
    """Orchestrates conversation using LangGraph."""

    def __init__(self):
        self.session_client = SessionClient(config.session_manager_url)
        self.prompt_client = PromptClient(config.prompt_builder_url)
        self.knowledge_client = KnowledgeClient(config.knowledge_base_url)
        self.mcp_client = MCPClient(config.mcp_server_url)
        self.model_config_client = ModelConfigClient(
            config.model_config_url,
            config.model_config_internal_token
        )
        self.classifier_client = PromptClassifierClient(config.prompt_classifier_url)
        self._agent = None
        self._agent_no_tools = None
        self._tools: List[BaseTool] = []
        self._model_config: Optional[Dict[str, Any]] = None
        self._classifier_available: bool = False  # Track if classifier has a model configured

    async def connect(self):
        """Initialize connections to services."""
        logger.info("connecting_to_services")

        await self.session_client.connect()
        await self.prompt_client.connect()
        await self.knowledge_client.connect()
        await self.mcp_client.connect()
        await self.model_config_client.connect()
        await self.classifier_client.connect()

        # Check if classifier has a model configured
        try:
            classifier_config = await self.classifier_client.get("/config")
            if classifier_config and classifier_config.get("default_model"):
                self._classifier_available = True
                logger.info(
                    "classifier_available",
                    default_model=classifier_config.get("default_model")
                )
            else:
                self._classifier_available = False
                logger.warning(
                    "classifier_not_configured",
                    message="Prompt classifier has no default model configured, classification will be skipped"
                )
        except Exception as e:
            self._classifier_available = False
            logger.warning(
                "classifier_check_failed",
                error=str(e),
                message="Could not verify classifier configuration, classification will be skipped"
            )

        # Load model configuration (optional - if not found, chat will require explicit model_name)
        try:
            self._model_config = await self.model_config_client.get_model_config(
                config.default_model_config_name
            )
            if self._model_config:
                logger.info(
                    "model_config_loaded",
                    name=config.default_model_config_name,
                    provider=self._model_config.get("provider_type")
                )
            else:
                logger.warning(
                    "default_model_config_not_found",
                    name=config.default_model_config_name,
                    message="Chat requests will require explicit model_name parameter"
                )
                self._model_config = None
        except Exception as e:
            logger.warning(
                "failed_to_load_default_model_config",
                error=str(e),
                message="Chat requests will require explicit model_name parameter"
            )
            self._model_config = None

        # Load tools from MCP Server
        try:
            self._tools = await self.mcp_client.get_langchain_tools()
            logger.info("tools_loaded", count=len(self._tools))
        except Exception as e:
            logger.warning("failed_to_load_tools", error=str(e))
            self._tools = []

        # Create cached agents only if default model config is available
        if self._model_config:
            try:
                self._agent = create_agent_graph(self._model_config, self._tools if self._tools else None)
                self._agent_no_tools = create_agent_graph(self._model_config, tools=None)
            except Exception as e:
                logger.warning("failed_to_create_default_agent", error=str(e))
                self._agent = None
                self._agent_no_tools = None
        else:
            self._agent = None
            self._agent_no_tools = None

        logger.info("orchestrator_connected")

    async def close(self):
        """Close connections."""
        logger.info("closing_orchestrator")
        await self.session_client.close()
        await self.prompt_client.close()
        await self.knowledge_client.close()
        await self.mcp_client.close()
        await self.model_config_client.close()
        await self.classifier_client.close()

    async def process_message(
        self,
        user_message: str,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
        enable_rag: bool = True,
        enable_tools: bool = True,
        require_rag_match: bool = False,
        require_mcp_usage: bool = False,
        strict_mode: bool = False,
        rag_relevance_threshold: Optional[float] = None,
        template_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        model_name: Optional[str] = None,
        enable_classification: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        Process a user message.

        Args:
            user_message: The user's message
            session_id: Session ID (creates new if not provided)
            user_id: User ID for session association
            enable_rag: Enable RAG retrieval
            enable_tools: Enable tool usage
            require_rag_match: Block LLM if no RAG match (whitelist topics)
            require_mcp_usage: Block LLM if MCP tools not available/used
            strict_mode: Enable both RAG and MCP requirements
            rag_relevance_threshold: Minimum score for RAG documents (default from config)
            template_id: Custom prompt template ID
            context: Additional context data
            temperature: LLM temperature (0.0-2.0)
            max_tokens: Maximum tokens to generate
            model_name: Name of model configuration to use (from model-config service)
            enable_classification: Enable prompt classification for RAG optimization (default from config)

        Returns:
            Chat response with response text and metadata
        """
        start_time = time.time()

        # Determine which model config to use
        if model_name:
            # Explicit model config requested - fetch it
            custom_model_config = await self.model_config_client.get_model_config(model_name)
            if not custom_model_config:
                raise HTTPException(
                    status_code=404,
                    detail={
                        "error": "model_config_not_found",
                        "message": f"Model configuration '{model_name}' not found",
                        "requested_config": model_name
                    }
                )
            current_model_config = custom_model_config
            logger.info(
                "using_model_config",
                model_name=model_name,
                provider=custom_model_config.get("provider_type"),
                model=custom_model_config.get("model_name")
            )
        elif self._model_config:
            # Use cached default model config
            current_model_config = self._model_config
            model_name = config.default_model_config_name
        else:
            # No model config specified and no default available
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "model_config_required",
                    "message": "No model configuration specified and no default configuration available. Please specify 'model_name' in the request.",
                    "hint": "Create a model configuration via the model-config service and specify it in the request"
                }
            )

        # Create or verify session
        if not session_id:
            session_id = generate_session_id()
            await self.session_client.create_session(session_id, user_id)
            logger.info("session_created", session_id=session_id)

        logger.info(
            "processing_message",
            session_id=session_id,
            enable_rag=enable_rag,
            enable_tools=enable_tools,
            strict_mode=strict_mode,
            require_rag_match=require_rag_match,
            require_mcp_usage=require_mcp_usage,
        )

        # Apply strict mode settings (consider both request params and config)
        should_require_rag = (
            require_rag_match or strict_mode or 
            config.require_rag_match or config.strict_mode
        )
        should_require_mcp = (
            require_mcp_usage or strict_mode or 
            config.require_mcp_usage or config.strict_mode
        )
        
        # Use custom threshold or default from config
        relevance_threshold = rag_relevance_threshold if rag_relevance_threshold is not None else config.rag_relevance_threshold

        # 1. Get session history
        history = await self.session_client.get_messages(session_id)

        # 2. Compile system prompt
        system_prompt = await self._get_system_prompt(enable_tools, template_id)

        # 2.5. Prompt classification for RAG optimization
        classification_used = False
        classification_result = None
        search_query = user_message  # Default: use original user message

        # Use config default if enable_classification not specified
        should_classify = enable_classification if enable_classification is not None else config.enable_classification_default

        # Only attempt classification if classifier is available (has model configured)
        if should_classify and enable_rag and not self._classifier_available:
            logger.info(
                "classification_skipped_no_model",
                message="Classification requested but classifier has no model configured"
            )

        if should_classify and enable_rag and self._classifier_available:
            try:
                classification = await self.classifier_client.classify(
                    prompt=user_message,
                    model_name=model_name,
                    include_classification=True,
                    language="it",
                    context=None,
                )

                # Check if classification succeeded (no error key)
                if not classification.get("error"):
                    classification_used = True
                    classification_result = {
                        "original_prompt": classification.get("original_prompt"),
                        "reformulated_prompt": classification.get("reformulated_prompt"),
                        "keywords": classification.get("keywords", []),
                        "query_type": classification.get("query_type"),
                        "confidence": classification.get("confidence"),
                    }
                    # Use reformulated prompt for RAG search
                    search_query = classification.get("reformulated_prompt", user_message)

                    logger.info(
                        "prompt_classified",
                        original=user_message[:100],
                        reformulated=search_query[:100],
                        keywords=classification.get("keywords", []),
                        query_type=classification.get("query_type"),
                    )
                else:
                    logger.warning(
                        "classification_failed_fallback",
                        error=classification.get("error"),
                        using_original=True,
                    )
            except Exception as e:
                logger.warning(
                    "classification_error_fallback",
                    error=str(e),
                    using_original=True,
                )

        # 3. RAG retrieval with proper threshold filtering at source
        rag_context = None
        sources = []
        rag_used = False
        rag_search_failed = False
        max_rag_score = 0.0

        # Max results to use for context (prevents token overuse)
        max_rag_results = config.max_rag_results if hasattr(config, 'max_rag_results') else 5

        if enable_rag:
            # Always use the provided/configured relevance_threshold for RAG filtering
            effective_threshold = relevance_threshold

            # Use reformulated query if classification was used, otherwise original message
            rag_result = await self.knowledge_client.search(
                query=search_query,
                k=max_rag_results,
                score_threshold=effective_threshold
            )

            # Check if search failed (knowledge-base service down)
            if rag_result.get("search_failed"):
                rag_search_failed = True
                logger.error(
                    "rag_search_service_failed",
                    session_id=session_id,
                    error=rag_result.get("error")
                )

            if rag_result and rag_result.get("results"):
                results = rag_result["results"]

                # Track max score
                for r in results:
                    score = r.get("score", 0.0)
                    if score > max_rag_score:
                        max_rag_score = score

                # Limit results to prevent token overuse
                if len(results) > max_rag_results:
                    results = results[:max_rag_results]

                # Build context from results - raw content only, no hardcoded instructions
                # Grounding rules should be defined in the prompt template, not here
                rag_context = "\n\n---\n\n".join([r["content"] for r in results])
                sources = [r.get("metadata", {}) for r in results]
                rag_used = True

                logger.info(
                    "rag_context_retrieved",
                    total_results=len(rag_result["results"]),
                    used_results=len(results),
                    max_score=round(max_rag_score, 3),
                    threshold=effective_threshold,
                    context_length=len(rag_context)
                )

        # STRICT MODE PRE-LLM CHECK: RAG Match Requirement
        if should_require_rag and enable_rag:
            # Check if RAG search service failed
            if rag_search_failed:
                logger.error(
                    "strict_mode_rag_service_unavailable",
                    session_id=session_id,
                    blocked=True,
                    blocked_reason="rag_service_unavailable"
                )
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error": "service_unavailable",
                        "reason": "rag_service_unavailable",
                        "message": "I cannot answer this question because the knowledge base service is currently unavailable.",
                    }
                )

            # Check if we have any relevant documents
            if not rag_used or not sources:
                logger.warning(
                    "strict_mode_rag_check_failed",
                    session_id=session_id,
                    rag_used=rag_used,
                    sources_count=len(sources),
                    max_score=round(max_rag_score, 3),
                    threshold=relevance_threshold,
                    blocked=True,
                    blocked_reason="no_relevant_rag_match"
                )
                raise HTTPException(
                    status_code=422,
                    detail={
                        "error": "strict_mode_violation",
                        "reason": "no_relevant_rag_match",
                        "message": "I cannot answer this question as it doesn't match any allowed topics in my knowledge base.",
                        "rag_used": rag_used,
                        "rag_sources_count": len(sources),
                        "max_relevance_score": round(max_rag_score, 3),
                        "required_threshold": relevance_threshold
                    }
                )

        # STRICT MODE PRE-LLM CHECK: MCP Tools Availability
        if should_require_mcp:
            if not self._check_mcp_tools_available():
                logger.warning(
                    "strict_mode_mcp_check_failed",
                    session_id=session_id,
                    tools_available=len(self._tools),
                    blocked=True,
                    blocked_reason="no_mcp_tools_available"
                )
                raise HTTPException(
                    status_code=422,
                    detail={
                        "error": "strict_mode_violation",
                        "reason": "no_mcp_tools_available",
                        "message": "I cannot process this request as no tools are available in the system.",
                        "tools_available": len(self._tools)
                    }
                )
            # Force enable_tools if MCP is required
            enable_tools = True

        # 4. Build messages - integrate RAG context into system prompt
        # This ensures grounding rules and RAG content are in the same SystemMessage
        if rag_context:
            system_prompt_with_rag = f"{system_prompt}\n{rag_context}"
        else:
            system_prompt_with_rag = system_prompt

        messages = self._build_messages(system_prompt_with_rag, history, user_message)

        # 5. Execute agent
        # Create custom agent if using non-default model config, temperature, or max_tokens
        use_custom_config = (current_model_config != self._model_config)
        if use_custom_config or temperature is not None or max_tokens is not None:
            logger.info(
                "creating_custom_agent",
                custom_config=use_custom_config,
                model_name=model_name,
                temperature=temperature,
                max_tokens=max_tokens
            )
            tools = self._tools if enable_tools and self._tools else None
            agent = create_agent_graph(
                model_config=current_model_config,
                tools=tools,
                temperature=temperature,
                max_tokens=max_tokens
            )
        else:
            # Use cached agent (only when using default config and no custom parameters)
            agent = self._agent if enable_tools and self._tools else self._agent_no_tools

        agent_config = {"configurable": {"thread_id": session_id}}
        # Pass context=None since RAG is now integrated into system_prompt
        result = await agent.ainvoke(
            {"messages": messages, "context": None, "tools_used": []},
            config=agent_config
        )

        # 6. Extract response
        last_message = result["messages"][-1]
        response_text = last_message.content

        # 7. Convert tool usage to ToolCall objects (native function calling)
        tools_used_detailed = self._extract_tool_calls(result)

        # 7.5 FALLBACK: Check for regex-based tool calls if no native calls detected
        # This handles models that output tool calls in text format (e.g., [TOOL:...] or SGLang format)
        if not tools_used_detailed and enable_tools and self._contains_tool_call_pattern(response_text):
            logger.info(
                "regex_tool_fallback_triggered",
                response_preview=response_text[:200]
            )
            response_text, tools_used_detailed = await self._handle_regex_tool_calls(
                response_text=response_text,
                messages=messages,
                rag_context=rag_context,
                agent=agent,
                agent_config=agent_config,
                max_iterations=config.max_tool_iterations if hasattr(config, 'max_tool_iterations') else 5
            )
        # 7.6 CLEANUP: Always clean tool patterns from response, even if tools are disabled
        # This prevents raw model tokens (e.g., SGLang format) from leaking into the response
        elif self._contains_tool_call_pattern(response_text):
            logger.warning(
                "cleaning_tool_patterns_from_response",
                enable_tools=enable_tools,
                response_preview=response_text[:200]
            )
            response_text = self._clean_tool_patterns(response_text)

            # If response is empty after cleanup, the model only output tool tokens
            # This typically happens when RAG context confuses the model
            if not response_text.strip():
                logger.error(
                    "response_empty_after_cleanup",
                    original_response=result["messages"][-1].content[:500],
                    enable_tools=enable_tools,
                    rag_used=rag_used
                )
                response_text = "Mi dispiace, non sono riuscito a generare una risposta appropriata. Riprova la tua domanda."

        # STRICT MODE POST-LLM CHECK: MCP Tool Usage
        if should_require_mcp and enable_tools:
            if not tools_used_detailed:
                logger.warning(
                    "strict_mode_mcp_usage_failed",
                    session_id=session_id,
                    tools_used_count=0,
                    blocked=True,
                    blocked_reason="no_mcp_tools_used"
                )
                raise HTTPException(
                    status_code=422,
                    detail={
                        "error": "strict_mode_violation",
                        "reason": "no_mcp_tools_used",
                        "tools_used_count": 0
                    }
                )

        # 8. Extract token usage
        token_usage = self._extract_token_usage(result)

        # 9. Generate message ID
        message_id = generate_message_id()

        # 10. Save to session
        await self.session_client.add_message(session_id, "user", user_message)
        await self.session_client.add_message(session_id, "assistant", response_text)

        processing_time_ms = (time.time() - start_time) * 1000

        logger.info(
            "message_processed",
            session_id=session_id,
            message_id=message_id,
            processing_time_ms=round(processing_time_ms, 2),
            tools_used_count=len(tools_used_detailed),
            rag_used=rag_used,
        )

        return {
            "response": response_text,
            "session_id": session_id,
            "message_id": message_id,
            "model_name": model_name,
            "tools_used": tools_used_detailed,
            "rag_used": rag_used,
            "rag_sources": sources,
            "token_usage": token_usage,
            "context_used": bool(rag_context),
            "classification_used": classification_used,
            "classification_result": classification_result,
            "processing_time_ms": processing_time_ms,
            "duration_ms": processing_time_ms,  # Alias for backward compatibility
            "timestamp": datetime.utcnow(),
        }

    async def stream_message(
        self,
        user_message: str,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
        enable_rag: bool = True,
        enable_tools: bool = True,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Stream a message response using LangGraph astream_events.

        Yields:
            Stream events with type and content
        """
        # Check if model config is available
        if not self._model_config:
            yield {
                "type": "error",
                "error": "No model configuration available. Streaming requires a default model configuration."
            }
            return

        # Create or verify session
        if not session_id:
            session_id = generate_session_id()
            await self.session_client.create_session(session_id, user_id)

        logger.info(
            "streaming_message",
            session_id=session_id,
            enable_rag=enable_rag,
            enable_tools=enable_tools,
        )

        # Setup
        history = await self.session_client.get_messages(session_id)
        system_prompt = await self._get_system_prompt(enable_tools)

        rag_context = None
        sources = []
        if enable_rag:
            rag_result = await self.knowledge_client.search(user_message)
            if rag_result and rag_result.get("results"):
                # Build context from results - raw content only
                rag_context = "\n\n---\n\n".join([r["content"] for r in rag_result["results"]])
                sources = [r.get("metadata", {}) for r in rag_result["results"]]

        # Integrate RAG into system prompt
        if rag_context:
            system_prompt_with_rag = f"{system_prompt}\n{rag_context}"
        else:
            system_prompt_with_rag = system_prompt

        messages = self._build_messages(system_prompt_with_rag, history, user_message)

        agent = self._agent if enable_tools and self._tools else self._agent_no_tools
        agent_config = {"configurable": {"thread_id": session_id}}

        full_response = ""
        tools_used = []

        try:
            async for event in agent.astream_events(
                {"messages": messages, "context": None, "tools_used": []},
                config=agent_config,
                version="v2"
            ):
                if event["event"] == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    if hasattr(chunk, "content") and chunk.content:
                        full_response += chunk.content
                        yield {"type": "token", "content": chunk.content}

                elif event["event"] == "on_tool_start":
                    tool_name = event.get("name", "unknown")
                    tools_used.append(tool_name)
                    yield {"type": "tool_start", "tool": tool_name}

                elif event["event"] == "on_tool_end":
                    yield {"type": "tool_end"}

            # Save to session
            await self.session_client.add_message(session_id, "user", user_message)
            await self.session_client.add_message(session_id, "assistant", full_response)

            yield {
                "type": "done",
                "session_id": session_id,
                "tools_used": tools_used,
                "sources": sources,
                "context_used": bool(rag_context)
            }

        except Exception as e:
            logger.error("streaming_error", error=str(e))
            yield {"type": "error", "error": str(e)}

    async def _get_system_prompt(self, enable_tools: bool, template_id: Optional[str] = None) -> str:
        """Get compiled system prompt."""
        try:
            result = await self.prompt_client.compile(
                template_id=template_id or "default_chatbot",
                context={"enable_tools": enable_tools}
            )
            return result.get("compiled", self._default_system_prompt())
        except Exception as e:
            logger.warning("failed_to_compile_prompt", error=str(e), template_id=template_id)
            return self._default_system_prompt()

    def _default_system_prompt(self) -> str:
        """Default system prompt if prompt builder is unavailable."""
        return """You are a helpful AI assistant. Be concise and accurate in your responses.
If you don't know something, say so. Use tools when available to provide better answers."""

    def _build_messages(
        self,
        system_prompt: str,
        history: List[Dict[str, Any]],
        user_message: str,
    ) -> List:
        """Build message list for the agent."""
        messages = [SystemMessage(content=system_prompt)]

        # Add history
        for msg in history:
            if msg["role"] == "user":
                messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                messages.append(AIMessage(content=msg["content"]))

        # Add current message
        messages.append(HumanMessage(content=user_message))

        return messages

    def _check_mcp_tools_available(self) -> bool:
        """Check if MCP tools are available."""
        return bool(self._tools)

    def _extract_tool_calls(self, agent_result: Dict[str, Any]) -> List[ToolCall]:
        """
        Extract detailed tool call information from agent result.

        This method correlates AIMessage.tool_calls with ToolMessage responses
        to build complete ToolCall objects with results.

        Args:
            agent_result: Result from agent execution

        Returns:
            List of ToolCall objects with details
        """
        tools_used = []
        messages = agent_result.get("messages", [])

        # Build a map of tool_call_id -> ToolMessage content
        tool_results_map: Dict[str, str] = {}
        for message in messages:
            if isinstance(message, ToolMessage):
                tool_call_id = getattr(message, "tool_call_id", None)
                if tool_call_id:
                    tool_results_map[tool_call_id] = message.content
                    logger.debug(
                        "found_tool_message",
                        tool_call_id=tool_call_id,
                        content_preview=str(message.content)[:100]
                    )

        # Extract tool calls from AIMessages and correlate with results
        for message in messages:
            if hasattr(message, "tool_calls") and message.tool_calls:
                for tc in message.tool_calls:
                    tool_name = tc.get("name", "unknown")
                    tool_call_id = tc.get("id")
                    parameters = tc.get("args", {})

                    # Get result from ToolMessage map
                    result = None
                    error = None
                    if tool_call_id and tool_call_id in tool_results_map:
                        result_content = tool_results_map[tool_call_id]
                        # Check if result indicates an error
                        if isinstance(result_content, str) and result_content.startswith("Error:"):
                            error = result_content
                        else:
                            result = result_content

                    tool_call = ToolCall(
                        tool_name=tool_name,
                        parameters=parameters,
                        result=result,
                        error=error,
                        duration_ms=None,  # LangGraph doesn't track this, could add custom tracking
                    )
                    tools_used.append(tool_call)
                    logger.debug(
                        "extracted_tool_call",
                        tool_name=tool_name,
                        has_result=bool(result),
                        has_error=bool(error)
                    )

        # Fallback: if no tool_calls found in messages but tools_used in state
        if not tools_used and "tools_used" in agent_result:
            for tool_name in agent_result["tools_used"]:
                if isinstance(tool_name, str):
                    tools_used.append(ToolCall(
                        tool_name=tool_name,
                        parameters={},
                    ))

        return tools_used

    def _extract_token_usage(self, agent_result: Dict[str, Any]) -> Optional[Dict[str, int]]:
        """
        Extract token usage from agent result.

        Args:
            agent_result: Result from agent execution

        Returns:
            Dict with prompt_tokens, completion_tokens, total_tokens or None
        """
        try:
            # Try to extract from last message metadata
            messages = agent_result.get("messages", [])
            if messages:
                last_message = messages[-1]
                if hasattr(last_message, "response_metadata"):
                    metadata = last_message.response_metadata
                    if "token_usage" in metadata:
                        usage = metadata["token_usage"]
                        return {
                            "prompt_tokens": usage.get("prompt_tokens", 0),
                            "completion_tokens": usage.get("completion_tokens", 0),
                            "total_tokens": usage.get("total_tokens", 0),
                        }
                    # Alternative: usage_metadata field
                    if "usage_metadata" in metadata:
                        usage = metadata["usage_metadata"]
                        return {
                            "prompt_tokens": usage.get("input_tokens", 0),
                            "completion_tokens": usage.get("output_tokens", 0),
                            "total_tokens": usage.get("total_tokens", 0),
                        }
        except Exception as e:
            logger.debug("failed_to_extract_token_usage", error=str(e))

        return None

    async def get_conversation_history(self, session_id: str) -> Dict[str, Any]:
        """Get conversation history for a session."""
        messages = await self.session_client.get_messages(session_id)
        return {
            "session_id": session_id,
            "messages": messages,
            "total": len(messages),
        }

    def _extract_tool_calls_from_text(self, response_text: str) -> List[Dict[str, Any]]:
        """
        Extract tool calls from response text using regex patterns.

        Supports multiple formats:
        1. [TOOL:tool_name(param1=value1, param2=value2)]
        2. SGLang format: <|channel|>commentary to=tool_name <|message|>{json}<|call|>
        3. Alternative SGLang: to=tool_name <|constrain|>json<|message|>{json}<|call|>

        Args:
            response_text: LLM response text

        Returns:
            List of dicts with tool_name and parameters
        """
        tool_calls = []

        # Pattern 1: [TOOL:tool_name(params)]
        for match in re.finditer(TOOL_PATTERN_SIMPLE, response_text):
            tool_name = match.group(1)
            params_str = match.group(2)

            parameters = {}
            if params_str:
                for param in params_str.split(","):
                    if "=" in param:
                        key, value = param.split("=", 1)
                        parameters[key.strip()] = value.strip().strip('"\'')

            tool_calls.append({
                "tool_name": tool_name,
                "parameters": parameters,
                "pattern": "simple"
            })
            logger.info("extracted_tool_call_simple", tool_name=tool_name, parameters=parameters)

        # Pattern 2: SGLang format
        for match in re.finditer(TOOL_PATTERN_SGLANG, response_text, re.DOTALL):
            tool_name = match.group(1)
            json_params = match.group(2)

            # Clean tool name (remove prefixes like "tool.", "browser:", etc.)
            if '.' in tool_name:
                tool_name = tool_name.split('.')[-1]
            if ':' in tool_name:
                tool_name = tool_name.split(':')[-1]

            try:
                parameters = json.loads(json_params)
                tool_calls.append({
                    "tool_name": tool_name,
                    "parameters": parameters,
                    "pattern": "sglang"
                })
                logger.info("extracted_tool_call_sglang", tool_name=tool_name, parameters=parameters)
            except json.JSONDecodeError:
                logger.warning("failed_to_parse_sglang_params", tool_name=tool_name, json_params=json_params)

        # Pattern 3: Alternative SGLang
        for match in re.finditer(TOOL_PATTERN_SGLANG_ALT, response_text, re.DOTALL):
            tool_name = match.group(1)
            json_params = match.group(2)

            # Clean tool name
            if '.' in tool_name:
                tool_name = tool_name.split('.')[-1]
            if ':' in tool_name:
                tool_name = tool_name.split(':')[-1]

            try:
                parameters = json.loads(json_params)
                # Avoid duplicates
                if not any(tc["tool_name"] == tool_name and tc["parameters"] == parameters for tc in tool_calls):
                    tool_calls.append({
                        "tool_name": tool_name,
                        "parameters": parameters,
                        "pattern": "sglang_alt"
                    })
                    logger.info("extracted_tool_call_sglang_alt", tool_name=tool_name, parameters=parameters)
            except json.JSONDecodeError:
                logger.warning("failed_to_parse_sglang_alt_params", tool_name=tool_name, json_params=json_params)

        return tool_calls

    def _contains_tool_call_pattern(self, text: str) -> bool:
        """Check if text contains any tool call pattern."""
        if re.search(TOOL_PATTERN_SIMPLE, text):
            return True
        if re.search(TOOL_PATTERN_SGLANG, text, re.DOTALL):
            return True
        if re.search(TOOL_PATTERN_SGLANG_ALT, text, re.DOTALL):
            return True
        return False

    async def _execute_tool_via_mcp(
        self, tool_name: str, parameters: Dict[str, Any]
    ) -> ToolCall:
        """
        Execute a tool via MCP server.

        Args:
            tool_name: Tool name
            parameters: Tool parameters

        Returns:
            ToolCall with result/error
        """
        start_time = time.time()

        try:
            result = await self.mcp_client.execute_tool(
                tool_name=tool_name,
                parameters=parameters,
                timeout_seconds=30
            )

            duration_ms = (time.time() - start_time) * 1000

            if result.get("success"):
                logger.info(
                    "tool_executed_successfully",
                    tool_name=tool_name,
                    duration_ms=round(duration_ms, 2)
                )
                return ToolCall(
                    tool_name=tool_name,
                    parameters=parameters,
                    result=result.get("result"),
                    error=None,
                    duration_ms=duration_ms
                )
            else:
                error_msg = result.get("error", "Unknown error")
                logger.error(
                    "tool_execution_failed",
                    tool_name=tool_name,
                    error=error_msg
                )
                return ToolCall(
                    tool_name=tool_name,
                    parameters=parameters,
                    result=None,
                    error=error_msg,
                    duration_ms=duration_ms
                )

        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            error_msg = str(e)
            logger.error(
                "tool_execution_exception",
                tool_name=tool_name,
                error=error_msg
            )
            return ToolCall(
                tool_name=tool_name,
                parameters=parameters,
                result=None,
                error=error_msg,
                duration_ms=duration_ms
            )

    async def _handle_regex_tool_calls(
        self,
        response_text: str,
        messages: List,
        rag_context: Optional[str],
        agent,
        agent_config: Dict[str, Any],
        max_iterations: int = 5
    ) -> Tuple[str, List[ToolCall]]:
        """
        Handle tool calls detected via regex patterns.

        This is a fallback mechanism for models that don't support
        native function calling but output tool calls in text format.

        Args:
            response_text: Initial LLM response with tool call patterns
            messages: Original messages list
            rag_context: RAG context if any
            agent: LangGraph agent
            agent_config: Agent configuration
            max_iterations: Maximum tool call iterations

        Returns:
            Tuple of (final_response, tools_used)
        """
        tools_used = []
        current_response = response_text
        iteration = 0

        while iteration < max_iterations:
            # Extract tool calls from current response
            tool_calls = self._extract_tool_calls_from_text(current_response)

            if not tool_calls:
                # No more tool calls, return cleaned response
                break

            logger.info(
                "regex_tool_calls_detected",
                iteration=iteration,
                tool_calls_count=len(tool_calls)
            )

            # Execute each tool
            tool_results = []
            for tc in tool_calls:
                tool_result = await self._execute_tool_via_mcp(
                    tool_name=tc["tool_name"],
                    parameters=tc["parameters"]
                )
                tools_used.append(tool_result)
                tool_results.append(tool_result)

            # Build tool results text for regeneration
            results_text = "\n\nTool Execution Results:\n"
            for tr in tool_results:
                if tr.error:
                    results_text += f"- {tr.tool_name}: ERROR - {tr.error}\n"
                else:
                    results_text += f"- {tr.tool_name}: {tr.result}\n"

            results_text += "\nPlease provide a natural response to the user based on these tool results. Do NOT use tool call syntax in your response."

            # Add tool results as a new message and regenerate
            tool_results_message = HumanMessage(content=results_text)
            new_messages = list(messages) + [tool_results_message]

            # Regenerate response
            result = await agent.ainvoke(
                {"messages": new_messages, "context": rag_context, "tools_used": [t.tool_name for t in tools_used]},
                config=agent_config
            )

            last_message = result["messages"][-1]
            current_response = last_message.content

            iteration += 1

        # Clean any remaining tool patterns from response
        final_response = self._clean_tool_patterns(current_response)

        return final_response, tools_used

    def _clean_tool_patterns(self, text: str) -> str:
        """Remove tool call patterns from response text."""
        # Remove [TOOL:...] patterns
        text = re.sub(TOOL_PATTERN_SIMPLE, '', text)
        # Remove SGLang patterns - need to remove the entire block
        text = re.sub(r'<\|start\|>.*?<\|call\|>', '', text, flags=re.DOTALL)
        text = re.sub(TOOL_PATTERN_SGLANG, '', text, flags=re.DOTALL)
        text = re.sub(TOOL_PATTERN_SGLANG_ALT, '', text, flags=re.DOTALL)
        # Clean up extra whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()
