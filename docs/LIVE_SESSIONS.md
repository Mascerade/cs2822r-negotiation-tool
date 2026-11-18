# Live sessions

Keep NegotiAItor open at the table. It listens and transcribes. After every line the other side says, it updates three things:
- who you're really facing
- which prepared lessons are coming up
- the notes and the map

When you end the session, it writes notes and compares what you prepared for with what actually happened.

## What runs today

The **demo** (`npm run mock`, then **Go live** on Strategize) replays a recorded class session, the Red Cross Alpha / Global Relief referral negotiation of November 16, 2026. In that session the team expected to negotiate with C. but faced a harder-line new director. The demo replays the real transcript, with each line already labeled, through the same code the real feature would use:

- `frontend/src/lib/live.ts`: turns labels into persona shares (softmax over accumulated evidence), lessons that came up, notes, map changes and the deal point. This is pure code: the model labels and code decides, as everywhere else in the app.
- `frontend/src/components/LiveSession`, `PersonaBars`, `LiveDebrief`: the screens.
- `frontend/src/api/liveTypes.ts`: the line and label format a real labeler must return.

The script (`frontend/public/mock/live.json`) is a recording of real people, so it stays out of git, like the demo fixture. Get it from the team folder.

**The real app:** `api.liveSession` returns 501 and the Go live button is hidden until the pieces below exist.

## What the real version needs

| Piece | Choice | Why |
|---|---|---|
| Audio in | Browser `getUserMedia` (laptop mic on the table); Chrome tab audio via `getDisplayMedia` for video calls | No install. A desktop app comes later, if we need system audio or background capture. |
| Speech to text | **AssemblyAI** streaming (`assemblyai-stt-3-7-realtime`, `speaker_labels: true`, `max_speakers: 4`) | Speaker labels while streaming, final per turn, which matches "label each finished line". About $0.42 per hour including diarization, with up to 100 keyterms included for names like "Northville". Zero retention if you opt out of training; SOC 2 and HIPAA BAA. Temporary browser tokens keep the key on the server. |
| Fallback | **Deepgram** Nova-3 streaming (`diarize=true`, `mip_opt_out=true`, keyterms) | Mature streaming API with a speaker on every word, and a short-lived JWT for the browser. About $0.49 per hour. Not Deepgram Flux, which has no diarization. |
| Labeler | **Claude Haiku 5.5**, one call per finished line (persona weights, lessons, notes, map changes) as structured output | Fast and cheap at $0.10 / $0.50 per million tokens. Sonnet has already done the heavy reading, so Haiku only labels against fixed personas and lessons, which is the kind of work it did well in `docs/MODEL_STUDY.md`. Well under $1 per hour. |
| Notes and debrief | Haiku 5.5 live; Sonnet 5.5 once at the end for the final notes | The end-of-session write-up is worth the stronger model. |
| Server | A FastAPI WebSocket for labels in and state out (same event-log pattern as cases), plus an endpoint that mints the provider token | Audio goes from the browser straight to the provider; only text reaches our server. |

**Ruled out:**
- **OpenAI realtime transcription:** no speaker labels while streaming, and $1.02 per hour.
- **Gladia and Google Chirp 3:** diarization works only on recorded batches.
- **Browser Web Speech API:** free, but it can't tell speakers apart.

**Baseten** can serve streaming Whisper with diarization, but only as a dedicated GPU deployment: no per-hour price, sales-led scaling, and no keyterms. It's worth considering later for high volume or strict data control. For a first build, it's more work and less certain cost than AssemblyAI.

Prices and features are from the providers' official pages, checked on 2026-11-18; recheck before building. AssemblyAI's 3.7 model shipped on 2026-11-17, so keep `universal-3-6-pro` behind a config switch.

## Before using it in a real negotiation

- Everyone at the table must agree to be recorded. The other side's words go to the transcription provider.
- Check that the course allows AI help during the simulation.
- Close the provider connection when you pause: AssemblyAI bills for idle connection time.

## How to tell if it works

Replay past simulations line by line. We know which persona each counterpart was assigned, so we can measure:
- how often the bars land on the right persona
- how many lines it takes to get there

Then run it live in Simulation 5, and compare the debrief's "prepared vs what happened" with the team's own notes.
