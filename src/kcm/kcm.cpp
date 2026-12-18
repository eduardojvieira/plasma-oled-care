/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "kcm.h"

#include <KGlobalAccel>
#include <KLocalizedString>
#include <KPluginFactory>

#include <QAction>
#include <QDBusConnection>
#include <QDBusConnectionInterface>

#include <algorithm>

using namespace Qt::StringLiterals;
using namespace std::chrono_literals;

K_PLUGIN_CLASS_WITH_JSON(Kcm, "kcm_oledcare.json")

// The daemon registers the same action, and does what it says.
static const QString s_component = u"plasma-oled-care"_s;
static const QString s_pauseAction = u"toggle-pause"_s;

// The daemon ends a preview this long after the last call, in case this process hangs: see Daemon1.xml.
static constexpr auto s_previewRefresh = 5s;

Kcm::Kcm(QObject *parent, const KPluginMetaData &metaData, const QVariantList &args)
    : KQuickManagedConfigModule(parent, metaData)
    , m_settings(new OledCare::KcmSettings(KSharedConfig::openConfig(u"plasmaoledcarerc"_s), this))
    , m_daemon(new DaemonClient(this))
    , m_service(new ServiceControl(this))
    , m_startPage(args.value(0).toString())
{
    setButtons(Default | Apply); // No Help: there is no handbook, and each section says what it does.
    // The daemon applies a change as soon as it is told.
    for (KConfigSkeletonItem *item : m_settings->items()) {
        item->setWriteFlags(KConfigBase::Notify);
    }
    connect(m_daemon, &DaemonClient::changed, this, [this] {
        m_service->setWatching(!m_daemon->isRunning());
        settingsChanged(); // A display may have appeared or gone.
    });
    // Until the daemon answers it does not look running either, and its answer comes through changed().
    if (!QDBusConnection::sessionBus().interface()->isServiceRegistered(u"org.plasmaoledcare.Daemon"_s)) {
        m_service->setWatching(true);
    }

    // Brightness is chosen by looking at it: the one being moved, with the guard if it is one of the guard.
    for (auto [signal, guard] : {std::pair{&OledCare::KcmSettings::PanelDimChanged, false},
                                 {&OledCare::KcmSettings::TargetDimChanged, false},
                                 {&OledCare::KcmSettings::GuardPanelDimChanged, true},
                                 {&OledCare::KcmSettings::GuardScreenDimChanged, true}}) {
        connect(m_settings, signal, this, [this, guard] {
            m_previewGuard = guard;
            updatePreview();
        });
    }
    m_previewRefresh.setInterval(s_previewRefresh);
    connect(&m_previewRefresh, &QTimer::timeout, this, &Kcm::updatePreview);
}

Kcm::~Kcm()
{
    if (m_previewRefresh.isActive()) {
        m_daemon->stopPreview();
    }
}

OledCare::KcmSettings *Kcm::settings() const
{
    return m_settings;
}

DaemonClient *Kcm::daemon() const
{
    return m_daemon;
}

ServiceControl *Kcm::service() const
{
    return m_service;
}

// ---- Preview ----

void Kcm::updatePreview()
{
    static const QStringList protection = {u"PanelDim"_s, u"TargetDim"_s};
    static const QStringList guard = {u"GuardPanelDim"_s, u"GuardScreenDim"_s};
    const auto unsaved = [this](const QStringList &keys) {
        return std::ranges::any_of(keys, [this](const QString &key) {
            return m_settings->findItem(key)->isSaveNeeded();
        });
    };
    // A change that was moved back leaves the other one, if there is one, to be seen.
    if (!unsaved(m_previewGuard ? guard : protection)) {
        m_previewGuard = !m_previewGuard;
    }
    const QStringList &keys = m_previewGuard ? guard : protection;
    if (!unsaved(keys)) {
        if (m_previewRefresh.isActive()) {
            m_previewRefresh.stop();
            m_daemon->stopPreview();
        }
        return;
    }
    QVariantMap parameters;
    for (const QString &key : keys) {
        parameters.insert(key, m_settings->findItem(key)->property());
    }
    m_daemon->preview(parameters);
    m_previewRefresh.start();
}

// ---- Displays ----

QVariantMap Kcm::appliedOutputTypes() const
{
    QVariantMap types;
    for (const QVariant &output : m_daemon->outputs()) {
        const QVariantMap map = output.toMap();
        types.insert(map.value(u"uuid"_s).toString(), map.value(u"source"_s) == "user"_L1 ? map.value(u"type"_s) : u"auto"_s);
    }
    return types;
}

QVariantMap Kcm::outputTypes() const
{
    QVariantMap types = appliedOutputTypes();
    types.insert(m_outputTypes);
    return types;
}

void Kcm::setOutputType(const QString &uuid, const QString &type)
{
    if (appliedOutputTypes().value(uuid) == type) {
        m_outputTypes.remove(uuid);
    } else {
        m_outputTypes.insert(uuid, type);
    }
    Q_EMIT outputTypesChanged();
    settingsChanged();
}

// ---- Shortcut ----

QKeySequence Kcm::pauseShortcut() const
{
    return m_pauseShortcut;
}

void Kcm::setPauseShortcut(const QKeySequence &keys)
{
    if (m_pauseShortcut != keys) {
        m_pauseShortcut = keys;
        Q_EMIT pauseShortcutChanged();
        settingsChanged();
    }
}

// ---- Apply ----

void Kcm::load()
{
    KQuickManagedConfigModule::load();
    m_outputTypes.clear();
    Q_EMIT outputTypesChanged();
    m_savedPauseShortcut = KGlobalAccel::self()->globalShortcut(s_component, s_pauseAction).value(0);
    setPauseShortcut(m_savedPauseShortcut);
    updatePreview();
}

void Kcm::save()
{
    KQuickManagedConfigModule::save();
    for (const auto &[uuid, type] : m_outputTypes.asKeyValueRange()) {
        m_daemon->setOutputType(uuid, type.toString());
    }
    m_outputTypes.clear();
    Q_EMIT outputTypesChanged();
    if (m_pauseShortcut != m_savedPauseShortcut) {
        QAction action;
        action.setObjectName(s_pauseAction);
        action.setProperty("componentName", s_component);
        action.setProperty("componentDisplayName", i18nd("plasma_oled_care", "Plasma OLED Care"));
        action.setText(i18nd("plasma_oled_care", "Pause or Resume Protection"));
        KGlobalAccel::self()->setShortcut(&action, {m_pauseShortcut}, KGlobalAccel::NoAutoloading);
        m_savedPauseShortcut = m_pauseShortcut;
    }
    updatePreview(); // Saved: the daemon now shows these values by itself.
}

void Kcm::defaults()
{
    KQuickManagedConfigModule::defaults();
    for (const QString &uuid : appliedOutputTypes().keys()) {
        setOutputType(uuid, u"auto"_s);
    }
    setPauseShortcut({});
}

bool Kcm::isSaveNeeded() const
{
    return !m_outputTypes.isEmpty() || m_pauseShortcut != m_savedPauseShortcut;
}

bool Kcm::isDefaults() const
{
    const QVariantMap types = outputTypes();
    return m_pauseShortcut.isEmpty() && std::ranges::all_of(types, [](const QVariant &type) {
               return type == "auto"_L1;
           });
}

#include "kcm.moc"
