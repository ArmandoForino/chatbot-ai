"""Rick and Morty API Handler with LangChain @tool."""

import httpx
from typing import List, Dict, Any
import structlog

from tools.base import BaseHandler, with_circuit_breaker

logger = structlog.get_logger()

BASE_URL = "https://rickandmortyapi.com/api"
# Configurable timeout for external API calls
REQUEST_TIMEOUT = 10.0


class RickAndMortyHandler(BaseHandler):
    """Handler for Rick and Morty API with robust error handling."""

    def __init__(self):
        """Initialize handler with shared HTTP client."""
        super().__init__()
        self._client: httpx.AsyncClient | None = None

    async def get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client with proper timeout configuration."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=REQUEST_TIMEOUT,
                follow_redirects=True,
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return self._client

    async def close(self):
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Return tool definitions for registration."""
        return [
            {
                "name": "get_character",
                "description": "Get information about a Rick and Morty character by ID",
                "handler": "rickandmorty",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "character_id": {
                            "type": "integer",
                            "description": "The ID of the character"
                        }
                    },
                    "required": ["character_id"]
                }
            },
            {
                "name": "search_characters",
                "description": "Search for Rick and Morty characters by name",
                "handler": "rickandmorty",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Name to search for"
                        }
                    },
                    "required": ["name"]
                }
            },
            {
                "name": "get_episode",
                "description": "Get information about a Rick and Morty episode by ID",
                "handler": "rickandmorty",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "episode_id": {
                            "type": "integer",
                            "description": "The ID of the episode"
                        }
                    },
                    "required": ["episode_id"]
                }
            },
            {
                "name": "get_location",
                "description": "Get information about a Rick and Morty location by ID",
                "handler": "rickandmorty",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "location_id": {
                            "type": "integer",
                            "description": "The ID of the location"
                        }
                    },
                    "required": ["location_id"]
                }
            },
        ]

    @with_circuit_breaker
    async def execute_tool(self, tool_name: str, parameters: Dict[str, Any]) -> str:
        """Execute a Rick and Morty API tool with proper error handling."""
        client = await self.get_client()

        # Handle case where parameters might be wrapped in 'kwargs'
        # This can happen if LangChain passes arguments incorrectly
        if "kwargs" in parameters and isinstance(parameters["kwargs"], dict):
            logger.warning(
                "parameters_wrapped_in_kwargs",
                tool_name=tool_name,
                original_params=parameters
            )
            parameters = parameters["kwargs"]

        logger.info("execute_tool_called", tool_name=tool_name, parameters=parameters)

        try:
            if tool_name == "get_character":
                character_id = parameters.get("character_id") or parameters.get("id")
                if character_id is None:
                    raise ValueError("character_id is required")
                return await self._get_character(client, int(character_id))
            elif tool_name == "search_characters":
                name = parameters.get("name")
                if not name:
                    raise ValueError("name is required for search_characters")
                return await self._search_characters(client, name)
            elif tool_name == "get_episode":
                episode_id = parameters.get("episode_id") or parameters.get("id")
                if episode_id is None:
                    raise ValueError("episode_id is required")
                return await self._get_episode(client, int(episode_id))
            elif tool_name == "get_location":
                location_id = parameters.get("location_id") or parameters.get("id")
                if location_id is None:
                    raise ValueError("location_id is required")
                return await self._get_location(client, int(location_id))
            else:
                raise ValueError(f"Unknown tool: {tool_name}")
        except httpx.TimeoutException as e:
            logger.error("rickandmorty_api_timeout", tool=tool_name, error=str(e))
            raise TimeoutError(f"Rick and Morty API timeout: {str(e)}")
        except httpx.HTTPStatusError as e:
            logger.error("rickandmorty_api_error", tool=tool_name, status=e.response.status_code)
            raise ValueError(f"Rick and Morty API error: {e.response.status_code}")
        except Exception as e:
            logger.error("rickandmorty_execution_error", tool=tool_name, error=str(e))
            raise

    async def _get_character(self, client: httpx.AsyncClient, character_id: int) -> str:
        """Get character by ID."""
        response = await client.get(f"{BASE_URL}/character/{character_id}")

        if response.status_code == 404:
            return f"Character with ID {character_id} not found."

        response.raise_for_status()
        data = response.json()

        return f"""
Character: {data['name']}
Status: {data['status']}
Species: {data['species']}
Gender: {data['gender']}
Origin: {data['origin']['name']}
Location: {data['location']['name']}
Episodes: {len(data['episode'])} appearances
"""

    async def _search_characters(self, client: httpx.AsyncClient, name: str) -> str:
        """Search characters by name."""
        response = await client.get(f"{BASE_URL}/character", params={"name": name})

        if response.status_code == 404:
            return f"No characters found matching '{name}'"

        response.raise_for_status()
        data = response.json()

        results = []
        for char in data["results"][:5]:
            results.append(f"- {char['name']} (ID: {char['id']}, {char['status']} {char['species']})")

        total = data["info"]["count"]
        shown = min(5, len(data["results"]))

        return f"Found {total} characters matching '{name}' (showing {shown}):\n" + "\n".join(results)

    async def _get_episode(self, client: httpx.AsyncClient, episode_id: int) -> str:
        """Get episode by ID."""
        response = await client.get(f"{BASE_URL}/episode/{episode_id}")

        if response.status_code == 404:
            return f"Episode with ID {episode_id} not found."

        response.raise_for_status()
        data = response.json()

        return f"""
Episode: {data['name']}
Code: {data['episode']}
Air Date: {data['air_date']}
Characters: {len(data['characters'])} featured
"""

    async def _get_location(self, client: httpx.AsyncClient, location_id: int) -> str:
        """Get location by ID."""
        response = await client.get(f"{BASE_URL}/location/{location_id}")

        if response.status_code == 404:
            return f"Location with ID {location_id} not found."

        response.raise_for_status()
        data = response.json()

        return f"""
Location: {data['name']}
Type: {data['type']}
Dimension: {data['dimension']}
Residents: {len(data['residents'])}
"""
