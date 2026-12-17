"""Jarvis's abilities.

Each public function here is a "tool". Gemini reads the type hints and
docstrings to decide when to call them, and the offline brain calls them
directly. Every tool returns a plain string.
"""

from __future__ import annotations

import ast
import datetime as dt
import html
import json
import math
import operator
import os
import platform
import random
import re
import secrets
import shutil
import string
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET

from . import config

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) JarvisAssistant/1.0"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _http_get(url: str, timeout: float = 10) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _http_json(url: str, timeout: float = 10):
    return json.loads(_http_get(url, timeout))


def _offline_msg(what: str, err: Exception) -> str:
    return f"I couldn't reach the {what} service ({type(err).__name__}). Check the internet connection."


# --------------------------------------------------------------------------
# Time & date
# --------------------------------------------------------------------------

def get_current_time() -> str:
    """Get the current local date and time."""
    now = config.now()
    return now.strftime("It is %I:%M %p %Z on %A, %B %d, %Y.").replace(" 0", " ")


def days_until(date: str) -> str:
    """Count the days from today until a date.

    Args:
        date: Target date in YYYY-MM-DD format, or "MM-DD" for the next occurrence (e.g. a birthday).
    """
    today = config.today()
    try:
        if re.fullmatch(r"\d{1,2}-\d{1,2}", date.strip()):
            m, d = map(int, date.split("-"))
            target = dt.date(today.year, m, d)
            if target < today:
                target = dt.date(today.year + 1, m, d)
        else:
            target = dt.date.fromisoformat(date.strip())
    except ValueError:
        return "Please give the date as YYYY-MM-DD or MM-DD."
    delta = (target - today).days
    if delta == 0:
        return f"{target:%B %d, %Y} is today."
    if delta < 0:
        return f"{target:%B %d, %Y} was {-delta} days ago."
    return f"There are {delta} days until {target:%A, %B %d, %Y}."


# --------------------------------------------------------------------------
# Math
# --------------------------------------------------------------------------

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_MATH_NAMES = {name: getattr(math, name) for name in (
    "sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "log", "log10", "log2",
    "exp", "floor", "ceil", "factorial", "radians", "degrees", "pi", "e", "tau",
)}
_MATH_NAMES.update(abs=abs, round=round, min=min, max=max)


