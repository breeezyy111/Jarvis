"""Run Jarvis:  python3 -m jarvis [--web] [--no-voice] [--setup]"""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="jarvis", description="J.A.R.V.I.S. personal assistant")
    parser.add_argument("--web", action="store_true", help="open the browser interface (best voice support on Chromebook)")
    parser.add_argument("--port", type=int, default=8765, help="port for the web interface (default 8765)")
    parser.add_argument("--no-browser", action="store_true", help="with --web: don't open the browser automatically")
    parser.add_argument("--no-voice", action="store_true", help="terminal mode: don't speak replies aloud")
    parser.add_argument("--setup", action="store_true", help="run the setup wizard again")
    args = parser.parse_args()

    if args.web:
        from . import web
        web.main(port=args.port, open_browser=not args.no_browser)
    else:
        from . import cli
        cli.main(voice=not args.no_voice, setup=args.setup)


if __name__ == "__main__":
    main()
