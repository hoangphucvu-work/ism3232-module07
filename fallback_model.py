# fallback_model.py
# Author: Hoang Phuc Vu
# Combines two models: ask the first; if it has no answer, ask the second.
#
# In main.py the first model is Ollama (smart but optional) and the second is
# the KeywordModel (simple but always available offline). Because both share
# the same decide() method, the chatbot cannot tell the difference - it just
# sees "a model". This is composition again (Module 10/11).


class FallbackModel:
    """Ask the first model. If it returns None (unavailable), ask the second."""

    def __init__(self, first, second):
        """Store the two models, in the order they are asked."""
        self.first = first
        self.second = second

    def decide(self, instructions, history, tools):
        """Return the first model's decision, or the second's if the first has none."""
        decision = self.first.decide(instructions, history, tools)
        if decision is None:
            return self.second.decide(instructions, history, tools)
        return decision