def _safe_eval(node):
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _safe_eval(node.left), _safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("exponent too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _MATH_NAMES:
        return _MATH_NAMES[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _MATH_NAMES:
        args = [_safe_eval(a) for a in node.args]
        if node.func.id == "factorial" and args and args[0] > 500:
            raise ValueError("number too large")
        return _MATH_NAMES[node.func.id](*args)
    raise ValueError("unsupported expression")


def calculate(expression: str) -> str:
    """Evaluate a math expression exactly, e.g. "sqrt(144) + 2^10" or "15% of 80".

    Args:
        expression: The math expression. Supports + - * / ^ %, parentheses, sqrt, sin, cos, tan, log, pi, e, factorial.
    """
    expr = expression.lower().strip().rstrip("?=")
    expr = re.sub(r"^(what is|what's|calculate|compute)\s+", "", expr)
    expr = re.sub(r"([\d.]+)\s*% of\s*([\d.]+)", r"(\1/100*\2)", expr)
    for word, sym in (("plus", "+"), ("minus", "-"), ("times", "*"), ("multiplied by", "*"),
                      ("divided by", "/"), ("over", "/"), ("to the power of", "**"),
                      ("squared", "**2"), ("cubed", "**3"), ("x", "*"), ("×", "*"), ("÷", "/")):
        expr = re.sub(rf"(?<![a-z]){re.escape(word)}(?![a-z])", sym, expr)
    expr = expr.replace("^", "**").replace(",", "")
    try:
        result = _safe_eval(ast.parse(expr, mode="eval"))
    except ZeroDivisionError:
        return "Dividing by zero, I'm afraid, is beyond even me."
    except Exception:
        return f"I couldn't evaluate '{expression}'."
    if isinstance(result, float):
        result = round(result, 10)
        if result.is_integer():
            result = int(result)
    return f"{expression.strip()} = {result:,}" if isinstance(result, int) else f"{expression.strip()} = {result}"


_UNITS = {
    # length (to meters)
    "mm": ("length", 0.001), "cm": ("length", 0.01), "m": ("length", 1), "km": ("length", 1000),
    "in": ("length", 0.0254), "inch": ("length", 0.0254), "inches": ("length", 0.0254),
    "ft": ("length", 0.3048), "foot": ("length", 0.3048), "feet": ("length", 0.3048),
    "yd": ("length", 0.9144), "yard": ("length", 0.9144), "yards": ("length", 0.9144),
    "mi": ("length", 1609.344), "mile": ("length", 1609.344), "miles": ("length", 1609.344),
    "meter": ("length", 1), "meters": ("length", 1), "kilometers": ("length", 1000),
    "centimeters": ("length", 0.01),
    # mass (to kg)
    "g": ("mass", 0.001), "gram": ("mass", 0.001), "grams": ("mass", 0.001),
    "kg": ("mass", 1), "kilograms": ("mass", 1), "lb": ("mass", 0.45359237),
    "lbs": ("mass", 0.45359237), "pound": ("mass", 0.45359237), "pounds": ("mass", 0.45359237),
    "oz": ("mass", 0.028349523), "ounce": ("mass", 0.028349523), "ounces": ("mass", 0.028349523),
    # volume (to liters)
    "ml": ("volume", 0.001), "l": ("volume", 1), "liter": ("volume", 1), "liters": ("volume", 1),
    "gal": ("volume", 3.785411784), "gallon": ("volume", 3.785411784), "gallons": ("volume", 3.785411784),
    "cup": ("volume", 0.2365882365), "cups": ("volume", 0.2365882365),
    # speed (to m/s)
    "mph": ("speed", 0.44704), "kph": ("speed", 1 / 3.6), "km/h": ("speed", 1 / 3.6), "m/s": ("speed", 1),
}
_TEMPS = {"c": "c", "celsius": "c", "f": "f", "fahrenheit": "f", "k": "k", "kelvin": "k"}


def convert_units(value: float, from_unit: str, to_unit: str) -> str:
    """Convert between units of length, mass, volume, speed or temperature.

    Args:
        value: The number to convert.
        from_unit: Unit to convert from, e.g. "miles", "kg", "F".
        to_unit: Unit to convert to, e.g. "km", "lb", "C".
    """
    f, t = from_unit.lower().strip(), to_unit.lower().strip()
    if f in _TEMPS and t in _TEMPS:
        f, t = _TEMPS[f], _TEMPS[t]
        c = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[f]
        out = {"c": c, "f": c * 9 / 5 + 32, "k": c + 273.15}[t]
        return f"{value:g}°{f.upper()} = {out:.2f}°{t.upper()}"
    if f not in _UNITS or t not in _UNITS:
        return f"I don't know how to convert {from_unit} to {to_unit}."
    (kind_f, fac_f), (kind_t, fac_t) = _UNITS[f], _UNITS[t]
    if kind_f != kind_t:
        return f"Cannot convert {kind_f} into {kind_t}."
    return f"{value:g} {from_unit} = {value * fac_f / fac_t:,.4g} {to_unit}"


# --------------------------------------------------------------------------
# Notes, to-dos and long-term memory
# --------------------------------------------------------------------------

def add_note(text: str) -> str:
    """Save a note for the user.

    Args:
        text: The note's content.
    """
    notes = config.load_json("notes.json", [])
    notes.append({"text": text, "created": config.now().strftime("%Y-%m-%d %I:%M %p %Z")})
    config.save_json("notes.json", notes)
    return f"Note #{len(notes)} saved: {text}"


def list_notes() -> str:
    """List all of the user's saved notes."""
    notes = config.load_json("notes.json", [])
    if not notes:
        return "You have no notes."
    return "Your notes:\n" + "\n".join(f"{i}. {n['text']} ({n['created'].replace('T', ' ')})"
                                       for i, n in enumerate(notes, 1))


def delete_note(number: int) -> str:
    """Delete a saved note by its number (as shown by list_notes).

    Args:
        number: The note number, starting at 1.
    """
    notes = config.load_json("notes.json", [])
    if not 1 <= number <= len(notes):
        return f"There is no note #{number}."
    removed = notes.pop(number - 1)
    config.save_json("notes.json", notes)
    return f"Deleted note: {removed['text']}"


def add_todo(task: str) -> str:
    """Add a task to the user's to-do list.

    Args:
        task: What needs doing.
    """
    todos = config.load_json("todos.json", [])
    todos.append({"task": task, "done": False})
    config.save_json("todos.json", todos)
    return f"Added to your to-do list: {task}"


def list_todos() -> str:
    """Show the user's to-do list."""
    todos = config.load_json("todos.json", [])
    if not todos:
        return "Your to-do list is empty."
    lines = [f"{i}. [{'x' if t['done'] else ' '}] {t['task']}" for i, t in enumerate(todos, 1)]
    left = sum(not t["done"] for t in todos)
    return f"To-do list ({left} remaining):\n" + "\n".join(lines)


def complete_todo(number: int) -> str:
    """Mark a to-do item as done.

    Args:
        number: The task number, starting at 1.
    """
    todos = config.load_json("todos.json", [])
    if not 1 <= number <= len(todos):
        return f"There is no task #{number}."
    todos[number - 1]["done"] = True
    config.save_json("todos.json", todos)
    return f"Marked done: {todos[number - 1]['task']}"


def clear_completed_todos() -> str:
    """Remove all completed items from the to-do list."""
    todos = config.load_json("todos.json", [])
    kept = [t for t in todos if not t["done"]]
    config.save_json("todos.json", kept)
    return f"Cleared {len(todos) - len(kept)} completed task(s)."


def remember_fact(fact: str) -> str:
    """Permanently remember a fact about the user (preferences, birthdays, names, etc).

    Args:
        fact: The fact, phrased as a full sentence, e.g. "The user's favorite color is blue."
    """
    facts = config.load_json("memory.json", [])
    if fact not in facts:
        facts.append(fact)
        config.save_json("memory.json", facts)
    return f"I'll remember that: {fact}"


def recall_facts() -> str:
    """List everything remembered about the user."""
    facts = config.load_json("memory.json", [])
    return "Here's what I remember:\n- " + "\n- ".join(facts) if facts else "I haven't memorised anything yet."


def forget_fact(keyword: str) -> str:
    """Forget remembered facts that contain a keyword.

    Args:
        keyword: Any remembered fact containing this word is forgotten.
    """
    facts = config.load_json("memory.json", [])
    kept = [f for f in facts if keyword.lower() not in f.lower()]
    config.save_json("memory.json", kept)
    return f"Forgotten {len(facts) - len(kept)} fact(s)."


# --------------------------------------------------------------------------
# Reminders and timers (run in the background)
# --------------------------------------------------------------------------

class ReminderScheduler:
    """Background thread that fires reminders and calls a notifier callback."""

    def __init__(self):
        self._notify = lambda msg: print(f"\n⏰ {msg}")
        self._thread = None
        self._stop = threading.Event()

    def set_notifier(self, func) -> None:
        self._notify = func

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(1):
            now = time.time()
            items = config.load_json("reminders.json", [])
            due = [r for r in items if r["at"] <= now]
            if due:
                config.save_json("reminders.json", [r for r in items if r["at"] > now])
                for r in due:
                    late = now - r["at"]
                    suffix = " (this was due while I was offline)" if late > 60 else ""
                    self._notify(f"Reminder: {r['message']}{suffix}")


scheduler = ReminderScheduler()


def set_reminder(message: str, minutes: float = 0, at_time: str = "") -> str:
    """Set a reminder or timer that alerts the user later.

    Args:
        message: What to remind the user about (use "Timer finished" for plain timers).
        minutes: Minutes from now. Use this OR at_time.
        at_time: A clock time today/tomorrow in Eastern time, 24h "HH:MM" format, e.g. "17:30".
    """
    now = config.now()
    if at_time:
        try:
            h, m = map(int, at_time.strip().split(":"))
            when = now.replace(hour=h, minute=m, second=0, microsecond=0)
        except ValueError:
            return "Please give the time as HH:MM."
        if when <= now:
            when += dt.timedelta(days=1)
    elif minutes and minutes > 0:
        when = now + dt.timedelta(minutes=minutes)
    else:
        return "When should I remind you? Give minutes from now or a time like 17:30."
    items = config.load_json("reminders.json", [])
    items.append({"message": message, "at": when.timestamp()})
    config.save_json("reminders.json", items)
    return f"Reminder set for {when:%I:%M %p %Z}".replace(" 0", " ") + f": {message}"


def list_reminders() -> str:
    """List pending reminders and timers."""
    items = sorted(config.load_json("reminders.json", []), key=lambda r: r["at"])
    if not items:
        return "No reminders pending."
    return "Pending reminders:\n" + "\n".join(
        f"{i}. {config.from_timestamp(r['at']):%a %I:%M %p %Z} - {r['message']}"
        for i, r in enumerate(items, 1))


def cancel_reminders() -> str:
    """Cancel all pending reminders and timers."""
    n = len(config.load_json("reminders.json", []))
    config.save_json("reminders.json", [])
    return f"Cancelled {n} reminder(s)."


# --------------------------------------------------------------------------
# Internet information
# --------------------------------------------------------------------------

_WEATHER_CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "freezing fog",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 66: "freezing rain", 67: "heavy freezing rain", 71: "light snow", 73: "snow",
    75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "heavy showers", 82: "violent showers",
    85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm", 96: "thunderstorm with hail",
    99: "severe thunderstorm with hail",
}


def get_weather(city: str = "") -> str:
    """Get current weather and a 3-day forecast for a city.

    Args:
        city: City name, e.g. "London" or "Austin, Texas". Leave empty for the user's home city.
    """
    city = city.strip() or config.load_config().get("city", "")
    if not city:
        return "Which city? You can also set a home city with the 'setup' command."
    try:
        name = city.split(",")[0].strip()
        geo = _http_json("https://geocoding-api.open-meteo.com/v1/search?count=5&name="
                         + urllib.parse.quote(name))
        results = geo.get("results") or []
        if not results:
            return f"I couldn't find a place called {city}."
        place = results[0]
        if "," in city:  # prefer a match on the region/country the user named
            hint = city.split(",", 1)[1].strip().lower()
            for r in results:
                if hint in (r.get("admin1", "") + " " + r.get("country", "") + " " + r.get("country_code", "")).lower():
                    place = r
                    break
        us = place.get("country_code") == "US"
        unit = "fahrenheit" if us else "celsius"
        wx = _http_json(
            "https://api.open-meteo.com/v1/forecast?"
            f"latitude={place['latitude']}&longitude={place['longitude']}"
            "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
            f"&temperature_unit={unit}&wind_speed_unit={'mph' if us else 'kmh'}&timezone=auto&forecast_days=3")
    except Exception as e:
        return _offline_msg("weather", e)
    deg = "°F" if us else "°C"
    cur = wx["current"]
    where = ", ".join(x for x in (place.get("name"), place.get("admin1"), place.get("country")) if x)
    out = [f"Weather in {where}: {_WEATHER_CODES.get(cur['weather_code'], 'unknown')}, "
           f"{cur['temperature_2m']:.0f}{deg} (feels like {cur['apparent_temperature']:.0f}{deg}), "
           f"humidity {cur['relative_humidity_2m']}%, wind {cur['wind_speed_10m']:.0f} {'mph' if us else 'km/h'}."]
    d = wx["daily"]
    for i, day in enumerate(d["time"]):
        label = "Today" if i == 0 else dt.date.fromisoformat(day).strftime("%A")
        out.append(f"{label}: {_WEATHER_CODES.get(d['weather_code'][i], '?')}, "
                   f"high {d['temperature_2m_max'][i]:.0f}{deg}, low {d['temperature_2m_min'][i]:.0f}{deg}, "
                   f"{d['precipitation_probability_max'][i] or 0}% chance of rain.")
    return "\n".join(out)


def web_search(query: str) -> str:
    """Search the web and return the top results with short snippets. Use for current events or facts you're unsure of.

    Args:
        query: The search query.
    """
    try:
        page = _http_get("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query))
    except Exception as e:
        return _offline_msg("search", e)
    titles = re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S)
    if not titles:
        return wikipedia_summary(query)
    out = []
    for i, (href, title) in enumerate(titles[:5]):
        m = re.search(r"uddg=([^&]+)", href)
        link = urllib.parse.unquote(m.group(1)) if m else href
        clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
        snippet = clean(snippets[i]) if i < len(snippets) else ""
        out.append(f"{i + 1}. {clean(title)}\n   {snippet}\n   {link}")
    return f"Top results for '{query}':\n" + "\n".join(out)


def wikipedia_summary(topic: str) -> str:
    """Get a short encyclopedia summary of a person, place, thing or idea from Wikipedia.

    Args:
        topic: The subject to look up.
    """
    try:
        hits = _http_json("https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search="
                          + urllib.parse.quote(topic))
        if not hits[1]:
            return f"Wikipedia has nothing on '{topic}'."
        title = hits[1][0]
        data = _http_json("https://en.wikipedia.org/api/rest_v1/page/summary/"
                          + urllib.parse.quote(title.replace(" ", "_")))
    except Exception as e:
        return _offline_msg("Wikipedia", e)
    return f"{data.get('title', title)}: {data.get('extract', 'No summary available.')}"


def define_word(word: str) -> str:
    """Look up the dictionary definition of an English word.

    Args:
        word: The word to define.
    """
    try:
        data = _http_json("https://api.dictionaryapi.dev/api/v2/entries/en/" + urllib.parse.quote(word.strip()))
    except urllib.error.HTTPError:
        return f"I couldn't find a definition for '{word}'."
    except Exception as e:
        return _offline_msg("dictionary", e)
    entry = data[0]
    lines = [f"{entry['word']} {entry.get('phonetic', '')}".strip()]
    for meaning in entry.get("meanings", [])[:3]:
        d = meaning["definitions"][0]
        line = f"({meaning['partOfSpeech']}) {d['definition']}"
        if d.get("example"):
            line += f' Example: "{d["example"]}"'
        lines.append(line)
    return "\n".join(lines)


def get_news(topic: str = "") -> str:
    """Get the latest news headlines, optionally about a topic.

    Args:
        topic: A subject like "technology" or "NASA". Leave empty for top headlines.
    """
    url = ("https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q=" + urllib.parse.quote(topic)
           if topic else "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en")
    try:
        root = ET.fromstring(_http_get(url))
    except Exception as e:
        return _offline_msg("news", e)
    items = root.findall(".//item")[:6]
    if not items:
        return "No headlines found."
    return (f"Latest headlines{' on ' + topic if topic else ''}:\n"
            + "\n".join(f"{i}. {it.findtext('title')}" for i, it in enumerate(items, 1)))


def convert_currency(amount: float, from_currency: str, to_currency: str) -> str:
    """Convert money between currencies using live exchange rates.

    Args:
        amount: How much money.
        from_currency: 3-letter code, e.g. "USD".
        to_currency: 3-letter code, e.g. "EUR".
    """
    f, t = from_currency.upper().strip(), to_currency.upper().strip()
    try:
        data = _http_json(f"https://open.er-api.com/v6/latest/{urllib.parse.quote(f)}")
    except Exception as e:
        return _offline_msg("exchange-rate", e)
    rate = data.get("rates", {}).get(t)
    if data.get("result") != "success" or rate is None:
        return f"I don't have a rate for {f} to {t}."
    return f"{amount:,.2f} {f} = {amount * rate:,.2f} {t} (rate {rate:.4f})"


def get_random_fact() -> str:
    """Tell the user a random interesting fact."""
    try:
        return _http_json("https://uselessfacts.jsph.pl/api/v2/facts/random?language=en")["text"]
    except Exception:
        return random.choice([
            "Honey never spoils; edible honey has been found in 3,000-year-old Egyptian tombs.",
            "Octopuses have three hearts and blue blood.",
            "A day on Venus is longer than a year on Venus.",
            "Bananas are berries, but strawberries aren't.",
        ])


# --------------------------------------------------------------------------
# Computer control
# --------------------------------------------------------------------------

SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
    "drive": "https://drive.google.com", "docs": "https://docs.google.com", "classroom": "https://classroom.google.com",
    "maps": "https://maps.google.com", "calendar": "https://calendar.google.com", "github": "https://github.com",
    "wikipedia": "https://www.wikipedia.org", "netflix": "https://www.netflix.com", "spotify": "https://open.spotify.com",
    "reddit": "https://www.reddit.com", "twitter": "https://x.com", "x": "https://x.com",
    "amazon": "https://www.amazon.com", "chatgpt": "https://chatgpt.com", "gemini": "https://gemini.google.com",
    "news": "https://news.google.com", "translate": "https://translate.google.com",
}


