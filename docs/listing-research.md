# Listing research: Rightmove UK Rent and Price Drop Watch with n8n, Slack and Google Sheets (github)

Date: 2026-12-19
Store: github

## Search terms

- `rightmove` on Apify Store: our Actor `benthepythondev/rightmove-price-monitor` rank before: not found of 100 (Apify Store API search 2026-12-19; top results memo23/rightmove-scraper, epctex/rightmove-scraper, automation-lab/rightmove-scraper)
- `rightmove scraper` on Apify Store: our Actor rank before: #98 of 100 (Apify Store API search 2026-12-19)
- `rightmove price monitor` on Apify Store: our Actor rank before: not found of 100 (Apify Store API search 2026-12-19)
- `rightmove rent` on Apify Store: our Actor rank before: not found of 100 (Apify Store API search 2026-12-19)
- `uk property scraper` on Apify Store: our Actor rank before: not found of 100 (Apify Store API search 2026-12-19)
- `rightmove price drop` on Apify Store: our Actor rank before: not found of 100 (Apify Store API search 2026-12-19)
- `rightmove n8n`: rank before: not found (new repository; GitHub repository search returned 2 repositories on 2026-12-19, `ScrapeUnblocker/n8n-nodes-scrapeunblocker-rightmove` with 0 stars for a different Actor and `Aryboy240/n8n-uk-house-hunt` with 0 stars, a direct multi-site Telegram workflow)
- `rightmove` on n8n templates: rank before: not found of 0 (n8n template search returned 0 workflows on 2026-12-19)

## Rivals

