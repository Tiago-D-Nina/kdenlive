# SPDX-FileCopyrightText: 2026 Tiago D. Nina
# SPDX-License-Identifier: GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
"""Thin async D-Bus client for talking to a running Kdenlive instance.

Kdenlive registers itself on the session bus through ``KDBusService`` as
``org.kde.kdenlive`` (or ``org.kde.kdenlive-<PID>`` when several instances
run). This module discovers that service, then locates the objects that
implement the interfaces we care about:

* ``org.kde.kdenlive.rendering`` -- already exists upstream today
  (``addProjectClip`` / ``addTimelineClip``). Used by milestone M0, so the
  MCP bridge works against a stock Kdenlive build with no recompilation.
* ``org.kde.kdenlive.scripting`` -- the richer interface added by this
  project (``triggerAction``, ``timelineState``, ``insertClip``,
  ``addTitle`` ...). Only present once Kdenlive is built with
  ``-DBUILD_SCRIPTING=ON``. Methods degrade gracefully when it is absent.

The object paths are discovered by introspection rather than hard-coded, so
this keeps working even if Kdenlive changes where it registers its objects.
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from dbus_next import BusType, Message, MessageType
from dbus_next.aio import MessageBus

RENDERING_IFACE = "org.kde.kdenlive.rendering"
SCRIPTING_IFACE = "org.kde.kdenlive.scripting"

# Paths we try first before falling back to a recursive introspection walk.
_LIKELY_PATHS = [
    "/kdenlive/scripting",
    "/kdenlive/MainWindow_1",
    "/MainApplication",
    "/kdenlive",
    "/",
]


class KdenliveNotFound(RuntimeError):
    """Raised when no running Kdenlive instance can be found on the bus."""


class KdenliveDBus:
    """Discovers and calls into a running Kdenlive over the session bus."""

    def __init__(self) -> None:
        self._bus: Optional[MessageBus] = None
        self._service: Optional[str] = None
        # Cache: interface name -> (object_path, proxy interface)
        self._ifaces: dict[str, tuple[str, Any]] = {}

    # -- connection / discovery ------------------------------------------

    async def _ensure_bus(self) -> MessageBus:
        if self._bus is None:
            self._bus = await MessageBus(bus_type=BusType.SESSION).connect()
        return self._bus

    async def _list_names(self) -> list[str]:
        bus = await self._ensure_bus()
        introspection = await bus.introspect(
            "org.freedesktop.DBus", "/org/freedesktop/DBus"
        )
        obj = bus.get_proxy_object(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", introspection
        )
        iface = obj.get_interface("org.freedesktop.DBus")
        return await iface.call_list_names()

    async def _find_service(self) -> str:
        """Return the bus name of a running Kdenlive, caching the result."""
        if self._service is not None:
            return self._service
        names = await self._list_names()
        candidates = [
            n
            for n in names
            if n == "org.kde.kdenlive" or n.startswith("org.kde.kdenlive-")
        ]
        if not candidates:
            raise KdenliveNotFound(
                "No running Kdenlive found on the session bus "
                "(looked for org.kde.kdenlive*). Start Kdenlive first."
            )
        # Prefer the plain name; otherwise the lowest PID suffix for stability.
        candidates.sort(key=lambda n: (n != "org.kde.kdenlive", n))
        self._service = candidates[0]
        return self._service

    async def _introspect(self, path: str):
        bus = await self._ensure_bus()
        service = await self._find_service()
        return await bus.introspect(service, path)

    async def _walk_for_interface(self, path: str, iface_name: str) -> Optional[str]:
        """Depth-first search of the object tree for `iface_name`."""
        try:
            node = await self._introspect(path)
        except Exception:
            return None
        if any(i.name == iface_name for i in node.interfaces):
            return path
        for child in node.nodes:
            if not child.name:
                continue
            child_path = ("/" if path == "/" else path + "/") + child.name
            found = await self._walk_for_interface(child_path, iface_name)
            if found:
                return found
        return None

    async def _get_interface(self, iface_name: str):
        """Return a proxy for `iface_name`, discovering its object path once."""
        if iface_name in self._ifaces:
            return self._ifaces[iface_name][1]

        bus = await self._ensure_bus()
        service = await self._find_service()

        path: Optional[str] = None
        # Fast path: try the well-known locations first.
        for candidate in _LIKELY_PATHS:
            try:
                node = await bus.introspect(service, candidate)
            except Exception:
                continue
            if any(i.name == iface_name for i in node.interfaces):
                path = candidate
                break
        # Slow path: recursive introspection from the root.
        if path is None:
            path = await self._walk_for_interface("/", iface_name)
        if path is None:
            raise KdenliveNotFound(
                f"Interface {iface_name} not found on {service}. "
                "If this is a scripting method, rebuild Kdenlive with "
                "-DBUILD_SCRIPTING=ON."
            )

        node = await bus.introspect(service, path)
        obj = bus.get_proxy_object(service, path, node)
        iface = obj.get_interface(iface_name)
        self._ifaces[iface_name] = (path, iface)
        return iface

    def reset(self) -> None:
        """Drop cached service/interfaces (e.g. after Kdenlive restarts)."""
        self._service = None
        self._ifaces.clear()

    # -- M0: methods that exist in stock Kdenlive today ------------------

    async def add_project_clip(self, url: str, folder: str = "-1") -> None:
        iface = await self._get_interface(RENDERING_IFACE)
        await iface.call_add_project_clip(url, folder)

    async def add_timeline_clip(self, url: str) -> None:
        iface = await self._get_interface(RENDERING_IFACE)
        await iface.call_add_timeline_clip(url)

    # -- M1/M2: methods provided by the scripting interface --------------

    async def trigger_action(self, name: str) -> bool:
        iface = await self._get_interface(SCRIPTING_IFACE)
        return await iface.call_trigger_action(name)

    async def available_actions(self) -> list[str]:
        iface = await self._get_interface(SCRIPTING_IFACE)
        return await iface.call_available_actions()

    async def timeline_state(self) -> str:
        iface = await self._get_interface(SCRIPTING_IFACE)
        return await iface.call_timeline_state()

    async def insert_clip(self, url: str, track: int, frame: int) -> str:
        iface = await self._get_interface(SCRIPTING_IFACE)
        return await iface.call_insert_clip(url, track, frame)

    async def add_title(self, text: str, props_json: str) -> str:
        iface = await self._get_interface(SCRIPTING_IFACE)
        return await iface.call_add_title(text, props_json)

    async def has_scripting(self) -> bool:
        """True if the richer scripting interface is available."""
        try:
            await self._get_interface(SCRIPTING_IFACE)
            return True
        except Exception:
            return False


# Single shared instance used by the server.
client = KdenliveDBus()
