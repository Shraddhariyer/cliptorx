// Mobile navigation
const navToggle = document.getElementById("navToggle");
const navLinks = document.getElementById("navLinks");
if (navToggle && navLinks) {
  navToggle.addEventListener("click", () => {
    const open = navLinks.classList.toggle("open");
    navToggle.setAttribute("aria-expanded", String(open));
  });
  navLinks.querySelectorAll("a").forEach((a) => {
    a.addEventListener("click", () => {
      navLinks.classList.remove("open");
      navToggle.setAttribute("aria-expanded", "false");
    });
  });
}

// Manual prev/next nudge on hero sliding showcase
const reelViewport = document.getElementById("reelViewport");
const prevBtn = document.getElementById("reelPrev");
const nextBtn = document.getElementById("reelNext");
if (reelViewport && prevBtn && nextBtn) {
  prevBtn.addEventListener("click", () => {
    reelViewport.scrollBy({ left: -220, behavior: "smooth" });
  });
  nextBtn.addEventListener("click", () => {
    reelViewport.scrollBy({ left: 220, behavior: "smooth" });
  });
}

// 3-Stage Interactive Video Transformation (01 Input -> 02 Process -> 03 Output)
document.querySelectorAll(".stage-tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".stage-tab").forEach((t) => {
      t.classList.remove("active");
      t.setAttribute("aria-selected", "false");
    });
    document.querySelectorAll(".stage-view").forEach((v) => v.classList.remove("active"));
    tab.classList.add("active");
    tab.setAttribute("aria-selected", "true");
    const target = document.getElementById("stage-" + tab.dataset.stage);
    if (target) target.classList.add("active");
  });
});

// Interactive Editing Playground
const pgPhone = document.getElementById("pgPhone");
const pgCap = document.getElementById("pgCap");
const pgFrameArea = document.getElementById("pgFrameArea");
const pgWm = document.getElementById("pgWm");
const pgWmToggle = document.getElementById("pgWmToggle");

const FRAME_DESC = {
  duo: ["Podcast Duo Split", "Stacks 2 speakers cleanly"],
  blur: ["Full-Frame Blur", "100% of slides/body preserved"],
  crop: ["Active-Speaker Crop", "YuNet face + voice focus"],
  stack: ["Webcam Stack / PiP", "Facecam + main feed"]
};

document.querySelectorAll("[data-pg-cap]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-pg-cap]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    if (pgCap) pgCap.className = "pg-cap style-" + btn.dataset.pgCap;
  });
});

document.querySelectorAll("[data-pg-ratio]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-pg-ratio]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    if (pgPhone) pgPhone.className = "pg-phone ratio-" + btn.dataset.pgRatio;
  });
});

document.querySelectorAll("[data-pg-frame]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-pg-frame]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const info = FRAME_DESC[btn.dataset.pgFrame] || FRAME_DESC.duo;
    if (pgFrameArea) pgFrameArea.innerHTML = `<strong style="color:var(--text)">${info[0]}</strong><span>${info[1]}</span>`;
  });
});

if (pgWmToggle && pgWm) {
  pgWmToggle.addEventListener("change", () => {
    pgWm.classList.toggle("hidden", !pgWmToggle.checked);
  });
}

// Copy Prompt buttons
document.querySelectorAll(".copy-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const text = btn.dataset.copy || "";
    const prev = btn.textContent;
    try {
      await navigator.clipboard.writeText(text);
      btn.textContent = "Copied!";
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); btn.textContent = "Copied!"; } catch { btn.textContent = "Ready"; }
      document.body.removeChild(ta);
    }
    setTimeout(() => { btn.textContent = prev; }, 1600);
  });
});

// Subtle scroll-triggered reveals
if ("IntersectionObserver" in window) {
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add("visible");
          io.unobserve(e.target);
        }
      });
    },
    { threshold: 0.12 }
  );
  document.querySelectorAll(".reveal").forEach((el) => io.observe(el));
} else {
  document.querySelectorAll(".reveal").forEach((el) => el.classList.add("visible"));
}
