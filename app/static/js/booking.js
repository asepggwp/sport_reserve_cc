document.addEventListener("DOMContentLoaded", function () {
  const form = document.getElementById("bookingForm");
  if (!form) return;

  // ==========================================
  // ELEMEN JADWAL
  // ==========================================

  const bookingDate = document.getElementById("bookingDate");
  const duration = document.getElementById("duration");
  const startTime = document.getElementById("startTime");
  const endTime = document.getElementById("endTime");

  const timeSlots = document.getElementById("timeSlots");
  const scheduleMessage = document.getElementById("scheduleMessage");
  const scheduleDateLabel = document.getElementById("scheduleDateLabel");

  const summaryDate = document.getElementById("summaryDate");
  const summaryTime = document.getElementById("summaryTime");
  const summaryDuration = document.getElementById("summaryDuration");
  const summaryTotal = document.getElementById("summaryTotal");

  const bookingButton = document.getElementById("nextToStage2");

  const availabilityUrl = form.dataset.availabilityUrl;
  const reservationsUrl = form.dataset.reservationsUrl;
  const fieldId = Number(form.dataset.fieldId);
  const pricePerHour = Number(form.dataset.price || 0);

  // ==========================================
  // ELEMEN TAHAP 2
  // ==========================================

  const activityType = document.getElementById("activityType");

  const trainingFields = document.getElementById("trainingFields");
  const friendlyFields = document.getElementById("friendlyFields");

  const trainingTeamName = document.getElementById("trainingTeamName");
  const trainingPlayers = document.getElementById("trainingPlayers");

  const teamAName = document.getElementById("teamAName");
  const teamAPlayers = document.getElementById("teamAPlayers");
  const teamBName = document.getElementById("teamBName");
  const teamBPlayers = document.getElementById("teamBPlayers");

  const bookingNotes = document.getElementById("bookingNotes");

  // ==========================================
  // VALIDASI KAPASITAS JUMLAH PEMAIN (MAKS 30)
  // ==========================================

  const MAX_PLAYERS = 30;
  const playerValidators = new Map();

  function validatePlayerCount(input) {
    const error = playerValidators.get(input);
    const value = Number(input.value);

    if (input.value !== "" && Number.isFinite(value) && value > MAX_PLAYERS) {
      error.textContent =
        "Kapasitas lebih dari " + MAX_PLAYERS + " pemain.";
      error.hidden = false;
      input.classList.add("is-invalid");
      input.setAttribute("aria-invalid", "true");
      return false;
    }

    error.textContent = "";
    error.hidden = true;
    input.classList.remove("is-invalid");
    input.removeAttribute("aria-invalid");
    return true;
  }

  function setupPlayerCapacity(input) {
    const error = document.createElement("small");
    error.className = "field-error";
    error.hidden = true;
    error.setAttribute("role", "alert");
    error.id = input.id + "Error";

    input.insertAdjacentElement("afterend", error);
    input.setAttribute("aria-describedby", error.id);

    playerValidators.set(input, error);

    input.addEventListener("input", function () {
      validatePlayerCount(input);
    });
  }

  [trainingPlayers, teamAPlayers, teamBPlayers].forEach(setupPlayerCapacity);

  // ==========================================
  // ELEMEN TAHAP 3
  // ==========================================

  const confirmDate = document.getElementById("confirmDate");
  const confirmTime = document.getElementById("confirmTime");
  const confirmDuration = document.getElementById("confirmDuration");
  const confirmActivity = document.getElementById("confirmActivity");
  const confirmTeamDetails = document.getElementById("confirmTeamDetails");
  const confirmNotes = document.getElementById("confirmNotes");
  const confirmTotal = document.getElementById("confirmTotal");

  const confirmButton = document.getElementById("confirmBooking");

  // ==========================================
  // ELEMEN TAHAP 4
  // ==========================================

  const paymentTransactionCode = document.getElementById(
    "paymentTransactionCode",
  );

  const paymentReservationStatus = document.getElementById(
    "paymentReservationStatus",
  );

  const paymentStatus = document.getElementById("paymentStatus");
  const paymentFieldName = document.getElementById("paymentFieldName");
  const paymentDate = document.getElementById("paymentDate");
  const paymentTime = document.getElementById("paymentTime");
  const paymentTotal = document.getElementById("paymentTotal");
  const paymentCountdown = document.getElementById("paymentCountdown");

  const paymentProof = document.getElementById("paymentProof");
  const submitPayment = document.getElementById("submitPayment");
  const paymentMessage = document.getElementById("paymentMessage");
  const paymentSuccessActions = document.getElementById(
    "paymentSuccessActions",
  );

  // ==========================================
  // NAVIGASI TAHAP
  // ==========================================

  const stages = [
    document.getElementById("stage1"),
    document.getElementById("stage2"),
    document.getElementById("stage3"),
    document.getElementById("stage4"),
  ];

  const progressSteps = document.querySelectorAll(".progress-step");
  const progressLines = document.querySelectorAll(".progress-line");

  let currentStage = 1;
  let operational = null;
  let reservations = [];
  let selectedSlot = null;
  let loading = false;
  let requestNumber = 0;
  let countdownInterval = null;
  let reservationCreated = false;
  let reservationId = null;
  let uploading = false;
  let pendingSlot = null;
  let savedPaymentData = null;
  let savedReservationData = null;
  let heldReservationId = null;
  let holdingSlot = false;

  const STORAGE_KEY = "sportreserve-booking-" + fieldId;

  function collectState() {
    return {
      stage: currentStage,
      date: bookingDate.value,
      duration: duration.value,
      slot: selectedSlot,
      activity: activityType.value,
      trainingTeam: trainingTeamName.value,
      trainingPlayers: trainingPlayers.value,
      teamA: teamAName.value,
      teamAPlayers: teamAPlayers.value,
      teamB: teamBName.value,
      teamBPlayers: teamBPlayers.value,
      notes: bookingNotes.value,
      channel: window.PaymentMethods ? PaymentMethods.selected() : null,
      reservationCreated: reservationCreated,
      reservationId: reservationId,
      paymentData: savedPaymentData,
      reservationData: savedReservationData,
    };
  }

  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(collectState()));
    } catch {
      // localStorage penuh/diblokir: abaikan.
    }
  }

  function clearState() {
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      // abaikan.
    }
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function applyState(state) {
    if (!state) return false;

    if (state.date) bookingDate.value = state.date;
    if (state.duration) duration.value = state.duration;
    if (state.activity) activityType.value = state.activity;

    trainingTeamName.value = state.trainingTeam || "";
    trainingPlayers.value = state.trainingPlayers || "";
    teamAName.value = state.teamA || "";
    teamAPlayers.value = state.teamAPlayers || "";
    teamBName.value = state.teamB || "";
    teamBPlayers.value = state.teamBPlayers || "";
    bookingNotes.value = state.notes || "";

    if (state.slot) {
      selectedSlot = state.slot;
      startTime.value = state.slot.start;
      endTime.value = state.slot.end;
      pendingSlot = state.slot;
    }

    updateActivityForm();
    updateSummary();

    if (
      state.reservationCreated &&
      state.paymentData &&
      state.reservationData
    ) {
      const expires = new Date(
        state.reservationData.hold_expires_at,
      ).getTime();

      if (!Number.isNaN(expires) && expires <= Date.now()) {
        clearState();
        return false;
      }

      reservationCreated = true;
      reservationId = state.reservationId;
      savedPaymentData = state.paymentData;
      savedReservationData = state.reservationData;

      displayPayment({
        reservation: state.reservationData,
        payment: state.paymentData,
      });

      confirmButton.disabled = true;
      confirmButton.textContent = "Reservasi Berhasil";
      paymentProof.disabled = false;
      submitPayment.disabled = true;

      showStage(4);
      return "stage4";
    }

    if (state.date && state.duration) {
      loadAvailability();
    }

    const stage = Number(state.stage) || 1;

    if (stage === 3 && selectedSlot) {
      updateConfirmation();
    }

    showStage(stage >= 1 && stage <= 3 ? stage : 1);
    return "restored";
  }

  // ==========================================
  // UTILITAS
  // ==========================================

  const now = new Date();

  const localDate = new Date(now.getTime() - now.getTimezoneOffset() * 60000)
    .toISOString()
    .split("T")[0];

  bookingDate.min = localDate;

  function formatRupiah(amount) {
    return new Intl.NumberFormat("id-ID", {
      style: "currency",
      currency: "IDR",
      maximumFractionDigits: 0,
    }).format(amount);
  }

  function formatDate(value) {
    if (!value) return "-";

    return new Date(value + "T00:00:00").toLocaleDateString("id-ID", {
      day: "numeric",
      month: "long",
      year: "numeric",
    });
  }

  function toMinutes(time) {
    const [hour, minute] = time.split(":").map(Number);
    return hour * 60 + minute;
  }

  function toTime(minutes) {
    const hour = Math.floor(minutes / 60);
    const minute = minutes % 60;

    return (
      String(hour).padStart(2, "0") + ":" + String(minute).padStart(2, "0")
    );
  }

  function overlaps(start, end, reservedStart, reservedEnd) {
    return start < reservedEnd && end > reservedStart;
  }

  function isPastSlot(start) {
    if (bookingDate.value < localDate) return true;
    if (bookingDate.value > localDate) return false;

    const current = new Date();
    const currentMinutes = current.getHours() * 60 + current.getMinutes();

    return start <= currentMinutes;
  }

  async function readResponse(response) {
    try {
      return await response.json();
    } catch {
      if (response.status === 503) {
        throw new Error(
          "Server sedang tidak tersedia. Silakan coba lagi nanti.",
        );
      }
      throw new Error("Respons server tidak dapat dibaca.");
    }
  }

  function showPopup(message, options) {
    options = options || {};

    let popup = document.getElementById("bookingPopup");

    if (!popup) {
      popup = document.createElement("div");
      popup.id = "bookingPopup";
      popup.className = "app-popup";
      popup.hidden = true;
      popup.innerHTML = [
        '<div class="app-popup-box" role="dialog" aria-modal="true"',
        ' aria-labelledby="bookingPopupTitle">',
        '<span class="app-popup-icon" aria-hidden="true">!</span>',
        '<h3 id="bookingPopupTitle"></h3>',
        '<p class="app-popup-message"></p>',
        '<div class="app-popup-actions">',
        '<a class="btn-primary app-popup-link" hidden></a>',
        '<button type="button" class="btn-secondary app-popup-close">',
        "Tutup</button>",
        "</div>",
        "</div>",
      ].join("");

      document.body.appendChild(popup);

      const close = function () {
        clearTimeout(popup.closeTimer);
        popup.classList.remove("open");

        popup.closeTimer = setTimeout(function () {
          popup.hidden = true;
        }, 200);
      };

      popup.querySelector(".app-popup-close").addEventListener("click", close);
      popup.addEventListener("click", function (event) {
        if (event.target === popup) close();
      });
      popup.addEventListener("keydown", function (event) {
        if (event.key === "Escape") close();
      });

      popup.close = close;
    }

    const title = popup.querySelector("#bookingPopupTitle");
    const text = popup.querySelector(".app-popup-message");
    const link = popup.querySelector(".app-popup-link");

    title.textContent = options.title || "Perlu Diketahui";
    text.textContent = message;

    if (options.actionHref) {
      link.href = options.actionHref;
      link.textContent = options.actionText || "Lanjut";
      link.hidden = false;
    } else {
      link.hidden = true;
      link.removeAttribute("href");
    }

    clearTimeout(popup.closeTimer);
    popup.hidden = false;

    requestAnimationFrame(function () {
      popup.classList.add("open");
    });

    popup.querySelector(".app-popup-close").focus();
  }

  function showPaymentMessage(text, isError) {
    paymentMessage.textContent = text;
    paymentMessage.classList.toggle("error", isError);
    paymentMessage.classList.toggle("success", !isError);
    paymentMessage.hidden = false;
  }

  // ==========================================
  // NAVIGASI TAHAP
  // ==========================================

  function showStage(stageNumber) {
    currentStage = stageNumber;

    stages.forEach((stage, index) => {
      const active = index + 1 === stageNumber;

      stage.hidden = !active;
      stage.classList.toggle("active", active);
    });

    progressSteps.forEach((step, index) => {
      step.classList.toggle("active", index + 1 === stageNumber);

      step.classList.toggle("completed", index + 1 < stageNumber);
    });

    progressLines.forEach((line, index) => {
      line.classList.toggle("completed", index + 1 < stageNumber);
    });

    window.scrollTo({
      top: 0,
      behavior: "smooth",
    });

    saveState();
  }

  function syncConfirmButton() {
    const channel = window.PaymentMethods ? PaymentMethods.selected() : null;

    confirmButton.disabled = reservationCreated || loading || !channel;
  }

  // ==========================================
  // RINGKASAN JADWAL
  // ==========================================

  function updateSummary() {
    const selectedDuration = Number(duration.value);

    summaryDate.textContent = formatDate(bookingDate.value);

    summaryTime.textContent = selectedSlot
      ? `${selectedSlot.start} - ${selectedSlot.end}`
      : "-";

    summaryDuration.textContent = selectedDuration
      ? `${selectedDuration} Jam`
      : "-";

    summaryTotal.textContent = selectedDuration
      ? formatRupiah(pricePerHour * selectedDuration)
      : formatRupiah(0);
  }

  function releaseHeldSlot(keepalive) {
    if (!heldReservationId || reservationCreated) {
      return Promise.resolve();
    }

    const id = heldReservationId;
    heldReservationId = null;

    return fetch("/reservations/hold/release", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reservation_id: id }),
      keepalive: !!keepalive,
    }).catch(function () {});
  }

  async function acquireSlotHold(startLabel, endLabel) {
    const response = await fetch("/reservations/hold", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        field_id: fieldId,
        date: bookingDate.value,
        start_time: startLabel,
        end_time: endLabel,
        duration: Number(duration.value),
      }),
    });

    let data = {};
    try {
      data = await readResponse(response);
    } catch (error) {
      throw error;
    }

    if (!response.ok || !data.success) {
      throw new Error(
        data.message || "Jadwal tidak dapat dikunci. Pilih waktu lain.",
      );
    }

    heldReservationId = data.reservation.id;
  }

  // Halaman ditutup/period berpindah: kunci pilihan dilepas kembali.
  window.addEventListener("pagehide", function () {
    releaseHeldSlot(true);
  });

  function resetSelection() {
    releaseHeldSlot(true);

    selectedSlot = null;
    startTime.value = "";
    endTime.value = "";
    bookingButton.disabled = true;

    updateSummary();
  }

  // ==========================================
  // RENDER JADWAL
  // ==========================================

  function renderSlots() {
    timeSlots.innerHTML = "";
    resetSelection();

    if (!operational || !duration.value) return;

    const open = toMinutes(operational.open);
    const close = toMinutes(operational.close);
    const selectedDuration = Number(duration.value);

    for (
      let start = open;
      start + selectedDuration * 60 <= close;
      start += 60
    ) {
      const end = start + selectedDuration * 60;

      const startLabel = toTime(start);
      const endLabel = toTime(end);

      const button = document.createElement("button");

      button.type = "button";
      button.className = "time-slot";
      button.textContent = `${startLabel} - ${endLabel}`;

      // Slot yang sudah lewat hari ini tidak ditampilkan sama sekali.
      if (isPastSlot(start)) continue;

      const occupied = reservations.some((item) => {
        return overlaps(start, end, toMinutes(item.start), toMinutes(item.end));
      });

      if (occupied) {
        button.classList.add("unavailable");
        button.disabled = true;

        button.title = "Waktu sudah dipesan";
      } else {
        button.classList.add("available");

        button.addEventListener("click", async function () {
          if (holdingSlot) return;
          holdingSlot = true;

          try {
            await releaseHeldSlot(false);
            await acquireSlotHold(startLabel, endLabel);
          } catch (error) {
            holdingSlot = false;
            scheduleMessage.hidden = false;
            scheduleMessage.textContent =
              error.message || "Jadwal tidak dapat dikunci.";
            loadAvailability();
            return;
          }
          holdingSlot = false;

          document.querySelectorAll(".time-slot").forEach((slot) => {
            slot.classList.remove("selected");
          });

          button.classList.add("selected");

          selectedSlot = {
            start: startLabel,
            end: endLabel,
          };

          startTime.value = startLabel;
          endTime.value = endLabel;

          bookingButton.disabled = false;
          updateSummary();
          saveState();
        });
      }

      timeSlots.appendChild(button);
    }

    if (pendingSlot) {
      const wanted = `${pendingSlot.start} - ${pendingSlot.end}`;
      const target = Array.from(timeSlots.children).find(function (slot) {
        return slot.textContent === wanted && !slot.disabled;
      });

      pendingSlot = null;

      if (target) target.click();
    }

    scheduleMessage.hidden = timeSlots.children.length > 0;

    if (!timeSlots.children.length) {
      scheduleMessage.textContent =
        "Tidak ada rentang waktu tersedia untuk durasi ini.";
    }
  }

  // ==========================================
  // CEK KETERSEDIAAN
  // ==========================================

  async function loadAvailability() {
    if (!bookingDate.value || !duration.value) {
      // Batalkan permintaan yang masih berjalan agar hasil lamanya
      // tidak muncul setelah tanggal/durasi dikosongkan.
      requestNumber++;
      loading = false;
      syncConfirmButton();

      timeSlots.innerHTML = "";

      scheduleMessage.hidden = false;
      scheduleMessage.textContent =
        "Pilih tanggal dan durasi untuk melihat jadwal.";

      operational = null;
      reservations = [];

      resetSelection();
      return;
    }

    const currentRequest = ++requestNumber;

    loading = true;
    operational = null;
    reservations = [];

    resetSelection();

    timeSlots.innerHTML = "";
    scheduleMessage.hidden = false;
    scheduleMessage.textContent = "Memuat jadwal...";

    scheduleDateLabel.textContent = formatDate(bookingDate.value);

    try {
      const response = await fetch(
        availabilityUrl + "?date=" + encodeURIComponent(bookingDate.value),
      );

      const data = await readResponse(response);

      if (currentRequest !== requestNumber) return;

      if (!response.ok || !data.success) {
        throw new Error(data.message || "Gagal memuat jadwal.");
      }

      if (!data.is_open) {
        scheduleMessage.textContent =
          data.message || "Lapangan tutup pada tanggal tersebut.";
        return;
      }

      operational = data.operational;
      reservations = data.reservations || [];

      renderSlots();
    } catch (error) {
      if (currentRequest !== requestNumber) return;

      scheduleMessage.hidden = false;
      scheduleMessage.textContent =
        error instanceof TypeError
          ? "Tidak dapat terhubung ke server. Periksa koneksi internetmu."
          : error.message || "Terjadi kesalahan saat memuat jadwal.";
    } finally {
      if (currentRequest === requestNumber) {
        loading = false;
        syncConfirmButton();
      }
    }
  }

  bookingDate.addEventListener("change", function () {
    updateSummary();
    loadAvailability();
    saveState();
  });

  duration.addEventListener("change", function () {
    loadAvailability();
    saveState();
  });

  // Jadwal mengikuti jam berjalan: render ulang tiap menit untuk hari ini
  // selama belum ada slot dipilih, supaya slot yang baru lewat hilang.
  setInterval(function () {
    const current = new Date();
    const today = new Date(
      current.getTime() - current.getTimezoneOffset() * 60000,
    )
      .toISOString()
      .split("T")[0];

    if (operational && bookingDate.value === today && !selectedSlot) {
      renderSlots();
    }
  }, 60000);

  // ==========================================
  // PEMILIH DURASI CUSTOM (PILL, MELEBAR KE SAMPING LALU KE BAWAH)
  // ==========================================

  const durationOptions =
    document.querySelectorAll(".duration-option");

  function syncDurationUI() {
    durationOptions.forEach(function (option) {
      const active = option.dataset.hours === duration.value;
      option.classList.toggle("selected", active);
      option.setAttribute("aria-checked", String(active));
    });
  }

  durationOptions.forEach(function (option) {
    option.addEventListener("click", function () {
      duration.value = option.dataset.hours;
      duration.dispatchEvent(new Event("change", { bubbles: true }));
    });
  });

  duration.addEventListener("change", syncDurationUI);

  // ==========================================
  // KALENDER CUSTOM (PENGGANTI DATE PICKER BAWAAN BROWSER)
  // ==========================================

  const dateBtn = document.getElementById("bookingDateBtn");
  const dateLabel = document.getElementById("bookingDateLabel");
  const calendarPop = document.getElementById("calendarPop");
  const calGrid = document.getElementById("calGrid");
  const calTitle = document.getElementById("calTitle");
  const calPrev = document.getElementById("calPrev");
  const calNext = document.getElementById("calNext");

  function todayString() {
    const current = new Date();
    return new Date(
      current.getTime() - current.getTimezoneOffset() * 60000,
    )
      .toISOString()
      .split("T")[0];
  }

  function toDateString(date) {
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return date.getFullYear() + "-" + month + "-" + day;
  }

  let calCursor = new Date();
  calCursor.setDate(1);

  function renderCalendar() {
    const year = calCursor.getFullYear();
    const month = calCursor.getMonth();
    const today = todayString();

    calTitle.textContent = calCursor.toLocaleDateString("id-ID", {
      month: "long",
      year: "numeric",
    });

    const currentMonthStart = new Date();
    currentMonthStart.setDate(1);
    calPrev.disabled = calCursor <= currentMonthStart;

    calGrid.textContent = "";

    const leadingBlanks = (calCursor.getDay() + 6) % 7;
    const daysInMonth = new Date(year, month + 1, 0).getDate();

    for (let i = 0; i < leadingBlanks; i++) {
      const empty = document.createElement("span");
      empty.className = "cal-empty";
      calGrid.appendChild(empty);
    }

    for (let day = 1; day <= daysInMonth; day++) {
      const value = toDateString(new Date(year, month, day));
      const button = document.createElement("button");

      button.type = "button";
      button.className = "cal-day";
      button.textContent = day;
      button.disabled = value < today;
      button.classList.toggle("today", value === today);
      button.classList.toggle("selected", value === bookingDate.value);

      button.addEventListener("click", function () {
        bookingDate.value = value;
        bookingDate.dispatchEvent(new Event("change", { bubbles: true }));
        closeCalendar();
      });

      calGrid.appendChild(button);
    }
  }

  function updateDateButton() {
    dateLabel.textContent = bookingDate.value
      ? formatDate(bookingDate.value)
      : "Pilih tanggal";

    if (bookingDate.value) {
      const parsed = new Date(bookingDate.value + "T00:00:00");
      if (!Number.isNaN(parsed.getTime())) {
        calCursor = new Date(parsed.getFullYear(), parsed.getMonth(), 1);
      }
    }
  }

  function closeCalendar() {
    calendarPop.hidden = true;
    dateBtn.setAttribute("aria-expanded", "false");
  }

  if (dateBtn && calendarPop) {
    dateBtn.addEventListener("click", function () {
      const opening = calendarPop.hidden;

      if (opening) {
        updateDateButton();
        renderCalendar();
      }

      calendarPop.hidden = !opening;
      dateBtn.setAttribute("aria-expanded", String(opening));
    });

    calPrev.addEventListener("click", function () {
      calCursor = new Date(
        calCursor.getFullYear(),
        calCursor.getMonth() - 1,
        1,
      );
      renderCalendar();
    });

    calNext.addEventListener("click", function () {
      calCursor = new Date(
        calCursor.getFullYear(),
        calCursor.getMonth() + 1,
        1,
      );
      renderCalendar();
    });

    document.addEventListener("click", function (event) {
      if (
        !calendarPop.hidden &&
        !event.target.closest(".calendar-field")
      ) {
        closeCalendar();
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !calendarPop.hidden) closeCalendar();
    });

    bookingDate.addEventListener("change", updateDateButton);
    updateDateButton();
  }

  // ==========================================
  // TAHAP 1 KE TAHAP 2
  // ==========================================

  bookingButton.addEventListener("click", function () {
    if (loading || !bookingDate.value || !duration.value || !selectedSlot) {
      showPopup("Silakan lengkapi tanggal, durasi, dan jadwal.", {
        title: "Jadwal belum lengkap",
      });
      return;
    }

    showStage(2);
  });

  // ==========================================
  // FORM DINAMIS JENIS KEGIATAN
  // ==========================================

  function setFieldsRequired(container, required) {
    container.querySelectorAll("input").forEach((input) => {
      input.required = required;
    });
  }

  function updateActivityForm() {
    const activity = activityType.value;

    trainingFields.hidden = activity !== "latihan";
    friendlyFields.hidden = activity !== "friendly_match";

    setFieldsRequired(trainingFields, activity === "latihan");
    setFieldsRequired(friendlyFields, activity === "friendly_match");

    [trainingPlayers, teamAPlayers, teamBPlayers].forEach((input) => {
      if (playerValidators.has(input)) validatePlayerCount(input);
    });
  }

  activityType.addEventListener("change", function () {
    updateActivityForm();
    saveState();
  });

  // ==========================================
  // VALIDASI TAHAP 2
  // ==========================================

  function validateStage2() {
    if (!activityType.value) {
      showPopup("Silakan pilih jenis kegiatan.", {
        title: "Jenis kegiatan belum dipilih",
      });
      activityType.focus();
      return false;
    }

    const activeFields =
      activityType.value === "latihan" ? trainingFields : friendlyFields;

    const activePlayerInputs =
      activityType.value === "latihan"
        ? [trainingPlayers]
        : [teamAPlayers, teamBPlayers];

    let playersValid = true;
    let firstInvalidPlayer = null;

    activePlayerInputs.forEach((input) => {
      if (!validatePlayerCount(input)) {
        playersValid = false;
        if (!firstInvalidPlayer) firstInvalidPlayer = input;
      }
    });

    if (!playersValid) {
      firstInvalidPlayer.focus();
      return false;
    }

    const inputs = activeFields.querySelectorAll("input");

    for (const input of inputs) {
      if (!input.checkValidity()) {
        input.reportValidity();
        return false;
      }
    }

    if (activityType.value === "friendly_match") {
      if (
        teamAName.value.trim().toLowerCase() ===
        teamBName.value.trim().toLowerCase()
      ) {
        showPopup("Nama Tim A dan Tim B tidak boleh sama.", {
          title: "Nama tim tidak valid",
        });
        teamBName.focus();
        return false;
      }
    }

    return true;
  }

  // ==========================================
  // RINGKASAN KONFIRMASI
  // ==========================================

  function addTeamDetail(label, value) {
    const row = document.createElement("div");
    row.className = "summary-row";

    const title = document.createElement("span");
    title.textContent = label;

    const content = document.createElement("strong");
    content.textContent = value;

    row.append(title, content);
    confirmTeamDetails.appendChild(row);
  }

  function updateConfirmation() {
    confirmDate.textContent = formatDate(bookingDate.value);

    confirmTime.textContent = `${selectedSlot.start} - ${selectedSlot.end}`;

    confirmDuration.textContent = `${duration.value} Jam`;

    confirmActivity.textContent =
      activityType.value === "latihan" ? "Latihan" : "Friendly Match";

    confirmTeamDetails.innerHTML = "";

    if (activityType.value === "latihan") {
      addTeamDetail("Nama Tim", trainingTeamName.value.trim());
      addTeamDetail("Jumlah Pemain", `${trainingPlayers.value} Orang`);
    } else {
      addTeamDetail("Tim A", teamAName.value.trim());
      addTeamDetail("Pemain Tim A", `${teamAPlayers.value} Orang`);
      addTeamDetail("Tim B", teamBName.value.trim());
      addTeamDetail("Pemain Tim B", `${teamBPlayers.value} Orang`);
    }

    confirmNotes.textContent = bookingNotes.value.trim() || "-";

    // Ini hanya estimasi. Total final dihitung backend.
    confirmTotal.textContent = formatRupiah(
      pricePerHour * Number(duration.value),
    );
  }

  // ==========================================
  // NAVIGASI TAHAP 2 DAN 3
  // ==========================================

  document
    .getElementById("backToStage1")
    .addEventListener("click", function () {
      showStage(1);
    });

  document
    .getElementById("nextToStage3")
    .addEventListener("click", function () {
      if (!validateStage2()) return;

      updateConfirmation();
      showStage(3);
    });

  document
    .getElementById("backToStage2")
    .addEventListener("click", function () {
      showStage(2);
    });

  // ==========================================
  // COUNTDOWN PEMBAYARAN
  // ==========================================

  function startCountdown(expirationTime) {
    if (countdownInterval) {
      clearInterval(countdownInterval);
    }

    const expiration = new Date(expirationTime).getTime();

    if (Number.isNaN(expiration)) {
      paymentCountdown.textContent = "--:--";
      return;
    }

    function updateCountdown() {
      const remaining = Math.max(
        0,
        Math.floor((expiration - Date.now()) / 1000),
      );

      const minutes = Math.floor(remaining / 60);
      const seconds = remaining % 60;

      paymentCountdown.textContent =
        `${String(minutes).padStart(2, "0")}:` +
        `${String(seconds).padStart(2, "0")}`;

      if (remaining <= 0) {
        clearInterval(countdownInterval);
        countdownInterval = null;

        paymentReservationStatus.textContent = "Kedaluwarsa";
        paymentStatus.textContent = "Kedaluwarsa";

        submitPayment.disabled = true;
        paymentProof.disabled = true;

        showPaymentMessage(
          "Waktu pembayaran telah habis. Jadwal tidak lagi ditahan.",
          true,
        );

        if (paymentSuccessActions) paymentSuccessActions.hidden = false;

        const navigation = submitPayment.closest(".booking-navigation");
        if (navigation) navigation.hidden = true;

        paymentCountdown.textContent = "00:00";

        clearState();
      }
    }

    updateCountdown();

    if (expiration > Date.now()) {
      countdownInterval = setInterval(updateCountdown, 1000);
    }
  }

  // ==========================================
  // TAMPILKAN DATA PEMBAYARAN
  // ==========================================

  function displayPayment(data) {
    heldReservationId = null;

    const reservation = data.reservation;
    const payment = data.payment;

    savedReservationData = reservation;
    savedPaymentData = payment;

    paymentTransactionCode.textContent = payment.transaction_code;
    paymentReservationStatus.textContent = "Ditahan";
    paymentStatus.textContent = "Menunggu";

    paymentFieldName.textContent = reservation.field;
    paymentDate.textContent = formatDate(reservation.date);

    paymentTime.textContent = `${reservation.start_time} - ${reservation.end_time}`;

    paymentTotal.textContent = formatRupiah(payment.amount);

    // Perbarui total dengan harga final dari backend.
    confirmTotal.textContent = formatRupiah(payment.amount);
    summaryTotal.textContent = formatRupiah(payment.amount);

    // Tampilkan QR metode yang dipilih pada langkah 3.
    const channelName = String(
      payment.channel || (payment.method && payment.method.ewallet) || "",
    ).toUpperCase();
    const isAuto = channelName.indexOf("MIDTRANS_") === 0;
    setPaymentMode(isAuto, channelName);

    if (window.PaymentMethods && payment.method) {
      if (!isAuto) {
        PaymentMethods.renderPayment(
          document.getElementById("qrisContainer"),
          payment.method,
        );
      }
      PaymentMethods.lock();
    }

    startCountdown(reservation.hold_expires_at);
    saveState();
  }

  // ==========================================
  // KONFIRMASI RESERVASI KE BACKEND
  // ==========================================

  // Midtrans: tombol bayar saja. Manual: QR + unggah bukti.
  function setPaymentMode(isAuto, channelName) {
    const toggle = function (id, show) {
      const el = document.getElementById(id);
      if (el) el.style.display = show ? "" : "none";
    };
    toggle("midtransBlock", isAuto);
    toggle("manualPayment", !isAuto);
    toggle("submitPayment", !isAuto);

    const btn = document.getElementById("payMidtrans");
    if (btn && isAuto) {
      btn.textContent =
        channelName === "MIDTRANS_BCA_VA"
          ? "Bayar dengan BCA Virtual Account"
          : "Bayar dengan QRIS";
    }
  }

  async function confirmReservation() {
    if (reservationCreated) {
      showStage(4);
      return;
    }

    if (loading) return;

    if (!selectedSlot) {
      showPopup("Silakan pilih jadwal terlebih dahulu.", {
        title: "Jadwal belum dipilih",
      });
      showStage(1);
      return;
    }

    if (!validateStage2()) {
      showStage(2);
      return;
    }

    // Metode pembayaran wajib dipilih di langkah 3.
    const channel = window.PaymentMethods
      ? PaymentMethods.selected()
      : null;

    if (!channel) {
      showPopup("Pilih metode pembayaran terlebih dahulu.", {
        title: "Metode pembayaran belum dipilih",
      });
      return;
    }

    const payload = {
      channel: channel,
      field_id: fieldId,
      date: bookingDate.value,
      start_time: startTime.value,
      end_time: endTime.value,
      duration: Number(duration.value),
      activity_type: activityType.value,
      notes: bookingNotes.value.trim(),
    };

    if (activityType.value === "latihan") {
      payload.training_team_name = trainingTeamName.value.trim();
      payload.training_players = Number(trainingPlayers.value);
    } else {
      payload.team_a_name = teamAName.value.trim();
      payload.team_b_name = teamBName.value.trim();
      payload.team_a_players = Number(teamAPlayers.value);
      payload.team_b_players = Number(teamBPlayers.value);
    }

    loading = true;
    confirmButton.disabled = true;
    confirmButton.textContent = "Memproses reservasi...";

    try {
      const response = await fetch("/reservations/confirm", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      const data = await readResponse(response);

      if (!response.ok || !data.success) {
        throw new Error(data.message || "Gagal membuat reservasi.");
      }

      if (!data.reservation || !data.payment) {
        throw new Error("Data reservasi dari server tidak lengkap.");
      }

      reservationCreated = true;
      reservationId = data.reservation.id;

      displayPayment(data);

      // Cegah pembuatan reservasi kedua dari tombol yang sama.
      confirmButton.disabled = true;
      confirmButton.textContent = "Reservasi Berhasil";

      // Upload aktif; tombol kirim aktif setelah file valid dipilih.
      paymentProof.disabled = false;
      submitPayment.disabled = true;

      showStage(4);
    } catch (error) {
      const message =
        error.message || "Terjadi kesalahan saat membuat reservasi.";

      if (message.includes("Selesaikan atau tunggu pembayaran")) {
        showPopup(message, {
          title: "Pembayaran sebelumnya belum selesai",
          actionHref: reservationsUrl,
          actionText: "Lihat Reservasi Saya",
        });
      } else {
        showPopup(message, { title: "Reservasi gagal" });
      }
    } finally {
      loading = false;

      if (!reservationCreated) {
        confirmButton.disabled = false;
        confirmButton.textContent = "Konfirmasi Reservasi";
      }
    }
  }

  confirmButton.addEventListener("click", confirmReservation);

  // ==========================================
  // NAVIGASI TAHAP 4
  // ==========================================

  document
    .getElementById("backToStage3")
    .addEventListener("click", function () {
      showStage(3);

      if (reservationCreated) {
        confirmButton.textContent = "Ke Pembayaran";
        confirmButton.disabled = false;
      }
    });

  // ==========================================
  // PEMBAYARAN: UNGGAH BUKTI KE BACKEND
  // Logika upload ada di static/js/payment-upload.js
  // ==========================================

  paymentProof.addEventListener("change", function () {
    const file = paymentProof.files[0];

    paymentMessage.hidden = true;
    submitPayment.disabled = true;

    if (!file || !reservationCreated) return;

    if (!window.PaymentUpload) {
      showPaymentMessage(
        "Skrip upload belum dimuat. Muat ulang halaman.",
        true,
      );
      return;
    }

    const error = window.PaymentUpload.validate(file);

    if (error) {
      showPaymentMessage(error, true);
      return;
    }

    submitPayment.disabled = false;
  });

  window.getReservationId = function () { return reservationId; };
  window.showPaymentMessage = showPaymentMessage;

  submitPayment.addEventListener("click", async function () {
    const file = paymentProof.files[0];

    if (!reservationId || !file || uploading || !window.PaymentUpload) return;

    uploading = true;
    submitPayment.disabled = true;
    submitPayment.textContent = "Mengunggah...";

    try {
      const data = await window.PaymentUpload.send(reservationId, file);

      // Bukti sudah terkirim: hold dihentikan server, countdown tidak
      // diperlukan lagi.
      if (countdownInterval) {
        clearInterval(countdownInterval);
        countdownInterval = null;
      }

      const countdownCard = paymentCountdown.closest(
        ".payment-countdown-card",
      );

      if (countdownCard) countdownCard.style.display = "none";

      paymentReservationStatus.textContent = "Menunggu Verifikasi";
      paymentStatus.textContent = "Menunggu Verifikasi";

      paymentProof.disabled = true;
      submitPayment.textContent = "Bukti Terkirim";

      showPaymentMessage(data.message, false);

      if (paymentSuccessActions) paymentSuccessActions.hidden = false;

      // Sembunyikan tombol Kembali/Kirim agar tidak menumpuk dengan
      // tombol "Lihat Reservasi Saya".
      const navigation = submitPayment.closest(".booking-navigation");
      if (navigation) navigation.hidden = true;

      // Alur selesai: state wizard tidak diperlukan lagi.
      clearState();
    } catch (error) {
      showPaymentMessage(
        error.message || "Gagal mengunggah bukti pembayaran.",
        true,
      );

      submitPayment.textContent = "Kirim Bukti Pembayaran";

      // Aktif lagi untuk dicoba ulang, kecuali waktu sudah habis.
      submitPayment.disabled = paymentProof.disabled;
    } finally {
      uploading = false;
    }
  });

  // ==========================================
  // INISIALISASI
  // ==========================================

  // Tombol konfirmasi baru aktif setelah metode pembayaran dipilih.
  confirmButton.disabled = true;

  const savedState = loadState();
  const restored = applyState(savedState);
  const savedChannel = savedState ? savedState.channel : null;

  if (window.PaymentMethods && restored !== "stage4") {
    PaymentMethods.loadChoices(
      document.getElementById("methodChoices"),
      function (channel) {
        syncConfirmButton();
        saveState();
      },
      savedChannel
    );
  }

  if (!restored) {
    updateSummary();
    updateActivityForm();
    showStage(1);
  }

  // Sinkronkan tampilan picker & kalender dengan state yang direstorasi.
  syncDurationUI();
  updateDateButton();

  document.addEventListener("input", saveState);
  document.addEventListener("change", saveState);
});