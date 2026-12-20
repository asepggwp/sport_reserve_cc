
document.addEventListener("DOMContentLoaded", function () {
    const sortSelect = document.querySelector(".filter-control select");
    const fieldGrid = document.querySelector(".field-grid");

    if (!sortSelect || !fieldGrid) return;

    sortSelect.addEventListener("change", function () {
        const cards = Array.from(
            fieldGrid.querySelectorAll(".field-card")
        );

        if (sortSelect.value === "lowest") {
            cards.sort((a, b) => {
                return Number(a.dataset.price) - Number(b.dataset.price);
            });
        } else if (sortSelect.value === "highest") {
            cards.sort((a, b) => {
                return Number(b.dataset.price) - Number(a.dataset.price);
            });
        }

        cards.forEach(card => fieldGrid.appendChild(card));
    });
});

document.addEventListener("DOMContentLoaded", function () {
    const toggle = document.querySelector("[data-nav-toggle]");
    const mobileNav = document.getElementById("mobile-nav");
    if (!toggle || !mobileNav) return;

    const panel = mobileNav.querySelector(".mobile-nav-panel");
    const closeTargets = mobileNav.querySelectorAll("[data-nav-close]");
    const focusableSelector = [
        "a[href]",
        "button:not([disabled])",
        "input:not([disabled])",
        "select:not([disabled])",
        "textarea:not([disabled])",
        '[tabindex]:not([tabindex="-1"])',
    ].join(",");
    let lastFocused = null;

    function isOpen() {
        return mobileNav.classList.contains("is-open");
    }

    function openNav() {
        if (isOpen()) return;

        lastFocused = document.activeElement;
        mobileNav.classList.add("is-open");
        mobileNav.setAttribute("aria-hidden", "false");
        toggle.setAttribute("aria-expanded", "true");
        toggle.setAttribute("aria-label", "Tutup menu navigasi");
        document.body.classList.add("nav-open");

        const firstFocusable = panel.querySelector(focusableSelector);
        if (firstFocusable) firstFocusable.focus();
    }

    function closeNav() {
        if (!isOpen()) return;

        mobileNav.classList.remove("is-open");
        mobileNav.setAttribute("aria-hidden", "true");
        toggle.setAttribute("aria-expanded", "false");
        toggle.setAttribute("aria-label", "Buka menu navigasi");
        document.body.classList.remove("nav-open");

        if (
            lastFocused &&
            lastFocused.isConnected &&
            typeof lastFocused.focus === "function"
        ) {
            lastFocused.focus();
        }
        lastFocused = null;
    }

    toggle.addEventListener("click", function () {
        if (isOpen()) closeNav();
        else openNav();
    });

    closeTargets.forEach(function (target) {
        target.addEventListener("click", closeNav);
    });

    document.addEventListener("keydown", function (event) {
        if (!isOpen()) return;

        if (event.key === "Escape") {
            closeNav();
            return;
        }

        if (event.key === "Tab") {
            const focusable = Array.from(
                panel.querySelectorAll(focusableSelector)
            ).filter(function (el) {
                return el.offsetParent !== null;
            });
            if (!focusable.length) return;

            const first = focusable[0];
            const last = focusable[focusable.length - 1];

            if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last.focus();
            } else if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault();
                first.focus();
            }
        }
    });

    window.addEventListener("resize", function () {
        if (window.innerWidth > 820) closeNav();
    });
});

document.addEventListener("DOMContentLoaded", function () {
    const navbar = document.querySelector(".navbar");
    if (!navbar) return;

    function updateNavbar() {
        navbar.classList.toggle("scrolled", window.scrollY > 10);
    }

    updateNavbar();
    window.addEventListener("scroll", updateNavbar, { passive: true });
});

document.addEventListener("DOMContentLoaded", function () {
    if (!("IntersectionObserver" in window)) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const selector = [
        ".about-text",
        ".schedule-card",
        ".order-step",
        ".field-card",
        ".cta-band .container",
        ".admin-stat",
        ".sport-head",
        ".sport-feature",
        ".sport-chips li",
        ".listing-toolbar",
        ".detail-media",
        ".detail-content",
        ".about-facts-row > div",
        ".about-split > div",
        ".about-card",
        ".about-faq details",
        ".about-title",
        ".rsv-head",
        ".rsv-filter",
        ".rsv-table-wrap",
        ".booking-form-card",
        ".booking-summary",
        ".reservation-detail-grid > div",
    ].join(",");

    const observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
            if (!entry.isIntersecting) return;

            const el = entry.target;
            observer.unobserve(el);
            el.classList.add("is-visible");

            el.addEventListener("transitionend", function done(event) {
                if (event.target !== el) return;
                el.classList.remove("reveal", "is-visible");
                el.style.transitionDelay = "";
                el.removeEventListener("transitionend", done);
            });
        });
    }, { threshold: 0.12 });

    document.querySelectorAll(selector).forEach(function (el) {
        const siblings = Array.from(el.parentElement.children)
            .filter(function (child) { return child.matches(selector); });
        const index = Math.max(siblings.indexOf(el), 0);

        el.style.transitionDelay = (index * 80) + "ms";
        el.classList.add("reveal");
        observer.observe(el);
    });
});

// Unggah file custom: tombol memicu input native yang disembunyikan,
// nama file ditampilkan dalam Bahasa Indonesia, bukan teks default browser.
document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-file-trigger]").forEach(function (button) {
        const input = document.getElementById(button.dataset.fileTrigger);
        if (!input) return;

        const nameEl = document.getElementById(input.id + "Name");

        button.addEventListener("click", function () {
            if (!input.disabled) input.click();
        });

        input.addEventListener("change", function () {
            if (!nameEl) return;
            const file = input.files && input.files[0];
            nameEl.textContent = file ? file.name : "Belum ada file dipilih";
        });
    });
});