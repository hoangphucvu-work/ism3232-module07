# fake_model.py
# Author: Vu Hoang Phuc
# Scripted model for automated pytest tests (no Ollama required).


class FakeModel:
    """Returns a pre-scripted list of model decisions one turn at a time."""

    def __init__(self, turns):
        """Store scripted turn dicts for deterministic testing."""
        self.turns = list(turns)
        self.calls = 0

    def decide(self, messages, tool_list):
        """Return the next scripted decision dict."""
        if self.calls >= len(self.turns):
            return {"type": "reply", "text": "No further scripted reply."}
        turn = self.turns[self.calls]
        self.calls += 1
        return turn
