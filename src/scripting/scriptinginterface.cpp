/*
    SPDX-FileCopyrightText: 2026 Tiago D. Nina
    SPDX-License-Identifier: GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
*/

#include "scriptinginterface.h"
#include "core.h"
#include "mainwindow.h"
#include "scriptingadaptor.h"

#include <KActionCollection>

#include <QAction>
#include <QDBusConnection>
#include <QDebug>
#include <QJsonDocument>
#include <QJsonObject>

ScriptingInterface::ScriptingInterface(QObject *parent)
    : QObject(parent)
{
    // The generated adaptor attaches itself to this object and exports the
    // org.kde.kdenlive.scripting interface once the object is registered.
    new ScriptingAdaptor(this);
    const bool ok = QDBusConnection::sessionBus().registerObject(QStringLiteral("/kdenlive/scripting"), this);
    if (!ok) {
        qWarning() << "ScriptingInterface: failed to register /kdenlive/scripting on the session bus";
    }
}

// -- M1: named UI actions ---------------------------------------------------

bool ScriptingInterface::triggerAction(const QString &name)
{
    if (pCore->window() == nullptr) {
        return false;
    }
    QAction *action = pCore->window()->actionCollection()->action(name);
    if (action == nullptr) {
        return false;
    }
    action->trigger();
    return true;
}

QStringList ScriptingInterface::availableActions()
{
    QStringList names;
    if (pCore->window() == nullptr) {
        return names;
    }
    const QList<QAction *> actions = pCore->window()->actionCollection()->actions();
    for (QAction *action : actions) {
        const QString name = action->objectName();
        if (!name.isEmpty()) {
            names << name;
        }
    }
    return names;
}

// -- M2: parametric, state-aware editing ------------------------------------

QString ScriptingInterface::timelineState()
{
    QJsonObject obj;
    if (pCore->currentDoc() != nullptr) {
        obj[QStringLiteral("projectOpen")] = true;
        obj[QStringLiteral("duration")] = pCore->projectDuration();
        obj[QStringLiteral("playhead")] = pCore->getMonitorPosition();
        obj[QStringLiteral("timelineId")] = pCore->currentTimelineId().toString();
    } else {
        obj[QStringLiteral("projectOpen")] = false;
    }
    return QString::fromUtf8(QJsonDocument(obj).toJson(QJsonDocument::Compact));
}

QString ScriptingInterface::insertClip(const QString &url, int track, int frame)
{
    // TODO(M2): implement precise insertion using
    //   TimelineModel::requestClipInsertion(binClipId, trackId, position, id, ...)
    //   (see src/timeline2/model/timelinemodel.hpp:511). Steps:
    //     1. resolve/import the bin clip id from `url`
    //        (pCore->projectItemModel()->getClipByUrl(...))
    //     2. map `track` (0-based UI index) to the model's internal trackId
    //     3. call requestClipInsertion(binId, trackId, frame, id)
    // Kept as an explicit, honest stub until it can be built and tested
    // locally, so it never silently misplaces a clip.
    QJsonObject obj;
    obj[QStringLiteral("status")] = QStringLiteral("not_implemented");
    obj[QStringLiteral("message")] = QStringLiteral("insertClip is stubbed; see TODO in scriptinginterface.cpp");
    obj[QStringLiteral("url")] = url;
    obj[QStringLiteral("track")] = track;
    obj[QStringLiteral("frame")] = frame;
    return QString::fromUtf8(QJsonDocument(obj).toJson(QJsonDocument::Compact));
}

QString ScriptingInterface::addTitle(const QString &text, const QString &propsJson)
{
    // TODO(M2): build a title clip reusing the Titler pipeline
    //   (src/titler/titledocument.cpp) and add it to the bin. The `propsJson`
    //   carries {bold, italic, font, color, fontSize}. Kept as a stub until it
    //   can be compiled and verified locally.
    QJsonObject obj;
    obj[QStringLiteral("status")] = QStringLiteral("not_implemented");
    obj[QStringLiteral("message")] = QStringLiteral("addTitle is stubbed; see TODO in scriptinginterface.cpp");
    obj[QStringLiteral("text")] = text;
    obj[QStringLiteral("props")] = QString(propsJson);
    return QString::fromUtf8(QJsonDocument(obj).toJson(QJsonDocument::Compact));
}
