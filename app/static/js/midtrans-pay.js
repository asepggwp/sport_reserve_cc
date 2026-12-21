(function () {
  var btn = document.getElementById("payMidtrans");
  if (!btn) return;

  var recovery = document.getElementById("paymentRecovery");
  var retry = document.getElementById("retryPayment");
  var cancel = document.getElementById("cancelPaymentReservation");
  var expiryActions = document.getElementById("paymentSuccessActions");

  function resetButton(label) {
    btn.disabled = false;
    btn.textContent = label;
  }

  function showRecovery() {
    if (expiryActions) expiryActions.hidden = true;
    if (recovery) recovery.hidden = false;
  }

  function hideRecovery() {
    if (recovery) recovery.hidden = true;
  }

  function loadSnap(url, clientKey) {
    return new Promise(function (resolve, reject) {
      if (window.snap) return resolve();
      var el = document.createElement("script");
      el.src = url;
      el.setAttribute("data-client-key", clientKey);
      el.onload = resolve;
      el.onerror = function () {
        reject(new Error("Gagal memuat Midtrans."));
      };
      document.head.appendChild(el);
    });
  }

  function say(text, isError) {
    window.showPaymentMessage(text, isError);
  }

  async function startPayment() {
    var id = window.getReservationId();
    if (!id) return;
    var label = btn.textContent;
    if (label === "Menyiapkan pembayaran...") label = "Bayar Sekarang";
    btn.disabled = true;
    btn.textContent = "Menyiapkan pembayaran...";
    hideRecovery();
    try {
      var res = await fetch("/midtrans/token/" + id, { method: "POST" });
      var data = await res.json().catch(function () { return {}; });
      if (!res.ok || !data.success) {
        throw new Error(data.message || "Pembayaran otomatis gagal dimulai.");
      }
      await loadSnap(data.snap_js, data.client_key);
      window.snap.pay(data.token, {
        onSuccess: function () {
          say("Pembayaran diterima. Membuka detail reservasi...", false);
          setTimeout(function () {
            window.location.href = "/reservations/" + id;
          }, 1500);
        },
        onPending: function () {
          say("Menunggu pembayaran selesai. Membuka detail reservasi...", false);
          setTimeout(function () {
            window.location.href = "/reservations/" + id;
          }, 1500);
        },
        onError: function () {
          resetButton(label);
          say("Pembayaran belum dapat dimulai. Jadwal Anda tetap ditahan sampai hitung mundur habis.", true);
          showRecovery();
        },
        onClose: function () {
          btn.disabled = false;
          btn.textContent = label;
        }
      });
    } catch (err) {
      resetButton(label);
      say("Pembayaran belum dapat dimulai. Jadwal Anda tetap ditahan sampai hitung mundur habis.", true);
      showRecovery();
    }
  }

  btn.addEventListener("click", startPayment);

  if (retry) {
    retry.addEventListener("click", startPayment);
  }

  if (cancel) {
    cancel.addEventListener("click", async function () {
      var id = window.getReservationId();
      if (!id) return;
      cancel.disabled = true;
      try {
        var res = await fetch("/reservations/" + id + "/cancel", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
        });
        var data = await res.json().catch(function () { return {}; });
        if (!res.ok || !data.success) {
          say(data.message || "Reservasi belum dapat dibatalkan. Silakan coba lagi.", true);
          return;
        }
        window.location.href = "/reservations/";
      } catch {
        say("Reservasi belum dapat dibatalkan. Periksa koneksi lalu coba lagi.", true);
      } finally {
        cancel.disabled = false;
      }
    });
  }
})();
