# Rightmove UK Rent & Price Drop Watch with n8n, Slack and Google Sheets

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [Rightmove Rent & Price Change Monitor](https://apify.com/benthepythondev/rightmove-price-monitor) Apify Actor on a schedule for UK towns, postcodes or pasted Rightmove search URLs, then send new listings, price drops, price increases and removed properties to Slack with optional Google Sheets rows. It is built for UK renters, buy-to-let investors, letting agents, relocation agents and property analysts who watch Rightmove listings for new stock and price cuts.

The workflow needs one Apify API token and an n8n Header Auth credential. It needs no Rightmove login, cookie, Rightmove API key, database, LLM key or separate scraping code. Change detection state lives in the Actor's named `rightmove-price-monitor-state` Key-Value Store, keyed by `monitorId`, so the workflow does not use n8n workflow static data and the GitHub Action does not need a state file.

## What is in this repository

- `workflows/rightmove-price-watch.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, input validation, one Actor request per run, a deduplicated change digest, a Slack message and Google Sheets append.
- `action.yml` and `scripts/run_rightmove_watch.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, filter and format change rows, and write a JSON array plus a plain-text digest.
- `examples/raw-run.json`: the five raw listing rows returned by the live Actor run on 19 December 2026 for `{"locations": ["Manchester"], "listingType": "rent", "maxListings": 5, "monitorId": "n8n-example-watch"}`.
- `examples/real-run.json` and `examples/digest.txt`: the normalized rows and digest produced from that live run.
- `examples/input-real-run.json`: the input used for that live run.
- `data/actor.json`: snapshot of the public Apify Store metadata and active plus scheduled pricing events on 19 December 2026.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the committed real run and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never put a token in the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/rightmove-price-watch.json`.
3. Open **Set watch settings** and edit the watch. The default watches 2+ bed rentals in Manchester up to GBP 2,500 per month, scans up to 50 listings, emits `new`, `price_drop` and `removed` events, and requires at least a 5% cut for price drop alerts. Replace the placeholder Slack webhook URL.
4. Select your Header Auth credential on **Run Rightmove Price Monitor**.
5. Replace the Google Sheet ID on **Append to Google Sheets** or disable that node if you only need the Slack digest.
6. Click **Execute workflow** once to seed the baseline. With `firstRunMode: seedOnly` the first run returns one `no_results` marker, sends no alert and incurs only the Actor start fee. Activate **Daily schedule** for the next runs.

If no listings changed, or every returned row is a `no_results` marker, the Code node returns no items and the Slack and Google Sheets nodes are skipped.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `locations` | `Manchester` | UK towns, cities, boroughs, postcodes, outcodes or Rightmove IDs separated by commas, semicolons or new lines. Up to 20 per run. |
| `searchUrls` | empty | Pasted `rightmove.co.uk` search URLs with your browser filters preserved, separated by semicolons or new lines. Up to 20 per run. |
| `listingType` | `rent` | `rent` for GBP per month rentals or `sale` for GBP asking prices. |
| `maxListings` | `50` | Maximum active listings scanned per location or search URL, from 1 to 2000. |
| `minPrice` | `0` | Minimum price in GBP for location searches, or `0` for no lower bound. |
| `maxPrice` | `2500` | Maximum price in GBP for location searches, or `0` for no upper bound. |
| `minBeds` | `2` | Minimum bedrooms for location searches, or `0` for no lower bound. |
| `maxBeds` | `0` | Maximum bedrooms for location searches, or `0` for no upper bound. |
| `monitorId` | `manchester-2bed-rent` | Stable name for this watch in the Actor's state store. Reuse the same value on every run. Leave empty to derive a key from the search. |
| `eventTypes` | `new,price_drop,removed` | Comma or space separated events to emit, any of `new`, `price_drop`, `price_increase` and `removed`. |
| `minPriceDropPct` | `5` | Minimum percentage drop required for `price_drop` alerts, from 0 to 99. |
| `trackRemoved` | `true` | Emit `removed` events when a complete, non-truncated scan no longer finds a tracked listing. |
| `firstRunMode` | `seedOnly` | `seedOnly` saves the first baseline with no listing charges. `emitAll` reports every active listing as `new`. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The **Build monitor input** Code node validates the settings and turns them into one Actor input. The default settings produce:

```json
{
  "locations": ["Manchester"],
  "searchUrls": [],
  "listingType": "rent",
  "sortBy": "newest",
  "maxListings": 50,
  "minPrice": 0,
  "maxPrice": 2500,
  "minBeds": 2,
  "maxBeds": 0,
  "monitorId": "manchester-2bed-rent",
  "onlyChanges": true,
  "firstRunMode": "seedOnly",
  "eventTypes": ["new", "price_drop", "removed"],
  "minPriceDropPct": 5,
  "trackRemoved": true
}
```

## Output fields

Each emitted event becomes one row. The live run on 19 December 2026 returned five `new` rows for Manchester rentals, including `HENBURY STREET, Manchester, M14` at GBP 170 per week (3 bed, 2 bath, House Share) and `Kampus, 44 Aytoun Street, M1` at GBP 1,560 pcm (1 bed, 1 bath, Apartment).

| Field | Example from the live run |
|---|---|
| `listing_id` | `46730965` |
| `event_type` | `new`, `price_drop`, `price_increase` or `removed` |
| `address` | `HENBURY STREET, Manchester, M14` |
| `price` | `170` for a weekly house share, `1560` for a monthly apartment |
| `previous_price` | Previous numeric price on a `price_drop` or `price_increase` event, otherwise null |
| `price_change` | Numeric change in GBP on a price event, otherwise null |
| `price_change_pct` | Percentage change on a price event, for example `-6.52` |
| `price_currency` | `GBP` |
| `price_display` | `£737 pcm` |
| `price_display_secondary` | `£170 pw` |
| `price_frequency` | `weekly` or `monthly` |
| `price_qualifier` | Guide price or similar qualifier when present |
| `beds`, `baths` | `3` and `2` |
| `property_type` | `House Share`, `Apartment`, `Flat`, `House` |
| `availability` | `available_from:2027-07-01` or `price_reduced` |
| `let_available_date` | `2027-07-01T00:00:00Z` |
| `days_on_market` | `0` for a new listing, computed from `first_visible_date` |
| `first_visible_date` | `2014-11-03T17:40:27Z` |
| `listing_update_reason` | `new` |
| `listing_update_date` | `2026-10-19T12:24:45Z` |
| `added_or_reduced` | `Added on 19/10/2026` |
| `url` | `https://www.rightmove.co.uk/properties/46730965` |
| `agent`, `agent_phone` | `beehiveliving`, `0161 524 8135` |
| `latitude`, `longitude` | `53.452986`, `-2.237794` |
| `image`, `num_images` | Main photo URL and `9` |
| `listing_type` | `rent` or `sale` |
| `search_location` | `Manchester, Greater Manchester` |
| `changed_fields` | `["price"]` or `["availability"]` on an event, `[]` on a new listing |
| `first_seen_at`, `last_seen_at`, `detected_at` | ISO timestamps from the Actor |
| `monitor_id` | `n8n-example-watch` |
| `source` | `Rightmove Rent & Price Change Monitor` |

## How change detection works

The Actor keeps a named Key-Value Store called `rightmove-price-monitor-state`. Each watch is stored under its `monitorId` (or a hash derived from locations, search URLs, listing type and price and bedroom filters when `monitorId` is empty). The store keeps up to 5,000 listings per monitor for 90 days.

With `onlyChanges: true` the Actor compares each scan with that snapshot and emits:

- `new` for a listing not seen before for that monitor.
- `price_drop` when the numeric price falls, with `previous_price`, `price_change` and `price_change_pct`. A `minPriceDropPct` above 0 suppresses smaller cuts.
- `price_increase` when the numeric price rises.
- `removed` when a tracked listing no longer appears, but only when `trackRemoved` is true and the scan completed without hitting `maxListings` truncation or upstream errors. Capped city scans therefore do not create false removals.

Unchanged listings are not emitted and are not charged per listing when `onlyChanges` is true. On the first run, `firstRunMode: seedOnly` saves the baseline and returns one unbilled `no_results` row. Later quiet runs return one `no_results` row with the reason (`no_changes`), which the workflow skips.

The **Build change digest** Code node ignores `no_results` markers, ignores rows without a listing id or URL, deduplicates by listing id or URL, and sorts events in this order: `price_drop` (largest cut first), `new`, `price_increase`, `removed`. It builds a Slack subject such as `Rightmove rent watch: 2 price drops, 3 new` and one block per listing with the price change, property details, days on market, agent, URL and a `Powered by` line.

Example digest block:

```text
1. HENBURY STREET, Manchester, M14 (new: £170 pw)
House Share | 3 bed | 2 bath | available_from:2027-07-01 | 4429 days on market | agent beehiveliving | Manchester, Greater Manchester
https://www.rightmove.co.uk/properties/46730965
```

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: Rightmove rent watch

on:
  schedule:
    - cron: "0 7 * * *"
  workflow_dispatch:

jobs:
  rightmove:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: benthepythondev00/rightmove-price-monitor-n8n-workflow@v1.0.0
        id: watch
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          locations: "Manchester"
          listing_type: "rent"
          max_listings: "50"
          max_price: "2500"
          min_beds: "2"
          monitor_id: "manchester-2bed-rent"
          event_types: "new,price_drop,removed"
          min_price_drop_pct: "5"
          first_run_mode: "seedOnly"
          output_path: rightmove-listings.json
          digest_path: rightmove-listings-digest.txt
      - run: echo "${{ steps.watch.outputs.subject }}"
```

The Action writes the JSON array to `output_path`, the digest to `digest_path` and exposes nine outputs: `count`, `price_drop_count`, `new_count`, `price_increase_count`, `removed_count`, `subject`, `digest`, `output_path` and `digest_path`. Cross-run state stays in the Actor Key-Value Store under `monitor_id`, so there is no state file to commit. Keep the same `monitor_id` between runs so the Actor compares against the same baseline.

Run the same runner locally with Python 3.9 or newer:

```bash
export APIFY_TOKEN=your_token
python3 scripts/run_rightmove_watch.py \
  --locations "Manchester" \
  --listing-type rent \
  --max-listings 50 \
  --max-price 2500 \
  --min-beds 2 \
  --monitor-id manchester-2bed-rent \
  --event-types new,price_drop,removed \
  --min-price-drop-pct 5 \
  --output rightmove-listings.json \
  --digest-output rightmove-listings-digest.txt
```

Add `--dry-run` to print the Actor input without making a request. Add `--probe` to send the `X-IE-Probe: 1` header on live QA calls. Use `--no-track-removed` to disable removal events or `--first-run-mode emitAll` to alert on all current listings.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing.

On 19 December 2026 the Actor Store page listed it from $1.60 per 1,000 results. The active pricing events on that date were $0.00005 per run start and $0.002 per emitted listing on the Free plan, with $0.0018 on Bronze, $0.0017 on Silver and $0.0016 on Gold. A scheduled pricing change starts on 25 December 2026 at 20:14 UTC: $0.005 per run start and $0.0015 per emitted `monitor-event` on the Free plan, with $0.00135 on Bronze, $0.001275 on Silver and $0.0012 on Gold. Unchanged listings when `onlyChanges` is true, `seedOnly` baselines and `no_results` rows are never charged as listing events.

- A first `seedOnly` run costs only the start fee ($0.00005 before 25 December 2026, $0.005 from 25 December 2026).
- Five new listings on the Free plan cost about $0.01005 on 19 December 2026 and $0.0125 from 25 December 2026.
- A quiet daily run with `onlyChanges: true` emits one `no_results` row and costs only the start fee.
- Scanning more listings does not charge unchanged listings, but every emitted change event is billed. Keep `maxListings` and the schedule modest for large cities.

Check the [Actor page](https://apify.com/benthepythondev/rightmove-price-monitor) for current rates and plan discounts before your first paid run.

## Data source and terms

This bundle wraps the already-published Actor instead of calling Rightmove directly. The Actor reads publicly accessible Rightmove UK listing pages and search JSON over HTTP, with no Rightmove login, cookie or Rightmove API key.

Rightmove's site footer at https://www.rightmove.co.uk/this-site/terms-of-use.html stated on 19 December 2026: "Rightmove prohibits the scraping of its content. You can find further details here." The Actor and this workflow do not change that position. Use them only in line with Rightmove's terms of use, UK data-protection rules and your own legal advice. If you store or contact estate agents or landlords, you are responsible for the data and the contact. Rightmove can change its pages, endpoints or blocking behaviour at any time, which can break a run.

Apify pay-per-event and Store publishing terms apply to Actor runs. This project is not affiliated with or endorsed by Rightmove or Apify.

## Compared with other n8n and GitHub options

| Option | What it offers | How this repository differs |
|---|---|---|
| [memo23/rightmove-scraper](https://apify.com/memo23/rightmove-scraper) | Apify Actor for sale, rent, agents, commercial, overseas and sold prices with about 100 fields and optional AI deal scoring; from $1.20 per 1,000 results; 371 total users and 58 monthly users on 19 December 2026; 5.00 stars from 8 ratings. | Ships an importable n8n workflow and composite GitHub Action around a dedicated change monitor with typed `price_drop`, `price_increase` and `removed` events, `price_change_pct`, `seedOnly` baseline and Slack plus Sheets delivery. memo23 offers broader fields and AI scoring while its monitoring mode emits only new IDs. |
| [epctex/rightmove-scraper](https://apify.com/epctex/rightmove-scraper) | Apify Actor with 51 fields per property, rent, sale, new homes and student accommodation; from $0.29 per 1,000 dataset items; 301 total users and 56 monthly users; 5.00 stars from 9 ratings; Free plan capped at 5 runs per month and 10 items per run with no API. | Adds cross-run change detection, a 5%+ price drop threshold, safe removal events, Slack digest, Google Sheets and a GitHub Action. The workflow uses the dedicated monitor Actor and does not cap Free plan API access at 5 runs. |
| [automation-lab/rightmove-scraper](https://apify.com/automation-lab/rightmove-scraper) | Apify Actor with full details at no extra charge and price-band splitting for large searches; from $1.12 per 1,000 properties scraped; 181 total users and 10 monthly users; no ratings; 98.8% runs succeeded. | Wraps a monitor that also emits `price_drop` and `price_increase` with percentage thresholds, safely emits `removed` on complete scans, computes `days_on_market`, and ships the workflow, Slack digest and Sheets rows. automation-lab emits `ADDED` and `UPDATED` only and does not infer removals. |
| [Aryboy240/n8n-uk-house-hunt](https://github.com/Aryboy240/n8n-uk-house-hunt) | GitHub n8n workflow, 0 stars on 19 December 2026, that searches Rightmove, OnTheMarket and Zoopla directly, merges duplicates by postcode and sends new listings and price changes to Telegram with an Environment Agency flood-risk check. | Uses the maintained Apify Actor through one synchronous HTTP node, so there is no scraper code, proxy or FlareSolverr setup to keep working. Adds typed price-drop percentage thresholds, removed events, `seedOnly` baseline, Slack digest, Google Sheets and a composite GitHub Action. |
| n8n template search for `rightmove` | `https://api.n8n.io/api/templates/search?search=rightmove` returned 0 workflows on 19 December 2026. | This repository is the first importable n8n workflow listed for Rightmove price monitoring. The n8n template gallery itself is not used for submission. |

## FAQ

### What does the workflow return?

One row per emitted Rightmove change event with `listing_id`, `event_type`, `address`, `price`, `previous_price`, `price_change`, `price_change_pct`, `price_currency`, `price_display`, `price_frequency`, `beds`, `baths`, `property_type`, `availability`, `let_available_date`, `days_on_market`, `first_visible_date`, `added_or_reduced`, `url`, `agent`, `agent_phone`, `latitude`, `longitude`, `image`, `num_images`, `listing_type`, `search_location`, `changed_fields`, `first_seen_at`, `last_seen_at`, `detected_at` and `monitor_id`.

### Who is it for?

UK renters tracking new rentals and price cuts, buy-to-let investors and letting agents watching competitor stock and let-agreed removals, relocation agents monitoring a client's postcodes, and property analysts feeding Rightmove change rows into Slack or Google Sheets.

### How much does a run cost?

On 19 December 2026 the Actor Store page listed it from $1.60 per 1,000 results. Active Free plan events that day were $0.00005 per run start and $0.002 per emitted listing. From 25 December 2026 the scheduled Free plan events are $0.005 per run start and $0.0015 per emitted event. With `onlyChanges: true`, unchanged listings are not billed; `seedOnly` baselines and `no_results` rows are not billed as listing events. Check the Actor page for current rates.

### Does it need a Rightmove login, cookie or API key?

No. The Actor reads public Rightmove listings without a Rightmove account. The only external credential is an Apify API token. Slack and Google Sheets are optional destinations.

### Can I monitor several towns, postcodes or search URLs at once?

Yes. Put up to 20 locations in `locations` separated by commas or new lines and up to 20 pasted Rightmove search URLs in `searchUrls`. One Actor run handles them together under the same `monitorId`.

### How do I get only price drops over a certain percentage?

Keep `price_drop` in `eventTypes` and set `minPriceDropPct`, for example `5` for cuts of 5% or more. The Actor compares each listing with the previous snapshot and emits a `price_drop` row only when the cut meets the threshold. Add `price_increase` to `eventTypes` if you also want rises.

### How do I avoid paying for existing listings on the first run?

Leave `firstRunMode` at `seedOnly`. The first run saves the baseline in the Actor state store and returns one unbilled `no_results` row. Later runs emit only changes. Set `firstRunMode` to `emitAll` if you want the first run to alert on every active listing.

### Why are removed listings not firing for a large city search?

The Actor emits `removed` only when a scan completes without hitting `maxListings` truncation or upstream errors. Without that guard, listings that fall below the cap could be reported as removed when they are still live. Narrow the search by postcode, price or bedrooms, or raise `maxListings`, so the watch fits inside one complete scan.

### What happens when a run finds no changes?

The Actor succeeds, updates `RUN_SUMMARY` and returns one unbilled `{"status": "no_results"}` row. The Code node returns no items, so the Slack and Google Sheets nodes are skipped.

### Can I use only Slack or only Google Sheets?

Yes. Disable the node you do not need. When a run finds no changes, the Code node returns no items and both delivery nodes are skipped. The digest text alone is also available in the GitHub Action `digest` output.

### Can I run it from GitHub Actions?

Yes. Use `benthepythondev00/rightmove-price-monitor-n8n-workflow@v1.0.0` with an Apify token, watch settings, an output path and a digest path. The Action writes a JSON array, a plain-text digest and step outputs with counts. State lives in the Actor Key-Value Store under `monitor_id`, so no state file needs committing.

### Is scraping Rightmove allowed?

The Actor and workflow wrap public Rightmove listings, and Rightmove's site footer states that it prohibits scraping of its content. This repository does not grant any right to scrape or redistribute Rightmove data. Check Rightmove's terms of use and UK data-protection rules for your use, and respect rate limits and any blocking or terms changes.

## Development

```bash
python3 -m unittest discover -s tests -v
node tests/workflow_code_harness.mjs
python3 scripts/generate_snapshot.py --check
```

The test suite validates the workflow structure, settings parsing and validation, input mapping, empty and `no_results` handling, event sorting and deduplication, digest formatting, mock HTTP requests, the committed real run and the live Actor snapshot.

## Attribution

Built on the **Rightmove Rent & Price Change Monitor** Actor by benthepythondev on Apify: [https://apify.com/benthepythondev/rightmove-price-monitor](https://apify.com/benthepythondev/rightmove-price-monitor). Use the Actor page for the live input schema, output schema and pricing. Rightmove data comes from rightmove.co.uk and remains subject to Rightmove's terms of use.
