# Andaaza

For the hosted app, see [Deploy to Vercel with Neon](VERCEL.md).

Double-click Start-Andaaza.cmd on Windows, then visit http://127.0.0.1:8000/.
Keep the terminal open while using the app. Press Ctrl+C there to stop it.
The launcher uses Python and the existing frontend build. On a fresh checkout
install Python 3.12+ and Node 22.12+ with npm first. Node is used only to
build the React client. FastAPI serves both the client and /api.
See http://127.0.0.1:8000/docs for the API.

See [Testing Andaaza](TESTING.md) for the automated checks and manual acceptance checklist.

## Local configuration

Copy .env.example to .env if missing. Keep secrets out of frontend files and Git.
Set SARVAM_API_KEY in .env and refresh the page to enable optional drafting.
An environment variable overrides the file. No key is needed for manual publishing.

Set DATABASE_URL in .env to a PostgreSQL URL. Restart after changing it.
Without a URL the app uses backend/app.db (SQLite). Startup creates the
application tables and seeds four examples in an empty library. Changing
databases does not migrate existing data.

## Accounts

Use Sign up to choose Elder or Learner. Each email belongs to one role.
Log in with email and password. Use the profile menu to log out on a shared
device. Passwords use Argon2id. A session lasts seven days and its opaque
cookie is HttpOnly and SameSite Strict. Logout revokes that session.
API clients must include the X-Andaaza header with value 1 on writes.
Prior anonymous profiles are retained separately. No new account automatically
claims recordings or progress from an old browser cookie.

This is a local demo. Before public deployment add verified account recovery,
email verification, HTTPS, shared rate limits, production storage and backups.
The login throttle is per process. Signup allows either role without proof of age.

## Admin dashboard

After first startup, double-click `Create-Admin.cmd` or run
`.\.venv\Scripts\python.exe -m backend.create_admin` in a trusted local terminal.
Use a new email and a password of 12–128 characters. Existing accounts keep
their role. Log in through the usual login screen with those credentials.
The admin dashboard is in English. Use Refresh to fetch new data.

The overview shows current counts across the library. A start is one
learner with progress on one lesson. Restarting a finished lesson changes
current completion. The 7, 30 and 90 day charts count events by UTC date,
starting when this update is installed. Earlier records have no dates.
Repeated finishes count again. Practice includes free-form evaluations
only. Companion counts reflect whether approved sources were found.
The event log stores a day, lesson ID and event type, without user identity,
voice or question text.

Open Lessons to inspect published sources. Sessions lists every recording.
An elder can allow review of a generated draft including its transcript,
recording and saved interview answers. Unchecking the box or publishing
ends access to the unpublished draft. Published recordings remain playable.
Questions can be prioritized in the teacher's inbox. The question text
stays private until the teacher answers. Feedback shows one current rating
per learner per lesson and optional comments without account information.

## Try the workflow

1. Sign up as an elder, choose Share a skill, and explain a decision in up
   to five minutes. Save privately to persist the clip under this account.
2. Write three steps or send the clip to Sarvam. Sarvam processing and the
   voice input buttons send speech to the provider and can use credits.
   Review the transcript, cues, follow-up and practice decision. Add your
   answer by voice or text and edit any incorrect suggestions before approval.
3. Publish, then sign up with a separate learner email. Browse the lesson,
   play its source audio, tap a highlighted sense and try the decision.
   Say one or two or tap a choice. Wrong answers play the approved original
   feedback if available. Otherwise the choice player uses Sarvam Bulbul.
4. Ask the lesson companion or send a question directly to the teacher.
   Open the elder's bell or Questions to reply. The learner's bell links
   to the answer, which also appears in an open lesson.
   Starter lessons have simulated teachers and no inbox.
5. Open Rate this lesson to leave or edit a 1–5 star rating and a correction.

### Notifications and voice replies

