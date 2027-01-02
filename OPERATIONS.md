# Host your own catalog

The site runs from a saved catalog. Visitors never need to sign in. Only the operator
of an hourly mirror needs a UNA account. The updater runs on GitHub Actions and
publishes an allowlisted directory to GitHub Pages. The production workflow is off
until you set a repository variable.

## Publish a snapshot

1. Start with your own copy of the repository on `main`. If you forked it, review the
   workflows and [enable Actions in your fork](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflows-in-forked-repositories).
   Keep the original Git history when forking. Only `catalog-data` tracks current
   catalog files. Pages assembles them with the frontend from `main`.
2. Go to **Settings → Pages → Build and deployment** and select
   [GitHub Actions](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).
3. Under **Settings → Environments**, create `una-sync`. Restrict deployments to the
   selected branch `main`. Apply the same restriction to `github-pages`. Review
   changes to the production workflow and updater before merging them.
4. Under **Settings → Secrets and variables → Actions → Variables**, create a
   **repository variable** named `CATALOG_MODE` with value `snapshot`.
5. Open **Actions → Catalog → Run workflow**, select `main` and run it.
   Check the deployment link, search, icons and the timestamp.

Snapshot mode needs no secrets. A push to `main` publishes the website with the last
saved catalog. If `catalog-data` is absent, the workflow uses the public
`jpbot0/una-watch-store` catalog-data branch. The first sync writes that branch automatically, provided Actions has
permission to create and update it. Only public catalog files belong on that branch.

## Enable hourly updates

Sign in on your own computer in a private, unrecorded terminal. The standalone helper
uses Python 3.10 or later with HTTP/2 support. With uv installed, run

```sh
uv run get_tokens.py
```

