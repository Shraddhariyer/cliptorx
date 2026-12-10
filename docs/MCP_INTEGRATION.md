# cliptorx — Local MCP Server Integration

`cliptorx` provides an optional, local-only Model Context Protocol (MCP) server over **stdio** using the official `mcp` Python SDK.

- **Zero hosted backend, zero API keys, zero accounts.**
- Runs only when started explicitly (`cliptorx mcp`), without affecting normal CLI usage when `mcp` is omitted.

---

## 1. Installation

Install the `[agent]` extra alongside `core`:

```bash
pip install -e ".[agent]"
# or include MCP in the full install profile:
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Profile agent
```

Automatically configure both portable skills and local stdio MCP entries for supported agents:

```bash
cliptorx skill install --agent all --scope user --with-mcp
```

---

## 2. Starting Manually

```bash
cliptorx mcp --allow-dir /path/to/StreamArchive --allow-dir /path/to/Podcasts
```

By default, local file access is confined strictly to the current working directory + `CLIPTORX_HOME` (`~/Cliptorx`). Add extra allowed roots via repeatable `--allow-dir` flags or `CLIPTORX_MCP_ALLOWED_DIRS`.

---

## 3. Exposed MCP Tools

| Category | Tools | Behaviour |
|---|---|---|
| Environment | `doctor_hardware` | Hardware, encoders, Whisper/YuNet cache & allowed roots |
| Onboarding & Profiles | `onboard_creator`, `manage_creator_profile` | Saved local profiles, no repeated re-asking |
| Media & Transcript | `inspect_video_metadata`, `transcribe_video`, `analyze_highlights` | Read-only probing, Faster-Whisper scan, multimodal scores |
| Planning & Jobs | `create_job_spec`, `start_clip_job`, `get_job_status`, `cancel_job`, `resume_job` | Async SQLite `job_id` immediately for long renders |
| Editing & Branding | `edit_and_rerender_clip`, `manage_branding` | Re-render presets, bounded visual review fixes, brand kits |
| QA & Exports | `validate_project`, `manage_exports` | `quality-report.json`, `publish/` files, platform variants |

No arbitrary shell execution or unrestricted filesystem write/delete tool is exposed.

---

## 4. IDE Client Setup Examples

Use the resolved Python interpreter path inside `.venv` when configuring standalone IDEs outside the repo directory (`cliptorx skill install --with-mcp` writes these automatically):

- **Google Antigravity** (`~/.gemini/antigravity/mcp_config.json`): `mcpServers.cliptorx`
- **Claude Code** (`.mcp.json` or `~/.claude.json`): `mcpServers.cliptorx` (`"type": "stdio"`)
- **OpenAI Codex** (`~/.codex/config.toml`): `[mcp_servers.cliptorx]`
- **Cursor** (`.cursor/mcp.json` / `~/.cursor/mcp.json`): `mcpServers.cliptorx`
- **Gemini CLI** (`~/.gemini/settings.json` / `.gemini/settings.json`): `mcpServers.cliptorx`
- **GitHub Copilot / VS Code** (`.vscode/mcp.json`): `servers.cliptorx`
- **OpenCode** (`opencode.json` / `~/.config/opencode/opencode.json`): `mcp.servers.cliptorx`

Full JSON/TOML examples live in [`.agents/skills/cliptorx/references/MCP_SETUP.md`](../.agents/skills/cliptorx/references/MCP_SETUP.md).
