#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "rightmove-price-watch.json"
ACTOR_URL = "https://apify.com/benthepythondev/rightmove-price-monitor"
RUNNER_PATH = ROOT / "scripts" / "run_rightmove_watch.py"
PROHIBITED = (
    "github.io",
    "stripe.com",
    "gumroad.com",
    "rapidapi.com",
    "paypal.com",
    "lemonsqueezy",
    "apify_api_",
)


def load_runner():
    spec = importlib.util.spec_from_file_location("run_rightmove_watch", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def mixed_rows():
    base = {
        "price_currency": "GBP",
        "price_frequency": "monthly",
        "listing_type": "rent",
        "search_location": "Manchester",
        "monitor_id": "manchester-2bed-rent",
        "beds": 2,
        "baths": 1,
        "agent": "Test Agent",
        "property_type": "Flat",
        "days_on_market": 5,
        "availability": "available_from:2026-12-20",
    }
    return [
        {
            **base,
            "listing_id": "102",
            "event_type": "price_drop",
            "address": "2 Drop Road",
            "price": 1800,
            "previous_price": 2000,
            "price_change": -200,
            "price_change_pct": -10,
            "changed_fields": ["price"],
            "url": "https://www.rightmove.co.uk/properties/102",
        },
        {
            **base,
            "listing_id": "105",
            "event_type": "price_drop",
            "address": "5 Big Cut Way",
            "price": 1600,
            "previous_price": 2000,
            "price_change": -400,
            "price_change_pct": -20,
            "changed_fields": ["price"],
            "url": "https://www.rightmove.co.uk/properties/105",
        },
        {
            **base,
            "listing_id": "101",
            "event_type": "new",
            "address": "1 Test Street",
            "price": 1500,
            "previous_price": None,
            "price_change": None,
            "price_change_pct": None,
            "changed_fields": [],
            "url": "https://www.rightmove.co.uk/properties/101",
        },
        {
            **base,
            "listing_id": "103",
            "event_type": "price_increase",
            "address": "3 Rise Lane",
            "price": 1650,
            "previous_price": 1500,
            "price_change": 150,
            "price_change_pct": 10,
            "changed_fields": ["price", "beds"],
            "url": "https://www.rightmove.co.uk/properties/103",
        },
        {
            **base,
            "listing_id": "104",
            "event_type": "removed",
            "address": "4 Gone Court",
            "price": 1400,
            "previous_price": 1400,
            "price_change": 0,
            "price_change_pct": 0,
            "availability": "removed",
            "days_on_market": 30,
            "changed_fields": ["availability"],
            "url": "https://www.rightmove.co.uk/properties/104",
        },
    ]


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()
        cls.raw_rows = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
        cls.real_rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Watch Rightmove UK rents and price drops with Slack and Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Build monitor input",
            "Run Rightmove Price Monitor",
            "Build change digest",
            "Send Slack digest",
            "Split listing rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set watch settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set watch settings"]["main"][0][0]["node"],
            "Build monitor input",
        )
        self.assertEqual(
            self.workflow["connections"]["Build monitor input"]["main"][0][0]["node"],
            "Run Rightmove Price Monitor",
        )
        self.assertEqual(
            self.workflow["connections"]["Run Rightmove Price Monitor"]["main"][0][0]["node"],
            "Build change digest",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Build change digest"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split listing rows"])
        self.assertEqual(
            self.workflow["connections"]["Split listing rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 5)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertIn("rightmove-price-monitor-state", all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "locations": "string",
            "searchUrls": "string",
            "listingType": "string",
            "maxListings": "number",
            "minPrice": "number",
            "maxPrice": "number",
            "minBeds": "number",
            "maxBeds": "number",
            "monitorId": "string",
            "eventTypes": "string",
            "minPriceDropPct": "number",
            "trackRemoved": "boolean",
            "firstRunMode": "string",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
        self.assertEqual(assignments["locations"]["value"], "Manchester")
        self.assertEqual(assignments["listingType"]["value"], "rent")
        self.assertEqual(assignments["maxListings"]["value"], 50)
        self.assertEqual(assignments["maxPrice"]["value"], 2500)
        self.assertEqual(assignments["minBeds"]["value"], 2)
        self.assertEqual(assignments["monitorId"]["value"], "manchester-2bed-rent")
        self.assertEqual(assignments["eventTypes"]["value"], "new,price_drop,removed")
        self.assertEqual(assignments["minPriceDropPct"]["value"], 5)
        self.assertEqual(assignments["trackRemoved"]["value"], True)
        self.assertEqual(assignments["firstRunMode"]["value"], "seedOnly")

    def test_build_input_node_reads_settings(self):
        code = self.nodes["Build monitor input"]["parameters"]["jsCode"]
        for needle in (
            "Set watch settings",
            "locations",
            "searchUrls",
            "listingType",
            "maxListings",
            "minPrice",
            "maxPrice",
            "minBeds",
            "maxBeds",
            "monitorId",
            "eventTypes",
            "minPriceDropPct",
            "trackRemoved",
            "firstRunMode",
            "onlyChanges: true",
            "At most 20 locations",
            "At most 20 search URLs",
        ):
            self.assertIn(needle, code)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run Rightmove Price Monitor"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/actors/benthepythondev~rightmove-price-monitor/run-sync-get-dataset-items?timeout=300&format=json&clean=true",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        self.assertEqual(params["body"], "={{ JSON.stringify($json.actorInput) }}")
        slack = self.nodes["Send Slack digest"]["parameters"]
        self.assertEqual(slack["url"], "={{ $json.slackWebhookUrl }}")
        self.assertIn("$json.subject", slack["jsonBody"])
        self.assertIn("$json.digest", slack["jsonBody"])
        sheets = self.nodes["Append to Google Sheets"]["parameters"]
        self.assertEqual(sheets["operation"], "append")
        self.assertEqual(sheets["columns"]["mappingMode"], "autoMapInputData")

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_input(self):
        payload = self.runner.build_input()
        self.assertEqual(
            payload["actor_input"],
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
                "onlyChanges": True,
                "firstRunMode": "seedOnly",
                "eventTypes": ["new", "price_drop", "removed"],
                "minPriceDropPct": 5.0,
                "trackRemoved": True,
            },
        )
        self.assertEqual(payload["monitor_id"], "manchester-2bed-rent")
        self.assertEqual(payload["listing_type"], "rent")

        multi = self.runner.build_input(
            locations="Manchester, SW11; M1\nLeeds, Manchester",
            search_urls=(
                "https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E904\n"
                "https://www.rightmove.co.uk/property-for-sale/find.html?locationIdentifier=REGION%5E87490"
            ),
            listing_type="sale",
            max_listings=120,
            min_price=500,
            max_price=2000,
            min_beds=1,
            max_beds=3,
            monitor_id="uk-sale-watch",
            event_types="removed, price_drop, new, price_drop",
            min_price_drop_pct=7.5,
            track_removed=False,
            first_run_mode="emital",
        )
        self.assertEqual(multi["actor_input"]["locations"], ["Manchester", "SW11", "M1", "Leeds"])
        self.assertEqual(
            multi["actor_input"]["searchUrls"],
            [
                "https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E904",
                "https://www.rightmove.co.uk/property-for-sale/find.html?locationIdentifier=REGION%5E87490",
            ],
        )
        self.assertEqual(multi["actor_input"]["listingType"], "sale")
        self.assertEqual(multi["actor_input"]["maxListings"], 120)
        self.assertEqual(multi["actor_input"]["minPrice"], 500)
        self.assertEqual(multi["actor_input"]["maxPrice"], 2000)
        self.assertEqual(multi["actor_input"]["minBeds"], 1)
        self.assertEqual(multi["actor_input"]["maxBeds"], 3)
        self.assertEqual(multi["actor_input"]["monitorId"], "uk-sale-watch")
        self.assertEqual(multi["actor_input"]["eventTypes"], ["new", "price_drop", "removed"])
        self.assertEqual(multi["actor_input"]["minPriceDropPct"], 7.5)
        self.assertFalse(multi["actor_input"]["trackRemoved"])
        self.assertEqual(multi["actor_input"]["firstRunMode"], "emitAll")
        self.assertTrue(multi["actor_input"]["onlyChanges"])

        urls_only = self.runner.build_input(
            locations="",
            search_urls="https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E904",
        )
        self.assertEqual(urls_only["actor_input"]["locations"], [])
        self.assertEqual(len(urls_only["actor_input"]["searchUrls"]), 1)

        invalid = [
            {"locations": "", "search_urls": ""},
            {"locations": ", ; \n"},
            {"search_urls": "https://example.com/rightmove"},
            {"search_urls": "rightmove.co.uk/property-to-rent"},
            {"locations": ", ".join(f"Town{i}" for i in range(21))},
            {
                "locations": "",
                "search_urls": ";".join(
                    f"https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E{i}"
                    for i in range(21)
                ),
            },
            {"listing_type": "buy"},
            {"max_listings": 0},
            {"max_listings": 2001},
            {"max_listings": "many"},
            {"max_listings": True},
            {"min_price": -1},
            {"max_price": 100000001},
            {"min_beds": -1},
            {"max_beds": 11},
            {"min_price": 3000, "max_price": 2500},
            {"min_beds": 3, "max_beds": 2},
            {"event_types": ""},
            {"event_types": "new,sold"},
            {"min_price_drop_pct": -1},
            {"min_price_drop_pct": 100},
            {"min_price_drop_pct": "half"},
            {"first_run_mode": "baseline"},
            {"monitor_id": "x" * 81},
            {"track_removed": "maybe"},
        ]
        for bad in invalid:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.runner.build_input(**bad)

    def test_runner_parse_and_normalize(self):
        rows = self.runner.parse_listings(self.raw_rows)
        self.assertEqual(len(rows), 5)
        self.assertEqual(
            [row["listing_id"] for row in rows],
            ["46730965", "96612861", "96612846", "96612912", "96612915"],
        )
        first = rows[0]
        self.assertEqual(first["address"], "HENBURY STREET, Manchester, M14")
        self.assertEqual(first["event_type"], "new")
        self.assertEqual(first["price"], 170)
        self.assertEqual(first["price_frequency"], "weekly")
        self.assertEqual(first["beds"], 3)
        self.assertEqual(first["baths"], 2)
        self.assertEqual(first["days_on_market"], 4429)
        self.assertEqual(first["monitor_id"], "n8n-example-watch")
        self.assertEqual(first["source"], "Rightmove Rent & Price Change Monitor")
        self.assertTrue(first["url"].startswith("https://www.rightmove.co.uk/properties/"))

        deduped = self.runner.parse_listings([
            {"listing_id": "1", "event_type": "new", "price": 100, "url": "https://www.rightmove.co.uk/properties/1"},
            {"status": "no_results", "reason": "no_changes"},
            {"listing_id": "2", "event_type": "price_drop", "price": 200, "previous_price": 250,
             "price_change": -50, "price_change_pct": -20, "url": "https://www.rightmove.co.uk/properties/2"},
            {"listing_id": "1", "event_type": "new", "price": 999, "url": "https://www.rightmove.co.uk/properties/1"},
            {"address": "Missing id and url"},
            {"listing_id": "3", "event_type": "unknown", "price": 300},
        ])
        self.assertEqual([row["listing_id"] for row in deduped], ["2", "1"])
        self.assertEqual(deduped[1]["price"], 100)
        self.assertEqual(self.runner.parse_listings({"data": deduped[:1]}), deduped[:1])
        self.assertEqual(self.runner.parse_listings({"items": deduped[:1]}), deduped[:1])
        self.assertEqual(len(self.runner.parse_listings(deduped[0])), 1)
        url_only = self.runner.parse_listings([
            {"url": "https://www.rightmove.co.uk/properties/999", "event_type": "new", "price": 1200}
        ])
        self.assertEqual(len(url_only), 1)
        self.assertEqual(url_only[0]["listing_id"], "")
        self.assertEqual(url_only[0]["url"], "https://www.rightmove.co.uk/properties/999")
        self.assertEqual(self.runner.parse_listings(None), [])
        self.assertEqual(self.runner.parse_listings({"status": "no_results"}), [])

    def test_runner_digest(self):
        rows = self.runner.parse_listings(self.raw_rows)
        digest = self.runner.format_digest(rows)
        self.assertIn("Rightmove rent watch: 5 new", digest)
        self.assertIn("1. HENBURY STREET, Manchester, M14 (new: £170 pw)", digest)
        self.assertIn(
            "House Share | 3 bed | 2 bath | available_from:2027-07-01 | 4429 days on market | agent beehiveliving | Manchester, Greater Manchester",
            digest,
        )
        self.assertIn("https://www.rightmove.co.uk/properties/46730965", digest)
        self.assertIn(f"Powered by {ACTOR_URL}", digest)
        self.assertEqual(self.runner.format_digest([], listing_type="rent"), "Rightmove rent watch: no changes")
        self.assertEqual(self.runner.format_digest([], listing_type="sale"), "Rightmove sale watch: no changes")
        self.assertEqual(self.runner.format_money("GBP", 1800, "monthly"), "£1,800 pcm")
        self.assertEqual(self.runner.format_money("GBP", 170, "weekly"), "£170 pw")
        self.assertEqual(self.runner.format_money("GBP", 1234.5, ""), "£1,234.50")
        self.assertEqual(self.runner.format_money("EUR", 1000, "monthly"), "€1,000 pcm")
        self.assertEqual(self.runner.format_money("GBP", None), "?")

        changes = self.runner.parse_listings(mixed_rows())
        self.assertEqual(
            [row["listing_id"] for row in changes],
            ["105", "102", "101", "103", "104"],
        )
        digest = self.runner.format_digest(changes)
        self.assertIn("Rightmove rent watch: 2 price drops, 1 new, 1 price increase, 1 removed", digest)
        self.assertIn("1. 5 Big Cut Way (price_drop: £2,000 pcm -> £1,600 pcm (-£400, -20.00%))", digest)
        self.assertIn("2. 2 Drop Road (price_drop: £2,000 pcm -> £1,800 pcm (-£200, -10.00%))", digest)
        self.assertIn("3. 1 Test Street (new: £1,500 pcm)", digest)
        self.assertIn("4. 3 Rise Lane (price_increase: £1,500 pcm -> £1,650 pcm (+£150, +10.00%))", digest)
        self.assertIn("5. 4 Gone Court (removed: last price £1,400 pcm)", digest)
        self.assertIn("changed: beds", digest)
        self.assertIn("changed: availability", digest)
        self.assertNotIn("changed: price", digest)
        self.assertEqual(
            self.runner.format_subject([{"event_type": "new", "listing_type": "sale"}], listing_type="sale"),
            "Rightmove sale watch: 1 new",
        )
        weekly = self.runner.normalize_listing({
            "listing_id": "7", "event_type": "price_drop", "address": "Weekly Flat",
            "price": 180, "previous_price": 200, "price_change": -20, "price_change_pct": -10,
            "price_currency": "GBP", "price_frequency": "weekly", "listing_type": "rent",
        })
        self.assertIn(
            "Weekly Flat (price_drop: £200 pw -> £180 pw (-£20, -10.00%))",
            self.runner.format_digest([weekly]),
        )

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--locations", "Manchester, SW11",
                "--listing-type", "rent",
                "--max-listings", "10",
                "--max-price", "2000",
                "--min-beds", "2",
                "--monitor-id", "test-watch",
                "--event-types", "new,price_drop",
                "--min-price-drop-pct", "5",
                "--no-track-removed",
                "--first-run-mode", "emitAll",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
            env={**os.environ, "IE_DISABLE_FUNNEL_FORWARD": "1"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["monitor_id"], "test-watch")
        self.assertEqual(data["listing_type"], "rent")
        self.assertEqual(
            data["actor_input"],
            {
                "locations": ["Manchester", "SW11"],
                "searchUrls": [],
                "listingType": "rent",
                "sortBy": "newest",
                "maxListings": 10,
                "minPrice": 0,
                "maxPrice": 2000,
                "minBeds": 2,
                "maxBeds": 0,
                "monitorId": "test-watch",
                "onlyChanges": True,
                "firstRunMode": "emitAll",
                "eventTypes": ["new", "price_drop"],
                "minPriceDropPct": 5.0,
                "trackRemoved": False,
            },
        )
        default_proc = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--dry-run"],
            cwd=ROOT, text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(default_proc.returncode, 0, default_proc.stderr)
        default_data = json.loads(default_proc.stdout)
        self.assertEqual(default_data["monitor_id"], "manchester-2bed-rent")
        self.assertEqual(default_data["actor_input"]["firstRunMode"], "seedOnly")
        self.assertTrue(default_data["actor_input"]["onlyChanges"])

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint(self):
        captured = []
        calls = {"count": 0}
        source_rows = self.raw_rows

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                calls["count"] += 1
                captured.append({
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "probe": self.headers.get("X-IE-Probe"),
                    "body": body,
                })
                if calls["count"] == 1:
                    rows = source_rows
                else:
                    rows = [{"status": "no_results", "reason": "no_changes"}]
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "rightmove.json"
                digest_path = pathlib.Path(tmp) / "digest.txt"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                env = {k: v for k, v in os.environ.items() if k not in ("APIFY_TOKEN", "RIGHTMOVE_APIFY_TOKEN")}
                base_args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--locations", "Manchester, SW11",
                    "--max-listings", "5",
                    "--min-beds", "0",
                    "--max-price", "0",
                    "--monitor-id", "test-watch",
                    "--digest-output", str(digest_path),
                    "--probe",
                ]
                proc = subprocess.run(
                    base_args + ["--output", str(out_path), "--github-output", str(gh_path)],
                    cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(captured), 1)
                self.assertEqual(captured[0]["auth"], "Bearer test-token")
                self.assertEqual(captured[0]["probe"], "1")
                self.assertIn("timeout=300", captured[0]["path"])
                self.assertIn("format=json", captured[0]["path"])
                self.assertIn("clean=true", captured[0]["path"])
                self.assertEqual(
                    captured[0]["body"],
                    {
                        "locations": ["Manchester", "SW11"],
                        "searchUrls": [],
                        "listingType": "rent",
                        "sortBy": "newest",
                        "maxListings": 5,
                        "minPrice": 0,
                        "maxPrice": 0,
                        "minBeds": 0,
                        "maxBeds": 0,
                        "monitorId": "test-watch",
                        "onlyChanges": True,
                        "firstRunMode": "seedOnly",
                        "eventTypes": ["new", "price_drop", "removed"],
                        "minPriceDropPct": 5.0,
                        "trackRemoved": True,
                    },
                )
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 5)
                self.assertEqual(written[0]["listing_id"], "46730965")
                self.assertEqual(written[0]["address"], "HENBURY STREET, Manchester, M14")
                digest_text = digest_path.read_text(encoding="utf-8")
                self.assertTrue(digest_text.startswith("Rightmove rent watch: 5 new"))
                self.assertIn(ACTOR_URL, digest_text)
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=5", gh_text)
                self.assertIn("new_count=5", gh_text)
                self.assertIn("price_drop_count=0", gh_text)
                self.assertIn("price_increase_count=0", gh_text)
                self.assertIn("removed_count=0", gh_text)
                self.assertIn("RIGHTMOVE_EOF", gh_text)
                self.assertIn("digest_path=", gh_text)

                gh_path2 = pathlib.Path(tmp) / "github-output-2.txt"
                out_path2 = pathlib.Path(tmp) / "rightmove-2.json"
                proc = subprocess.run(
                    base_args + ["--output", str(out_path2), "--github-output", str(gh_path2)],
                    cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("Rightmove rent watch: no changes", proc.stdout)
                self.assertEqual(json.loads(out_path2.read_text(encoding="utf-8")), [])
                gh_text2 = gh_path2.read_text(encoding="utf-8")
                self.assertIn("count=0", gh_text2)
                self.assertIn("subject=Rightmove rent watch: no changes", gh_text2)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            proc = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                ],
                cwd=ROOT, text=True, capture_output=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        self.assertEqual(len(self.raw_rows), 5)
        self.assertEqual(len(self.real_rows), 5)
        required = {
            "listing_id", "event_type", "address", "price", "previous_price", "price_change",
            "price_change_pct", "price_currency", "price_display", "price_frequency", "beds",
            "baths", "property_type", "availability", "days_on_market", "url", "agent",
            "agent_phone", "latitude", "longitude", "image", "listing_type", "search_location",
            "changed_fields", "first_seen_at", "last_seen_at", "detected_at", "monitor_id",
            "source",
        }
        for row in self.real_rows:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertNotEqual(row.get("status"), "no_results")
        self.assertEqual(self.real_rows[0]["listing_id"], "46730965")
        self.assertEqual(self.real_rows[0]["address"], "HENBURY STREET, Manchester, M14")
        self.assertEqual(self.real_rows[0]["price"], 170)
        self.assertEqual(self.real_rows[0]["event_type"], "new")
        self.assertEqual(self.real_rows[0]["days_on_market"], 4429)
        self.assertEqual(self.real_rows[0]["source"], "Rightmove Rent & Price Change Monitor")
        input_example = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(
            input_example,
            {
                "locations": ["Manchester"],
                "listingType": "rent",
                "maxListings": 5,
                "monitorId": "n8n-example-watch",
            },
        )
        digest = (ROOT / "examples" / "digest.txt").read_text(encoding="utf-8")
        self.assertTrue(digest.startswith("Rightmove rent watch: 5 new"))
        self.assertIn(ACTOR_URL, digest)
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/rightmove-price-monitor")
        self.assertEqual(snapshot["actor_id"], "E8Bh19W3ldSN20uAw")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertEqual(prices["apify-actor-start"], 0.00005)
        self.assertEqual(prices["apify-default-dataset-item"], 0.002)
        upcoming = snapshot["upcoming_pricing"]
        self.assertEqual(upcoming["starts_at"], "2026-12-25T20:14:18Z")
        upcoming_prices = {event["event"]: event["price_usd"] for event in upcoming["events"]}
        self.assertEqual(upcoming_prices["apify-actor-start"], 0.005)
        self.assertEqual(upcoming_prices["monitor-event"], 0.0015)
        self.assertGreaterEqual(snapshot["stats"]["total_runs"], 199)
        self.assertGreaterEqual(snapshot["stats"]["total_users"], 2)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in (
            "n8n", ACTOR_URL, "Import from File", "Authorization: Bearer", "GitHub Action",
            "FAQ", "seedOnly", "price_drop", "price_change_pct", "days_on_market",
            "Rightmove prohibits the scraping", "rightmove-price-monitor-state",
        ):
            self.assertIn(needle, readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(ACTOR_URL, llms)
        self.assertIn("seedOnly", llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for needle in (
            "using: composite", "apify_token", "github.action_path",
            "output_path", "digest_path", "monitor_id",
        ):
            self.assertIn(needle, action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in (
            "# Listing research:", "## Search terms", "## Rivals", "## Applied",
            "## Feature baseline", "## AI search", "## Rank after live",
        ):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in PROHIBITED:
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
