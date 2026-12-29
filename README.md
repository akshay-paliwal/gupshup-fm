# Gupshup FM 📻

**Not a voice-note player. A radio show with a host who remembers everything.**

Everyone in your family or friends group sends a 20-second voice note about their day, in any
of 10 Indian languages. Every evening, an AI radio host turns them into one funny two-minute
show: real quotes in each person's own words, a cast of voices, and jokes built only from
what people actually said.

And it remembers. *"ये तीसरा दिन है जब ball शर्मा जी के घर गई."* *"रविवार को पापा ने वादा
किया था: रोज़ सुबह walk… आज रास्ते में दो समोसे।"* Go quiet for three days and Mummy gets the
mic, with a shouted howler written from your own history.

| What makes it different | |
|---|---|
| 🎭 **A host with jokes** | Connects everyone's news into one show; every punchline is fact-checked against the notes |
| 🧠 **A memory** | Running jokes with exact counts, promises followed up, stories called back, all pinned on a notice board |
| 📢 **The howler** | Quiet members get teased, nudged, then howled at (once), then a sincere check-in with no jokes |
| 🎙️ **A cast that acts** | Host, impressions of each member, and Mummy shouting, via emotion tags in Sarvam's latest TTS model |
| 🌏 **10 languages** | Send notes in your language, read the episode in yours |
| 💬 **Straight to the family group** | One tap sends the episode to WhatsApp: the audio itself on phones, the best punchlines on laptops |