def open_website(site: str) -> str:
    """Open a website in the browser by name (e.g. "youtube", "gmail") or full URL.

    Args:
        site: A known site name or a URL.
    """
    key = site.lower().strip().removeprefix("the ")
    url = SITES.get(key)
    if not url:
        if re.match(r"^https?://", key):
            url = site.strip()
        elif re.match(r"^[\w-]+(\.[\w-]+)+(/.*)?$", key):
            url = "https://" + key
        else:
            url = "https://www.google.com/search?q=" + urllib.parse.quote(site)
    ok = webbrowser.open(url)
    return f"Opening {url}" if ok else f"I couldn't open a browser. The link is {url}"


def play_youtube(query: str) -> str:
    """Search YouTube for a video or song and open the results.

    Args:
        query: What to search for on YouTube.
    """
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    webbrowser.open(url)
    return f"Searching YouTube for {query}."


def google_search_in_browser(query: str) -> str:
    """Open a Google search for the query in the browser.

    Args:
        query: What to search for.
    """
    url = "https://www.google.com/search?q=" + urllib.parse.quote(query)
    webbrowser.open(url)
    return f"Searching Google for {query}."


def system_status() -> str:
    """Report the computer's CPU, memory, disk and battery status."""
    lines = [f"System: {platform.system()} {platform.release()} ({platform.machine()})"]
    try:
        import psutil
        lines.append(f"CPU: {psutil.cpu_percent(interval=0.5)}% used across {psutil.cpu_count()} cores")
        mem = psutil.virtual_memory()
        lines.append(f"Memory: {mem.percent}% used ({mem.used / 2**30:.1f} of {mem.total / 2**30:.1f} GB)")
        batt = psutil.sensors_battery()
        if batt:
            lines.append(f"Battery: {batt.percent:.0f}%{' (charging)' if batt.power_plugged else ''}")
    except Exception:
        try:
            load = os.getloadavg()[0]
            lines.append(f"CPU load (1 min): {load:.2f} on {os.cpu_count()} cores")
        except (OSError, AttributeError):
            pass
    du = shutil.disk_usage(os.path.expanduser("~"))
    lines.append(f"Disk: {du.used / du.total:.0%} used ({du.free / 2**30:.1f} GB free)")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Fun & utilities
