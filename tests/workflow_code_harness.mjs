import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'rightmove-price-watch.json'), 'utf8')
);
const buildNode = workflow.nodes.find((item) => item.name === 'Build monitor input');
const digestNode = workflow.nodes.find((item) => item.name === 'Build change digest');
assert.ok(buildNode, 'workflow must contain the Build monitor input Code node');
assert.ok(digestNode, 'workflow must contain the Build change digest Code node');
const buildCode = buildNode.parameters.jsCode;
const digestCode = digestNode.parameters.jsCode;
const rawRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'raw-run.json'), 'utf8')
);

const defaultConfig = {
  locations: 'Manchester',
  searchUrls: '',
  listingType: 'rent',
  maxListings: 50,
  minPrice: 0,
  maxPrice: 2500,
  minBeds: 2,
  maxBeds: 0,
  monitorId: 'manchester-2bed-rent',
  eventTypes: 'new,price_drop,removed',
  minPriceDropPct: 5,
  trackRemoved: true,
  firstRunMode: 'seedOnly',
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runBuild(config) {
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$', buildCode);
  return fn($);
}

function runDigest(input, settings = { listingType: 'rent', slackWebhookUrl: defaultConfig.slackWebhookUrl }) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $ = (name) => {
    assert.equal(name, 'Build monitor input');
    return { first: () => ({ json: settings }) };
  };
  const fn = new Function('$input', '$', digestCode);
  return fn($input, $);
}

// Default settings map to one complete Actor input.
const built = runBuild(defaultConfig);
assert.equal(built.length, 1);
assert.deepEqual(built[0].json.actorInput, {
  locations: ['Manchester'],
  searchUrls: [],
  listingType: 'rent',
  sortBy: 'newest',
  maxListings: 50,
  minPrice: 0,
  maxPrice: 2500,
  minBeds: 2,
  maxBeds: 0,
  monitorId: 'manchester-2bed-rent',
  onlyChanges: true,
  firstRunMode: 'seedOnly',
  eventTypes: ['new', 'price_drop', 'removed'],
  minPriceDropPct: 5,
  trackRemoved: true,
});
assert.equal(built[0].json.monitorId, 'manchester-2bed-rent');
assert.equal(built[0].json.listingType, 'rent');
assert.equal(built[0].json.slackWebhookUrl, defaultConfig.slackWebhookUrl);

// Multiple locations, dedupe, aliases and canonical event order.
const multi = runBuild({
  ...defaultConfig,
  locations: 'Manchester, SW11; M1\nLeeds, Manchester',
  searchUrls: 'https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E904;https://www.rightmove.co.uk/property-for-sale/find.html?locationIdentifier=REGION%5E87490;https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E904',
  eventTypes: 'removed, price_drop, new, price_drop',
  firstRunMode: 'emital',
  trackRemoved: 'no',
  monitorId: '',
});
assert.deepEqual(multi[0].json.actorInput.locations, ['Manchester', 'SW11', 'M1', 'Leeds']);
assert.deepEqual(multi[0].json.actorInput.searchUrls, [
  'https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E904',
  'https://www.rightmove.co.uk/property-for-sale/find.html?locationIdentifier=REGION%5E87490',
]);
assert.deepEqual(multi[0].json.actorInput.eventTypes, ['new', 'price_drop', 'removed']);
assert.equal(multi[0].json.actorInput.firstRunMode, 'emitAll');
assert.equal(multi[0].json.actorInput.trackRemoved, false);
assert.equal(multi[0].json.actorInput.monitorId, '');

// Search URLs alone satisfy the watch.
const urlsOnly = runBuild({
  ...defaultConfig,
  locations: '',
  searchUrls: 'https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E904',
});
assert.deepEqual(urlsOnly[0].json.actorInput.locations, []);
assert.equal(urlsOnly[0].json.actorInput.searchUrls.length, 1);

