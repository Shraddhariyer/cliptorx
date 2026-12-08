const PRESET_INFO = {
  hormozi: "Punchy uppercase active-word emphasis designed for fast vertical hooks.",
  pill: "Dark translucent rounded card behind text so captions stay crisp over colorful HUDs.",
  mrbeast: "Heavy outline + drop shadow + cyan/gold dual pop for energetic stream edits.",
  karaoke: "Smooth sequential word highlight tracking spoken timing at frame accuracy.",
  cinematic: "Un-uppercased movie-style subtitle typography (Supports dual-language English + native lines).",
  minimal: "Clean unobtrusive lower-third captions ideal for tutorials and talking heads."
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
