/* GUIAME 1966 — Lightweight Vanilla JS (Menu, Lightbox, Archive Search, Scroll-to-Top) */
(function () {
  "use strict";

  // 1. Mobile nav toggle & accessible dropdowns
  var navToggle = document.querySelector(".nav-toggle");
  var navList = document.querySelector(".nav-list");
  if (navToggle && navList) {
    navToggle.addEventListener("click", function () {
      var expanded = navList.classList.toggle("open");
      navToggle.setAttribute("aria-expanded", String(expanded));
    });
  }

  var dropdownBtns = document.querySelectorAll(".nav-dropdown-btn");
  dropdownBtns.forEach(function (btn) {
    btn.addEventListener("click", function (e) {
      e.preventDefault();
      var item = btn.closest(".nav-item");
      var wasOpen = item.classList.contains("open");
      document.querySelectorAll(".nav-item.open").forEach(function (el) {
        if (el !== item) {
          el.classList.remove("open");
          var b = el.querySelector(".nav-dropdown-btn");
          if (b) b.setAttribute("aria-expanded", "false");
        }
      });
      item.classList.toggle("open", !wasOpen);
      btn.setAttribute("aria-expanded", String(!wasOpen));
    });
  });

  document.addEventListener("click", function (e) {
    if (!e.target.closest(".site-nav")) {
      document.querySelectorAll(".nav-item.open").forEach(function (el) {
        el.classList.remove("open");
        var b = el.querySelector(".nav-dropdown-btn");
        if (b) b.setAttribute("aria-expanded", "false");
      });
    }
  });

  // 2. Back-to-top button
  var topBtn = document.querySelector(".back-to-top");
  if (topBtn) {
    window.addEventListener(
      "scroll",
      function () {
        topBtn.classList.toggle("visible", window.scrollY > 360);
      },
      { passive: true }
    );
    topBtn.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  // 3. Lightbox for all photo galleries
  var galleryLinks = Array.from(document.querySelectorAll("a[data-lightbox]"));
  if (galleryLinks.length > 0) {
    var lb = document.createElement("div");
    lb.className = "lightbox";
    lb.setAttribute("role", "dialog");
    lb.setAttribute("aria-modal", "true");
    lb.setAttribute("aria-label", "Visor de fotografías");
    lb.innerHTML =
      '<div class="lightbox-top">' +
      '  <span class="lightbox-counter"></span>' +
      '  <div class="lightbox-actions">' +
      '    <a class="lightbox-btn lightbox-download" target="_blank" rel="noopener">Abrir imagen</a>' +
      '    <button type="button" class="lightbox-btn lightbox-close" aria-label="Cerrar">Cerrar ✕</button>' +
      "  </div>" +
      "</div>" +
      '<button type="button" class="lightbox-nav lightbox-prev" aria-label="Anterior">‹</button>' +
      '<div class="lightbox-stage"><img src="" alt="" /></div>' +
      '<button type="button" class="lightbox-nav lightbox-next" aria-label="Siguiente">›</button>' +
      '<div class="lightbox-caption"></div>';
    document.body.appendChild(lb);

    var lbImg = lb.querySelector(".lightbox-stage img");
    var lbCap = lb.querySelector(".lightbox-caption");
    var lbCounter = lb.querySelector(".lightbox-counter");
    var lbDownload = lb.querySelector(".lightbox-download");
    var lbClose = lb.querySelector(".lightbox-close");
    var lbPrev = lb.querySelector(".lightbox-prev");
    var lbNext = lb.querySelector(".lightbox-next");

    var activeGroup = [];
    var activeIndex = 0;
    var touchStartX = 0;

    function showSlide(idx) {
      if (!activeGroup.length) return;
      activeIndex = (idx + activeGroup.length) % activeGroup.length;
      var link = activeGroup[activeIndex];
      var src = link.getAttribute("href");
      var cap = link.getAttribute("data-caption") || "";
      lbImg.src = src;
      lbImg.alt = cap || "Fotografía GUIAME 1966";
      lbCap.textContent = cap;
      lbCap.style.display = cap ? "block" : "none";
      lbCounter.textContent = activeIndex + 1 + " / " + activeGroup.length;
      lbDownload.href = src;
      var multi = activeGroup.length > 1;
      lbPrev.style.display = multi ? "flex" : "none";
      lbNext.style.display = multi ? "flex" : "none";
    }

    function openLightbox(link) {
      var groupName = link.getAttribute("data-lightbox");
      activeGroup = galleryLinks.filter(function (el) {
        return el.getAttribute("data-lightbox") === groupName;
      });
      activeIndex = activeGroup.indexOf(link);
      showSlide(activeIndex);
      lb.classList.add("open");
      document.body.style.overflow = "hidden";
      lbClose.focus();
    }

    function closeLightbox() {
      lb.classList.remove("open");
      document.body.style.overflow = "";
      lbImg.src = "";
    }

    galleryLinks.forEach(function (link) {
      link.addEventListener("click", function (e) {
        e.preventDefault();
        openLightbox(link);
      });
    });

    lbClose.addEventListener("click", closeLightbox);
    lbPrev.addEventListener("click", function () { showSlide(activeIndex - 1); });
    lbNext.addEventListener("click", function () { showSlide(activeIndex + 1); });
    lb.addEventListener("click", function (e) {
      if (e.target === lb) closeLightbox();
    });
    lb.addEventListener("touchstart", function (e) {
      touchStartX = e.changedTouches[0].screenX;
    }, { passive: true });
    lb.addEventListener("touchend", function (e) {
      var dx = e.changedTouches[0].screenX - touchStartX;
      if (Math.abs(dx) > 45 && activeGroup.length > 1) {
        showSlide(dx < 0 ? activeIndex + 1 : activeIndex - 1);
      }
    }, { passive: true });

    document.addEventListener("keydown", function (e) {
      if (!lb.classList.contains("open")) return;
      if (e.key === "Escape") closeLightbox();
      else if (e.key === "ArrowLeft") showSlide(activeIndex - 1);
      else if (e.key === "ArrowRight") showSlide(activeIndex + 1);
    });
  }

  // 4. Instant Search & Category Filter on Articles Archive
  var searchInput = document.querySelector("#archive-search");
  var postCards = Array.from(document.querySelectorAll(".post-card"));
  var filterBtns = Array.from(document.querySelectorAll(".filter-pill"));
  var countEl = document.querySelector(".archive-count");

  if (postCards.length > 0 && (searchInput || filterBtns.length > 0)) {
    var activeCat = "all";

    function normText(s) {
      return (s || "")
        .toLowerCase()
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "");
    }

    function applyFilter() {
      var q = searchInput ? normText(searchInput.value.trim()) : "";
      var visible = 0;
      postCards.forEach(function (card) {
        var cats = (card.getAttribute("data-cats") || "").split(",");
        var hay = normText(card.getAttribute("data-search") || "");
        var catMatch = activeCat === "all" || cats.indexOf(activeCat) !== -1;
        var textMatch = !q || hay.indexOf(q) !== -1;
        var show = catMatch && textMatch;
        card.hidden = !show;
        if (show) visible++;
      });
      if (countEl) {
        countEl.textContent =
          "Mostrando " + visible + " de " + postCards.length + " artículos";
      }
    }

    if (searchInput) {
      searchInput.addEventListener("input", applyFilter);
    }
    filterBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        activeCat = btn.getAttribute("data-cat") || "all";
        filterBtns.forEach(function (b) {
          b.classList.toggle("active", b === btn);
          b.setAttribute("aria-pressed", String(b === btn));
        });
        applyFilter();
      });
    });
  }
})();
