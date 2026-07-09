# SPDX-FileCopyrightText: 2026 Tiago D. Nina
# SPDX-License-Identifier: GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
"""MCP server exposing Kdenlive editing operations as tools.

Run with::

    kdenlive-mcp            # after `pip install -e .`
    python -m kdenlive_mcp.server

The server speaks MCP over stdio, so point your MCP host (e.g. Claude) at
this command. Every tool call is translated into a D-Bus call against a
running Kdenlive instance (see :mod:`kdenlive_mcp.dbus_client`).

Tools are grouped by milestone:

* **M0** (`add_clip_to_bin`, `insert_clip_on_timeline`) work against a stock
  Kdenlive build -- no recompilation needed.
* **M1/M2** (`run_command`, `list_commands`, `timeline_status`,
  `insert_clip_at`, `add_title`) require Kdenlive built with
  ``-DBUILD_SCRIPTING=ON``. They return a clear message if that build option
  is missing rather than failing obscurely.
"""

from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP

from .dbus_client import KdenliveNotFound, client

mcp = FastMCP("kdenlive")


def _err(exc: Exception) -> str:
    if isinstance(exc, KdenliveNotFound):
        return f"Kdenlive unavailable: {exc}"
    return f"D-Bus call failed: {exc!r}"


# --------------------------------------------------------------------------
# M0 -- works against stock Kdenlive (no recompile)
# --------------------------------------------------------------------------


@mcp.tool()
async def add_clip_to_bin(url: str) -> str:
    """Add a media file to the Project Bin of the running Kdenlive.

    Args:
        url: Absolute path (or file:// URL) of the media file to import.
    """
    try:
        await client.add_project_clip(url)
        return f"Added '{url}' to the project bin."
    except Exception as exc:  # noqa: BLE001 - surfaced to the model
        return _err(exc)


@mcp.tool()
async def insert_clip_on_timeline(url: str) -> str:
    """Insert a media file onto the timeline at the current position.

    Uses Kdenlive's existing behaviour: the clip is added to the bin (if
    needed) and inserted on the active track at the playhead.

    Args:
        url: Absolute path (or file:// URL) of the media file.
    """
    try:
        await client.add_timeline_clip(url)
        return f"Inserted '{url}' on the timeline."
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# M1/M2 -- require -DBUILD_SCRIPTING=ON
# --------------------------------------------------------------------------


@mcp.tool()
async def list_commands() -> str:
    """List every named UI command that `run_command` can trigger.

    Returns a JSON array of action names (e.g. "clip_split", "add_subtitle",
    "delete_track"). Requires Kdenlive built with -DBUILD_SCRIPTING=ON.
    """
    try:
        actions = await client.available_actions()
        return json.dumps(sorted(actions))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@mcp.tool()
async def run_command(name: str) -> str:
    """Trigger a named Kdenlive UI action (like clicking its menu item).

    The action acts on the current selection/context, exactly as it would in
    the UI. Use `list_commands` to discover valid names. Requires Kdenlive
    built with -DBUILD_SCRIPTING=ON.

    Args:
        name: Action name, e.g. "clip_split" or "add_subtitle".
    """
    try:
        ok = await client.trigger_action(name)
        if ok:
            return f"Triggered '{name}'."
        return f"Action '{name}' does not exist. Try list_commands."
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@mcp.tool()
async def timeline_status() -> str:
    """Return a JSON snapshot of the current project/timeline state.

    Includes project duration and per-track clip information, so the model
    can reason about what is on the timeline before editing. Requires
    Kdenlive built with -DBUILD_SCRIPTING=ON.
    """
    try:
        return await client.timeline_state()
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@mcp.tool()
async def insert_clip_at(url: str, track: int, frame: int) -> str:
    """Insert a media file at a precise track and frame position.

    Args:
        url: Absolute path (or file:// URL) of the media file.
        track: Target timeline track index.
        frame: Frame position where the clip should start.
    """
    try:
        result = await client.insert_clip(url, track, frame)
        return result or f"Inserted '{url}' on track {track} at frame {frame}."
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@mcp.tool()
async def add_title(
    text: str,
    bold: bool = False,
    italic: bool = False,
    font: str = "",
    color: str = "",
    font_size: int = 0,
) -> str:
    """Create a text/title clip and add it to the project.

    Args:
        text: The text to display.
        bold: Render the text bold.
        italic: Render the text italic.
        font: Font family name (empty = Kdenlive default).
        color: Text colour as #RRGGBB or #AARRGGBB (empty = default).
        font_size: Point size (0 = default).
    """
    props = {
        "bold": bold,
        "italic": italic,
        "font": font,
        "color": color,
        "fontSize": font_size,
    }
    try:
        result = await client.add_title(text, json.dumps(props))
        return result or f"Created title clip: {text!r}."
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def main() -> None:
    """Console-script entry point: serve MCP over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