The bell shows new questions and replies from the time notifications were
enabled. Visible pages check every four seconds and on focus. Read status
follows your account. Open an alert, mark it read beside the question, or
mark all as read. Open **Push and email alerts** under the bell to opt in
to either channel. Elders receive new question alerts, learners receive
reply alerts. Both omit the question, transcript and recording.

**Voice announcements** are optional and independent of push and email.
Under the bell, enable **Voice announcements** to hear a short Sarvam Bulbul
message for unread questions or replies, including any waiting when you
enable it. Open Andaaza in a visible tab. Speech waits for the microphone
and other audio to finish. If the browser blocks autoplay, select **Play
announcement**. Use **Stop announcement** to skip it. Neither listening nor
skipping clears unread badges. PostgreSQL stores account preferences,
playback receipts and the generic clips in each language. No question or
answer text is sent for these announcements.

**Background delivery** requires the Python server and PostgreSQL running.
The server queues deliveries with the question or reply, checks every three
seconds and attempts delivery up to five times. Push needs browser permission
on localhost or HTTPS. It works with the tab closed where browser and OS
settings allow. Signing out or session expiry stops that browser's alerts.
Enable it again after login. Keep the generated private key
`backend/.vapid.pem` private and backed up. Changing it requires resubscription.
Set VAPID_SUBJECT to your contact mailto address before deployment.

**Email setup** uses the SMTP settings in `.env.example`. Copy those settings
to `.env`, uncomment and fill them with your provider's values. Use
`starttls` on port 587 or `ssl` on 465 as directed by your provider. Set
APP_URL to the address your recipients use. The local address only works
on this computer. Restart the server. In the bell settings request a
six-digit code, then enter it within ten minutes to enable account-wide
email. Use the same settings to disable alerts.

Elders can record up to 60 seconds, listen back and correct Sarvam's
transcript. The saved recording stays private until the elder checks the
sharing box and selects **Add answer to lesson**. This shares the entire
note with signed-in lesson readers. Publishing text alone deletes the draft
audio. The approved answer immediately becomes a source for future companion
questions. The original lesson steps stay unchanged.

### Knowledge and sources

Sarvam proposes passages from the original recording transcript and saved
interview answers. On the last answer the server rebuilds the draft. Use
Rebuild from interview to retry or update an older draft. Unmatched steps
are left blank for the elder. Check wording and context before publication.
Text matching verifies the passage, while the elder checks its meaning.

Choose the notes to publish and review the difficulty and practice scenario.
Unanswered review questions stay private. Explicitly allow interview excerpts
or approve the corresponding full answers. The initial recording is shared
when published. A source displays the recording ID, answer number when
applicable and character range in the original text. The API uses zero-based
positions with exclusive ends. Audio clip times are shown separately.
Previously published lessons keep their existing content.

Run `.\.venv\Scripts\python.exe -m backend.check_postgres --live` to
test final extraction with a synthetic transcript and live Sarvam credits.
Test records are rolled back. Other model calls in this check use fixtures.

### Language selection

Choose English, हिन्दी, Hinglish, தமிழ், বাংলা, తెలుగు, मराठी, ગુજરાતી,
ಕನ್ನಡ, മലയാളം, ਪੰਜਾਬੀ, ଓଡ଼ିଆ or অসমীয়া at sign-in or in the app header.
Changing the language reloads the page. Save any unfinished draft first.
The browser remembers your selection.

Under your profile, enable **Detect spoken language automatically** if you
want to speak in another language while keeping the selected interface and
response language. This setting applies to new microphone sessions and
uploads. English already uses automatic detection. For Hinglish, Sarvam
returns Roman transliteration. For the most predictable recognition, select
the language you will speak and leave automatic detection off.

Assamese supports text and speech input. Sarvam Bulbul does not currently
offer an Assamese voice, so generated narration uses an English translation.
Original recordings play without translation. Odia uses the locale `or`
in the app, `or-IN` for live streaming and `od-IN` for REST and narration.

