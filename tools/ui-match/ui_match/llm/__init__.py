"""The only part that knows about a language model. See docs/CUSTOM_LLM.md."""
from .base import LLM, LLMError, Message, PromptLLM, Reply, ToolCall, parse_json_call, to_plain_messages
from .copilot import CopilotLLM
from .openai_compatible import OpenAICompatibleLLM

__all__ = ["CopilotLLM", "LLM", "LLMError", "Message", "OpenAICompatibleLLM", "PromptLLM", "Reply", "ToolCall", "parse_json_call", "to_plain_messages"]
