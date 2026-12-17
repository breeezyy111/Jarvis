#!/usr/bin/env bash
# One-time setup for Jarvis on a Chromebook (Linux development environment).
# Run from the Jarvis folder:   bash setup_chromebook.sh
set -e

echo "==> Installing system packages (speech engine, audio, Python venv)..."
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip python3-dev espeak-ng portaudio19-dev

echo "==> Creating a Python virtual environment in .venv ..."
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip

echo "==> Installing Python packages..."
pip install google-genai pyttsx3 psutil tzdata
# Microphone support is optional; don't fail the whole setup if it can't build.
pip install SpeechRecognition pyaudio || echo "   (Microphone packages skipped. Use web mode for voice.)"

cat <<'MSG'

==> All set! To start Jarvis:

    source .venv/bin/activate
    python3 jarvis.py          # terminal mode
    python3 jarvis.py --web    # browser mode with voice (recommended on Chromebook)

Tip: to let the Linux terminal use your mic, open ChromeOS Settings
  -> Developers -> Linux development environment -> turn on "Allow Linux to access your microphone".
MSG
