/*
    SPDX-FileCopyrightText: 2026 Tiago D. Nina
    SPDX-License-Identifier: GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
*/

#pragma once

#include <QObject>
#include <QStringList>

/** @class ScriptingInterface
 *  @brief Exposes Kdenlive editing operations on the D-Bus session bus.
 *
 *  Registered at object path @c /kdenlive/scripting under the interface
 *  @c org.kde.kdenlive.scripting. It is the entry point used by the external
 *  MCP server (see @c tools/mcp-server) to let an AI assistant drive a running
 *  Kdenlive instance.
 *
 *  This whole class is only compiled when Kdenlive is built with
 *  @c -DBUILD_SCRIPTING=ON (which also requires @c USE_DBUS).
 *
 *  The public slots are forwarded from the auto-generated D-Bus adaptor. All
 *  rich methods return a JSON string so callers get structured results without
 *  needing complex D-Bus types.
 */
class ScriptingInterface : public QObject
{
    Q_OBJECT

public:
    explicit ScriptingInterface(QObject *parent = nullptr);

public Q_SLOTS:
    /** @brief Trigger a named UI action, as if the user clicked it.
     *  @param name the action's object name, e.g. "clip_split".
     *  @return true if the action exists and was triggered. */
    bool triggerAction(const QString &name);

    /** @brief List the object names of every registered UI action. */
    QStringList availableActions();

    /** @brief JSON snapshot of the current project/timeline state. */
    QString timelineState();

    /** @brief Insert a media file at a precise track/frame.
     *  @return JSON describing the result. */
    QString insertClip(const QString &url, int track, int frame);

    /** @brief Create a title clip from @p text with formatting in @p propsJson.
     *  @param propsJson e.g. {"bold":true,"italic":false,"font":"","color":"#ffffff","fontSize":0}
     *  @return JSON describing the result. */
    QString addTitle(const QString &text, const QString &propsJson);
};
