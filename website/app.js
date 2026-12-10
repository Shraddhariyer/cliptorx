const PRESET_INFO = {
  pill: "Dark translucent rounded pill card behind speech so captions stay readable over slides, cameras, or dynamic motion.",
  minimal: "Clean editorial lower-third typography designed for interviews, lectures, and documentaries.",
  cinematic: "Un-uppercased film-grade subtitle styling (supports dual-language native + English lines).",
  hormozi: "Punchy uppercase active-word pop emphasis built for high-tempo vertical hooks.",
  mrbeast: "Bold outline + hard drop shadow + dual-accent highlight for energetic creator reels.",
  karaoke: "Smooth sequential word highlight synchronized to Faster-Whisper word timestamps."
};

const LAYOUT_CONFIG = {
  duo: {
    desc: "Podcast & Interview Duo Split: stacks two speakers vertically with balanced headroom and speaker-colored captions.",
    render: (el) => {
      el.innerHTML = `<div class="pane-cam" style="height:50%">SPEAKER 1</div><div class="pane-cam" style="height:50%;border-color:var(--cyan);color:var(--cyan)">SPEAKER 2</div>`;
    }
  },
  blur: {
    desc: "Lectures, Fitness & Product Full-Frame Blur: keeps 100% of slides, diagrams, full-body posture, or product demos uncropped.",
    render: (el) => {
      el.innerHTML = `<div class="pane-game" style="height:100%;padding:12px;flex-direction:column;text-align:center"><div style="font-size:0.72rem;color:var(--accent);margin-bottom:6px">100% UNCROPPED</div><div>SLIDES / BODY / PRODUCT DEMO</div></div>`;
    }
  },
  crop: {
    desc: "Active-Speaker Smart Crop: centers and tracks the speaking subject smoothly across portrait 9:16, 4:5, or 1:1 exports.",
    render: (el) => {
      el.innerHTML = `<div class="pane-cam" style="height:100%;flex-direction:column;gap:6px"><div>ACTIVE SPEAKER TRACKING</div><div style="font-size:0.66rem;color:var(--muted)">YuNet Face + Voice Focus</div></div>`;
    }
  },
  stack: {
    desc: "Presenter / Gaming Stack & PiP: separates webcam facecam from screen share or gameplay HUD with zero overlay collisions.",
    render: (el) => {
      el.innerHTML = `<div class="pane-cam" style="height:40%">PRESENTER CAM</div><div class="pane-game" style="height:60%">SCREEN / GAMEPLAY HUD</div>`;
    }
  }
};

document.querySelectorAll(".preset-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".preset-btn").forEach((b) => {
      b.classList.remove("active");
      b.setAttribute("aria-pressed", "false");
    });
    btn.classList.add("active");
    btn.setAttribute("aria-pressed", "true");
    const preset = btn.dataset.preset;
    const cap = document.getElementById("previewCaption");
    if (cap) cap.className = "phone-caption style-" + preset;
    const desc = document.getElementById("presetDesc");
    if (desc) desc.textContent = PRESET_INFO[preset] || "";
  });
});

document.querySelectorAll(".layout-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".layout-btn").forEach((b) => {
      b.classList.remove("active");
      b.setAttribute("aria-pressed", "false");
    });
    btn.classList.add("active");
    btn.setAttribute("aria-pressed", "true");
    const mode = btn.dataset.layout;
    const target = document.getElementById("layoutPreviewPane");
    const desc = document.getElementById("layoutDesc");
    if (target && LAYOUT_CONFIG[mode]) {
      LAYOUT_CONFIG[mode].render(target);
      if (desc) desc.textContent = LAYOUT_CONFIG[mode].desc;
    }
  });
});

const layoutPane = document.getElementById("layoutPreviewPane");
if (layoutPane) {
  LAYOUT_CONFIG.duo.render(layoutPane);
}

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
