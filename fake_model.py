# fake_model.py
# Author: Hoang Phuc Vu
# A scripted "model" for pytest (Module 12): no Ollama, no randomness.
#
# A real model gives a different answer every run, which makes tests flaky.
# FakeModel simply hands back the decisions we wrote in advance, one per call,
# so a test can say "first ask for predict_match, then reply with this text"
# and check exactly what the chatbot and the toolbox did.


class FakeModel:
    """Returns pre-scripted decisions, one per call to decide()."""

    def __init__(self, turns):
        """Store the scripted decisions, e.g. [{"tool": ..., "arguments": ...}, {"text": ...}]."""
        self.turns = list(turns)
        self.calls = 0  # tests check this to prove the model was (or wasn't) asked
        self.seen = []  # a copy of the history at each call, for inspection

    def decide(self, instructions, history, tools):
        """Return the next scripted decision (same signature as the real models)."""
        self.seen.append(list(history))
        if self.calls >= len(self.turns):
            return {"text": "No further scripted reply."}
        turn = self.turns[self.calls]
        self.calls += 1
        return turn
