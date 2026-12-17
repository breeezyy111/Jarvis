"""Speech output (text-to-speech) and input (speech recognition).

Everything degrades gracefully: if a library or device is missing, Jarvis
simply stays silent or falls back to typed input.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import threading


def clean_for_speech(text: str) -> str:
    text = re.sub(r"https?://\S+", "link", text)
    text = re.sub(r"[*_`#>\[\]]", "", text)
    return text.strip()


class Speaker:
    def __init__(self, enabled: bool = True, rate: int = 175):
        self.enabled = enabled
        self.rate = rate
        self.engine = None
        self.command = None
        self.backend = "none"
        self._lock = threading.Lock()
        if not enabled:
            return
        try:
            import pyttsx3
            self.engine = pyttsx3.init()
            self.engine.setProperty("rate", rate)
            # Prefer a British male voice when one is installed.
            for v in self.engine.getProperty("voices") or []:
                ident = f"{v.id} {v.name}".lower()
                if "en-gb" in ident or "english_rp" in ident or "british" in ident:
                    self.engine.setProperty("voice", v.id)
                    break
            self.backend = "pyttsx3"
            return
        except Exception:
            self.engine = None
        for cmd in ("espeak-ng", "espeak"):
            if shutil.which(cmd):
                self.command = [cmd, "-v", "en-gb", "-s", str(rate)]
                self.backend = cmd
                return
        if shutil.which("spd-say"):
            self.command = ["spd-say", "-w", "-l", "en"]
            self.backend = "spd-say"

    @property
    def available(self) -> bool:
        return self.backend != "none"

    def say(self, text: str) -> None:
        if not self.enabled or not self.available:
            return
        text = clean_for_speech(text)
        if not text:
            return
        with self._lock:
            try:
                if self.engine:
                    self.engine.say(text)
                    self.engine.runAndWait()
                else:
                    subprocess.run(self.command + [text], check=False,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            except Exception:
                pass


class Listener:
    """Microphone input via the SpeechRecognition package (uses Google's free recogniser)."""

    def __init__(self):
        self.recognizer = None
        self.mic_index = None
        self.error = ""
        try:
            import speech_recognition as sr
            self.sr = sr
            names = sr.Microphone.list_microphone_names()
            if not names:
                self.error = "no microphone found"
                return
            self.recognizer = sr.Recognizer()
            self.recognizer.pause_threshold = 0.8
            self.recognizer.dynamic_energy_threshold = True
        except ImportError:
            self.error = "SpeechRecognition/PyAudio not installed"
        except Exception as e:
            self.error = f"microphone unavailable ({e})"

    @property
    def available(self) -> bool:
        return self.recognizer is not None

    def listen(self, timeout: float = 6, phrase_limit: float = 15) -> str:
        """Record one phrase and return its text ('' if nothing was understood)."""
        if not self.available:
            return ""
        sr = self.sr
        try:
            with sr.Microphone(device_index=self.mic_index) as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.4)
                audio = self.recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_limit)
            return self.recognizer.recognize_google(audio)
        except (sr.WaitTimeoutError, sr.UnknownValueError):
            return ""
        except sr.RequestError as e:
            self.error = f"speech service unreachable ({e})"
            return ""
        except Exception as e:
            self.error = str(e)
            return ""
