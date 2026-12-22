"""Pipeline steps 1-2: voice note -> transcript -> facts.

    python scripts/note_to_facts.py --speaker Mummy note.ogg
    python scripts/note_to_facts.py --speaker Papa --text "मैंने तो बस दो चम्मच खाया"

--text skips transcription, which is handy for testing with typed notes.
"""

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from radio_ghar import sarvam
from radio_ghar.facts import extract_facts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", nargs="?", help="voice note, under 30 seconds")
    parser.add_argument("--speaker", required=True)
    parser.add_argument("--text", help="use this transcript instead of an audio file")
    parser.add_argument("--date", default=dt.date.today().isoformat())
    args = parser.parse_args()

    if args.text:
        transcript, language = args.text, None
    elif args.audio:
        stt = sarvam.transcribe(args.audio)
        transcript, language = stt["transcript"], stt.get("language_code")
    else:
        parser.error("give an audio file or --text")

    facts = extract_facts(args.speaker, transcript, args.date)
    print(json.dumps({"speaker": args.speaker, "language": language,
                      "transcript": transcript, "facts": facts},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
