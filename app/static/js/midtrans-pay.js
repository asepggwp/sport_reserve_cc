(function () {
  var btn = document.getElementById("payMidtrans");
  if (!btn) return;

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

  btn.addEventListener("click", async function () {
    var id = window.getReservationId();
    if (!id) return;
    var label = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Menyiapkan pembayaran...";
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
        onError: function () { say("Pembayaran gagal. Coba lagi.", true); },
        onClose: function () {
          btn.disabled = false;
          btn.textContent = label;
        }
      });
    } catch (err) {
      say(err.message || "Terjadi kesalahan.", true);
      btn.disabled = false;
      btn.textContent = label;
    }
  });
})();
