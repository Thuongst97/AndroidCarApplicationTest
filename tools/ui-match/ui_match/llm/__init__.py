"""The only part that knows about a language model. See docs/CUSTOM_LLM.md."""
from .base import LLM, LLMError, Message, PromptLLM, Reply, ToolCall
from .openai_compatible import OpenAICompatibleLLM

__all__ = ["LLM", "LLMError", "Message", "OpenAICompatibleLLM", "PromptLLM", "Reply", "ToolCall"]
