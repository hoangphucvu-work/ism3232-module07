# ollama_model.py
# Author: Hoang Phuc Vu
# A real AI model running locally through Ollama (Module 11 + 12).
#
# Ollama is OPTIONAL for this project. If the `ollama` Python package is not
# installed, or the Ollama app is not running, decide() returns None and the
# FallbackModel quietly switches to the offline KeywordModel. Tests never use
# this class with a real server, so pytest passes on any laptop.

try:
    from ollama import chat  # the official Ollama Python client
except ImportError:  # package not installed -> run without Ollama
    chat = None

# Only the most recent messages are sent, so a long chat does not overflow
# the small local model's memory (its "context window").
MAX_MESSAGES = 20


class OllamaModel:
    """Sends the conversation and the tool list to a local Ollama model."""

    def __init__(self, model_name):
        """Remember which local model to ask (e.g. 'granite4.1:3b')."""
        self.model_name = model_name

    def is_available(self):
        """Return True if the ollama package is installed (the server may still be off)."""
        return chat is not None

    def decide(self, instructions, history, tools):
        """Return {"text": ...}, {"tool": ..., "arguments": ...}, or None if unavailable."""
        if chat is None:
            return None
        messages = [{"role": "system", "content": instructions}]
        for message in history[-MAX_MESSAGES:]:
            if message["role"] == "tool":
                messages = messages + self.tool_messages(message)
            else:
                messages.append(
                    {"role": message["role"], "content": message["content"]}
                )
        try:
            # Passing Python functions as tools: Ollama reads their names and
            # "Args:" docstrings to tell the model what each tool does.
            response = chat(model=self.model_name, messages=messages, tools=tools)
        except Exception:  # noqa: BLE001 - on purpose: any failure = no answer
            # Server not running, model not pulled, network hiccup... any failure
            # means "no answer", so the fallback model can take over.
            return None
        if response.message.tool_calls:
            call = response.message.tool_calls[0]  # handle one tool per round
            return {
                "tool": call.function.name,
                "arguments": dict(call.function.arguments or {}),
            }
        return {"text": response.message.content or ""}

    def tool_messages(self, message):
        """Turn one saved tool entry into the two messages Ollama expects.

        Ollama needs to see (1) the assistant asking for the tool and then
        (2) the tool's answer, in that order.
        """
        name = message["tool_name"]
        request = {"function": {"name": name, "arguments": message["arguments"]}}
        return [
            {"role": "assistant", "content": "", "tool_calls": [request]},
            {"role": "tool", "tool_name": name, "content": message["content"]},
        ]
