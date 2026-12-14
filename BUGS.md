# Bugs fixed (Task 4)

The price-quote feature had six bugs. Each fix has its own `Fix:` commit and a test
that failed before the fix and passes after it.

| # | Ticket | Side (client / server / contract) | Cause in the code | Fix | Test that proves it |
|---|--------|-----------------------------------|-------------------|-----|---------------------|
| T1 | "Every quote on the page says Validation failed." | Contract / client | `buildQuoteUrl()` sent the parameter `start=` but the API reads `start_hour`, so validation failed. | Send `start_hour` in the query string. | `tests/quote.test.js` – "buildQuoteUrl sends start_hour" |
| T2 | "Once the quote appears, the total shows ₹NaN." | Client | `quoteSummary()` read `quote.total_amount`, which does not exist; the API returns `total`. | Read `quote.total`. | `tests/quote.test.js` – "quoteSummary shows the correct total text" |
| T3 | "A 6 PM booking on a weekday was charged the normal price, but 6 PM is peak time." | Server | `is_peak()` used `hour > PEAK_FROM`, so 18:00 was treated as off-peak. | Use `hour >= PEAK_FROM`. | `tests/test_app.py` – `test_peak_hours_start_at_18` |
| T4 | "Nobody can book the 9 PM slot – it says the arena closes at 22:00." | Server | `check_slot()` used `start_hour + hours >= CLOSE_HOUR`, rejecting a booking that ends exactly at 22:00. | Use `> CLOSE_HOUR`. | `tests/test_app.py` – `test_booking_can_end_at_close` |
| T5 | "Cricket Net, 7 PM on a Monday: GST ₹67, accountant says ₹68." | Server | GST used `int()` truncation, so 67.5 became 67 instead of rounding up. | Round half up: `int(subtotal * GST_PERCENT / 100 + 0.5)`. | `tests/test_app.py` – `test_gst_rounds_half_up` |
| T6 | "When I open the site after midnight, the date box shows yesterday's date." | Client | `todayISO()` used `toISOString()` (UTC), so before 05:30 IST it was still the previous day. | Shift to IST (+5:30) and read the UTC parts. | `tests/quote.test.js` – "todayISO uses the India date, not UTC" |
