# myclip — Optional Local MCP Integration Guide

`myclip` exposes a local-only Model Context Protocol (`mcp`) server over `stdio` transport using the official `mcp` Python SDK (`pip install "myclip[agent]"`). Zero cloud servers or API keys are required.

Recommended server command (resolved automatically by `myclip skill install --with-mcp`):
```bash
"<path-to-python>" -m myclip mcp --workspace "<project-dir>"
```

## Client Snippets

### Google Antigravity (`~/.gemini/antigravity/mcp_config.json`)
```json
{
  "mcpServers": {
    "myclip": {
      "command": "myclip",
      "args": ["mcp"]
    }
  }
}
```

### Claude Code (`.mcp.json` or `claude mcp add`)
```json
{
  "mcpServers": {
    "myclip": {
      "type": "stdio",
      "command": "myclip",
      "args": ["mcp"]
    }
  }
}
```

### OpenAI Codex (`~/.codex/config.toml`)
```toml
[mcp_servers.myclip]
command = "myclip"
args = ["mcp"]
```

### Cursor (`.cursor/mcp.json` or `~/.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "myclip": {
      "type": "stdio",
      "command": "myclip",
      "args": ["mcp"]
    }
  }
}
```

### Gemini CLI (`~/.gemini/settings.json` or `.gemini/settings.json`)
```json
{
  "mcpServers": {
    "myclip": {
      "command": "myclip",
      "args": ["mcp"]
    }
  }
}
```

### GitHub Copilot / VS Code (`.vscode/mcp.json`)
```json
{
  "servers": {
    "myclip": {
      "type": "stdio",
      "command": "myclip",
      "args": ["mcp"]
    }
  }
}
```

### OpenCode (`opencode.json` or `~/.config/opencode/opencode.json`)
```json
{
  "mcp": {
    "servers": {
      "myclip": {
        "command": "myclip",
        "args": ["mcp"],
        "enabled": true
      }
    }
  }
}
```

## Security Model
- Runs locally on stdio only.
- Media and output file arguments are confined strictly to allowed workspace paths + `MYCLIP_HOME` (`DATA_DIR`).
- Remote URLs undergo SSRF/scheme validation (`security.validate_remote_url`).
- No arbitrary shell execution tool is exposed.