# --------------------------------------------------------------------------

JOKES = [
    "I would tell you a UDP joke, but you might not get it.",
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "I told my computer I needed a break, and it said: 'No problem, I'll go to sleep.'",
    "There are 10 kinds of people: those who understand binary and those who don't.",
    "Why did the AI cross the road? It was trained on data from the other side.",
    "I asked Mr. Stark for a raise. He upgraded my firmware instead.",
    "Why was the robot so bad at soccer? It kept booting the ball.",
]


def tell_joke() -> str:
    """Tell a joke."""
    try:
        j = _http_json("https://official-joke-api.appspot.com/random_joke", timeout=4)
        return f"{j['setup']} ... {j['punchline']}"
    except Exception:
        return random.choice(JOKES)


def flip_coin() -> str:
    """Flip a coin."""
    return f"It's {random.choice(['heads', 'tails'])}."


def roll_dice(sides: int = 6, count: int = 1) -> str:
    """Roll one or more dice.

    Args:
        sides: Number of sides per die (default 6).
        count: How many dice to roll (default 1).
    """
    sides, count = max(2, min(sides, 1000)), max(1, min(count, 50))
    rolls = [random.randint(1, sides) for _ in range(count)]
    return f"Rolled {count}d{sides}: {', '.join(map(str, rolls))}" + (f" (total {sum(rolls)})" if count > 1 else "")


