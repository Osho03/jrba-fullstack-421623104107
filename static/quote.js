// quote.js - price-quote helpers for the booking page (written by the previous developer)
// Works in the browser (as a normal <script>) and in Node.js (for tests).
function todayISO(now) {
  // Today's date in India as YYYY-MM-DD - the default value of the date box
  now = now || new Date();
  return now.toISOString().slice(0, 10);
}

function slotLabel(hour) {
  // 6 -> "6 AM", 12 -> "12 PM", 18 -> "6 PM"
  const suffix = hour < 12 ? "AM" : "PM";
  const h = hour % 12 === 0 ? 12 : hour % 12;
  return h + " " + suffix;
}

function formatRupees(amount) {
  // 3540 -> "₹3,540" and 125000 -> "₹1,25,000" (Indian grouping)
  return "₹" + Number(amount).toLocaleString("en-IN");
}

function buildQuoteUrl(courtId, playDate, startHour, hours) {
  // The URL the page calls to get a price quote from the server
  const params = new URLSearchParams({
    court_id: courtId, date: playDate, start_hour: startHour, hours: hours
  });
  return "/api/quote?" + params.toString();
}

function quoteSummary(quote) {
  // One line for the page, e.g. "2 hours: ₹3,200 + GST ₹576 = ₹3,776"
  const label = quote.lines.length === 1 ? "1 hour" : quote.lines.length + " hours";
  return label + ": " + formatRupees(quote.subtotal) + " + GST " + formatRupees(quote.gst) +
    " = " + formatRupees(quote.total_amount);
}

if (typeof module !== "undefined") {
  module.exports = { todayISO, slotLabel, formatRupees, buildQuoteUrl, quoteSummary };
}
