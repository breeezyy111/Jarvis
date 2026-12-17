# J.A.R.V.I.S.

*Just A Rather Very Intelligent System*: a personal AI assistant written in Python. Google Gemini is the brain, and it runs on a Chromebook.

![Jarvis web interface](docs/screenshot.png)

## Features

| Area | What Jarvis can do |
|---|---|
| **AI brain** | Natural conversation through Google Gemini. Gemini decides which of Jarvis's 34 tools to use (*function calling*). |
| **Voice** | Speaks every reply aloud. Listens via microphone, or with a hands-free **"Hey Jarvis" wake word** in web mode. |
| **Two interfaces** | A terminal app, and an Iron Man-style web HUD with an animated arc reactor. |
| **Works offline** | Without a key or internet, a built-in command engine still handles about 40 kinds of commands. |
| **Memory** | Remembers facts about you permanently ("remember my sister is Emma") and uses them in later conversations. |
| **Productivity** | Notes, a to-do list, reminders and timers. Reminders fire in the background, with voice alerts and desktop notifications. |
| **Information** | Live weather and 3-day forecasts, web search, Wikipedia, dictionary, news headlines, random facts. |
| **Eastern time** | Every time Jarvis gives or understands (the clock, reminders, "remind me at 5:30") is US Eastern (EST/EDT), whatever time zone the computer is set to. |
| **Math & conversions** | A safe calculator (sqrt, trig, percentages, "6 times 7"), unit and temperature conversion, live currency rates, countdowns to any date. |
| **Computer control** | Opens websites ("open Gmail"), plays YouTube videos, runs Google searches, reports CPU, memory, disk and battery status. |
| **Fun** | Jokes, coin flips, dice, random numbers, strong password generator. |

Weather, news, search and other information use free services that need no extra accounts. Gemini is the only key you need.

## Quick start: no install, no Linux, no terminal

All of Jarvis also comes as **one file, [`Jarvis.html`](Jarvis.html)**, that runs entirely inside Chrome. Use it if Linux is blocked on your Chromebook (common on school Chromebooks).

1. Get the file onto the Chromebook, either way:
   - **Download:** open [`Jarvis.html` on GitHub](Jarvis.html), click the **Download raw file** button (⤓), or
   - **Flash drive:** copy `Jarvis.html` onto the drive, plug it in, and drag it into *My files → Downloads*.
2. Open the **Files** app and double-click `Jarvis.html`. It opens in Chrome.
3. Jarvis asks your name, city and **Gemini API key** (free from <https://aistudio.google.com/apikey>). Click **Save**.
4. Click the glowing reactor and talk. Allow the microphone when Chrome asks.

It has the same look, voice, Gemini brain, wake word and features as the Python version. Notes, to-dos, reminders, memories and your key are saved in that Chrome browser only. Keep Jarvis open in a tab for reminders to go off. News and web search use Gemini's Google Search, so they need the API key.

## Setup on a Chromebook (Python version, needs Linux)

1. **Turn on Linux:** Settings → Advanced → Developers → *Linux development environment* → Turn on.
2. Open the **Terminal** app and download Jarvis:
   ```bash
   git clone https://github.com/breeezyy111/Jarvis.git
   cd Jarvis
   bash setup_chromebook.sh
   ```
3. **Get a free Gemini API key** at <https://aistudio.google.com/apikey>.
4. Start Jarvis:
   ```bash
   source .venv/bin/activate
   python3 jarvis.py --web     # browser interface with voice (recommended)
   python3 jarvis.py           # terminal interface
   ```
   The first time it runs, Jarvis asks your name, how to address you, your city and your API key. In web mode, use the **⚙ SETUP** button instead.

> **Voice on a Chromebook:** web mode uses Chrome's built-in speech recognition and voices, so it just works. Allow the microphone when Chrome asks. Terminal mode needs Linux mic access: Settings → Developers → Linux → *Allow Linux to access your microphone*.

## How to use it

**Web mode:** click the glowing reactor (or press **Ctrl+Space**) and speak. You can also turn on **"Hey Jarvis"** and say *"Jarvis, what's the weather?"* hands-free.

**Terminal mode:** type a message, or press **Enter** on an empty line to speak. Commands: `/voice`, `/setup`, `/reset`, `/help`, `/quit`.

Things to try:
- "What's the weather in Chicago?"
- "Remind me to study for my test in 20 minutes"
- "Add finish science project to my to-do list"
- "Remember that my birthday is March 3rd," then later "How many days until my birthday?"
- "What's in the news about space?"
- "Convert 50 dollars to euros"
- "Open YouTube" / "Play lo-fi beats on YouTube"
- "Give me a status report"
- "Explain black holes like I'm 10"

## How it works

```
jarvis/
├── brain.py     Gemini chat with automatic tool calling + offline pattern-matching fallback
├── skills.py    The 34 tools (weather, notes, reminders, math...) plus the reminder scheduler
├── voice.py     Text-to-speech (pyttsx3 / espeak) and speech recognition, with fallbacks
├── cli.py       Terminal interface and setup wizard
├── web.py       Local web server (Python standard library only)
├── web/index.html  The HUD interface (Web Speech API for voice)
└── config.py    Settings and saved data in ~/.jarvis/
```

1. You speak or type a request.
2. Gemini receives it along with the Jarvis personality prompt, the current time and everything Jarvis remembers about you.
3. Gemini picks a tool, for example `get_weather("Chicago")`. Python runs it and sends the result back.
4. Gemini turns the result into a natural, butler-style reply, which Jarvis shows and speaks.

If Gemini can't be reached (no key, no internet, rate limit), Jarvis switches automatically to its offline engine.

Your data (notes, to-dos, reminders, memories and settings) is stored only on your computer in `~/.jarvis/`.

## Run the tests

```bash
python3 -m unittest discover tests -v
```

## Options

```
python3 jarvis.py --web          # browser interface
python3 jarvis.py --web --port 9000
python3 jarvis.py --no-voice     # terminal without spoken replies
python3 jarvis.py --setup        # rerun the setup wizard
```

You can also put your key in a `.env` file (see `.env.example`), or set `JARVIS_MODEL` to choose a different Gemini model.