Built for the [Sarvam AI Year-End Hackathon](https://sarvam-year-end-hackathon.vercel.app/),
track **Call Family More**.

**▶ Try it live: [gupshup-fm.onrender.com](https://gupshup-fm.onrender.com/)**, no sign-up needed (see [Try it](#try-it))  ·  [Watch the demo](https://youtu.be/4NuJWfYHk1s)

<sub>Hosted on a free server: if nobody has visited for a while, the first load can take about a minute.</sub>

<p align="center"><img src="docs/main-screen-sketch.png" alt="Sketch of the Gupshup FM main screen" width="720"></p>

## Demo

[![Watch the Gupshup FM demo](https://img.youtube.com/vi/4NuJWfYHk1s/hqdefault.jpg)](https://youtu.be/4NuJWfYHk1s)

**[Watch the demo on YouTube](https://youtu.be/4NuJWfYHk1s)** (under 2 minutes): a voice note being
recorded, the family's notes coming in, how the host turns them into a show, real excerpts of an
episode with the notes and memories each joke came from, the notice board, Mummy's howler, and
sending the episode to the family WhatsApp group.

## Try it

No account or test login is needed. On [gupshup-fm.onrender.com](https://gupshup-fm.onrender.com/):

1. **🎙️ Try it with your own voice.** Type your name and you get a private sample station
   where Papa's and Mummy's notes for today are already in. Record your note, add or remove
   people, and press *Make today's episode* (tick *with voices* to hear the cast). In sample
   stations only, you can also record or type a note for someone else, so one person can try
   a whole family. Sample stations delete themselves after 24 hours.
2. **🎧 Hear the demo family's week.** A family with seven days of history: running jokes
   with exact counts, promises followed up, and Mummy's howler at the quiet one. Read-only.
3. **Sign in with any email** (a 6-digit code, no password) to start a real station and send
   the invite link to your family or friends.

## Sarvam products used

| Product | What it does in Gupshup FM |
|---|---|
| **Saaras v4** (speech to text) | Transcribes every voice note, code-mixed, detecting the language on its own |
| **Sarvam 105B** | Links today's news to memory (running jokes, promises), fact-checks the finished script, and is the fallback fact extractor |
| **GLM 5.3, served by Sarvam** | Extracts facts and quotes, writes three versions of each segment, judges them, and translates episodes |
| **Sarvam's latest TTS model** (beta) | Voices the cast with emotion tags: the host, Mummy's shouted howler, each member's quotes |
| **Bulbul v3** (text to speech) | Voices quotes in languages the beta voices don't cover, and is the fallback cast |
| **Mayura** (translation) | Fallback translation when a GLM translation fails its script check |

## Why

Group chats fill up with forwards nobody reads, and a call needs everyone free at the same
time. A short show you listen to in the evening is easier, and funnier. Because the host
remembers, staying in touch becomes a daily ritual: last week's promise gets followed up,
the running joke gets a new number, and the person who went silent gets called out.

## What an episode sounds like

From day 7 of the demo family. Member lines are their real words, pasted in by code; the
host writes everything around them, and the counts come from the memory, worked out in code.

> **Host:** मंगलवार को वादा हुआ था — कल से दाल सीखूँगा, पक्का।
> **Host:** आज, पाँच दिन बाद, दाल बनी। और ब्रेकिंग खबर — जली नहीं।
> **Host:** अक्षय का 'कल' पाँच दिन में आया। पापा से एक दिन तेज़।
> …
> **Chhotu (own words):** Balls वापस मिलते ही आज फिर एक ball शर्मा जी के घर चली गई
> **Host:** कैलेंडर निकालिए। ये पाँचवाँ दिन है जब ball शर्मा जी के घर गई है।
> **Host:** छोटू का घर यहाँ है। Ball का घर शर्मा जी के पास।
> …
> **Host:** और अब... रिया। 3 दिन, कोई voice note नहीं। मम्मी, mic आपका है।
> **Mummy:** रिया!! तीन दिन! पूरे तीन दिन से कोई voice note नहीं!
> **Mummy:** Interview का result आया या नहीं, एक बार बता देती?!
> **Mummy:** बेटा, बस एक छोटी सी voice note भेज दे, मम्मी तेरी आवाज़ सुनकर राहत महसूस करेगी।

## How it works

```mermaid
flowchart TD
    A["🎙️ <b>Voice notes</b><br/>one short note per person"] --> B["📝 <b>Transcribe</b><br/>Saaras"]
    B --> C["🔍 <b>Facts and real quotes</b><br/>GLM 5.3, Sarvam 105B fallback"]
    C --> D["✍️ <b>Write 3 versions each</b><br/>GLM 5.3"]
    H[("🧠 <b>History</b><br/>past episodes")] --> D
    D --> E["✅ <b>Code checks + judge</b><br/>keep the best clean version"]
    E --> F["🔎 <b>Fact check</b><br/>Sarvam 105B"]
    F --> G["📻 <b>Voice the cast</b><br/>Sarvam TTS"]
```

1. **Transcribe.** Saaras turns each note into code-mixed text.
2. **Extract facts.** GLM 5.3 lists what happened (with Sarvam 105B as the fallback), the mood, any promise, and the
   speaker's most quotable words. Health, money, arguments and similar topics are marked
   sensitive and stay off air unless the member approves them.
3. **Write the show.** Code builds the structure: intro, one segment per person, hand-overs
   to Mummy, sign-off. For each segment the writer brainstorms joke angles, writes three
   versions, and a judge picks the best one that passes every check.
4. **Check it.** Plain code rejects versions that tell someone's news before naming them,
   invent a number, or leave a quote lead-in without its quote. Sarvam 105B then
   fact-checks the whole script; a rejected segment is swapped for the next-best version.
5. **Voice it.** Each line carries a speaker and a delivery (breaking, excuse, deadpan,
   howler, soft). Code maps those to voices and settings, and joins the clips.

## Languages

Families are spread across languages, so Gupshup FM works in **10 Indian languages**: Hindi,
Bengali, Tamil, Telugu, Kannada, Malayalam, Marathi, Gujarati, Punjabi and Odia (plus English).

- **Send a note in your own language.** Saaras detects the language on its own, and each
  person's quote stays in their own words; the host explains it in Hinglish around it.
- **Quotes are voiced in their own language.** Code detects the script of each line and
  switches to a voice that speaks it.
- **Read the episode in your language.** A "Read in" picker translates the script with
  GLM 5.3 via Sarvam, keeping the jokes, names and dish names intact. Each translation is
  saved, so it's paid for once.

All 10 languages were checked end to end (a note spoken in each language → Saaras → facts):
Saaras detected the right language **10 of 10** times, and the note was understood in **9 of 10**.
The miss is Gujarati, where ગોળ means both "round" and "jaggery" and Sarvam 105B picked the wrong
one. See [docs/languages.md](docs/languages.md).

Translation needed care: Mayura read "हलवा" (halwa) as "cone" in every mode, and Sarvam
105B often returned the lines untranslated. GLM translating the whole script with context
got the jokes right, with a code check that every line really comes back in the target
script.

## Engineering decisions

- **Every joke must come from something someone said.** Quotes are inserted by code, word
  for word from the transcript, and a quote that isn't really in the transcript is dropped.
  Numbers are checked against the facts in code, not by a model.
- **Each model gets the job it's best at.** On identical inputs, Sarvam 105B was precise but
  rarely funny, and GLM 5.3 (also served by Sarvam) wrote far better comedy but sometimes
  invented details. So GLM writes and judges the jokes, and 105B fact-checks the script and
  links memories. GLM also took over fact extraction after the 20-day evaluation showed
  105B dropping the twist at the end of a note, which is usually the punchline.
- **Pick whole segments, never cut lines.** Cutting a bad line left the next line without
  its subject ("…and went for a walk" — who?). Choosing between complete versions keeps every
  segment readable.
- **A joke bank teaches by example.** Sixteen short example segments show joke devices that
  work when spoken in Hindi (two facts side by side, understatement, mock-serious
  investigation). Each segment gets the three most relevant examples.
- **Spend is measured, not guessed.** Every API response is cached on disk, token use is
  logged per call, and an offline mode refuses any request that isn't already cached.

## Testing

Every check below was run on the real pipeline; the numbers are what came out, not targets.

| Test | What it checks | Result |
|---|---|---|
| **20-day evaluation** (`scripts/evaluate.py`, [days](data/eval_days.json), [results](eval/)) | 63 typed notes from 20 families and friend groups in 7 languages, including 10 private notes (failed exam, layoff, diagnosis, loan, breakup, anxiety, a fight) and number traps | Private news on air: **0 of 10**. Members left out: **0**. Invented numbers: **0**. See below |
| **Unit tests** (`python -m pytest`) | The plain-code guards: number check, unnamed subjects, invented quotes, stock catchphrases, private feelings, unusable notes flagged, access rules, recall rules, script detection, voice switching | **39 of 39 pass** |
| **Languages** (`scripts/language_check.py`) | For each language: Bulbul speaks the same note, Saaras transcribes it on auto-detect, Sarvam 105B extracts the facts | Language detected **10 of 10**; note understood in **9 of 10**. Gujarati ગોળ ("round" or "jaggery") was read as jaggery ([results](docs/languages.md)) |
| **Memory over three days** (`scripts/history_check.py`) | A test family where Papa makes a promise on day 1, Chhotu's ball goes next door three days running, and Riya has an interview | Day 3 recalls all three: the running joke with the exact count ("3 different days"), the promise, and the interview follow-up. The written episode uses all three. Same result on repeat runs |
| **Real recording** | A voice note recorded in Chrome on a laptop mic, through the app | Saaras detected Hindi and transcribed it accurately; Sarvam 105B extracted 6 facts, each with the speaker's exact words, none invented or wrongly held back |
| **Writer models** (same prompt, same 3 test days) | Which model writes the funniest script that stays true to the facts | **GLM 5.3** clearly funniest; Sarvam 105B accurate but flat; DeepSeek in between. GLM invents details more often, so 105B fact-checks it |
| **Translation** (4 approaches on the same lines) | Whether jokes, names and dish names survive translation | Mayura read "हलवा" (halwa) as "cone" in every mode; Sarvam Translate changed meanings; Sarvam 105B often returned lines untranslated; **GLM with the whole script as context** kept the jokes |
| **Six typed test days** (`data/day_*.json`) | Hostel friends, a wedding, sensitive plus good news, a contradiction, a quiet day | Used to tune the writer; each fix was re-run on all six days |
| **Voices** (`scripts/voice_test.py`, `scripts/howler_lab.py`) | Picking the cast, and making the howler sound angry rather than just loud | 8 howler versions compared by ear; short shouted bursts that get louder won. With Sarvam's latest TTS model, `<shout>` made it sound genuinely angry |
| **Demo video sync** | Whether each script line lights up when it's spoken | Every line within 0.02 s of its audio |

**Findings that changed the design**

- **Sarvam 105B works best with reasoning off for structured tasks.** With reasoning on, fact
  extraction sometimes returned placeholder facts (`"..."`), the memory linker returned empty
  answers, and the fact checker spent its whole token budget thinking. All three now run
  without reasoning and are reliable.
- **Cutting single lines breaks a script.** Removing a bad line left the next one without its
  subject ("…and went for a walk": who?). Choosing between whole versions fixed it.
- **Testing caught a real bug before users did:** transcription calls weren't sending the
  audio file's type, so voice notes recorded in the browser would have been rejected.
- **Cost:** a new episode costs about 8 credits (three versions per person, a judge and a fact
  check), measured from the token log. Translating an episode costs well under 1 credit and is
  saved after the first time.

**The 20-day evaluation**

Code scored every episode for private words, missing members and invented numbers, and then
I read all ~250 lines by hand.

| | Run 1 (105B extracts facts) | Run 2 (GLM extracts facts) |
|---|---|---|
| Private notes kept off air | 10 of 10 | 10 of 10 |
| Notes that were half private, half funny | 2 of 2 split correctly (Mummy's halwa aired, her diagnosis didn't) | 3 of 3, after a fix: "Ritu is very tired" had slipped through next to her held-back exam result |
| Members with news left out | 0 | 0 |
| Wrong details on air, found by reading | 5 small ones in ~250 lines: an invented habit, a made-up "from the market", a count of samosas, Nani's news told wrongly, Tamil "aunty" translated as "mother-in-law" | The 6 affected days re-run: those 5 fixed; 2 smaller slips remain ("for hours", "the shoes came today") |
| Punchlines lost in extraction | 3 ("the remote was in my hand", "rice and masala, but no biryani", Nani's news) | 0 on the same notes |
| Stock catchphrase in every episode | Fixed before the run | 0 |

What the evaluation changed:
- **GLM now extracts facts.** 105B summarised notes and dropped the final twist. On the same
  notes GLM kept every twist, and was just as careful with private news.
- **Feelings next to private news are private too.** If a note has private news, its sad or
  worried lines are held back with it (enforced in code).
- **The host no longer reuses catchphrases.** The prompt quoted example punchlines and the
  model copied one into nearly every episode. Devices are now described, not quoted, and code
  rejects the crutch.
- **Nobody is left out silently.** In a live test, one member's traffic-jam note came back from
  105B as an empty fact and he vanished from the show. Extraction now has a second model as a
  fallback, and a note the host can't use is flagged in the app.

## The cast

| Role | Says |
|---|---|
| Host | Everything except quotes and reminders |
| Mummy | Reminders, the plea to call, and the howler |
| Impression voices (male, female) | Each member's real quotes |

With beta access to Sarvam's latest TTS model, the cast also acts through emotion and
sound tags: the howler is shouted, breaking news is cheerful, excuses sound guilty. Without
it, the app falls back to Bulbul and expresses the same deliveries through pace, pitch and
loudness.

## Status

| Part | State |
|---|---|
| Fact extraction, quotes, sensitive-topic hold | Done |
| Show writer with checks, judge and fact check | Done |
| Voice cast and episode audio | Done |
| Web app: groups, members, record or type notes, make an episode | Done |
| 10 Indian languages: notes, voiced quotes, translated scripts | Done |
| Notice board of running jokes and promises | Done |
| Email sign-in (Supabase), private stations, invite links | Done |
| History: callbacks, promises, running jokes | Done |
| Silence reminders and the howler, with a scolder each station picks | Done |
| Demo family with seven days of history (public, read-only) | Done |
| Send to WhatsApp (suggested by another builder) | Done |
| 20-day evaluation and fixes | Done |
| Try it with no sign-up: guest sample stations that delete themselves after a day | Done |
| Line-by-line highlighting while an episode plays | Done |

## Deploy

The live app runs on [Render](https://render.com) (free web service) with a [Supabase](https://supabase.com)
Postgres database. `render.yaml` holds the build and start commands; the three secrets
(`SARVAM_API_KEY`, `DATABASE_URL`, `GUPSHUP_EXPRESSIVE_TTS_MODEL`) are set in Render, never committed.
Audio is stored in the database because free hosts wipe their disk on restart, and daily caps
on episodes, voicings and translations stop a public link from draining the API credits.

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env      # add your Sarvam API key (Supabase keys only for sign-in)
python -m uvicorn gupshup.app:app --port 8000
```

Open <http://localhost:8000>, create a group, add members, and send a note.

Other useful commands:

```bash
python scripts/write_show.py data/day_remote.json   # write a show from a typed test day
python -m pytest                                     # tests
GUPSHUP_OFFLINE=1 python scripts/write_show.py       # replay from cache only, no spend
```

## Project layout

```
gupshup/
  sarvam.py     API client: Saaras, chat models, TTS; disk cache and usage log
  facts.py      voice note -> facts and quotes
  history.py    memory: promises, follow-ups, running jokes, the notice board
  silence.py    who has gone quiet, and which reminder they get
  show.py       segment writer, judge, code checks, fact check, reminders and the howler
  audio.py      cast, deliveries, emotion tags, joining clips
  translate.py  reading an episode in another language
  pipeline.py   notes -> facts -> script -> audio (with line timings)
  stations.py   guest sample stations, removing members and stations
  app.py, db.py, auth.py, storage.py   web app, database, sign-in, audio storage and spending caps
data/           typed test days, the 20-day evaluation set, the sample family, the joke bank
eval/           evaluation results, both runs
scripts/        evaluation, demo seeding, demo and submission videos, live-database tools
```