Tamil (ta-IN) supports “மீண்டும் சொல்லுங்கள்” to repeat, “காத்திருங்கள்” to pause
and “நிறுத்துங்கள்” to stop. Bengali (bn-IN) uses “আবার বলুন”, “একটু থামুন”
and “বন্ধ করুন” for the same actions.
Hindi uses Devanagari and Hinglish uses Roman script. The UI, starter
lessons, spoken prompts, interview drafting and practice feedback follow
the selected language. Existing drafts keep their original wording.
For published user lessons in another language, choose Translate lesson.
Inbox questions and replies can also be translated on demand using Sarvam.
Translations are for reading and do not replace original text or recordings.
Check the original before relying on any machine translation. Some technical
errors may still appear in English.

### Longer recordings

Use Chrome or Edge on localhost or HTTPS. The studio records up to five
minutes of mono PCM at 16 kHz. A full recording is about 9.6 MB.

- **Start recording** keeps the WAV local for playback, download or discard.
  Save privately to upload. Requesting a draft sends the recording to Sarvam.
  Long WAVs are divided near quiet points into requests of up to 28 seconds.
- **Live recording** sends audio continuously, including pauses, to Sarvam
  through FastAPI. Captions can change until finalized. Stop recording to
  save the WAV and final transcript privately together. At five minutes the
  recording stops automatically. Keep the studio open until saving completes.
  If transcription fails, download the local backup before closing the studio.
  Check for an existing recording before saving a duplicate.

Both live modes incur Sarvam charges. If upgrading an existing Python
environment, install the updated requirements and restart FastAPI.

### Hands-free conversations

Allow microphone access on localhost. Use headphones in a quiet room.
Starting a hands-free session sends speech automatically to Sarvam and
can use API credits. The browser listens during hands-free playback.
Speaking over the AI stops its audio and starts capturing your turn. A rolling
buffer of about 420 ms helps retain the first word. Only a detected turn with
its short lead-in is submitted. Headphones reduce false triggers from echo. A pause of about 1.35 seconds ends a turn.
Opening elder turns allow five minutes. Other turns allow 60 seconds and
submitted interview, practice and question text is limited to 1200 characters. Twelve
seconds without speech pauses the session.

- **Elder** — Open Share a skill and select Hands-free interview. Explain
  the skill and answer the follow-ups. The opening recording and saved
  interview answers stay private unless you allow admin review or publish them.
- **Learner** — Open a lesson and select Hands-free conversation to ask
  questions and hear sourced answers. Sending a question to the teacher
  still takes an explicit click.
- **Practice** — On a lesson with a decision, select Hands-free practice.
  Explain what you would do and why. A partial answer prompts for more
  detail. A correct answer ends the loop. You can also dictate, edit and
  submit a response with Check my answer. AI grading is advisory.

Say *repeat*, *pause* or *stop* on its own. You can also use *दोहराओ*,
*रुको*, *बंद करो* or *dobara bolo*, *ruko*, *band karo*. The onscreen
controls also work during playback. Pausing or stopping releases the mic.
An already submitted turn may still finish processing on the server.
Interruption detection is local. Speech streams through an authenticated
WebSocket. If streaming is unavailable, hands-free can retry the recorded turn
over HTTP. The AI responds after the final transcript. Manual playback outside hands-free mode does not
activate the microphone. Background noise or long pauses can affect turn detection.

### Voice interviews and lesson questions

After generating a draft, use **Listen with Sarvam** to hear the current
question. Record an answer (up to 20 seconds) or type it. Review transcription
before selecting **Save and continue**. Sarvam uses the original transcript
and saved answers to ask the next question, up to five turns. **Save and finish**
stores the current answer and triggers a final extraction instead of asking
another question. Reopen a saved recording
to resume. Only checked interview answers are included in the lesson. Review
the separate sensory fields, steps and practice decision before publishing.
Spoken interview answers are stored as separate private recordings.

### Original voice clips

