const PRESET_INFO = {
  hormozi: "Punchy uppercase active-word emphasis designed for fast vertical hooks.",
  pill: "Dark translucent rounded card behind text so captions stay crisp over colorful HUDs.",
  mrbeast: "Heavy outline + drop shadow + cyan/gold dual pop for energetic stream edits.",
  karaoke: "Smooth sequential word highlight tracking spoken timing cleanly.",
  cinematic: "Un-uppercased movie-style subtitle typography (supports dual-language native + English).",
  minimal: "Clean unobtrusive lower-third captions ideal for tutorials and talking heads."
};

const LAYOUT_CONFIG = {
  duo: {
    desc: "Podcast & Interview Duo Split: stacks two speakers smoothly vertically with balanced headroom.",
    render: (el) => {
      el.innerHTML = `<div class="pane-cam" style="height:50%">SPEAKER 1</div><div class="pane-cam" style="height:50%;border-color:var(--cyan);color:var(--cyan)">SPEAKER 2</div>`;
    }
  },
  blur: {
    desc: "Lectures, Fitness & Product Full-Frame Blur: keeps 100% of slides, full body movement, hands, or product demonstrations inside blurred vertical framing.",
    render: (el) => {
      el.innerHTML = `<div class="pane-game" style="height:100%;padding:12px;justify-content:center"><div style="font-size:0.75rem;color:var(--cyan);margin-bottom:6px">FULL-FRAME PRESERVED</div><div>SLIDES / FULL BODY / DEMO (UNCROPPED)</div></div>`;
    }
  },
  stack: {
    desc: "Webcam / Gaming Stack (top cam 40% + main feed 60%): cleanly separates presenter facecam from live screen or gameplay.",
    render: (el) => {
      el.innerHTML = `<div class="pane-cam" style="height:40%">PRESENTER CAM</div><div class="pane-game" style="height:60%">SCREEN / GAMEPLAY</div>`;
    }
  },
  pip: {
    desc: "Full-Width PiP: keeps 100% of wide content & corner UI uncropped with crisp corner camera inset & ambient blur.",
    render: (el) => {
      el.innerHTML = `<div class="pane-game" style="height:100%;padding:10px;justify-content:flex-start"><div class="hud-tag">CORNERS SAFE</div><div style="margin-top:46px">FULL 16:9 CANVAS</div><div class="cam-inset">PiP CAM</div></div>`;
    }
  }
};

document.querySelectorAll(".preset-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".preset-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const preset = btn.dataset.preset;
    const cap = document.getElementById("previewCaption");
    cap.className = "phone-caption style-" + preset;
    document.getElementById("presetDesc").textContent = PRESET_INFO[preset] || "";
  });
});

document.querySelectorAll(".layout-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".layout-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const mode = btn.dataset.layout;
    const target = document.getElementById("layoutPreviewPane");
    const desc = document.getElementById("layoutDesc");
    if (LAYOUT_CONFIG[mode]) {
      LAYOUT_CONFIG[mode].render(target);
      desc.textContent = LAYOUT_CONFIG[mode].desc;
    }
  });
});

const layoutPane = document.getElementById("layoutPreviewPane");
if (layoutPane) {
  LAYOUT_CONFIG.duo.render(layoutPane);
}

document.querySelectorAll(".copy-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const text = btn.dataset.copy;
    try {
      await navigator.clipboard.writeText(text);
      const prev = btn.textContent;
      btn.textContent = "Copied!";
      setTimeout(() => { btn.textContent = prev; }, 1600);
    } catch {
      btn.textContent = "Copy ready";
    }
  });
});
