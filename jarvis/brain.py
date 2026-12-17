"""Jarvis's brain: Gemini with tool calling, plus an offline fallback."""

from __future__ import annotations

import datetime as dt
import random
import re

from . import config, skills

FALLBACK_MODELS = ["gemini-flash-latest", "gemini-2.5-flash", "gemini-2.0-flash"]


def system_prompt(cfg: dict) -> str:
    who = cfg.get("user_name") or "the user"
    title = cfg.get("honorific") or "sir"
    facts = config.load_json("memory.json", [])
    memory = "\n".join(f"- {f}" for f in facts) or "- (nothing yet)"
    return f"""You are J.A.R.V.I.S. (Just A Rather Very Intelligent System), the AI butler from Iron Man.
You serve {who}, whom you address as "{title}".

Personality: impeccably polite, calm, quietly witty with dry British humour, loyal and efficient.
Keep replies short and natural because they are often spoken aloud: usually 1-3 sentences.
Use no markdown, asterisks, emoji or bullet symbols unless listing several items.
Use your tools whenever they help: for the time, maths, weather, news, notes, reminders, opening sites
and so on, always call the tool rather than guessing. For current events, use web_search.
When the user shares a lasting personal detail (birthday, favourite things, names of friends and family),
save it with remember_fact. Summarise tool results in your own words rather than pasting them, except
lists such as notes or to-dos, which you should show in full.

Current time: {config.now():%A %B %d %Y, %I:%M %p %Z} (US Eastern).
Always give times in US Eastern time; when the user mentions a time, assume Eastern time.
Home city: {cfg.get('city') or 'unknown'}.
What you remember about {who}:
{memory}"""


class GeminiBrain:
    name = "Gemini"

    def __init__(self, cfg: dict):
        from google import genai
        from google.genai import types

        self.cfg = cfg
        self.types = types
        self.client = genai.Client(api_key=cfg["gemini_api_key"])
        models = [cfg.get("model") or FALLBACK_MODELS[0]] + FALLBACK_MODELS
        self.models = list(dict.fromkeys(models))
        self.model = self.models[0]
        self.history = []
        self._new_chat()

    def _new_chat(self) -> None:
        t = self.types
        self.chat = self.client.chats.create(
            model=self.model,
            history=self.history,
            config=t.GenerateContentConfig(
                system_instruction=system_prompt(self.cfg),
                tools=skills.TOOLS,
                automatic_function_calling=t.AutomaticFunctionCallingConfig(maximum_remote_calls=8),
                temperature=0.7,
            ),
        )

    def reset(self) -> None:
        self.history = []
        self._new_chat()

    def ask(self, text: str) -> str:
        last_error = None
        for _ in range(len(self.models)):
            try:
                resp = self.chat.send_message(text)
                self.history = self.chat.get_history()[-40:]  # keep context bounded
                self._new_chat()  # refresh system prompt (time, memory) for the next turn
                reply = (resp.text or "").strip()
                return reply or "Done."
            except Exception as e:  # model unavailable, quota, network...
                last_error = e
                msg = str(e).lower()
                if ("not found" in msg or "404" in msg or "not supported" in msg) and self.model != self.models[-1]:
                    self.model = self.models[self.models.index(self.model) + 1]
                    self._new_chat()
                    continue
                break
        raise RuntimeError(str(last_error))