The studio requests Sarvam word timings for new uploads and live interviews.
The server keeps the opening WAV on the recording and saves each spoken answer
and its timing data in PostgreSQL in `voice_takes`. A dictated take is private
while awaiting submission. Recording again replaces that pending take. Saving
a typed response without a take or publishing without submitting the pending
answer discards that pending audio. Deleting an unpublished session removes
its takes. The studio lets the elder play each answer under its question.

Before publishing, open **Review voice clips**. Listen through the beginning
and end of each proposed clip. Speech recognition boundaries are estimates.
Select only the clips you want learners to hear. Select the corresponding
text too, including permission for interview excerpts where applicable.
For spoken practice feedback, select **Practice feedback** and keep the
matching explanation. Practice playback uses the approved original voice
even when the displayed text is translated. If autoplay is blocked use the
audio control. The full opening recording still accompanies a published
lesson. Review permission alone never exposes private follow-up audio.

Clip positions are relative to each recording, counted in 16 kHz mono PCM
frames with an exclusive end. The public endpoint serves only the approved
range. No caller-supplied times are accepted. A typed or edited answer,
absent or inconsistent word timings, or an old recording without timings
may have no eligible clip. Original voice clips do not use voice cloning.

Learners can use **Ask companion** with text or a dictated question. The
companion sends the question, up to three previous questions and published
lesson evidence to Sarvam. It returns up to three source passages. The model
selects the source IDs and the backend supplies the exact quotes. This excludes
unpublished interviews, pending questions and private recordings. Closing the
lesson clears the current companion chat. The direct teacher button sends a
question to the elder inbox. Example lessons have no teacher inbox.

### Bulbul narration

Open a lesson and select **Listen to lesson** for a sequence of the title,
introduction, steps, cues, notes and approved interviews. Pause, resume,
stop or choose 0.75×, 1×, 1.25× or 1.5×. Narration does not advance
learning progress. Separate controls read the current step, a sign, a
practice scenario or both choices. Feedback stays separate from the
lesson sequence so the correct decision is not read ahead of practice.
Hands-free prompts support interruption. Manual narration uses buttons.

Elders can select **Listen to draft** to hear current form values and
selected interview answers before publishing. The inbox can read a question
or a proposed answer. Admins can listen during lesson and source review.
Generated audio is separate from the original recording controls.

Speech uses Bulbul v4 Flash. On first playback the app sends text to Sarvam,
which can use API credits. The first request for each verified published
passage stores a WAV in `lesson_audio` by lesson, language, model and content
digest. A matching replay uses PostgreSQL. The API returns
`X-Narration-Cache` with `hit`, `miss` or `private`. Drafts, unanswered
questions, on-demand translations that differ from stored lesson text and
ad hoc prompts are played without storing their generated audio. If Sarvam
is unavailable, saved narration and original clips remain playable; new
speech can be retried. Chrome may require a click to start audio.

See [Project status](PROJECT_STATUS.md) for the original roadmap.

## Development

From the project root in PowerShell, with dependencies installed by the launcher:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

For frontend live updates, run npm.cmd run dev inside frontend in another terminal.
Vite proxies /api to port 8000. Run npm.cmd run build there after changes to
update the version served by FastAPI.

```powershell
.\.venv\Scripts\python.exe -m unittest backend.test_api -v
# Optional Chrome smoke test with synthetic audio and a temporary database
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m backend.smoke
```

## Live Sarvam check

On Windows with Chrome, Playwright and a configured SARVAM_API_KEY, run
`.\.venv\Scripts\python.exe -m backend.smoke --live` from the project root.
This sends synthetic English gardening clips and questions to Sarvam for
transcription, drafting, follow-ups, speech synthesis and evidence selection.
These calls use API credits. Chrome uses a simulated microphone.
The script prints the transcript and draft, publishes to a temporary database,
and checks playback. Run without --live for the offline manual flow.


