"""
Tool definitions for the news retrieval agent.

This module defines the abstract Tool base class and concrete tool implementations.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any
from pydantic import BaseModel


class ToolResult(BaseModel):
    """
    Three-layer tool result structure:
    - raw: Original, structured, full data
    - llm_input: Compressed natural language summary for LLM
    - ui_payload: Dedicated data structure for frontend display
    """

    raw: Dict[str, Any]
    llm_input: str
    ui_payload: Dict[str, Any]


class Tool(ABC):
    """
    Abstract base class for all tools.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool name"""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Tool description for LLM"""
        pass

    @property
    @abstractmethod
    def parameters(self) -> Dict[str, Any]:
        """JSON Schema style parameter specification"""
        pass

    @abstractmethod
    def execute(self, **kwargs) -> ToolResult:
        """Execute the tool and return ToolResult"""
        pass


class NewsSearchTool(Tool):
    """
    Tool for searching financial news by keywords, date, and factors.
    """

    @property
    def name(self) -> str:
        return "search_news"

    @property
    def description(self) -> str:
        return "Search financial news by keywords, date, and factors. Use this tool when users ask about news, facts, lists, or recent events."

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "Search keyword or phrase",
                },
                "date": {
                    "type": ["string", "null"],
                    "description": "Date in YYYY-MM-DD format or 'yesterday'. If null, search all dates.",
                },
                "factors": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "List of factor codes to filter by. If null, no factor filtering.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results to return",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 10,
                },
            },
            "required": ["keyword"],
        }

    def execute(self, **kwargs) -> ToolResult:
        """
        Execute news search. This is a placeholder - actual implementation
        will be in tool_executors.py to reuse existing API logic.
        """
        # This will be overridden by the executor
        raise NotImplementedError("Use NewsSearchExecutor instead")