// Validation errors.
assert.throws(() => runBuild({ ...defaultConfig, locations: '', searchUrls: '' }), /at least one location or search URL/i);
assert.throws(() => runBuild({ ...defaultConfig, searchUrls: 'https://example.com/rightmove' }), /rightmove\.co\.uk URLs/i);
assert.throws(() => runBuild({ ...defaultConfig, searchUrls: 'rightmove.co.uk/property-to-rent' }), /rightmove\.co\.uk URLs/i);
assert.throws(
  () => runBuild({ ...defaultConfig, locations: Array.from({ length: 21 }, (_, i) => `Town ${i}`).join(', ') }),
  /At most 20 locations/i
);
assert.throws(
  () => runBuild({
    ...defaultConfig,
    locations: '',
    searchUrls: Array.from({ length: 21 }, (_, i) => `https://www.rightmove.co.uk/property-to-rent/find.html?locationIdentifier=REGION%5E${i}`).join(';'),
  }),
  /At most 20 search URLs/i
);
assert.throws(() => runBuild({ ...defaultConfig, listingType: 'buy' }), /rent or sale/i);
assert.throws(() => runBuild({ ...defaultConfig, maxListings: 0 }), /maxListings must be an integer/i);
assert.throws(() => runBuild({ ...defaultConfig, maxListings: 2001 }), /maxListings must be an integer/i);
assert.throws(() => runBuild({ ...defaultConfig, maxListings: 'many' }), /maxListings must be an integer/i);
assert.throws(() => runBuild({ ...defaultConfig, minPrice: 3000, maxPrice: 2500 }), /maxPrice must be 0 or greater/i);
assert.throws(() => runBuild({ ...defaultConfig, minBeds: 3, maxBeds: 2 }), /maxBeds must be 0 or greater/i);
assert.throws(() => runBuild({ ...defaultConfig, eventTypes: '  ' }), /at least one event type/i);
assert.throws(() => runBuild({ ...defaultConfig, eventTypes: 'new,sold' }), /Unknown event type/i);
assert.throws(() => runBuild({ ...defaultConfig, minPriceDropPct: -1 }), /number between 0 and 99/i);
assert.throws(() => runBuild({ ...defaultConfig, minPriceDropPct: 100 }), /number between 0 and 99/i);
assert.throws(() => runBuild({ ...defaultConfig, firstRunMode: 'baseline' }), /emitAll or seedOnly/i);
assert.throws(() => runBuild({ ...defaultConfig, monitorId: 'x'.repeat(81) }), /80 characters/i);
assert.throws(() => runBuild({ ...defaultConfig, trackRemoved: 'maybe' }), /true or false/i);
assert.throws(() => runBuild({ ...defaultConfig, maxPrice: 'lots' }), /maxPrice must be an integer/i);
assert.throws(() => runBuild({ ...defaultConfig, maxListings: true }), /maxListings must be an integer/i);
assert.throws(() => runBuild({ ...defaultConfig, minPriceDropPct: false }), /number between 0 and 99/i);