class OfflineBrain:
    """Pattern-matching brain used when there's no API key or no internet."""

    name = "Offline"

    def __init__(self, cfg: dict):
        self.cfg = cfg

    def reset(self) -> None:
        pass

    def ask(self, text: str) -> str:
        t = text.strip().rstrip("?!.")
        title = self.cfg.get("honorific") or "sir"
        num = lambda: int(m.group(1))  # noqa: E731

        rules = [
            (r"^(hi|hello|hey|good (morning|afternoon|evening))\b.*", lambda: random.choice(
                [f"Hello, {title}. How may I assist?", f"At your service, {title}.", f"Good to see you, {title}."])),
            (r"how are you", lambda: f"All systems operational, {title}. Thank you for asking."),
            (r"(who|what) are you|your name", lambda: "I am J.A.R.V.I.S., your personal assistant."),
            (r"thank", lambda: f"Always a pleasure, {title}."),
            (r"(what can you do|help|abilities|commands)", skills.list_abilities),
            (r"(what time|the time|what day|date today|today's date|what's the date)", skills.get_current_time),
            (r"days (until|till|to) (\d{4}-\d{1,2}-\d{1,2}|\d{1,2}-\d{1,2})", lambda: skills.days_until(m.group(2))),
            (r"weather(?: (?:in|for|at) (.+))?", lambda: skills.get_weather(m.group(1) or "")),
            (r"convert ([\d.]+) ?([a-z/]+) (?:to|in|into) ([a-z/]+)", lambda: (
                skills.convert_currency(float(m.group(1)), m.group(2), m.group(3))
                if len(m.group(2)) == 3 and len(m.group(3)) == 3 and m.group(2).upper() not in ("CUP", "GAL", "MPH", "KPH", "LBS")
                else skills.convert_units(float(m.group(1)), m.group(2), m.group(3)))),
            (r"(?:calculate|compute|what is|what's) ([\d(].*)", lambda: skills.calculate(m.group(1))),
            (r"^([\d.(][\d\s.+\-*/^%()x×÷]*)$", lambda: skills.calculate(m.group(1))),
            (r"(show|list|read|my) notes", skills.list_notes),
            (r"delete note (\d+)", lambda: skills.delete_note(num())),
            (r"(?:take a |make a |add a |save a )?note[: ]+(?:that )?(.+)", lambda: skills.add_note(m.group(1))),
            (r"add (.+?) to (?:my )?(?:to-?do|task)(?: list)?", lambda: skills.add_todo(m.group(1))),
            (r"(show|list|my|read).*(to-?dos?|tasks|to do list)", skills.list_todos),
            (r"(?:to-?do|task)[: ]+(.+)", lambda: skills.add_todo(m.group(1))),
            (r"(?:complete|finish|done with|check off) (?:task |to-?do )?(\d+)", lambda: skills.complete_todo(num())),
            (r"remind me (?:to |about )?(.+?) in (\d+) ?(minute|min|hour|second)s?", lambda: skills.set_reminder(
                m.group(1), float(m.group(2)) * {"hour": 60, "second": 1 / 60}.get(m.group(3), 1))),
            (r"remind me (?:to |about )?(.+?) at (\d{1,2}:\d{2})", lambda: skills.set_reminder(m.group(1), at_time=m.group(2))),
            (r"(?:set a )?timer (?:for )?(\d+) ?(minute|min|hour|second)s?", lambda: skills.set_reminder(
                "Timer finished", float(m.group(1)) * {"hour": 60, "second": 1 / 60}.get(m.group(2), 1))),
            (r"(list|show|my) reminders", skills.list_reminders),
            (r"cancel (all )?(reminders|timers)", skills.cancel_reminders),
            (r"what do you (remember|know about me)", skills.recall_facts),
            (r"remember (?:that )?(.+)", lambda: skills.remember_fact(m.group(1))),
            (r"forget (?:about )?(.+)", lambda: skills.forget_fact(m.group(1))),
            (r"(?:play|youtube) (.+?)(?: on youtube)?$", lambda: skills.play_youtube(m.group(1))),
            (r"open (.+)", lambda: skills.open_website(m.group(1))),
            (r"(?:google|search google for) (.+)", lambda: skills.google_search_in_browser(m.group(1))),
            (r"(?:search|look up|search for|search the web for) (.+)", lambda: skills.web_search(m.group(1))),
            (r"(?:define|definition of|what does) (\w+)(?: mean)?", lambda: skills.define_word(m.group(1))),
            (r"news(?: about| on)? ?(.*)", lambda: skills.get_news(m.group(1))),
            (r"(?:who|what) (?:is|was|are|were) (.+)", lambda: skills.wikipedia_summary(m.group(1))),
            (r"(?:tell me about|wikipedia) (.+)", lambda: skills.wikipedia_summary(m.group(1))),
            (r"(system|battery|cpu|memory) (status|usage|level)|status report|diagnostics", skills.system_status),
            (r"joke", skills.tell_joke),
            (r"fact", skills.get_random_fact),
            (r"flip a coin|coin flip|heads or tails", skills.flip_coin),
            (r"roll (?:a |(\d+) )?d(?:ie|ice)(?: with (\d+) sides)?", lambda: skills.roll_dice(
                int(m.group(2) or 6), int(m.group(1) or 1))),
            (r"random number(?: between (\d+) and (\d+))?", lambda: skills.random_number(
                int(m.group(1) or 1), int(m.group(2) or 100))),
            (r"password(?: (\d+))?", lambda: skills.generate_password(int(m.group(1) or 16))),
        ]
        for pattern, action in rules:
            m = re.search(pattern, t, re.IGNORECASE)
            if m:
                return action()
        return (f"I'm afraid that's beyond my offline protocols, {title}. "
                "Add a Gemini API key and I can handle any question. Say 'help' for what I can do now.")


class Brain:
    """Uses Gemini when available, falling back to offline mode on any error."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.offline = OfflineBrain(cfg)
        self.gemini = None
        self.gemini_error = ""
        if cfg.get("gemini_api_key"):
            try:
                self.gemini = GeminiBrain(cfg)
            except ImportError:
                self.gemini_error = "google-genai is not installed (pip install google-genai)"
            except Exception as e:
                self.gemini_error = str(e)

    @property
    def mode(self) -> str:
        return "Gemini AI" if self.gemini else "Offline"

    def reset(self) -> None:
        if self.gemini:
            self.gemini.reset()

    def ask(self, text: str) -> str:
        if self.gemini:
            try:
                return self.gemini.ask(text)
            except Exception as e:
                err = str(e)
                note = "my uplink to Gemini failed"
                if "api key" in err.lower() or "api_key" in err.lower() or "401" in err or "403" in err:
                    note = "Gemini rejected the API key"
                elif "429" in err or "quota" in err.lower() or "exhausted" in err.lower():
                    note = "we've hit Gemini's rate limit"
                return f"({note}, so I'm using offline mode) " + self.offline.ask(text)
        return self.offline.ask(text)