Or use Python in a virtual environment. On Windows PowerShell, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install "httpx[http2]>=0.28.1,<1"
.\.venv\Scripts\python.exe get_tokens.py
```

The script prompts for your existing UNA number including the country code, requests
one SMS and prompts for the latest six-digit code. Both inputs are hidden.
On success the terminal displays only `access_token` and `refresh_token` in JSON.
The script refuses redirection and CI use. Treat the terminal output as sensitive.
Keep tokens out of screenshots, shell commands, issue reports, commits and logs.

1. Under **Settings → Environments → una-sync → Environment secrets**, create
   `UNA_ACCESS_TOKEN` using just the access token value without quotes or a Bearer prefix.
   To enable renewal, add `UNA_REFRESH_TOKEN` from the same sign-in and configure
   the GitHub App below. Access-only mode continues until that access expires.
2. Optionally add `WEBHOOK_URL` as a secret in that same environment.
3. Change the repository variable `CATALOG_MODE` to `hourly` and run **Catalog**
   manually on `main` with **publish_only** unchecked. Confirm the full update
   and check the next scheduled run. The schedule targets 17 minutes past the hour.
   GitHub can delay runs and [disable inactive schedules](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows).
4. Switch back to `snapshot` to stop authenticated updates. Removing the variable
   disables production jobs. The existing site stays online.

For a stable updater identity, set the optional repository variable
`UNA_DEVICE_ID` to a UUID generated once with `python -c "import uuid; print(uuid.uuid4())"`.
Without this variable, each authenticated app detail request gets a fresh
random UUID, including retries. No phone identifier is needed.

The saved snapshot and signing in are independent. You can run `get_tokens.py`
without cloning any other file. The script never downloads the catalog, changes
GitHub settings, prompts visitors, or writes tokens to a file.

## Optional webhook

Omit `WEBHOOK_URL` to skip notifications. When configured, a live sync sends a
JSON POST to this HTTPS address after the deployment attempt. Keep the entire URL
private. The receiver should accept `Content-Type: application/json` and reply with
a 2xx status. An example payload is

```json
{"event":"ok","id":"12345678-1"}
```

| Event | Meaning |
| --- | --- |
| `ok` | A complete catalog was retrieved and published. |
| `reauth_required` | The updater needs fresh authorization. |
| `sync_failed` | Retrieval, validation or deployment failed. |

The ID combines the workflow run ID and attempt number. Retries reuse it so the
receiver can suppress duplicates. A delivery error produces a warning and leaves
the site intact. No credentials, response bodies or account details enter the payload.
Snapshot-only deployments send no webhook.

## Automatic renewal

1. Create a private [GitHub App](https://github.com/settings/apps/new) for this
   mirror. Set the homepage to the repository URL and disable the App webhook.
   Give it **Repository permissions → Environments → Read and write**. Leave
   other optional permissions off. Install it only on the catalog repository.
2. Generate a private key. Put the complete PEM, with its line breaks, in the
   `una-sync` environment secret `UPDATER_APP_PRIVATE_KEY`. Keep the key outside
   the repository. Add the App's client ID as the `UPDATER_APP_CLIENT_ID`
   **repository variable**. Keep the two UNA tokens as environment secrets.
3. Run **Catalog** manually with **publish_only** unchecked and check its result.
   After the first renewal, check the two secrets' update times in GitHub Settings.
   Remove the client ID variable to return to access-only mode.

Only live syncs request an [installation token](https://github.com/actions/create-github-app-token)
for this repository. GitHub requires [Environments write permission](https://docs.github.com/en/rest/actions/secrets#create-or-update-an-environment-secret)
to replace environment secrets. The workflow serializes runs. Use one UNA login per
mirror. Two mirrors sharing a refresh token could invalidate each other's credentials.

The observed UNA renewal request is an HTTPS POST to `/auth/refresh-token` with
the refresh credential in the Bearer header and an empty JSON object. The live
check returned HTTP 201 with a replacement pair. This was observed in the companion
client and verified in one account session. UNA could change it.
The updater renews within ten minutes of expiry, on expiry, or on the first Store
401. It writes the refresh credential first, then the access credential via stdin.
Only a successful write of both permits continued fetching. A network interruption
or a failed write may require a new login. There is no second renewal in the same run.

## Store images

Every full run fetches the list and each app's details, including apps on the same
version. Only public, static preview files and icons are cached. No personal review
or authenticated image URL is published. The updater spaces out requests, waits
two minutes on a short rate limit and retries that read once. New images are
validated and unchanged files are reused. Removed apps and images drop out of
the next successful snapshot. An app with no previews still has its icon.

## Recovery

If a run fails in **report**, first open **prepare → Update catalog** and look
for a **Catalog delayed** or **Catalog paused** warning. The updater can finish
that step successfully by publishing the last good snapshot. The warning gives
the failed operation, any available HTTP status and the relevant source line
in the workflow revision. Pages, listings and previews are numbered from one.
Listing numbers count across pages in Store order. The public log omits URLs,
response text, app names and credential values.

The updater validates every page, checks record totals and unique IDs, and checks
image integrity. Partial syncs preserve the previous listings. The public
`data/status.json` contains `lastSuccessfulSync`, `lastAttempt` and `state`
(`ok`, `paused` or `delayed`). A successful check advances the retrieval time even
when no listing changed. The browser warns after six hours and again at 24 hours. Paused updates appear immediately.

Each Pages build writes `sitemap.xml` at the site root with the homepage and one
`?app=<id>` URL per validated listing. The publisher derives the Pages address
from `GITHUB_REPOSITORY`, defaulting to `jpbot0/una-watch-store` locally.
The sitemap is generated in the public output and stays out of `catalog-data`.

If authorization fails and renewal cannot complete, scheduled API calls pause.
Run the local helper again, replace both configured UNA credentials with a matching pair,
then manually run **Catalog** with **publish_only** unchecked. A 403, persistent
rate limit, download failure or invalid catalog counts
as a sync failure and the next scheduled run can try again.

## Local snapshot check

From a fresh Git clone, run `node ops/restore-data.js` to populate the ignored
`data/` directory. The helper prefers the local `origin/catalog-data` reference.
It leaves existing local files alone. Shallow clones without a data branch need
network access to fetch catalog-data from origin or, for new forks, jpbot0/una-watch-store.

Run `python -m ops.publish data public` with Python 3.11+
and a fresh destination directory. Serve only the resulting `public/` directory
on a static host. Local development uses `npm start` and the local snapshot.
Pull requests check the snapshot and public assets without any credentials.
