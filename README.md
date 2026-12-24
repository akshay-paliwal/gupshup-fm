# Gupshup FM

A radio station for your family or friends group, where the listeners are also the news.
Everyone sends a short voice note; once a day Gupshup FM turns them into one funny
Hinglish radio show built only from real facts. The host remembers past episodes and
calls out anyone who has gone quiet, up to a full Mummy's howler.

Built for the Sarvam AI Year-End Hackathon (track: Call Family More), entirely on
Sarvam's platform: Saaras transcribes, Sarvam 105B extracts and fact-checks, GLM 5.3
(served by Sarvam) writes the comedy, and Bulbul voices the cast. With beta access to
Sarvam's latest TTS model, the cast also acts: the howler shouts and the host laughs.

> **Timeline note:** work started on Dec 22, before the Dec 25 kickoff (allowed by the
> organisers; pre-kickoff commits don't count towards the streak). Commit dates are real.
> Done before kickoff: Sarvam API client, voice casting and tests, fact extraction, the
> show writer (segment writing, joke bank, fact checks) and a writer-model comparison.
> Built during the hackathon: the web app, history and callbacks, silence reminders and
> the howler, the demo family, and the evaluation.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then paste your Sarvam API key into .env
```

## Try it

```bash
python scripts/voice_test.py                     # hear the pilot lines in several voices
python scripts/note_to_facts.py --speaker Mummy note.ogg
python -m pytest
```