To test automatic microphone turn detection in Chrome using synthetic English
audio, use `python -m backend.smoke --live --hands-free` in the virtual environment.
The test sends synthetic clips and text to Sarvam and uses API credits.
It runs against an isolated temporary database.

Run `python -X utf8 -m backend.smoke --language-ui` for a mobile Chrome
check of both roles in all 12 non-English modes without Sarvam calls.
To exercise signup, interruption, transcription and grading in languages
with synthetic speech available, including companion retrieval and interviews, use
`python -X utf8 -m backend.smoke --live --languages`. This uses Sarvam credits
for synthetic test speech and live model calls. No personal recordings are used.

## Save work, revise and search

- In the studio, **Save edits and finish for now** keeps incomplete steps,
  title, category, signs and practice text in the elder's account. Reopen the
  private recording to resume. Recheck consent for notes, answers and clips.
  Generating a new draft can replace earlier manual edits.
- Open one of your own published lessons and choose **Edit lesson and view
  history**. Publishing changes archives the previous version. Reworded
  passages become teacher edits without stale quotes or clips. Restoring an
  older version creates another version and restores its approved references.
  Q&A and learner progress stay with the lesson. Reload a previously open
  library to see another user's latest revision.
- Search matches published material and answered questions. PostgreSQL uses
  GIN indexes with the simple text search configuration. Matching passages
  can include approved clips. Learners can select **Save tip** beside a step
  or extracted note and return to its current wording under **Saved**.
- Open **Profile → Recovery key** while signed in. Confirm your password and
  keep the key in a private password manager. Generating a replacement
  invalidates the previous key. **Forgot password?** uses that key once and
  revokes all sessions. It cannot help if you never saved a key.

## Optional storage and containers

PostgreSQL remains authoritative. To mirror approved audio on playback, set
S3_BUCKET to a private bucket and supply IAM credentials or the AWS settings
in .env.example. Use a custom HTTPS S3_ENDPOINT only for compatible providers.
Grant read and write to the andaaza/published/ prefix, with permission to
distinguish a missing object. The application copies published recordings,
approved excerpts, released replies and verified lesson narration when
requested. It excludes private recordings and drafts. An unavailable or
mismatched mirror falls back to PostgreSQL. Configure retention in the
bucket separately, as revisions do not purge old objects.

Docker Compose creates an independent database. Set POSTGRES_PASSWORD to
a new URL-safe value in .env and run `docker compose up --build` from the
repository root. Open http://127.0.0.1:8080/. The local app on port 8000
retains its existing database. Compose persists data and the push key in
named volumes. Stop with `docker compose down`. Compose passes the optional
Sarvam key. Add optional provider variables to the app service explicitly
if desired. The final image serves the React build through Python.

For a hosted container, configure DATABASE_URL, APP_URL with the exact public
HTTPS origin, SARVAM_API_KEY and a persistent writable /data volume. The
health endpoint is /api/health. Forward WebSocket upgrades and the original
Host header. Trust proxy headers only from your reverse proxy. Back up the
database and VAPID key securely and rehearse restores before public use.

## My learning

The learning path prioritizes missed signs, explanations, incomplete lessons
and weekly review. Within a stage it orders beginner lessons before advanced
ones. A correct choice leads to explaining the decision. After a correct
explanation and all three lesson steps, review returns in seven days.
Only the account, lesson, version, attempt count, next stage and date are
saved for practice progress. An edited lesson starts a new practice record.

## PostgreSQL backup

Run `.\.venv\Scripts\python.exe -m backend.backup --schema-only rehearsal.pgdump`
to check the schema without account or audio data. Omit `--schema-only` and
use a new, protected output path outside the project for a full backup.
The command uses PostgreSQL client tools and refuses to overwrite an archive.
Keep it in encrypted storage. Catalog validation does not prove restoration.
Rehearse with pg_restore in a separate empty database with outbound mail and
push delivery disabled. Preserve the VAPID key separately.
