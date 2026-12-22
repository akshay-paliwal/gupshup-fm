# Radio Ghar 98.3

A family radio station where the listeners are also the news. Everyone in a family or
friends group sends a short voice note; once a day Radio Ghar turns them into one funny
Hinglish radio show built only from real facts. The host remembers past episodes and
calls out anyone who has gone quiet, up to a full Mummy's howler.

Built for the Sarvam AI Year-End Hackathon (track: Call Family More) with Saaras,
Sarvam 105B and Bulbul.

> **Timeline note:** work started on Dec 22, before the Dec 25 kickoff (allowed by the
> organisers; pre-kickoff commits don't count towards the streak). Done before kickoff:
> Sarvam API client, voice test script, fact extraction. History, the howler and testing
> are built during the hackathon.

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
