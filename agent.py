# agent.py
# Author: Hoang Phuc Vu
# The SAMANTHAA chatbot (the Module 12 SupportChatbot, copied into the capstone).
#
# Design in one sentence: the RULES run first, then the MODEL decides, and the
# TOOLBOX checks every tool request. The chatbot is built by composition: it
# does not know how the model or the tools work inside, it just holds them as
# parts. That is why tests can swap in a FakeModel without changing this file.

from settings import (
    HANDOFF_REPLY,
    HANDOFF_WORDS,
    MAX_TOOL_ROUNDS,
    MODEL_DOWN_REPLY,
    TOO_MANY_ROUNDS_REPLY,
)


class SupportChatbot:
    """A chatbot whose model chooses tools and whose toolbox checks them."""

    def __init__(self, name, instructions, tools, model):
        """Set up one chatbot with its own name, instructions, tools, model and history.

        name:         shown to the user (e.g. "SAMANTHAA")
        instructions: the system prompt from settings.py
        tools:        a SamanthaaTools object (tool_list() and run())
        model:        any object with decide(instructions, history, tools)
        """
        self.name = name
        self.instructions = instructions
        self.tools = tools
        self.model = model
        self.history = []  # every user, assistant and tool message, in order

    def respond(self, user_message):
        """Record the user's message, choose a reply, record it, and return it."""
        self.history.append({"role": "user", "content": user_message})
        reply = self.choose_reply(user_message)
        self.history.append({"role": "assistant", "content": reply})
        return reply

    def choose_reply(self, user_message):
        """Rules first: betting questions go to a human before the model sees them."""
        if self.needs_human(user_message):
            return HANDOFF_REPLY
        return self.model_reply()

    def needs_human(self, text):
        """Return True if the message contains a handoff word as a WHOLE word.

        Whole words matter: "bet" must trigger, but "between" and "Alphabet" must not.
        """
        cleaned = (
            " "
            + " ".join(word.strip("?.!,;:'\"()") for word in text.lower().split())
            + " "
        )
        for word in HANDOFF_WORDS:
            if " " + word + " " in cleaned:
                return True
        return False

    def model_reply(self):
        """Ask the model; run each tool it asks for and ask again, up to a limit.

        The model returns one of three things:
          None                               -> the model is down
          {"text": "..."}                    -> a final answer for the user
          {"tool": name, "arguments": {...}} -> a tool request
        """
        rounds = 0
        while rounds < MAX_TOOL_ROUNDS:
            tool_list = self.tools.tool_list()
            try:
                decision = self.model.decide(self.instructions, self.history, tool_list)
            except Exception:  # noqa: BLE001 - on purpose: any model error
                # A crashing model must never crash the chat; treat it as "down".
                decision = None
            if decision is None:
                return MODEL_DOWN_REPLY
            if "text" in decision:
                return decision["text"]

            name = decision.get("tool", "")
            arguments = decision.get("arguments") or {}
            result = self.tools.run(name, arguments, self.history)  # checked door
            # Save the tool result in history so the model can read it next round.
            self.history.append(
                {
                    "role": "tool",
                    "tool_name": name,
                    "arguments": arguments,
                    "content": result,
                }
            )
            rounds += 1
        return TOO_MANY_ROUNDS_REPLY

    def count_user_messages(self):
        """Return how many messages the user has sent so far."""
        count = 0
        for message in self.history:
            if message["role"] == "user":
                count += 1
        return count
