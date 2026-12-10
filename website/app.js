// Mobile Navigation Toggle
const navToggle = document.getElementById("navToggle");
const navLinks = document.getElementById("navLinks");
if (navToggle && navLinks) {
  navToggle.addEventListener("click", () => {
    const isOpen = navLinks.classList.toggle("open");
    navToggle.setAttribute("aria-expanded", String(isOpen));
  });
  navLinks.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      navLinks.classList.remove("open");
      navToggle.setAttribute("aria-expanded", "false");
    });
  });
}

// Interactive Transformation Section
const TRANSFORM_DATA = {
  highlights: {
    title: "Multimodal Highlight Detection",
    desc: "Combines acoustic energy, conversational Q&A cues, optical motion, scene cuts, and chat spikes—scoring quiet insightful moments alongside high-energy action.",
    img: "./assets/demo-podcast.jpg",
    alt: "Real rendered 9:16 FBI podcast clip with title card and pill captions",
    bullets: [
      "Preserves setup questions and complete answers instead of cutting mid-thought.",
      "Supports silent visual highlights (demos, gameplay, fitness) via OpenCV motion deltas.",
      "Quality-first gating avoids padding weak filler clips."
    ]
  },
  reframe: {
    title: "Intelligent Reframing & Speaker Tracking",
    desc: "Adapts 16:9, 8K, or portrait sources into 9:16, 4:5, 1:1, or 16:9 using YuNet face detection, active-speaker crop, duo split, or full-frame blur.",
    img: "./assets/demo-lecture.jpg",
    alt: "Real rendered 9:16 Stanford lecture clip preserving full slide and corner webcam",
    bullets: [
      "Full-frame blur keeps presentation slides, hands, and posture 100% uncropped.",
      "Active-speaker crop and duo split center speakers smoothly without jarring cuts.",
      "Separate gaming stack and PiP layouts protect minimaps and HUDs."
    ]
  },
  captions: {
    title: "Zero-Overlap Captions & Silence Removal",
    desc: "Faster-Whisper word-level timestamps power 6 ASS presets, Hinglish Romanization, speaker colors, and optional jump-cut silence trimming.",
    img: "./assets/demo-vlog.jpg",
    alt: "Real rendered 9:16 vlog clip with clean lower-third highlight caption",
    bullets: [
      "Strict non-overlapping ASS Dialogue timing eliminates double-rendered flicker.",
      "Automatic Hinglish code-switching recovery and custom creator glossaries.",
      "Optional silence removal trims dead air while preserving breathing room."
    ]
  },
  branding: {
    title: "Collision-Free Branding & Platform Exports",
    desc: "Places vector social badges, logos, title cards, and CTAs clear of faces, captions, and HUDs—plus clean.mp4 masters, .srt/.vtt, and thumbnails.",
    img: "./assets/demo-podcast.jpg",
    alt: "Real rendered 9:16 podcast clip showing collision-avoided YouTube and Instagram handles",
    bullets: [
      "Unified collision planner relocates or resizes overlays before rendering.",
      "Zero forced Cliptorx watermarks—branding is 100% creator-controlled.",
      "Exports publish-ready folders with metadata, hashtags, and QA reports."
    ]
  }
};

document.querySelectorAll(".tab-pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-pill").forEach((b) => {
      b.classList.remove("active");
      b.setAttribute("aria-selected", "false");
    });
    btn.classList.add("active");
    btn.setAttribute("aria-selected", "true");
    const key = btn.dataset.transform;
    const item = TRANSFORM_DATA[key];
    if (!item) return;
    document.getElementById("transformTitle").textContent = item.title;
    document.getElementById("transformDesc").textContent = item.desc;
    const img = document.getElementById("transformImg");
    img.src = item.img;
    img.alt = item.alt;
    const ul = document.getElementById("transformBullets");
    ul.innerHTML = item.bullets.map((b) => `<li>${b}</li>`).join("");
  });
});

// Interactive Editing Playground
const pgCanvas = document.getElementById("pgCanvas");
const pgCaption = document.getElementById("pgCaption");
const pgFrameBox = document.getElementById("pgFrameBox");
const pgWm = document.getElementById("pgWm");
const pgWmToggle = document.getElementById("pgWmToggle");

const FRAME_LABELS = {
  duo: ["Podcast Duo Split", "Speaker 1 (top) + Speaker 2 (bottom)"],
  blur: ["Full-Frame Blur", "100% of slides, posture, or product preserved"],
  crop: ["Active-Speaker Crop", "YuNet face + voice tracking centered"],
  stack: ["Presenter / Gaming Stack", "Webcam top + main canvas bottom"]
};

document.querySelectorAll("[data-pg-caption]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-pg-caption]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    pgCaption.className = "pg-caption style-" + btn.dataset.pgCaption;
  });
});

document.querySelectorAll("[data-pg-ratio]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-pg-ratio]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    pgCanvas.className = "pg-canvas ratio-" + btn.dataset.pgRatio;
  });
});

document.querySelectorAll("[data-pg-frame]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-pg-frame]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const info = FRAME_LABELS[btn.dataset.pgFrame] || FRAME_LABELS.duo;
    pgFrameBox.innerHTML = `<strong>${info[0]}</strong><span>${info[1]}</span>`;
  });
});

if (pgWmToggle && pgWm) {
  pgWmToggle.addEventListener("change", () => {
    pgWm.classList.toggle("hidden", !pgWmToggle.checked);
  });
}

// Copy Prompt Buttons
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
