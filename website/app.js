const PRESET_INFO = {
  hormozi: "Punchy uppercase active-word emphasis designed for fast vertical hooks.",
  pill: "Dark translucent rounded card behind text so captions stay crisp over colorful HUDs.",
  mrbeast: "Heavy outline + drop shadow + cyan/gold dual pop for energetic stream edits.",
  karaoke: "Smooth sequential word highlight tracking spoken timing cleanly.",
  cinematic: "Un-uppercased movie-style subtitle typography (supports dual-language native + English).",
  minimal: "Clean unobtrusive lower-third captions ideal for tutorials and talking heads."
};

const LAYOUT_CONFIG = {
  stack: {
    desc: "Gaming Stack (top facecam 40% + gameplay bottom 60%): automatically separates facecam from live HUD center.",
    render: (el) => {
      el.innerHTML = `<div class="pane-cam" style="height:40%">FACECAM</div><div class="pane-game" style="height:60%">GAMEPLAY CROP</div>`;
    }
  },
  stack_bottom: {
    desc: "Bottom Cam Stack (gameplay top 60% + facecam bottom 40%): keeps sky/scoreboard clear up top.",
    render: (el) => {
      el.innerHTML = `<div class="pane-game" style="height:60%">GAMEPLAY + SCOREBOARD</div><div class="pane-cam" style="height:40%">FACECAM</div>`;
    }
  },
  pip: {
    desc: "Full-Width PiP (BGMI/GTA/Valorant): keeps 100% of minimap & kill-feed uncropped with crisp corner webcam & ambient blur.",
    render: (el) => {
      el.innerHTML = `<div class="pane-game" style="height:100%;padding:10px;justify-content:flex-start"><div class="hud-tag">MINIMAP SAFE</div><div style="margin-top:46px">FULL 16:9 GAMEPLAY</div><div class="cam-inset">PiP CAM</div></div>`;
    }
  },
  duo: {
    desc: "Podcast Duo Split: stacks two speakers smoothly vertically with balanced headroom.",
    render: (el) => {
      el.innerHTML = `<div class="pane-cam" style="height:50%">SPEAKER 1</div><div class="pane-cam" style="height:50%;border-color:var(--cyan);color:var(--cyan)">SPEAKER 2</div>`;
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
  LAYOUT_CONFIG.stack.render(layoutPane);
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
