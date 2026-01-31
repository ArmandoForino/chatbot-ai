"""Prompt classification logic using LLM."""

from typing import Dict, Any, Optional, List
import structlog
import time
import json
import re

from langchain_core.messages import SystemMessage, HumanMessage

logger = structlog.get_logger()

CLASSIFIER_SYSTEM_PROMPT = """Sei un assistente specializzato nel riformulare le domande degli utenti per ottimizzarle per la ricerca semantica in un sistema RAG (Retrieval-Augmented Generation).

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
    "query_type": "informative|procedural|comparative|definitional|troubleshooting|conversational|unknown",
    "confidence": 0.95
}

NON aggiungere altro testo prima o dopo il JSON."""


class PromptClassifier:
    """Classifies and reformulates prompts for RAG using LLM."""

    def __init__(self, model_config_client, llm_factory):
        """
        Initialize classifier.

        Args:
            model_config_client: Client for model-config service
            llm_factory: Factory for creating LLM instances
        """
        self.model_config_client = model_config_client
        self.llm_factory = llm_factory
        self._default_model_config: Optional[Dict[str, Any]] = None

    async def initialize(self, default_model_name: str):
        """Load default model configuration."""
        try:
            self._default_model_config = await self.model_config_client.get_model_config(
                default_model_name
            )
            if self._default_model_config:
                logger.info(
                    "classifier_model_loaded",
                    name=default_model_name,
                    provider=self._default_model_config.get("provider_type")
                )
            else:
                logger.warning(
                    "default_classifier_model_not_found",
                    name=default_model_name
                )
        except Exception as e:
            logger.error("failed_to_load_classifier_model", error=str(e))

    async def classify(
        self,
        prompt: str,
        model_name: Optional[str] = None,
        include_classification: bool = True,
        language: str = "it",
        context: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 256,
    ) -> Dict[str, Any]:
        """
        Classify and reformulate a prompt.

        Args:
            prompt: Original user prompt
            model_name: Optional model config name to use
            include_classification: Whether to include query type classification
            language: Prompt language
            context: Additional context
            temperature: LLM temperature
            max_tokens: Max tokens for response

        Returns:
            Classification result dict
        """
        start_time = time.time()

        # Get model config
        if model_name:
            model_config = await self.model_config_client.get_model_config(model_name)
            if not model_config:
                raise ValueError(f"Model configuration '{model_name}' not found")
        elif self._default_model_config:
            model_config = self._default_model_config
            model_name = model_config.get("name")
        else:
            raise ValueError("No model configuration available")

        # Create LLM instance
        llm = self.llm_factory.create_from_config(
            model_config=model_config,
            streaming=False,
            temperature=temperature,
            max_tokens=max_tokens
        )

        # Build messages
        system_content = CLASSIFIER_SYSTEM_PROMPT
        if language != "it":
            system_content += f"\n\nNota: Il prompt e in lingua '{language}'. Mantieni la stessa lingua nell'output."

        messages = [
            SystemMessage(content=system_content),
            HumanMessage(content=f"Prompt da riformulare: {prompt}")
        ]

        if context:
            messages.append(HumanMessage(content=f"Contesto aggiuntivo: {context}"))

        # Call LLM
        try:
            response = await llm.ainvoke(messages)
            response_text = response.content

            # Parse JSON response
            result = self._parse_llm_response(response_text, prompt)

            # Add metadata
            result["original_prompt"] = prompt
            result["model_name"] = model_name
            result["processing_time_ms"] = (time.time() - start_time) * 1000

            if not include_classification:
                result.pop("query_type", None)
                result.pop("confidence", None)

            logger.info(
                "prompt_classified",
                original_length=len(prompt),
                reformulated_length=len(result.get("reformulated_prompt", "")),
                query_type=result.get("query_type"),
                processing_time_ms=round(result["processing_time_ms"], 2)
            )

            return result

        except Exception as e:
            logger.error("classification_failed", error=str(e), prompt_preview=prompt[:100])
            # Fallback: return original prompt
            return {
                "original_prompt": prompt,
                "reformulated_prompt": prompt,
                "keywords": self._extract_keywords_fallback(prompt),
                "query_type": "unknown",
                "confidence": 0.0,
                "model_name": model_name,
                "processing_time_ms": (time.time() - start_time) * 1000,
                "error": str(e)
            }

    def _parse_llm_response(self, response_text: str, original_prompt: str) -> Dict[str, Any]:
        """Parse LLM JSON response."""
        try:
            # Try to extract JSON from response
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

        # Fallback parsing
        logger.warning("failed_to_parse_json_response", response=response_text[:200])
        return {
            "reformulated_prompt": response_text.strip() or original_prompt,
            "keywords": self._extract_keywords_fallback(original_prompt),
            "query_type": "unknown",
            "confidence": 0.0
        }

    def _extract_keywords_fallback(self, text: str) -> List[str]:
        """Extract keywords using simple heuristics (fallback)."""
        stop_words = {
            "il", "lo", "la", "i", "gli", "le", "un", "uno", "una",
            "di", "a", "da", "in", "con", "su", "per", "tra", "fra",
            "e", "o", "ma", "se", "che", "come", "quando", "dove",
            "cosa", "chi", "quale", "quanto", "perche",
            "questo", "quello", "mio", "tuo", "suo",
            "essere", "avere", "fare", "dire", "potere", "dovere", "volere",
            "mi", "ti", "ci", "vi", "si", "lo", "la", "li", "le", "ne",
            "the", "a", "an", "is", "are", "was", "were", "be", "been",
            "being", "have", "has", "had", "do", "does", "did", "will",
            "would", "could", "should", "may", "might", "must", "shall",
            "can", "need", "dare", "ought", "used", "to", "of", "in",
            "for", "on", "with", "at", "by", "from", "as", "into",
            "through", "during", "before", "after", "above", "below",
            "between", "under", "again", "further", "then", "once"
        }

        words = re.findall(r'\b\w+\b', text.lower())
        keywords = [w for w in words if len(w) > 2 and w not in stop_words]
        return list(dict.fromkeys(keywords))[:10]
