// Notifikasi pelanggan: lonceng di pojok kanan bawah + pop-up saat ada kabar baru.
(function () {
  const POLL_MS = 30000;
  const TOAST_MS = 9000;

  // ID notifikasi terakhir yang sudah dimunculkan sebagai pop-up. Disimpan di
  // browser supaya pop-up yang sama tidak muncul lagi di tiap halaman.
  const TOAST_KEY = "sr_notif_toasted";

  function readToasted() {
    try {
      return parseInt(localStorage.getItem(TOAST_KEY), 10) || 0;
    } catch {
      return 0;
    }
  }

  function saveToasted(id) {
    try {
      localStorage.setItem(TOAST_KEY, String(id));
    } catch {
      // penyimpanan diblokir: pop-up mungkin muncul ulang, tidak fatal
    }
  }

  let unread = 0;
  let toastedId = readToasted();
  let panelOpen = false;
  let closeTimer = null;
  let bell, badge, panel, list, countEl, backdrop;

  function create(tag, className, text) {
    const element = document.createElement(tag);

    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;

    return element;
  }

  function build() {
    bell = create("button", "notif-bell");
    bell.type = "button";
    bell.setAttribute("aria-label", "Notifikasi");
    bell.setAttribute("aria-expanded", "false");
    bell.appendChild(create("span", "notif-bell-icon"));
    bell.querySelector(".notif-bell-icon").innerHTML =
      '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" ' +
      'viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" ' +
      'aria-hidden="true">' +
      '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path>' +
      '<path d="M13.73 21a2 2 0 0 1-3.46 0"></path>' +
      "</svg>";

    badge = create("span", "notif-badge");
    badge.hidden = true;
    bell.appendChild(badge);

    panel = create("div", "notif-panel");
    panel.hidden = true;

    const head = create("div", "notif-panel-head");
    head.appendChild(create("strong", "notif-panel-title", "Notifikasi"));
    countEl = create("span", "notif-count");
    countEl.hidden = true;
    head.appendChild(countEl);
    panel.appendChild(head);

    list = create("div", "notif-list");
    panel.appendChild(list);

    backdrop = create("div", "notif-backdrop");
    backdrop.hidden = true;
    backdrop.setAttribute("aria-hidden", "true");

    bell.addEventListener("click", togglePanel);

    document.addEventListener("click", function (event) {
      if (
        panelOpen &&
        !panel.contains(event.target) &&
        !bell.contains(event.target)
      ) {
        closePanel();
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && panelOpen) closePanel();
    });

    document.body.appendChild(backdrop);
    document.body.appendChild(panel);

    const slot = document.querySelector("[data-notif-slot]");

    if (slot) {
      slot.appendChild(bell);
    } else {
      bell.classList.add("notif-bell--fixed");
      document.body.appendChild(bell);
    }
  }

  function setBadge(count) {
    unread = count;
    badge.textContent = count > 9 ? "9+" : String(count);
    badge.hidden = count === 0;
    bell.classList.toggle("has-unread", count > 0);

    if (countEl) {
      countEl.textContent = count > 9 ? "9+ baru" : count + " baru";
      countEl.hidden = count === 0;
    }
  }

  function renderList(items) {
    list.textContent = "";

    if (!items.length) {
      list.appendChild(create("p", "notif-empty", "Belum ada notifikasi."));
      return;
    }

    items.forEach(function (item) {
      const row = create(
        item.url ? "a" : "div",
        "notif-item notif-" + item.jenis + (item.dibaca ? "" : " unread"),
      );

      if (item.url) row.href = item.url;

      row.appendChild(create("strong", "", item.judul));
      row.appendChild(create("span", "", item.pesan));
      row.appendChild(create("small", "", item.waktu + " WIB"));
      list.appendChild(row);
    });
  }

  function showToast(item) {
    const toast = create(item.url ? "a" : "div", "notif-toast notif-" + item.jenis);

    if (item.url) toast.href = item.url;

    toast.appendChild(create("strong", "", item.judul));
    toast.appendChild(create("span", "", item.pesan));

    function dismiss() {
      toast.classList.remove("show");
      setTimeout(function () {
        toast.remove();
      }, 400);
    }

    const close = create("button", "notif-toast-close", "×");
    close.type = "button";
    close.setAttribute("aria-label", "Tutup pemberitahuan");
    close.addEventListener("click", function (event) {
      event.preventDefault();
      event.stopPropagation();
      dismiss();
    });
    toast.appendChild(close);
    document.body.appendChild(toast);

    requestAnimationFrame(function () {
      toast.classList.add("show");
    });

    setTimeout(dismiss, TOAST_MS);
  }

  async function load() {
    try {
      const response = await fetch("/notifications");

      if (!response.ok) return;

      const data = await response.json();

      if (!data.success) return;

      renderList(data.items);
      setBadge(data.unread);

      // Pop-up hanya untuk notifikasi belum dibaca yang belum pernah ditampilkan.
      const fresh = data.items.find(function (item) {
        return !item.dibaca && item.id > toastedId;
      });

      if (fresh && !panelOpen) {
        showToast(fresh);
      }

      data.items.forEach(function (item) {
        if (!item.dibaca && item.id > toastedId) toastedId = item.id;
      });
      saveToasted(toastedId);
    } catch {
      // Gagal sementara (jaringan): coba lagi pada polling berikutnya.
    }
  }

  async function markRead() {
    try {
      await fetch("/notifications/read", { method: "POST" });
      setBadge(0);
    } catch {
      // abaikan; akan dicoba lagi saat panel dibuka berikutnya
    }
  }

  function openPanel() {
    panelOpen = true;
    clearTimeout(closeTimer);
    panel.hidden = false;
    backdrop.hidden = false;
    bell.setAttribute("aria-expanded", "true");

    requestAnimationFrame(function () {
      panel.classList.add("open");
      backdrop.classList.add("show");
    });

    if (unread > 0) markRead();
  }

  function closePanel() {
    panelOpen = false;
    panel.classList.remove("open");
    backdrop.classList.remove("show");
    bell.setAttribute("aria-expanded", "false");

    clearTimeout(closeTimer);
    closeTimer = setTimeout(function () {
      if (!panelOpen) {
        panel.hidden = true;
        backdrop.hidden = true;
      }
    }, 230);

    // Tandai item sebagai terbaca di tampilan setelah panel ditutup.
    list.querySelectorAll(".unread").forEach(function (row) {
      row.classList.remove("unread");
    });
  }

  function togglePanel() {
    if (panelOpen) closePanel();
    else openPanel();
  }

  document.addEventListener("DOMContentLoaded", function () {
    build();
    load();
    setInterval(load, POLL_MS);
  });
})();
