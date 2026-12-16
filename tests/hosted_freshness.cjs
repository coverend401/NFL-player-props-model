const assert = require('node:assert/strict');
const {requireUpcoming} = require('../scripts/verify_hosted_research.cjs');
const now = Date.parse('2026-12-16T23:00:00Z');
assert.throws(() => requireUpcoming({game_kickoffs: {old: '2026-12-15T01:15:00Z'}}, now), /STALE_RESEARCH_SLATE/);
assert.doesNotThrow(() => requireUpcoming({game_kickoffs: {next: '2026-12-18T01:15:00Z'}}, now));
assert.throws(() => requireUpcoming({game_kickoffs: {next: '2026-12-18T01:15:00Z'}}, Date.parse('2026-12-18T00:15:00Z')), /STALE_RESEARCH_SLATE/);
assert.throws(() => requireUpcoming({game_kickoffs: {bad: 'invalid'}}, now), /STALE_RESEARCH_SLATE/);
console.log('Hosted stale-slate guards: PASS');