def random_number(low: int = 1, high: int = 100) -> str:
    """Pick a random whole number in a range.

    Args:
        low: Smallest allowed number.
        high: Largest allowed number.
    """
    if low > high:
        low, high = high, low
    return f"Your number is {random.randint(low, high)}."


def generate_password(length: int = 16) -> str:
    """Generate a strong random password.

    Args:
        length: Number of characters (8 to 64).
    """
    length = max(8, min(length, 64))
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_=+?"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw)
                and any(c.isdigit() for c in pw) and any(c in "!@#$%^&*-_=+?" for c in pw)):
            return f"Here's a strong password: {pw}"


def list_abilities() -> str:
    """Describe everything Jarvis can do."""
    return (
        "Here's what I can do:\n"
        "- Conversation and questions on any topic (with a Gemini key)\n"
        "- Time, date and countdowns to any date\n"
        "- Calculator and unit, temperature and currency conversion\n"
        "- Weather and 3-day forecasts for any city\n"
        "- Web search, Wikipedia, dictionary definitions and news headlines\n"
        "- Notes, a to-do list, reminders and timers\n"
        "- Long-term memory of facts about you\n"
        "- Open websites, search Google and play YouTube videos\n"
        "- System status: CPU, memory, disk and battery\n"
        "- Jokes, fun facts, coin flips, dice, random numbers and password generation"
    )


# Every tool Gemini may call.
TOOLS = [
    get_current_time, days_until, calculate, convert_units, convert_currency,
    get_weather, web_search, wikipedia_summary, define_word, get_news, get_random_fact,
    add_note, list_notes, delete_note, add_todo, list_todos, complete_todo, clear_completed_todos,
    remember_fact, recall_facts, forget_fact, set_reminder, list_reminders, cancel_reminders,
    open_website, play_youtube, google_search_in_browser, system_status,
    tell_joke, flip_coin, roll_dice, random_number, generate_password, list_abilities,
]
