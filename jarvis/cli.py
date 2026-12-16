"""Terminal interface for Jarvis."""

from __future__ import annotations

import datetime as dt
import getpass
import sys
import threading

from . import config, skills
from .brain import Brain
from .voice import Listener, Speaker

CYAN, YELLOW, GREEN, DIM, RED, BOLD, RESET = (
    "\033[96m", "\033[93m", "\033[92m", "\033[2m", "\033[91m", "\033[1m", "\033[0m")
if not sys.stdout.isatty():
    CYAN = YELLOW = GREEN = DIM = RED = BOLD = RESET = ""

BANNER = rf"""{CYAN}{BOLD}
     ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗
     ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝
     ██║███████║██████╔╝██║   ██║██║███████╗
██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║
╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝{RESET}
{DIM}   Just A Rather Very Intelligent System{RESET}
"""

HELP = f"""{YELLOW}Commands:{RESET}
  (just type)   talk to Jarvis
  {BOLD}Enter{RESET}         on an empty line: speak through the microphone (if available)
  /voice        turn spoken replies on/off
  /setup        change your name, city or API key
  /reset        start a fresh conversation
  /help         show this help
  /quit         exit (or say "goodbye")
"""

print_lock = threading.Lock()


def setup_wizard(cfg: dict) -> dict:
    print(f"\n{CYAN}Initial setup. Press Enter to keep the value in [brackets].{RESET}")
    ask = lambda label, key: input(f"  {label} [{cfg.get(key, '')}]: ").strip() or cfg.get(key, "")  # noqa: E731
    cfg["user_name"] = ask("Your name", "user_name")
    cfg["honorific"] = ask("How should I address you (sir / ma'am / boss / your name)", "honorific") or "sir"
    cfg["city"] = ask("Your city, for weather", "city")
    print(f"\n  {DIM}A free Gemini API key makes me truly smart. Get one at https://aistudio.google.com/apikey{RESET}")
    masked = "saved" if cfg.get("gemini_api_key") else "none"
    key = getpass.getpass(f"  Gemini API key (input hidden) [{masked}]: ").strip()
    if key:
        cfg["gemini_api_key"] = key
    config.save_config(cfg)
    print(f"{GREEN}  Settings saved to {config.CONFIG_FILE}{RESET}\n")
    return cfg


def say(speaker: Speaker, text: str) -> None:
    with print_lock:
        print(f"{CYAN}{BOLD}JARVIS:{RESET} {text}\n")
    speaker.say(text)


def main(voice: bool = True, setup: bool = False) -> None:
    cfg = config.load_config()
    print(BANNER)
    if setup or config.is_first_run():
        cfg = setup_wizard(cfg)

    brain = Brain(cfg)
    speaker = Speaker(enabled=voice and cfg.get("voice", True), rate=cfg.get("voice_rate", 175))
    listener = Listener()

    def notify(msg: str) -> None:
        with print_lock:
            print(f"\n{YELLOW}{BOLD}⏰ {msg}{RESET}\n{GREEN}You:{RESET} ", end="", flush=True)
        speaker.say(f"Pardon the interruption, {cfg.get('honorific', 'sir')}. {msg}")

    skills.scheduler.set_notifier(notify)
    skills.scheduler.start()

    status = [f"Brain: {GREEN}{brain.mode}{RESET}"]
    if brain.gemini_error:
        status.append(f"{RED}(Gemini unavailable: {brain.gemini_error[:80]}){RESET}")
    status.append(f"Voice out: {GREEN + speaker.backend if speaker.available else DIM + 'off'}{RESET}")
    status.append(f"Mic: {GREEN + 'ready' if listener.available else DIM + 'off'}{RESET}")
    print("  " + "  |  ".join(status))
    if not listener.available:
        print(f"  {DIM}Tip: for voice input on a Chromebook, run 'python3 -m jarvis --web'.{RESET}")
    print(f"  {DIM}Type /help for commands.{RESET}\n")

    title = cfg.get("honorific") or "sir"
    name = cfg.get("user_name")
    hour = dt.datetime.now().hour
    part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    say(speaker, f"Good {part}, {name or title}. J.A.R.V.I.S. online and at your service.")

    while True:
        try:
            text = input(f"{GREEN}You:{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not text:
            if not listener.available:
                print(f"{DIM}  (Microphone unavailable: {listener.error}. Please type instead.){RESET}")
                continue
            print(f"{YELLOW}  🎙  Listening...{RESET}")
            text = listener.listen()
            if not text:
                print(f"{DIM}  (Didn't catch that.){RESET}")
                continue
            print(f"{GREEN}You (voice):{RESET} {text}")

        cmd = text.lower()
        if cmd in ("/quit", "/exit", "quit", "exit", "goodbye", "goodbye jarvis", "bye", "shut down"):
            say(speaker, f"Very good, {title}. Powering down.")
            break
        if cmd == "/help":
            print(HELP)
            continue
        if cmd == "/voice":
            speaker.enabled = not speaker.enabled
            print(f"{DIM}  Spoken replies {'on' if speaker.enabled else 'off'}.{RESET}")
            if speaker.enabled and not speaker.available:
                print(f"{DIM}  (No speech engine found. Install espeak-ng: sudo apt install espeak-ng){RESET}")
            continue
        if cmd == "/reset":
            brain.reset()
            print(f"{DIM}  Conversation cleared.{RESET}")
            continue
        if cmd == "/setup":
            cfg = setup_wizard(cfg)
            brain = Brain(cfg)
            title = cfg.get("honorific") or "sir"
            print(f"  Brain: {brain.mode}")
            continue

        with print_lock:
            print(f"{DIM}  ...{RESET}", end="\r", flush=True)
        reply = brain.ask(text)
        say(speaker, reply)

    skills.scheduler.stop()
