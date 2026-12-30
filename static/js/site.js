/* SK Electricals & Hardwares — Lightweight progressive JS
 * Features:
 * - Sticky compact header on scroll (passive + rAF)
 * - 3-slide hero banner with pause/play, prev/next, dots, keyboard, and phone swipe
 * - One-shot Intersection Observer for gentle reveals and LED light "switch on"
 * - Brand marquee tap-to-pause toggle (plus CSS hover/focus pause)
 * - Mobile nav toggle and file-size hint
 * Respects prefers-reduced-motion and never hides content if JS fails.
 */
(function () {
  "use strict";

  var prefersReduced =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (!prefersReduced && "IntersectionObserver" in window) {
    document.documentElement.classList.add("js-motion");
  }

  document.addEventListener("DOMContentLoaded", function () {
    // 1. Mobile navigation toggle
    var toggle = document.querySelector("[data-nav-toggle]");
    var nav = document.getElementById("primary-nav");
    if (toggle && nav) {
      toggle.addEventListener("click", function () {
        var expanded = toggle.getAttribute("aria-expanded") === "true";
        toggle.setAttribute("aria-expanded", String(!expanded));
        nav.classList.toggle("is-open", !expanded);
      });
    }

    // 2. Upload file hint on Send Your List
    var fileInput = document.querySelector('input[type="file"][name="photo"]');
    var fileHint = document.querySelector("[data-file-hint]");
    if (fileInput && fileHint) {
      fileInput.addEventListener("change", function () {
        if (fileInput.files && fileInput.files.length > 0) {
          var f = fileInput.files[0];
          var mb = (f.size / (1024 * 1024)).toFixed(2);
          fileHint.textContent = "Selected: " + f.name + " (" + mb + " MB)";
          if (f.size > 5 * 1024 * 1024) {
            fileHint.textContent += " — Too large (max 5 MB).";
          }
        } else {
          fileHint.textContent = "";
        }
      });
    }

    // 3. Sticky compact header on scroll
    var header = document.querySelector("[data-sticky-header]");
    if (header) {
      var ticking = false;
      var updateHeader = function () {
        var scrolled = window.scrollY > 56;
        header.classList.toggle("is-scrolled", scrolled);
        ticking = false;
      };
      updateHeader();
      window.addEventListener(
        "scroll",
        function () {
          if (!ticking) {
            ticking = true;
            window.requestAnimationFrame(updateHeader);
          }
        },
        { passive: true }
      );
    }

    // 4. Hero 3-slide carousel
    var carousel = document.querySelector("[data-hero-carousel]");
    if (carousel) {
      var slides = Array.prototype.slice.call(
        carousel.querySelectorAll("[data-slide]")
      );
      var dots = Array.prototype.slice.call(
        carousel.querySelectorAll("[data-slide-to]")
      );
      var prevBtn = carousel.querySelector("[data-slide-prev]");
      var nextBtn = carousel.querySelector("[data-slide-next]");
      var pauseBtn = carousel.querySelector("[data-slide-pause]");
      var statusEl = carousel.querySelector("[data-slide-status]");
      var current = 0;
      var userPaused = prefersReduced;
      var hoverPaused = false;
      var timer = null;
      var INTERVAL_MS = 6000;

      var renderSlide = function (index) {
        current = (index + slides.length) % slides.length;
        slides.forEach(function (slide, idx) {
          var active = idx === current;
          slide.classList.toggle("is-active", active);
          slide.setAttribute("aria-hidden", String(!active));
        });
        dots.forEach(function (dot, idx) {
          var active = idx === current;
          dot.classList.toggle("is-active", active);
          dot.setAttribute("aria-selected", String(active));
        });
        if (statusEl) {
          statusEl.textContent = "Slide " + (current + 1) + " of " + slides.length;
        }
      };

      var syncPauseUi = function () {
        carousel.classList.toggle("is-paused", userPaused || hoverPaused);
        if (pauseBtn) {
          pauseBtn.setAttribute("aria-pressed", String(userPaused));
          pauseBtn.textContent = userPaused ? "Play" : "Pause";
          pauseBtn.setAttribute(
            "aria-label",
            userPaused ? "Resume banner slideshow" : "Pause banner slideshow"
          );
        }
      };

      var stopTimer = function () {
        if (timer) {
          window.clearInterval(timer);
          timer = null;
        }
      };

      var startTimer = function () {
        stopTimer();
        if (userPaused || hoverPaused || document.hidden || slides.length < 2) {
          return;
        }
        timer = window.setInterval(function () {
          renderSlide(current + 1);
        }, INTERVAL_MS);
      };

      dots.forEach(function (dot) {
        dot.addEventListener("click", function () {
          var target = parseInt(dot.getAttribute("data-slide-to"), 10);
          if (!isNaN(target)) {
            renderSlide(target);
            startTimer();
          }
        });
      });

      if (prevBtn) {
        prevBtn.addEventListener("click", function () {
          renderSlide(current - 1);
          startTimer();
        });
      }

      if (nextBtn) {
        nextBtn.addEventListener("click", function () {
          renderSlide(current + 1);
          startTimer();
        });
      }

      if (pauseBtn) {
        pauseBtn.addEventListener("click", function () {
          userPaused = !userPaused;
          syncPauseUi();
          if (userPaused) {
            stopTimer();
          } else {
            startTimer();
          }
        });
      }

      carousel.addEventListener("mouseenter", function () {
        hoverPaused = true;
        carousel.classList.add("is-paused");
        stopTimer();
      });

      carousel.addEventListener("mouseleave", function () {
        hoverPaused = false;
        syncPauseUi();
        startTimer();
      });

      carousel.addEventListener("keydown", function (e) {
        if (e.key === "ArrowLeft") {
          renderSlide(current - 1);
          startTimer();
        } else if (e.key === "ArrowRight") {
          renderSlide(current + 1);
          startTimer();
        }
      });

      // Touch swipe on phones
      var touchStartX = null;
      var touchStartY = null;
      carousel.addEventListener(
        "touchstart",
        function (e) {
          if (e.touches && e.touches.length === 1) {
            touchStartX = e.touches[0].clientX;
            touchStartY = e.touches[0].clientY;
          }
        },
        { passive: true }
      );

      carousel.addEventListener(
        "touchend",
        function (e) {
          if (touchStartX === null || !e.changedTouches || !e.changedTouches.length) {
            return;
          }
          var dx = e.changedTouches[0].clientX - touchStartX;
          var dy = e.changedTouches[0].clientY - touchStartY;
          touchStartX = null;
          touchStartY = null;
          if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy)) {
            renderSlide(dx < 0 ? current + 1 : current - 1);
            startTimer();
          }
        },
        { passive: true }
      );

      document.addEventListener("visibilitychange", function () {
        if (document.hidden) {
          stopTimer();
        } else {
          startTimer();
        }
      });

      renderSlide(0);
      syncPauseUi();
      startTimer();
    }

    // 5. Brand marquee tap-to-pause toggle
    var marquee = document.querySelector("[data-brand-marquee]");
    var marqueeBtn = document.querySelector("[data-marquee-toggle]");
    if (marquee && marqueeBtn) {
      var marqueePaused = prefersReduced;
      var syncMarquee = function () {
        marquee.classList.toggle("is-paused", marqueePaused);
        marqueeBtn.setAttribute("aria-pressed", String(marqueePaused));
        marqueeBtn.textContent = marqueePaused ? "Play strip" : "Pause strip";
      };
      marqueeBtn.addEventListener("click", function () {
        marqueePaused = !marqueePaused;
        syncMarquee();
      });
      marquee.addEventListener("click", function (e) {
        if (e.target && e.target.closest("a")) {
          return;
        }
        marqueePaused = !marqueePaused;
        syncMarquee();
      });
      syncMarquee();
    }

    // 6. One-shot Intersection Observer for staggered reveals & interactive cues
    var reveals = Array.prototype.slice.call(
      document.querySelectorAll("[data-reveal]")
    );
    // Assign subtle sequential stagger delays inside grids (capped so mobile feels fast)
    Array.prototype.slice
      .call(document.querySelectorAll(".cat-grid, .product-grid, .feature-grid"))
      .forEach(function (grid) {
        Array.prototype.slice
          .call(grid.querySelectorAll("[data-reveal]"))
          .forEach(function (card, idx) {
            card.style.setProperty("--reveal-delay", ((idx % 4) * 70) + "ms");
          });
      });
    var lightFixture = document.querySelector("[data-light-fixture]");

    if (!prefersReduced && "IntersectionObserver" in window) {
      var revealObserver = new IntersectionObserver(
        function (entries, observer) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-visible");
              observer.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.12, rootMargin: "0px 0px -24px 0px" }
      );
      reveals.forEach(function (el) {
        revealObserver.observe(el);
      });

      if (lightFixture) {
        // Start unlit only once JS observer is guaranteed running.
        lightFixture.classList.add("is-ready-to-light");
        var lightObserver = new IntersectionObserver(
          function (entries, observer) {
            entries.forEach(function (entry) {
              if (entry.isIntersecting) {
                window.setTimeout(function () {
                  entry.target.classList.add("is-lit");
                }, 180);
                observer.unobserve(entry.target);
              }
            });
          },
          { threshold: 0.3 }
        );
        lightObserver.observe(lightFixture);
      }

      var switchFixture = document.querySelector("[data-switch-fixture]");
      if (switchFixture) {
        switchFixture.classList.add("is-ready-to-flip");
        var switchObserver = new IntersectionObserver(
          function (entries, observer) {
            entries.forEach(function (entry) {
              if (entry.isIntersecting) {
                window.setTimeout(function () {
                  entry.target.classList.add("is-flipped");
                }, 220);
                observer.unobserve(entry.target);
              }
            });
          },
          { threshold: 0.3 }
        );
        switchObserver.observe(switchFixture);
      }

      // Safety fallback: ensure nothing stays hidden if a weird viewport never triggers IO.
      window.setTimeout(function () {
        reveals.forEach(function (el) {
          var rect = el.getBoundingClientRect();
          if (rect.top < window.innerHeight * 1.1) {
            el.classList.add("is-visible");
          }
        });
      }, 1200);
    } else {
      reveals.forEach(function (el) {
        el.classList.add("is-visible");
      });
      if (lightFixture) {
        lightFixture.classList.add("is-lit");
      }
    }
  });
})();
