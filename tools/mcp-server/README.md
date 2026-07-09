<!--
    SPDX-FileCopyrightText: 2026 Tiago D. Nina
    SPDX-License-Identifier: GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
-->

# Kdenlive MCP server

An [MCP](https://modelcontextprotocol.io) server that lets an AI assistant
(e.g. Claude) drive a **running Kdenlive instance** over D-Bus.

See the full design in [`dev-docs/mcp-integration-plan.md`](../../dev-docs/mcp-integration-plan.md).

## How it works

```
Claude ──MCP (stdio)──▶ this server ──D-Bus (session bus)──▶ Kdenlive
```

The server discovers the running Kdenlive on the session bus
(`org.kde.kdenlive*`) and translates MCP tool calls into D-Bus calls.

## Tools

| Tool | Needs `-DBUILD_SCRIPTING=ON`? |
| --- | --- |
| `add_clip_to_bin(url)` | no (works on stock Kdenlive) |
| `insert_clip_on_timeline(url)` | no |
| `list_commands()` | yes |
| `run_command(name)` | yes |
| `timeline_status()` | yes |
| `insert_clip_at(url, track, frame)` | yes |
| `add_title(text, bold, italic, font, color, font_size)` | yes |

The two "no" tools use methods that already exist upstream
(`addProjectClip` / `addTimelineClip`), so you can try the whole pipeline
**before** touching any C++.

## Install

```bash
cd tools/mcp-server
python -m venv .venv && source .venv/bin/activate
pip install -e .
```

## Quick smoke test (no MCP host needed)

1. Start Kdenlive normally.
2. Confirm it is on the bus:
   ```bash
   qdbus | grep kdenlive          # e.g. org.kde.kdenlive-12345
   ```
3. Try the underlying D-Bus method directly:
   ```bash
   SVC=$(qdbus | grep -m1 kdenlive)
   qdbus "$SVC" /kdenlive/MainWindow_1 \
     org.kde.kdenlive.rendering.addProjectClip /path/to/video.mp4
   ```
   If that clip appears in the bin, the M0 path is working.

## Wire it into an MCP host

Point your MCP host at the `kdenlive-mcp` command. Example client config:

```json
{
  "mcpServers": {
    "kdenlive": {
      "command": "/path/to/tools/mcp-server/.venv/bin/kdenlive-mcp"
    }
  }
}
```

Then ask the assistant things like *"add /home/me/clip.mp4 to the bin"* or,
once you have built Kdenlive with `-DBUILD_SCRIPTING=ON`, *"put clip.mp4 on
track 2 at frame 100 and add a bold title that says Intro"*.

## Requirements

- A Linux/BSD session bus (D-Bus). This is the default Kdenlive build
  (`USE_DBUS=ON`).
- Python 3.10+.
- `mcp` and `dbus-next` (installed by `pip install -e .`).