// First live run: five new rows, sorted by price, with real facts.
let out = runDigest([rawRows], { listingType: 'rent', slackWebhookUrl: defaultConfig.slackWebhookUrl });
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.price_drop_count, 0);
assert.equal(out[0].json.price_increase_count, 0);
assert.equal(out[0].json.removed_count, 0);
assert.equal(out[0].json.subject, 'Rightmove rent watch: 5 new');
assert.equal(out[0].json.slackWebhookUrl, defaultConfig.slackWebhookUrl);
assert.equal(out[0].json.listings[0].listing_id, '46730965');
assert.equal(out[0].json.listings[0].address, 'HENBURY STREET, Manchester, M14');
assert.equal(out[0].json.listings[0].price, 170);
assert.equal(out[0].json.listings[0].price_frequency, 'weekly');
assert.equal(out[0].json.listings[0].days_on_market, 4429);
assert.equal(out[0].json.listings[0].event_type, 'new');
assert.equal(out[0].json.listings[1].listing_id, '96612861');
assert.equal(out[0].json.listings[0].source, 'Rightmove Rent & Price Change Monitor');
assert.ok(out[0].json.digest.includes('1. HENBURY STREET, Manchester, M14 (new: £170 pw)'));
assert.ok(out[0].json.digest.includes('House Share | 3 bed | 2 bath | available_from:2027-07-01 | 4429 days on market | agent beehiveliving | Manchester, Greater Manchester'));
assert.ok(out[0].json.digest.includes('https://www.rightmove.co.uk/properties/46730965'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/rightmove-price-monitor'));
assert.ok(!out[0].json.digest.startsWith('Rightmove rent watch:'));

// Empty, no_results and malformed responses return no items.
assert.deepEqual(runDigest([{ status: 'no_results', reason: 'seed_only_baseline_saved' }]), []);
assert.deepEqual(runDigest([{ status: 'no_results', reason: 'no_changes' }]), []);
assert.deepEqual(runDigest([]), []);
assert.deepEqual(runDigest([[{ address: 'No id and no url', price: 1000 }]]), []);
assert.deepEqual(runDigest([[{ listing_id: '1', event_type: 'unknown', price: 100 }]]), []);

// Mixed event types: priority order, prices, percentage changes and removed rows.
const baseRow = {
  price_currency: 'GBP',
  price_frequency: 'monthly',
  listing_type: 'rent',
  search_location: 'Manchester',
  monitor_id: 'manchester-2bed-rent',
  beds: 2,
  baths: 1,
  agent: 'Test Agent',
  property_type: 'Flat',
  days_on_market: 5,
  availability: 'available_from:2026-12-20',
};
const drop = {
  ...baseRow,
  listing_id: '102',
  event_type: 'price_drop',
  address: '2 Drop Road',
  price: 1800,
  previous_price: 2000,
  price_change: -200,
  price_change_pct: -10,
  changed_fields: ['price'],
  url: 'https://www.rightmove.co.uk/properties/102',
};
const dropLarger = {
  ...baseRow,
  listing_id: '105',
  event_type: 'price_drop',
  address: '5 Big Cut Way',
  price: 1600,
  previous_price: 2000,
  price_change: -400,
  price_change_pct: -20,
  changed_fields: ['price'],
  url: 'https://www.rightmove.co.uk/properties/105',
};
const fresh = {
  ...baseRow,
  listing_id: '101',
  event_type: 'new',
  address: '1 Test Street',
  price: 1500,
  previous_price: null,
  price_change: null,
  price_change_pct: null,
  changed_fields: [],
  url: 'https://www.rightmove.co.uk/properties/101',
};
const increase = {
  ...baseRow,
  listing_id: '103',
  event_type: 'price_increase',
  address: '3 Rise Lane',
  price: 1650,
  previous_price: 1500,
  price_change: 150,
  price_change_pct: 10,
  changed_fields: ['price', 'beds'],
  url: 'https://www.rightmove.co.uk/properties/103',
};
const removed = {
  ...baseRow,
  listing_id: '104',
  event_type: 'removed',
  address: '4 Gone Court',
  price: 1400,
  previous_price: 1400,
  price_change: 0,
  price_change_pct: 0,
  availability: 'removed',
  days_on_market: 30,
  changed_fields: ['availability'],
  url: 'https://www.rightmove.co.uk/properties/104',
};
out = runDigest([[fresh, increase, removed, drop, dropLarger, { ...drop, address: 'Duplicate row' }]], {
  listingType: 'rent',
  slackWebhookUrl: defaultConfig.slackWebhookUrl,
});
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.price_drop_count, 2);
assert.equal(out[0].json.new_count, 1);
assert.equal(out[0].json.price_increase_count, 1);
assert.equal(out[0].json.removed_count, 1);
assert.equal(out[0].json.subject, 'Rightmove rent watch: 2 price drops, 1 new, 1 price increase, 1 removed');
assert.deepEqual(
  out[0].json.listings.map((row) => row.listing_id),
  ['105', '102', '101', '103', '104']
);
assert.ok(out[0].json.digest.includes('1. 5 Big Cut Way (price_drop: £2,000 pcm -> £1,600 pcm (-£400, -20.00%))'));
assert.ok(out[0].json.digest.includes('2. 2 Drop Road (price_drop: £2,000 pcm -> £1,800 pcm (-£200, -10.00%))'));
assert.ok(out[0].json.digest.includes('3. 1 Test Street (new: £1,500 pcm)'));
assert.ok(out[0].json.digest.includes('4. 3 Rise Lane (price_increase: £1,500 pcm -> £1,650 pcm (+£150, +10.00%))'));
assert.ok(out[0].json.digest.includes('5. 4 Gone Court (removed: last price £1,400 pcm)'));
assert.ok(out[0].json.digest.includes('changed: beds'));
assert.ok(out[0].json.digest.includes('changed: availability'));
assert.ok(!out[0].json.digest.includes('changed: price'));

// Wrapped responses, single objects and URL-only listing keys are accepted.
out = runDigest([{ data: rawRows }], { listingType: 'rent' });
assert.equal(out[0].json.count, 5);
out = runDigest([{ items: rawRows.slice(0, 2) }], { listingType: 'rent' });
assert.equal(out[0].json.count, 2);
out = runDigest([rawRows[0]], { listingType: 'rent' });
assert.equal(out[0].json.count, 1);
out = runDigest([{ url: 'https://www.rightmove.co.uk/properties/999', event_type: 'new', price: 1200, listing_type: 'sale', price_frequency: 'monthly' }], { listingType: 'sale' });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.subject, 'Rightmove sale watch: 1 new');
assert.equal(out[0].json.listings[0].listing_id, '');

console.log('workflow code harness: all checks passed');
