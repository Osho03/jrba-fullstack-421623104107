"use strict";

// Element references
const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const authForms = document.getElementById("auth-forms");
const logoutBtn = document.getElementById("logout-btn");
const userInfo = document.getElementById("user-info");
const courtSelect = document.getElementById("court-select");
const dateInput = document.getElementById("date-input");
const hoursSelect = document.getElementById("hours-select");
const slotsEl = document.getElementById("slots");
const quoteEl = document.getElementById("quote");
const bookBtn = document.getElementById("book-btn");
const messageEl = document.getElementById("message");
const myBookingsEl = document.getElementById("my-bookings");

const state = { user: null, selectedHour: null };

// --------------------------------------------------------------------------- //
// Helpers
// --------------------------------------------------------------------------- //
async function api(path, options) {
  const opts = Object.assign({ headers: { "Content-Type": "application/json" } }, options);
  let response;
  try {
    response = await fetch(path, opts);
  } catch (err) {
    throw new Error("Cannot reach the server. Check your connection and try again.");
  }

  let data = null;
  const text = await response.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch (err) {
      data = null;
    }
  }

  if (!response.ok) {
    let message = (data && data.error) ? data.error : "Request failed (" + response.status + ")";
    if (data && data.details && typeof data.details === "object") {
      const parts = Object.keys(data.details).map(function (key) {
        return data.details[key];
      });
      if (parts.length) {
        message += ": " + parts.join("; ");
      }
    }
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return data;
}

function showMessage(text, kind) {
  messageEl.textContent = text || "";
  messageEl.className = "message" + (kind ? " " + kind : "");
}

// --------------------------------------------------------------------------- //
// Auth state
// --------------------------------------------------------------------------- //
function setUser(user) {
  state.user = user;
  const authed = !!user;
  authForms.hidden = authed;
  userInfo.hidden = !authed;
  logoutBtn.hidden = !authed;
  userInfo.textContent = authed ? "Logged in as " + user.name : "";
}

async function loadMe() {
  try {
    const data = await api("/api/auth/me");
    setUser(data.user);
    await loadMyBookings();
  } catch (err) {
    setUser(null);
    await loadMyBookings();
  }
}

// --------------------------------------------------------------------------- //
// Courts and slots
// --------------------------------------------------------------------------- //
async function loadCourts() {
  try {
    const data = await api("/api/courts");
    courtSelect.textContent = "";
    data.courts.forEach(function (court) {
      const option = document.createElement("option");
      option.value = court.id;
      option.textContent = court.name + " - " + formatRupees(court.price_per_hour) + "/hour";
      courtSelect.appendChild(option);
    });
  } catch (err) {
    showMessage(err.message, "error");
  }
}

async function loadSlots() {
  const courtId = courtSelect.value;
  const day = dateInput.value;
  slotsEl.textContent = "";
  state.selectedHour = null;
  quoteEl.textContent = "";
  if (!courtId || !day) {
    return;
  }

  const loading = document.createElement("p");
  loading.className = "muted";
  loading.textContent = "Loading\u2026";
  slotsEl.appendChild(loading);

  try {
    const data = await api(
      "/api/courts/" + encodeURIComponent(courtId) + "/slots?date=" + encodeURIComponent(day)
    );
    slotsEl.textContent = "";
    data.slots.forEach(function (slot) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "slot " + (slot.available ? "available" : "booked");
      button.dataset.hour = slot.hour;
      button.textContent = slotLabel(slot.hour);
      button.setAttribute("aria-pressed", "false");
      button.setAttribute("aria-label", slotLabel(slot.hour) + (slot.available ? " available" : " booked"));
      button.disabled = !slot.available;
      if (slot.available) {
        button.addEventListener("click", function () {
          selectSlot(slot.hour, button);
        });
      }
      slotsEl.appendChild(button);
    });
  } catch (err) {
    slotsEl.textContent = "";
    showMessage(err.message, "error");
  }
}

function selectSlot(hour, button) {
  Array.prototype.forEach.call(slotsEl.querySelectorAll(".slot.selected"), function (el) {
    el.classList.remove("selected");
    el.setAttribute("aria-pressed", "false");
  });
  state.selectedHour = hour;
  button.classList.add("selected");
  button.setAttribute("aria-pressed", "true");
  updateQuote();
}

async function updateQuote() {
  quoteEl.textContent = "";
  const courtId = courtSelect.value;
  const day = dateInput.value;
  const hours = Number(hoursSelect.value);
  if (state.selectedHour === null || !courtId || !day) {
    return;
  }
  try {
    const url = buildQuoteUrl(courtId, day, state.selectedHour, hours);
    const data = await api(url);
    quoteEl.textContent = quoteSummary(data);
  } catch (err) {
    quoteEl.textContent = "";
    showMessage(err.message, "error");
  }
}

