# Andaaza acceptance checklist

Use this to check a build before a demo. Record the build, browser, device,
language and result for each section. For a failure, note the first failed
step, expected result and actual result. Keep credentials and personal audio
out of bug reports.

## 1. Set up

- [ ] Open PowerShell in `D:\PROJECTS\andaaz`. Check that the local
  `.env` contains DATABASE_URL for PostgreSQL and SARVAM_API_KEY. Do not print
  or commit the values. Restart the app after changing the database.
- [ ] Open [the local app](http://127.0.0.1:8000/). If it is down, double-click
  `Start-Andaaza.cmd` and leave its window open. If the frontend changed since
  the last build, run `node frontend/node_modules/vite/bin/vite.js build frontend`
  from the project root with the existing dependencies, then refresh.
- [ ] Use Chrome with microphone permission. Begin in a quiet room with
  headphones. Use separate Chrome profiles or log out between roles.
  Ordinary tabs share the login.
- [ ] Use a test database for manual testing if possible. Manual accounts,
  published lessons, recordings, questions and ratings persist. Use invented
  examples and a recording you have permission to share. Publication makes the
  full opening audio available to signed-in users.

## 2. Automated regression checks

Run one command at a time. A passing command exits with code 0. Stop on a
traceback. The initial 401 for /api/auth/me is expected when signed out.
The browser checks require Chrome, Playwright and a free port 8484. They
start a separate server using temporary SQLite. Leave port 8000 running.

For delivery checks, install test dependencies with
`& .\.venv\Scripts\python.exe -m pip install -r requirements-test.txt`.
The PostgreSQL alert test rolls back, captures mail on loopback and simulates
push provider responses including a transient failure and an expired device.
The Chrome alert test uses a disposable profile. Add `--live` to
`backend.smoke --alerts` to send one Web Push notification to that profile
through Chrome's push service. No real email recipients are contacted.

```powershell
Set-Location 'D:\PROJECTS\andaaz'
$py = '.\.venv\Scripts\python.exe'
& $py -X utf8 -m unittest backend.test_api backend.test_library -v
& $py -X utf8 -m backend.check_postgres --library
& $py -X utf8 -m backend.smoke --library
& $py -X utf8 -m backend.check_postgres
& $py -X utf8 -m backend.smoke
& $py -X utf8 -m backend.smoke --narration
& $py -X utf8 -m backend.smoke --notifications
& $py -X utf8 -m backend.smoke --announcements
& $py -X utf8 -m backend.check_postgres --alerts
& $py -X utf8 -m backend.smoke --alerts
```

The unit suite checks APIs, permissions and simulated storage. PostgreSQL
checks initialize missing schema objects and roll back test records. Chrome
checks use separate temporary databases. An intentional simulated push failure
tests retries. A simulated storage mismatch tests the database fallback.

### Optional live checks that spend Sarvam credits

Run in the same PowerShell window. These send synthetic examples to Sarvam.

```powershell
& $py -X utf8 -m backend.check_postgres --live
& $py -X utf8 -m backend.check_postgres --notifications
& $py -X utf8 -m backend.check_postgres --announcements
& $py -X utf8 -m backend.smoke --live --announcements
& $py -X utf8 -m backend.smoke --live --notifications
& $py -X utf8 -m backend.smoke --live
& $py -X utf8 -m backend.smoke --live --hands-free
& $py -X utf8 -m backend.smoke --live --languages
& $py -X utf8 -m backend.smoke --live --recorder
& $py -X utf8 -m backend.check_postgres --stream
& $py -X utf8 -m backend.check_postgres --voice
& $py -X utf8 -m backend.check_postgres --narration
& $py -X utf8 -m backend.smoke --live --narration
```

The first exercises live final extraction and persisted references in a
rolled-back PostgreSQL transaction. Other model calls in that check use
fixtures. The remaining tests cover English voice capture through publication,
hands-free practice and conversation, then Hindi and Hinglish. Live outputs
vary. Investigate missing quotes, changed meaning or invented details even
when the request succeeds.

## 3. Accounts and access

- [ ] Register an elder and a learner with separate test emails and passwords
  of at least 12 characters. Try a duplicate email, an incorrect password and
  a password shorter than 12 characters. Each invalid attempt should fail.
- [ ] Refresh after login. The same role should remain signed in. Log out and
  refresh. The login screen should return.
- [ ] For a new admin use `Create-Admin.cmd` locally with a third address,
  then sign in normally. Public signup should offer only learner and elder.
- [ ] Visit [dashboard data](http://127.0.0.1:8000/api/admin/dashboard)
  while signed out, as a learner, as an elder and as admin. Expect HTTP
  401, 403, 403 and 200 respectively. Use Chrome's Network panel for status.
  Record the starting dashboard totals for comparison.
- [ ] In the elder and learner profiles create a **Recovery key** after
  confirming the password. Keep it private. From a different browser profile
  use **Forgot password?** to reset the test account. Verify the old session
  is signed out on the next protected request, the old password and used key
  fail, and the new password works. Generate a replacement key.
- [ ] In both accounts open the bell. Enable **Voice announcements** and
  **Push and email alerts → Enable push**. Use normal browser profiles.
  Allow notifications in the browser and OS. Leave email off without SMTP.

## 4. Elder capture and extraction

- [ ] Choose **Share a skill → Start recording**. Say the following in
  under five minutes, stop, play it back and choose **Save privately**.

> First fill a pot with soil. Plant basil seeds just below the surface.
> Water gently until the soil feels damp.

- [ ] Close and reopen the studio. The recording should be available to this
  elder. Choose **Send to Sarvam for a draft**. Check the transcript, steps,
  touch cue and follow-up. Reject fabricated senses or instructions. Missing
  evidence may leave a step blank for the teacher.
- [ ] Choose **Listen with Sarvam**, then dictate “I press the soil with
  my thumb. If it sticks, I stop watering.” Check the transcript and choose
  **Save and continue**. The next question should use the new detail.
- [ ] Reopen the saved interview. On another turn say “I wait until the
  soil dries before watering again.” Choose **Save and finish**. The lesson
  should rebuild. If extraction fails the answer should survive for retry.
- [ ] Review the notes, practice decision, difficulty and private open
  questions. Inspect **Source references**. Match an excerpt against the
  original passage and its answer number. Positions refer to characters.
  Check negations and conditions by ear. A quote match cannot verify meaning.
- [ ] As admin, check **Sessions**. The private session should show metadata
  only. Enable admin review as the elder, refresh the admin view and check
  the transcript and recording. Revoke access, close the admin review and
  refresh. Reopening the private content should be blocked.
- [ ] Give the draft a unique title such as **Basil thumb test QA 01**.
  Change a step, select **Save edits and finish for now**, reload and reopen
  the private recording. Check the text survived. Confirm a learner cannot
  find that title yet. Recheck the sharing choices before publishing.
- [ ] Before publishing, rewrite one step in your own words and keep one
  exact quote. Select only the notes you want. Approve interview excerpts
  used by the lesson or remove them. Leave an unrelated full answer unchecked.
  Open **Review voice clips** when available. Listen before selecting the
  timed clips, including practice feedback if available. Fill required fields,
  select **Approve and publish** and confirm exactly one library entry.
- [ ] Create a separate throwaway private recording, delete it and check it
  stays gone after refresh.
- [ ] Choose **Live recording** and talk for at least 35 seconds with pauses.
  Verify captions appear before you stop. Stop, wait for saving, reload, reopen
  and check the first and last sentence against playback. Try disconnecting
  the network mid-recording and check that a local backup is available on stop.
  The automated recorder check exercises Chrome captions. The PostgreSQL stream
  check compares synthetic audio byte for byte and rolls back its records.

## 5. Learner and teacher feedback loop

- [ ] On a new elder recording, dictate an interview answer with two sentences.
  Review the private audio and save the answer. Open **Review voice clips**.
  Confirm the displayed quote and the spoken words agree. Approve the
  practice explanation clip and its text. Leave at least one voice clip
  unchecked. Publish and try a wrong choice. Check that the approved voice
  plays, only the relevant words are heard and unchecked clips are absent.
  Repeat with a free-form wrong answer. In hands-free practice speak over
  playback to check interruption. Old starter lessons use simulated speech.
- [ ] The PostgreSQL `--voice` check uses synthetic speech and real Sarvam
  word timings with a fixed practice rubric. It verifies private answer
  access, exact sample bytes and denial of unapproved clip requests.

- [ ] In the learner account search for the new lesson by title or teacher.
  Play the original audio. Check the edited step shows **Teacher edit** and
  the quoted step shows the correct passage. Confirm private questions and
  unchecked full answers are absent. Approved excerpts may appear separately.
- [ ] Bookmark it, advance to step two, refresh and resume. Finish the lesson
  and verify **My learning** and **Saved**.
- [ ] Select **Save tip** on a step and an extracted note if present. Reload.
  Check the saved passages, remove one, and confirm the lesson bookmark
  remains. Search for a word found only in an approved passage and play
  the matching clip if it has one. An unrelated learner must not see your pins.
- [ ] Ask the companion “When should I stop watering?” Expect a relevant
  quote about damp soil or the thumb test. Open its evidence. Ask “How many
  grams of fertilizer should I use each week?” Expect no invented amount.
- [ ] Explicitly send the unanswered question to the elder. Use an
  elder-published lesson for this. Starter lessons have no teacher inbox.
- [ ] As admin prioritize the pending question. The admin should not see its
  pending text. Check the elder's unread badge and priority label in
  **Questions**. Record “I use no fertilizer at all.” Review the transcript
  and verify the learner cannot play the draft. Enable audio sharing and submit.
- [ ] Keep the learner's lesson open. Confirm the reply appears automatically
  and plays the original recording. Close the lesson, reload, and open the
  unread bell alert. Verify it takes you to the reply and clears the badge.
  Ask “Do you use fertilizer?”
  The companion should return the teacher's reply. Check that an unrelated
  elder cannot answer the question.
- [ ] Use **Rate this lesson**. Give four stars and a comment, then change
  to five. Admin feedback should show one current rating without an email.

### Delivery and publication controls

- [ ] Send another question with the elder's app tab closed but browser
  running. Check the OS alert opens the correct inbox. Close the learner's
  tab before the elder replies. Verify the reverse direction too. Neither
  alert should expose the question or answer. Disable push and repeat.
- [ ] With the receiving tab visible, expect the badge to update within
  a few seconds. Wait for one short announcement. It should defer during
  recording or playback. Hearing it leaves the badge unread. Reload and
  check it does not repeat. Open a notification or mark all read and reload.
  Test **Stop announcement** and the manual play button if autoplay is blocked.
- [ ] Publish one voice reply with audio sharing unchecked. Verify only
  the corrected text appears and no audio player is available to learners.
  Check that another elder cannot see or answer the pending question.
- [ ] If SMTP is configured, verify a test inbox using the six-digit code,
  check both question and reply emails, follow the link, then unsubscribe.
  Without SMTP, mark real delivery untested and run the local mail checks.
- [ ] As the publishing elder open **Edit lesson and view history** in two
  tabs. Publish a change to a quoted step in one tab. An older edit in the
  other tab must be rejected. Reload as learner. The new wording must appear
  without the old quote or clip. Restore the earlier version, refresh and
  confirm the original evidence, Q&A and your learner progress survive.

## 6. Practice, language and real microphone

- [ ] In a lesson, play a step, pause, resume, stop, then replay it. In
  Chrome's Network panel inspect `/api/speech`. A published passage should
  return `X-Narration-Cache: hit` on replay. Check the full player advances to
  the next passage at 1.25×. Close the dialog while loading and verify no
  audio starts afterward. Play an original recording during narration and
  check only one audio source plays.
- [ ] In the studio edit a step, choose **Listen to draft** and check that
  the edited text is read. The draft and inbox answer preview should return
  `X-Narration-Cache: private`. The admin review should offer playback.
- [ ] The Chrome narration test uses fixture audio unless you pass
  `--live`. The PostgreSQL narration check uses three real Bulbul requests
  and verifies that another account replays identical bytes without Sarvam.

- [ ] Open **The art of bhunao**. Check smell, sight and sound. Select the
  wrong choice and listen to feedback. Try the correct choice too.
- [ ] Start fresh practice attempts for the following tests.

| Spoken answer | Expected behavior |
| --- | --- |
| “Add the next ingredient now because I see oil.” | Incorrect, explains why smell matters |
| “Keep stirring and wait.” | Partial, asks for a reason |
| “Keep stirring until the raw smell becomes toasted because oil alone isn't enough.” | Correct |
| “I don't know.” | Asks for clarification or another attempt |

- [ ] After a wrong choice open **My learning** and look for a review of
  signs. After the correct choice look for a request to explain why. Give
  a correct free-form explanation and finish all three steps. Verify the
  completed stage after reload. Weekly review is covered by the automated
  time-based test. Do not change the computer clock.

- [ ] In **Hands-free interview**, **Hands-free conversation** and
  **Hands-free practice**, speak over the AI. Playback should stop and the
  new speech should be captured. Try repeat, pause, resume and stop. Verify
  Chrome releases the microphone on stop and closing the dialog.
- [ ] Repeat the interview and practice in Hindi and Hinglish. Try
  “मिट्टी उँगली से चिपके तो मैं पानी देना बंद करता हूँ।” and
  “Jab mitti thumb se chipakti hai, main paani dena band karta hoon.”
  Check script, meaning, interruptions and translated lessons. Open the
  original evidence and verify the text is unchanged.
- [ ] Test with speakers, a second speaker or accent, background noise,
  pauses and microphone permission denied. Check recovery after restoring
  permission. Verify controls on a narrow screen and a real phone when
  an HTTPS test deployment is available.

## 7. Final checks

- [ ] Refresh the admin dashboard. Check the new lesson, active rating,
  answered question and completion against the baseline. Switch between
  7, 30 and 90 days. Charts use UTC and only include tracked events.
  Multiple-choice taps do not count as free-form evaluations.
- [ ] Restart the app using the same database. Confirm the published
  recording, references, reply, rating and progress survive.
- [ ] During an unsaved test use Chrome DevTools Network → Offline, then
  restore connectivity. Check for a visible failure and successful retry.
  Verify there is no duplicate publication.
- [ ] Before a public launch separately verify HTTPS, backups and restore,
  account recovery, data deletion, retention, monitoring, concurrent users
  and representative devices. Local tests do not certify deployment readiness.

## 8. Release decision

- [ ] Use an isolated HTTPS staging site with the intended PostgreSQL database
  configuration. Check /api/health, real phone permissions, live captions,
  WebSocket interruption, push subscription and a fresh browser login.
- [ ] Restore a test backup to a separate empty database with outbound
  delivery disabled. Compare users, one lesson, original audio, sources,
  revisions and progress. A schema-only archive does not prove data recovery.
- [ ] If using cloud media, check the configured private bucket with synthetic
  published audio, verify anonymous access fails, and test PostgreSQL
  fallback. Confirm private drafts never reach the mirror.
- [ ] Run simultaneous elder and learner sessions. Check retry behavior,
  logs for private information, service alerts, provider budget and rollback.
  Record the build, tester, device, language and each failed or skipped check.
  Block release for permission leaks, lost recordings, unsupported guidance,
  broken core paths or an unverified restore. Disable untested optional providers.
