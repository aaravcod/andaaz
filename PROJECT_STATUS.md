# Andaaza project status

The app runs locally with a React client and a Python FastAPI server. PostgreSQL
holds accounts, sessions, lessons, recordings, progress, questions, ratings and activity.
Node is used for frontend builds only. The existing interface uses custom CSS.

## Original development plan

| Stage | Status | What works and what remains |
| --- | --- | --- |
| 1. Portals, API and database | Working locally | Elder and learner signup, login, logout and server-side permissions. One role per email. One-time recovery keys can be created in advance. Optional email alerts verify the address. Signup itself does not require mailbox verification. |
| 2. Capture and transcription | Working locally | The studio supports five-minute recordings, local preview or live Saaras v4 captions. Hands-free streams detected speech through a FastAPI WebSocket. Opening turns allow five minutes, later turns one minute. Audio and finalized opening transcripts persist together. Replies and TTS still follow turn boundaries. |
| 3. Follow-up interview | Working locally, five follow-ups | Sarvam asks up to five adaptive questions. Bulbul reads prompts automatically in hands-free mode or on request. Elders can dictate, correct or type responses, resume saved turns and select which answers to publish. Hands-free mode detects speech during AI playback and cancels queued audio on interruption. |
| 4. Lesson extraction | Working locally | Sarvam extracts steps, sensory cues, prerequisites, tips, examples, decisions, mistakes and warnings. The final interview answer triggers a rebuild. Published quotes point to the original transcript or interview answer and character range. Elder edits are labelled. Timestamped excerpts are available when word alignment succeeds. |
| 5. Review and approval | Working locally | Private drafts and recordings, editable review and explicit publication. Elders can save partial edits privately, revise their published steps, cues and practice, inspect older versions and restore earlier sources. |
| 6. Playback | Working locally | New WAV recordings and individual interview answers support timed, opt-in excerpts for steps, cues, practice, notes and interview sources. The full opening recording accompanies publication. Legacy lessons without word timing do not have automatic clips. |
| 7. Grounded learner questions | Working locally | The companion uses published steps, signs, interviews, practice feedback, the latest 12 approved replies and up to six older matches. The last three learner questions help resolve follow-ups. Missing evidence offers a teacher handoff. Source relevance is model-selected and may be imperfect. |
| 8. Narration | Working locally | Bulbul v4 Flash reads lessons, prompts, translated evidence, practice, drafts, inbox replies and admin reviews. Optional voice announcements for elders and learners play in a visible tab. PostgreSQL caches published narration and generic alerts, and tracks playback separately from unread status. Approved original feedback takes priority. |
| 9. Practice | Working locally | Learners can choose an option, type, dictate, or practise hands-free. Sarvam evaluates the decision and reasoning separately. One previous partial response is available for a follow-up. Analytics records anonymous free-form verdicts. Private progress stores the practice stage, attempt count, lesson version and date without answer text. My learning suggests reviewing signs, explaining the decision, continuing a lesson or returning for weekly practice. |
| 10. Elder inbox | Working locally | Only the originating teacher can answer. Text and optional original voice replies become lesson Q&A without a learner name. In-app alerts, unread counts and open discussions update every four seconds while visible. PostgreSQL queues opt-in Web Push and email alerts for elders and learners. Chrome background delivery passed. Email verification and alerts passed with a local SMTP inbox. External delivery needs provider settings. |
| 11. Search and analytics | Working locally | Indexed PostgreSQL search, categories, saved steps and tips, lesson bookmarks and account progress. The admin dashboard shows lesson performance, daily activity, session and source reviews, question priority and learner ratings. Full-text results exclude private answers and transcripts. |

## Scope of verification

- Automated API tests exercise roles, session revocation, malformed submissions,
  account isolation, draft caching, cue evidence, publication, question ownership, hands-free capture and free-form grading.
- The PostgreSQL check runs the API in a rolled-back transaction. Run
  `python -m backend.check_postgres` using the project environment after startup.
- The browser smoke test uses a temporary SQLite database and fake microphone.
  The live checks use synthetic speech. The multilingual suite exercises Hindi
  and Roman-script Hinglish in both roles. Real microphones, speaker echo and
  regional accents still need separate evaluation.

## Data and deployment

Local authentication replaces anonymous access. Historical anonymous data
remains separate from registered accounts. No private data is assigned to the
first person who registers. Recordings currently live in the database.



## Delivery scope

The original eleven development stages are implemented for a local web demo.
The capture gateway, processing, user API and delivery worker all run in Python.
The frontend uses React, Vite and existing CSS. The app includes four example
lessons. New teaching material comes from users. Tests use synthetic recordings.

- A Dockerfile and Compose configuration support separate local packaging and
  a fresh PostgreSQL database. No public deployment has been made.
- A private S3-compatible mirror can be enabled for published audio. Reads
  validate content against PostgreSQL. Integration checks use simulated S3.
- Live SMTP and an actual cloud bucket require provider configuration.
  Evaluate real elder recordings, accents and accessibility before a pilot.
  Hosting, TLS, shared throttling, consent and retention procedures, backup
  scheduling and disaster recovery still need operational decisions.
- The architecture labels native mobile apps, multi-stage curricula,
  collaborative editing, a broader community, additional adaptive scenarios,
  vector search at scale and opt-in voice cloning as later features. The web
  demo uses original recordings and generic Sarvam speech. It does not clone
  anyone's voice. Practice adapts to recent performance, but there
  is no long-term personalized curriculum.


## Verification of the current build

- 35 automated tests across backend.test_api and backend.test_library.
  The practice regression covers two-turn answers with combined and separate
  quotations, including rejection of invented evidence.
- Rolled-back PostgreSQL workflow covering live Sarvam extraction, full-text
  search, permissions, revision conflicts, recovery and restoration of sources.
- Desktop and mobile Chrome checks with synthetic users and test recordings.
- Simulated S3, including the mismatched object fallback. Real cloud credentials
  were not used. The backup rehearsal used schema only.
- Docker image built and exercised with a disposable SQLite database.
  The local running app uses PostgreSQL. The Compose file passed configuration
  validation. Public hosting and a complete hosted restore remain unverified.

### Pre-deployment test run · 26 December 2026

All 35 unit tests, nine PostgreSQL command variants and fourteen Chrome
workflows passed after rerunning the two initially failing browser checks.
The hands-free grading test now checks separate decision and explanation
turns. The multilingual test selects the localized logout action explicitly.
The browser tests ran in isolated profiles with synthetic speech. Sarvam and
Chrome Web Push were live. Mail and S3 used local test infrastructure.

The three-language announcement and narration checks passed. A 37.4-second
live stream produced 76 partial transcripts and nine segments. The stored
audio round-trip and approved feedback sample check passed. PostgreSQL
test records were rolled back. The rebuilt container started successfully
with Uvicorn and a disposable database. No public release was performed.