// --------------------------------------------------------------------------- //
// Bookings
// --------------------------------------------------------------------------- //
function emptyItem(text) {
  const item = document.createElement("li");
  item.className = "empty";
  item.textContent = text;
  return item;
}

async function loadMyBookings() {
  myBookingsEl.textContent = "";
  if (!state.user) {
    myBookingsEl.appendChild(emptyItem("Log in to see your bookings."));
    return;
  }
  try {
    const data = await api("/api/bookings/mine");
    if (!data.bookings.length) {
      myBookingsEl.appendChild(emptyItem("No bookings yet \u2014 grab a slot above."));
      return;
    }
    data.bookings.forEach(function (booking) {
      const item = document.createElement("li");
      item.dataset.id = booking.id;
      if (booking.status === "cancelled") {
        item.classList.add("is-cancelled");
      }

      const main = document.createElement("div");
      main.className = "bk-main";
      const court = document.createElement("span");
      court.className = "bk-court";
      court.textContent = booking.court_name;
      const meta = document.createElement("span");
      meta.className = "bk-meta";
      const startLabel = slotLabel(booking.start_hour);
      const endLabel = slotLabel(booking.start_hour + booking.hours);
      meta.textContent = booking.play_date + " \u00b7 " + startLabel + " \u2013 " + endLabel;
      main.appendChild(court);
      main.appendChild(meta);

      const side = document.createElement("div");
      side.className = "bk-side";
      const amount = document.createElement("span");
      amount.className = "bk-amount";
      amount.textContent = formatRupees(booking.amount);
      const badge = document.createElement("span");
      badge.className = "badge " + (booking.status === "booked" ? "badge-ok" : "badge-muted");
      badge.textContent = booking.status;
      side.appendChild(amount);
      side.appendChild(badge);

      if (booking.status === "booked") {
        const cancelButton = document.createElement("button");
        cancelButton.type = "button";
        cancelButton.className = "cancel-btn btn btn-ghost btn-sm";
        cancelButton.textContent = "Cancel";
        cancelButton.addEventListener("click", function () {
          cancelBooking(booking.id);
        });
        side.appendChild(cancelButton);
      }

      item.appendChild(main);
      item.appendChild(side);
      myBookingsEl.appendChild(item);
    });
  } catch (err) {
    showMessage(err.message, "error");
  }
}

async function book() {
  if (!state.user) {
    showMessage("Please log in to book a slot.", "error");
    return;
  }
  if (state.selectedHour === null) {
    showMessage("Pick an available slot first.", "error");
    return;
  }
  const body = {
    court_id: Number(courtSelect.value),
    date: dateInput.value,
    start_hour: state.selectedHour,
    hours: Number(hoursSelect.value)
  };
  try {
    const booking = await api("/api/bookings", {
      method: "POST",
      body: JSON.stringify(body)
    });
    showMessage("Booked! Booking #" + booking.id + " - " + formatRupees(booking.amount), "ok");
    await Promise.all([loadSlots(), loadMyBookings()]);
  } catch (err) {
    showMessage(err.message, "error");
  }
}

async function cancelBooking(id) {
  try {
    await api("/api/bookings/" + id + "/cancel", { method: "POST" });
    showMessage("Booking cancelled.", "ok");
    await Promise.all([loadSlots(), loadMyBookings()]);
  } catch (err) {
    showMessage(err.message, "error");
  }
}

// --------------------------------------------------------------------------- //
// Event wiring
// --------------------------------------------------------------------------- //
loginForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  try {
    const data = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: document.getElementById("login-email").value,
        password: document.getElementById("login-password").value
      })
    });
    setUser(data.user);
    showMessage("Welcome back, " + data.user.name + ".", "ok");
    document.getElementById("login-password").value = "";
    await Promise.all([loadSlots(), loadMyBookings()]);
  } catch (err) {
    showMessage(err.message, "error");
  }
});

registerForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  try {
    const data = await api("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("reg-name").value,
        email: document.getElementById("reg-email").value,
        password: document.getElementById("reg-password").value
      })
    });
    setUser(data.user);
    showMessage("Registered and logged in.", "ok");
    document.getElementById("reg-password").value = "";
    await Promise.all([loadSlots(), loadMyBookings()]);
  } catch (err) {
    showMessage(err.message, "error");
  }
});

logoutBtn.addEventListener("click", async function () {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch (err) {
    // ignore - clear the page anyway
  }
  setUser(null);
  await loadMyBookings();
  showMessage("Logged out.", "ok");
  await loadSlots();
});

courtSelect.addEventListener("change", function () {
  loadSlots();
});
dateInput.addEventListener("change", function () {
  loadSlots();
});
hoursSelect.addEventListener("change", function () {
  updateQuote();
});
bookBtn.addEventListener("click", book);

// --------------------------------------------------------------------------- //
// Start
// --------------------------------------------------------------------------- //
async function init() {
  await loadCourts();
  dateInput.value = todayISO();
  await loadSlots();
  await loadMe();
}

init();
