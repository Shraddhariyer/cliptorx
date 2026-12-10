# Cliptorx — Optional Local MCP Integration Guide (`cliptorx-mcp`)

`Cliptorx` exposes a local-only Model Context Protocol (`mcp`) server (`cliptorx-mcp`) over `stdio` transport using the official `mcp` Python SDK (`pip install "cliptorx[agent]"`). Zero cloud servers or API keys are required.

Recommended server command (resolved automatically by `cliptorx skill install --with-mcp`):
```bash
cliptorx-mcp --allow-dir "<project-dir>"
# or via Python module:
"<path-to-python>" -m cliptorx mcp --allow-dir "<project-dir>"
```

## Client Snippets

### Google Antigravity (`~/.gemini/antigravity/mcp_config.json`)
```json
{
  "mcpServers": {
    "cliptorx-mcp": {
      "command": "cliptorx-mcp",
      "args": []
    }
  }
}
```

### Claude Code (`.mcp.json` or `claude mcp add`)
```json
{
  "mcpServers": {
    "cliptorx-mcp": {
      "type": "stdio",
      "command": "cliptorx-mcp",
      "args": []
    }
  }
}
```

### OpenAI Codex (`~/.codex/config.toml`)
```toml
[mcp_servers.cliptorx-mcp]
command = "cliptorx-mcp"
args = []
```

### Cursor (`.cursor/mcp.json` or `~/.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "cliptorx-mcp": {
      "type": "stdio",
      "command": "cliptorx-mcp",
      "args": []
    }
  }
}
```

### Gemini CLI (`~/.gemini/settings.json` or `.gemini/settings.json`)
```json
{
  "mcpServers": {
    "cliptorx-mcp": {
      "command": "cliptorx-mcp",
      "args": []
    }
  }
}
```

### GitHub Copilot / VS Code (`.vscode/mcp.json`)
```json
{
  "servers": {
    "cliptorx-mcp": {
      "type": "stdio",
      "command": "cliptorx-mcp",
      "args": []
    }
  }
}
```

### OpenCode (`opencode.json` or `~/.config/opencode/opencode.json`)
```json
{
  "mcp": {
    "servers": {
      "cliptorx-mcp": {
        "command": "cliptorx-mcp",
        "args": [],
        "enabled": true
      }
    }
  }
}
```

## Security Model
- Runs locally on stdio only.
- Media and output file arguments are confined strictly to allowed workspace paths + `CLIPTORX_HOME` (`DATA_DIR`).
- Remote URLs undergo SSRF/scheme validation (`security.validate_remote_url`).
- No arbitrary shell execution tool is exposed.
