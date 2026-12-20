// Galeri foto detail lapangan: panah, penghitung, dan klik thumbnail.
document.addEventListener("DOMContentLoaded", function () {
  const gallery = document.querySelector("[data-gallery]");
  if (!gallery) return;

  const stage = gallery.querySelector(".detail-image");
  const main = gallery.querySelector("[data-gallery-main]");
  const thumbs = Array.from(gallery.querySelectorAll("[data-gallery-src]"));

  if (!stage || !main) return;

  const sources = thumbs.map(function (thumb) {
    return thumb.dataset.gallerySrc;
  });

  // Satu foto pun tetap hidup: zoom-pan pelan berulang (ken burns).
  if (sources.length <= 1) {
    stage.classList.add("gallery-kenburns");
    return;
  }

  // Track geser: semua foto sejajar, digeser dengan transform (bukan ganti src).
  const track = document.createElement("div");
  track.className = "gallery-track";

  sources.concat(sources[0]).forEach(function (src) {
    const slide = document.createElement("img");
    slide.className = "gallery-slide";
    slide.src = src;
    slide.alt = main.alt || "";
    track.appendChild(slide);
  });

  main.style.display = "none";
  stage.insertBefore(track, stage.firstChild);

  let current = 0;
  let autoTimer = null;
  let wrapping = false;

  const CHEVRON_LEFT =
    '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" ' +
    'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" ' +
    'stroke-linejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg>';
  const CHEVRON_RIGHT =
    '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" ' +
    'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" ' +
    'stroke-linejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>';

  function updateUI() {
    thumbs.forEach(function (thumb, thumbIndex) {
      thumb.classList.toggle("active", thumbIndex === current);
    });

    if (counter) {
      counter.textContent = (current + 1) + " / " + sources.length;
    }
  }

  function slideTo(position, animate) {
    track.style.transition = animate
      ? "transform 0.6s cubic-bezier(0.22, 1, 0.36, 1)"
      : "none";
    track.style.transform = "translateX(-" + position * 100 + "%)";
  }

  track.addEventListener("transitionend", function (event) {
    if (!wrapping || event.propertyName !== "transform") return;

    const direction = wrapping;
    wrapping = false;

    if (direction === "forward") slideTo(0, false);
  });

  function show(index) {
    if (index >= sources.length) {
      // Maju melewati foto terakhir: geser ke klon foto pertama, lalu
      // lompat tanpa animasi kembali ke posisi 0 (looping mulus).
      wrapping = "forward";
      current = 0;
      slideTo(sources.length, true);
      updateUI();
      return;
    }

    if (index < 0) {
      // Mundur dari foto pertama: lompat ke klon, lalu geser ke foto terakhir.
      wrapping = "backward";
      current = sources.length - 1;
      slideTo(sources.length, false);
      requestAnimationFrame(function () {
        requestAnimationFrame(function () {
          slideTo(current, true);
        });
      });
      updateUI();
      return;
    }

    current = index;
    slideTo(current, true);
    updateUI();
  }

  let counter = null;

  if (sources.length > 1) {
    const prev = document.createElement("button");
    prev.type = "button";
    prev.className = "gallery-nav gallery-nav-prev";
    prev.setAttribute("aria-label", "Foto sebelumnya");
    prev.innerHTML = CHEVRON_LEFT;

    const next = document.createElement("button");
    next.type = "button";
    next.className = "gallery-nav gallery-nav-next";
    next.setAttribute("aria-label", "Foto berikutnya");
    next.innerHTML = CHEVRON_RIGHT;

    counter = document.createElement("span");
    counter.className = "gallery-counter";

    prev.addEventListener("click", function () {
      show(current - 1);
    });

    next.addEventListener("click", function () {
      show(current + 1);
    });

    stage.appendChild(prev);
    stage.appendChild(next);
    stage.appendChild(counter);
  }

  function startAutoplay() {
    stopAutoplay();
    if (sources.length <= 1) return;
    autoTimer = setInterval(function () {
      show(current + 1);
    }, 4000);
  }

  function stopAutoplay() {
    if (autoTimer) clearInterval(autoTimer);
    autoTimer = null;
  }

  thumbs.forEach(function (thumb, index) {
    thumb.addEventListener("click", function () {
      show(index);
      startAutoplay();
    });
  });

  stage.addEventListener("mouseenter", stopAutoplay);
  stage.addEventListener("mouseleave", startAutoplay);
  stage.addEventListener("focusin", stopAutoplay);
  stage.addEventListener("focusout", startAutoplay);

  show(0);
  startAutoplay();
});
