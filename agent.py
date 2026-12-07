# agent.py
# Author: Hoang Phuc Vu
# The SAMANTHAA chatbot (the Module 12 SupportChatbot, copied into the capstone).
#
# Design in one sentence: the RULES run first, then the MODEL decides, and the
# TOOLBOX checks every tool request. The chatbot is built by composition: it
# does not know how the model or the tools work inside, it just holds them as
# parts. That is why tests can swap in a FakeModel without changing this file.

import re

from settings import (
    CLAIM_WARNING,
    HANDOFF_NUMBER,
    HANDOFF_REPLY,
    HANDOFF_WORDS,
    MAX_TOOL_ROUNDS,
    MODEL_DOWN_REPLY,
    TOO_MANY_ROUNDS_REPLY,
    UNVERIFIED_REPLY,
)

CLAIM_RETRIES = 2  # how many times the model may try again before the safe reply
NUMBER = re.compile(r"\d+(?:\.\d+)?")


class SupportChatbot:
    """A chatbot whose model chooses tools and whose toolbox checks them."""

    def __init__(self, name, instructions, tools, model, rules=None):
        """Set up one chatbot with its own name, instructions, tools, model and history.

        name:         shown to the user (e.g. "SAMANTHAA")
        instructions: the system prompt from settings.py
        tools:        a SamanthaaTools object (tool_list() and run())
        model:        any object with decide(instructions, history, tools)
        rules:        optional rule-based model (KeywordModel). When it clearly
                      understands a question, its tool runs and the checked
                      tool result is the answer, word for word, so a small model
                      cannot pick the wrong tool or misquote the numbers.
                      Questions the rules do not understand go to the model.
        """
        self.name = name
        self.instructions = instructions
        self.tools = tools
        self.model = model
        self.rules = rules
        self.history = []  # every user, assistant and tool message, in order

    def respond(self, user_message):
        """Record the user's message, choose a reply, record it, and return it."""
        self.history.append({"role": "user", "content": user_message})
        reply = self.choose_reply(user_message)
        self.history.append({"role": "assistant", "content": reply})
        return reply

    def choose_reply(self, user_message):
        """Rules first: betting questions go to a human before the model sees them."""
        word = self.handoff_word(user_message)
        if word:
            return self.hand_off(HANDOFF_REPLY, "handoff_word", word)
        return self.model_reply()

    def needs_human(self, text):
        """Return True if the message contains a handoff word as a WHOLE word."""
        return self.handoff_word(text) != ""

    def handoff_word(self, text):
        """Return the first handoff word in the message (as a WHOLE word), or "".

        Whole words matter: "bet" must trigger, but "between" and "Alphabet" must not.
        """
        cleaned = (
            " "
            + " ".join(word.strip("?.!,;:'\"()") for word in text.lower().split())
            + " "
        )
        for word in HANDOFF_WORDS:
            if " " + word + " " in cleaned:
                return word
        return ""

    def hand_off(self, reply, reason, word=""):
        """Save the customer's question for staff and add its number to the reply.

        This is what makes "I'm passing you to a human agent" true: the
        question appears in the Staff tab, and the customer can read the staff
        reply later with "check handoff N". If the toolbox cannot save it
        (e.g. a test toolbox with no database), the plain reply is returned.
        """
        try:
            number = self.tools.file_handoff(self.last_user_message(), reason, word)
        except Exception:  # noqa: BLE001 - a handoff reply must always be shown
            return reply
        return reply + HANDOFF_NUMBER.format(number=number)

    def last_user_message(self):
        """Return the most recent thing the user typed ('' if nothing yet)."""
        for message in reversed(self.history):
            if message["role"] == "user":
                return message["content"]
        return ""

    def model_reply(self):
        """Ask the model; run each tool it asks for and ask again, up to a limit.

        The model returns one of three things:
          None                               -> the model is down
          {"text": "..."}                    -> a final answer for the user
          {"tool": name, "arguments": {...}} -> a tool request
        """
        plan = self.planned_tool()  # the rules' tool for this question, or None
        if plan and "text" in plan:
            return plan["text"]
        if plan:
            return self.record_tool(plan["tool"], plan["arguments"])

        rounds = 0
        instructions = self.instructions
        retries = 0
        while rounds < MAX_TOOL_ROUNDS:
            tool_list = self.tools.tool_list()
            try:
                decision = self.model.decide(instructions, self.history, tool_list)
            except Exception:  # noqa: BLE001 - on purpose: any model error
                # A crashing model must never crash the chat; treat it as "down".
                decision = None
            if decision is None:
                return MODEL_DOWN_REPLY
            if "text" in decision:
                claims = self.echoed_claims(decision["text"])
                if not claims:
                    return decision["text"]
                if retries >= CLAIM_RETRIES:
                    return UNVERIFIED_REPLY  # never show a customer's claim as fact
                # Ask again, warning the model not to trust the customer.
                retries += 1
                instructions = self.instructions + CLAIM_WARNING.format(
                    numbers=", ".join(claims)
                )
                rounds += 1
                continue

            name = decision.get("tool", "")
            arguments = decision.get("arguments") or {}
            # The toolbox may correct an obvious wrong tool choice.
            name, arguments = self.tools.route(name, arguments, self.history)
            self.record_tool(name, arguments)
            rounds += 1
        return self.hand_off(TOO_MANY_ROUNDS_REPLY, "too_many_rounds")

    def planned_tool(self):
        """Ask the rules what this question needs; None if they are unsure.

        Returns {"tool": ..., "arguments": ...} for a lookup, {"text": ...} for
        a reply the rules are sure of (greetings, help, stats not in the data).
        """
        if self.rules is None:
            return None
        try:
            decision = self.rules.decide(
                self.instructions, self.history, self.tools.tool_list()
            )
        except Exception:  # noqa: BLE001 - the rules are optional help
            return None
        if decision and "tool" in decision:
            return {
                "tool": decision["tool"],
                "arguments": decision.get("arguments") or {},
            }
        if decision and decision.get("certain"):
            return {"text": decision["text"]}
        return None

    def record_tool(self, name, arguments):
        """Run one tool through the checked door, save the result in history,
        and return it.

        The history records the tool that really ran, so the model can read the
        result next round and the evaluation sees the truth.
        """
        result = self.tools.run(name, arguments, self.history)  # checked door
        self.history.append(
            {
                "role": "tool",
                "tool_name": name,
                "arguments": arguments,
                "content": result,
            }
        )
        return result

    def echoed_claims(self, text):
        """Return numbers in a reply that came from an earlier customer message
        but from no tool result, tool argument or instruction.

        Example: the customer says "Arsenal finished with 100 points", then asks
        "How many points did Arsenal get?". A reply of "100 points" repeats the
        customer's claim, so 100 is returned. Numbers in the CURRENT question
        are allowed ("Is Arsenal over 70 points?" -> "yes, over 70").
        """
        users = [m for m in self.history if m["role"] == "user"]
        earlier = set()
        for message in users[:-1]:
            earlier.update(NUMBER.findall(message["content"]))
        supported = set(NUMBER.findall(self.instructions))
        for message in self.history:
            if message["role"] == "tool":
                supported.update(NUMBER.findall(message["content"]))
                supported.update(NUMBER.findall(str(message.get("arguments", ""))))
        if users:
            supported.update(NUMBER.findall(users[-1]["content"]))
        claims = (set(NUMBER.findall(text)) & earlier) - supported
        return sorted(claims, key=float)

    def count_user_messages(self):
        """Return how many messages the user has sent so far."""
        count = 0
        for message in self.history:
            if message["role"] == "user":
                count += 1
        return count
