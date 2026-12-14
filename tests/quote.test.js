process.env.TZ = "Asia/Kolkata";   // the arena is in India - set this before any Date is used
const test = require("node:test");
const assert = require("node:assert");
const q = require("../static/quote.js");

test("slotLabel shows 12 PM for noon", () => {
  assert.strictEqual(q.slotLabel(12), "12 PM");
});

test("buildQuoteUrl sends start_hour (matches the API contract)", () => {
  assert.strictEqual(
    q.buildQuoteUrl(1, "2026-12-12", 18, 2),
    "/api/quote?court_id=1&date=2026-12-12&start_hour=18&hours=2"
  );
});

test("quoteSummary shows the correct total text", () => {
  const summary = q.quoteSummary({
    subtotal: 3200, gst: 576, total: 3776, lines: [{}, {}]
  });
  assert.strictEqual(summary, "2 hours: \u20b93,200 + GST \u20b9576 = \u20b93,776");
});

test("todayISO uses the India date, not UTC", () => {
  assert.strictEqual(
    q.todayISO(new Date("2026-12-12T20:00:00Z")),
    "2026-12-13"
  );
});

test("formatRupees uses Indian grouping", () => {
  assert.strictEqual(q.formatRupees(125000), "\u20b91,25,000");
});
