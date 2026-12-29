# Deploy Andaaza on Vercel with Neon

## Project and branch

1. In Vercel import the GitHub repository `aaravcod/andaaz`. Use the repository
   root and the **Other** preset. Keep build and output overrides off.
   The root `vercel.json` builds Vite and directs API traffic to one Python
   function. Do not select the frontend subdirectory.
2. Set **Settings → Environments → Production → Branch Tracking** to
   `deployment`. If the first import selected `main`, create a fresh deployment
   from `deployment` after making this change. Rebuilding an old deployment
   uses its original commit.
3. Keep Fluid compute and system environment variables enabled. The function
   requests a 300-second maximum duration. Use a function region near Neon.

## PostgreSQL through Vercel Marketplace

1. Open the web project's **Storage** tab, choose **Create Database**, and
   select [Neon Postgres](https://vercel.com/marketplace/neon). For Vercel-managed
   provisioning choose **Create New Neon Account** if prompted. Choose the Free
   plan and a region, then create the database.
2. Connect the database to the Andaaza project for **Production**. Use **Connect
   Project** if it was created from the team dashboard. Keep the default variable
   names. Check that the app has the pooled `DATABASE_URL` in **Settings →
   Environment Variables**. The backend also accepts `POSTGRES_URL`. If you used
   a custom prefix, map your pooled connection string to `DATABASE_URL`.
3. Keep preview deployments separate from production credentials and data.
   The first API call initializes the schema and four sample lessons on an
   empty database. No existing local accounts or recordings are transferred.

## Web project environment

Add both secrets for Production in **Settings → Environment Variables**.
Never give them a `VITE_` prefix.

| Variable | Value |
| --- | --- |
| `SARVAM_API_KEY` | Active Sarvam API key |
| `VAPID_PRIVATE_KEY_B64` | One line of base64 encoding a private P-256 PEM key |

Use the same push key on every deploy. The prepared local key is in
`.staging/vercel-vapid.txt`, excluded from Git and deployment. For an unrelated
installation generate a new value once in a private terminal with
`openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 | openssl base64 -A`.

Vercel supplies `VERCEL_PROJECT_PRODUCTION_URL` and `VERCEL_URL`. Set
`APP_URL` only to override the default, for example with a custom HTTPS
origin without a path. `VAPID_SUBJECT` defaults to that origin. The
S3 audio mirror is optional. Do not configure a web port or a start command.

## Verify

Deploy the latest commit on `deployment` to Production after connecting Neon
and adding the secrets. Check that `/api/health` returns `{"ready":true}`.
Then test login, an elder voice interview, a learner question and playback
over the public HTTPS URL. Health verifies PostgreSQL, not the Sarvam key.

## Hosting behavior

- Long recordings use authenticated upload parts below the Hobby request
  limit. A new upload replaces the elder's incomplete upload. Temporary parts
  expire after ten minutes and are cleared during later uploads or alert work.
  The live caption socket rotates after four minutes. At the end the full WAV
  is saved over HTTPS for normal processing. Keep the tab open until it saves.
- Push delivery runs after questions and replies. Unsent
  jobs retry on later inbox requests. There is no always-on worker when idle.
- This is a demo deployment. Monitor Neon storage and Sarvam usage. Restrict
  access while testing and add shared quotas before a broad public launch.

## Admin dashboard

After the first successful site visit, run `python -m backend.create_admin --neon`
from the project with the virtual environment active. Paste the production Neon
connection string into the hidden prompt, then supply an unused email and a
unique password. This targets the existing schema without editing your local
.env. Log in normally on the live site. Keep the connection string private.
