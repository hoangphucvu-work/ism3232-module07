# keyword_model.py
# Author: Vu Hoang Phuc
# Offline rule-based model for laptops without Ollama.


class KeywordModel:
    """Simple rule-based fallback model that uses the same decide() interface."""

    def decide(self, messages, tool_list):
        """Pick an EPL tool or friendly reply using simple keyword rules."""
        if messages and messages[-1]["role"] == "tool":
            return {"type": "reply", "text": messages[-1]["content"]}

        last_user = ""
        for msg in reversed(messages):
            if msg["role"] == "user":
                last_user = msg["content"]
                break

        for word in last_user.split():
            cleaned = word.strip("?.!,#").upper()
            if (
                cleaned.startswith("EPL")
                and len(cleaned) == 6
                and cleaned[3:].isdigit()
            ):
                return {
                    "type": "tool",
                    "name": "look_up_match",
                    "arguments": {"match_id": cleaned},
                }

        return {
            "type": "reply",
            "text": (
                "Hey! Give me the exact two English Premier League team names "
                "(or a match ID like EPL100) and I'll break down the Home Win, "
                "Draw, and Away Win probabilities for you."
            ),
        }