- [memo23/rightmove-scraper](https://apify.com/memo23/rightmove-scraper): "Rightmove Scraper: Buy, Rent, Sold, Agents & AI Deal Score"; from $1.20 per 1,000 results; 371 total users, 58 monthly users, 5.00 stars from 8 ratings, 99.9% runs succeeded; leads with eight search modes, about 100 fields per listing and optional AI market analysis at $0.15 per area, while its `monitoringMode` only emits listings new since the last run and does not emit `price_drop`, `price_increase`, `price_change_pct` or `removed` events.
- [epctex/rightmove-scraper](https://apify.com/epctex/rightmove-scraper): "Rightmove Scraper"; from $0.29 per 1,000 dataset items; 301 total users, 56 monthly users, 5.00 stars from 9 ratings; leads with low per-item pricing and 51 fields per record, but has no cross-run change detection, charges list queries including zero-result searches, and caps the Free plan at 5 runs per month and 10 items per run with no API access.
- [automation-lab/rightmove-scraper](https://apify.com/automation-lab/rightmove-scraper): "Rightmove Scraper"; from $1.12 per 1,000 properties scraped; 181 total users, 10 monthly users, no ratings, 98.8% runs succeeded; leads with full details at no extra charge and price-band splitting for searches over 1,000 results, with `monitoring: true` emitting `ADDED` and `UPDATED` rows only, no percentage threshold for drops, no `removed` inference, and no n8n workflow or GitHub Action.
- [Aryboy240/n8n-uk-house-hunt](https://github.com/Aryboy240/n8n-uk-house-hunt): GitHub n8n workflow, 0 stars on 2026-12-19; searches Rightmove, OnTheMarket and Zoopla directly with a data table, optional FlareSolverr and Telegram alerts plus Environment Agency flood-risk checks; leads with multi-site merging and flood checks, but the buyer must maintain the scrapers, data table and credentials.

## Applied

- Title: `Rightmove UK Rent and Price Drop Watch with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/rightmove-price-monitor-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/rightmove-price-monitor-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the Rightmove Rent & Price Change Monitor Apify Actor for UK locations or pasted Rightmove search URLs and send new listings, price drops, price increases and removed properties to Slack with optional Google Sheets rows.
- Description: Leads with the Actor's typed `new`, `price_drop`, `price_increase` and `removed` events, `price_change_pct`, `previous_price`, `days_on_market`, `seedOnly` zero-listing-charge baseline, 90-day Actor Key-Value Store state keyed by `monitorId`, Slack digest, Google Sheets append, GitHub Action with release tag, live Manchester sample rows and an FAQ answering cost, login, removed listings, multiple areas and Rightmove terms.
- Why: No importable n8n workflow or GitHub Action exists for `benthepythondev/rightmove-price-monitor`. The n8n template search for `rightmove` returned 0 workflows on 2026-12-19, the GitHub search for `rightmove n8n` returned two unrelated 0-star projects, and the three closest Rightmove Actors all lack `price_change_pct`, safe `removed` events, a `seedOnly` baseline, `days_on_market`, and workflow delivery. Our workflow wraps the live Actor at the Store price listed from $1.60 per 1,000 results on 19 December 2026 (active Free events $0.00005 run start plus $0.002 per emitted listing; scheduled from 25 December 2026: $0.005 run start plus $0.0015 per emitted event).

## Feature baseline

- Rent and for-sale search by UK town, postcode, outcode or pasted Rightmove search URL: baseline (3 of 3 rivals); ours: yes, passed to the Actor by `test_runner_build_input` and the workflow harness, with live Manchester rent rows in `examples/real-run.json`
- Price and bedroom filters plus a maximum listings cap: baseline (3 of 3 rivals); ours: yes, `minPrice`, `maxPrice`, `minBeds`, `maxBeds` and `maxListings` 1 to 2000, tested by `test_runner_build_input` and `test_code_node_harness`
- No Rightmove login, cookie or Rightmove API key: baseline (3 of 3 rivals); ours: yes, only an Apify API token, checked by `test_notes_and_no_embedded_credentials` and `test_cli_against_mock_apify_endpoint`
- Typed `price_drop` and `price_increase` events with `previous_price`, `price_change`, `price_change_pct` and a minimum drop percentage: differentiator (0 of 3 rivals expose full price-diff events; automation-lab emits `UPDATED` without a percentage threshold); ours: yes, digest formatting and sorting tested by `test_runner_digest` and `test_code_node_harness`, Actor logic covered by `rightmove-price-monitor/apify-actor/tests/test_monitor.py`
- Safe `removed` detection on complete non-truncated scans: differentiator (0 of 3 rivals); ours: yes, `trackRemoved` is passed to the Actor and enabled by default, tested by `test_runner_build_input` and documented in the README and FAQ
- `firstRunMode: seedOnly` zero-listing-charge baseline: differentiator (0 of 3 rivals); ours: yes, the workflow and Action default to `seedOnly`, tested by `test_set_node_matches_actor_inputs` and `test_runner_build_input`
- Computed `days_on_market` per listing: differentiator (0 of 3 rivals); ours: yes, normalized and included in the digest, tested by `test_runner_digest` and shown in the live run
- Importable n8n workflow JSON with Slack digest and Google Sheets append: differentiator (0 of 3 rivals; Aryboy240 uses direct scraping and Telegram); ours: yes, workflow structure tested by `test_workflow_shape`, digest and Slack payload tested by `test_code_node_harness`
- Composite GitHub Action with a release tag: differentiator (0 of 3 rivals); ours: yes, tested by `test_cli_against_mock_apify_endpoint` and published as `v1.0.0`
- Persistent change state in the Actor Key-Value Store keyed by `monitorId`, with no n8n static data or local state file: differentiator (0 of 3 rivals); ours: yes, `monitorId` and `onlyChanges: true` sent on every run, tested by `test_runner_build_input` and `test_code_node_harness`
- Full property details such as floorplans, EPC images, virtual tours, sold price history, estate agent records and AI deal scoring: baseline for memo23 and automation-lab; ours: missing, because the Actor returns listing fields, main image, agent name and phone, coordinates and days on market but not floorplans, EPC or sold history; the README comparison table states this plainly

## AI search (GEO/AEO)

- "Is there an n8n workflow to monitor Rightmove price drops?": answered by the README intro, "What is in this repository" and `workflows/rightmove-price-watch.json`.
- "How do I get Slack alerts for Rightmove rent drops or new listings?": answered by README "Quick start in n8n", "Watch settings" and "How change detection works".
- "How much does Rightmove price monitoring cost on Apify?": answered by README "Cost" with dated active and scheduled Free plan event prices and the Store page from $1.60 per 1,000 results line.
- "Can I track Rightmove removed or let-agreed listings automatically?": answered by README "How change detection works" and FAQ "Why are removed listings not firing for a large city search?".
- "Can I run a Rightmove price monitor from GitHub Actions?": answered by README "GitHub Action" and `action.yml`.
- "Does the Rightmove price monitor workflow need a Rightmove login or API key?": answered by README intro and FAQ "Does it need a Rightmove login, cookie or API key?".

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
