# Community app catalog for UNA Watch

*AI-Assisted

A (basic) independent browser for the UNA Watch App Store. Currently, installation is only available in the UNA Watch mobile app.

## Browsing

The header theme button switches between light and dark. The initial palette follows the device preference and your choice is saved locally. Open an app to see its Store description and previews. Save apps to bookmark them, also stored locally in the browser. No account needed.

## Run locally

Run `npm start` with Node.js 22+ and open http://127.0.0.1:4173.

On first start, if no  `data/` directory is present, it is restored from `origin/catalog-data`. Without a branch, the public jpbot0/una-watch-store catalog is fetched from this repo.

Run `node ops/restore-data.js` to initialize the folder without starting the server.

For static hosting, serve index.html, store.css, store.js, icons.js, catalog.js, freshness.js, assets/ and data/ together.

## Self-hosting

See [the setup guide](OPERATIONS.md) for GitHub Pages. You can host a static copy of the catalog without an UNA account.

For live updates, run [get_tokens.py](get_tokens.py) locally using your own UNA account. It requests one SMS and prints the refresh and bearer tokens to a private terminal. Add the access token to your own `una-sync` environment as `UNA_ACCESS_TOKEN`. For automatic renewal, add `UNA_REFRESH_TOKEN` and configure the dedicated GitHub App described in the [setup guide](OPERATIONS.md#automatic-renewal).

The optional `WEBHOOK_URL` secret enables HTTPS notifications after each synchronization. Leave it unset to update the site without sending notifications.

The footer tracks the age of the displayed catalog. Hover or tap for local time. A short notice above the listings appears during a pause or after 24 hours without a full update. The page checks for a newer snapshot every five minutes while visible and offers a reload without disturbing your current search.

## Update the catalog

For manual local updates, replace `data/apps.json` with another export generated from [ops/catalog.py](ops/catalog.py). Match both dates in `data/status.json` to its retrieval time and set the state to `ok`. The browser validates the file on page load. [catalog.js](catalog.js) contains the export adapter, filters and sorting. [store.js](store.js) handles the interface. No code generation, server restart or hardcoded counts are involved.

- The root object contains `retrieved` (ISO timestamp) and `data` (an array of all published listings in Store order).
- Preserve each app's stable `id` for links and saved apps. Include `name`, `description`, `developer.id`, `developer.name`, `ratingAvg`, `reviewsCount`, `downloadsCount` and `lastVersion`.
- The version supplies `version`, `description` (release notes), `categories[].id`, `uappSizeBytes` or `sizeBytes`, and `icon`. Supported categories are clockface, activity, utility and glance.
- Cache new PNGs as `data/icons/<lastVersion.icon.id>.png` before replacing the JSON. Uncached icons fall back to the Store CDN from the export, then to a letter. The current snapshot has a local copy of every icon.
- The updater fills `previewImages` from each app's details, in Store order. Each entry contains just a local filename in `data/previews/`. The updater uses a hash of the CDN filename for caching and strips EXIF location data before publication. Old snapshots without this field remain readable.
- Validate the expected total and unique IDs before replacing the live file, ideally by atomic rename. Keep credentials, packet captures and any updater outside the published directory.

Filter and sort choices use URL parameters. The view and bookmarks use local storage. Data comes from the supplied UNA Store export.

## Credits and Disclaimer

UNA Watch is a trademark of UNA Watch Ltd. This independent catalog is not affiliated with or endorsed by UNA Watch Ltd. Listing text and artwork belong to their creators. Request removal by opening an issue, discussion, or by reporting a security vulnerability on GitHub if you wish to remain anonymous. 

Fonts are served locally with licenses in assets/fonts/. The GitHub mark comes from [Octicons](https://github.com/primer/octicons) ([MIT license](assets/octicons-LICENSE.txt)).
