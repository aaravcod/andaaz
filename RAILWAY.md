# Deploy Andaaza to Railway

1. Add PostgreSQL to the Railway project. Keep the database private. A new
   database starts with four starter lessons and no local user accounts.
2. Connect a web service to the GitHub repository on branch `deployment`.
   Use the repository root. Leave the build and start command overrides empty.
   Railway reads `railway.json` and builds the existing Dockerfile.
3. Under **Settings → Networking → Public Networking**, generate a domain.
   Use automatic port detection. If a fixed target port is required, use
   8000 and set the web service variable `PORT=8000` to match.
4. Add these variables to the **web service** and deploy the pending changes.

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Select the database's `DATABASE_URL` using Add Reference. For a service named Postgres use `${{Postgres.DATABASE_URL}}`. |
| `SARVAM_API_KEY` | The current private key from your Sarvam account. |
| `VAPID_PRIVATE_KEY_B64` | One line of base64 encoding a private P-256 PEM key. Keep this value stable across deploys. |

The local setup generated the push secret in the ignored file
`.staging/railway-vapid.txt`. Paste only the contents. For an independent
installation, generate a fresh value once in a private terminal with
`openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 | openssl base64 -A`.
Replacing a key requires existing browsers to resubscribe. Never put private
values in the repository, frontend, screenshots or build logs.

Railway supplies `RAILWAY_PUBLIC_DOMAIN` and normally `PORT`. If using a
custom domain, set `APP_URL` to its exact HTTPS origin, without a path.
The web service only accepts that public host and the Railway health probe.
The default push contact is the public origin. Set `VAPID_SUBJECT` to a
maintained contact URL or mailto URI to override it.

## Verify the deployment

Open `https://YOUR-DOMAIN/api/health` and check for `{"ready":true}`.
Then test signup, microphone access, a spoken lesson and a notification.
The health check verifies the database connection. It does not validate the
Sarvam subscription. Keep one replica and sleeping disabled for the delivery
worker. PostgreSQL stores the original audio. Configure database backups.

To provision the first administrator, use an interactive shell **inside the
Railway web service** and run `python -m backend.create_admin`. Use the public
HTTPS URL to sign in. No default administrator or password is provisioned.

SMTP email is optional and requires a [Railway plan that supports outbound
SMTP](https://docs.railway.com/networking/outbound-networking). Leave the
SMTP variables unset for in-app and browser push notifications only.
S3 mirroring is optional. Neither the local dotenv file nor a persistent
web-service volume is required.
