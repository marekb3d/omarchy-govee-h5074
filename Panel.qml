import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// State and commands behind the popup. Nothing here touches Bluetooth or the
// network: the background service does, and publishes panel.json. The panel
// watches that file and runs bin/govee-climate for every change.
Panel {
  id: root
  moduleName: "marekb3d.govee-climate"
  manageIpc: false

  property Item anchorItem: null
  property var hostWidget: null

  readonly property string stateHome: String(Quickshell.env("XDG_STATE_HOME") || "").charAt(0) === "/"
    ? Quickshell.env("XDG_STATE_HOME") : Quickshell.env("HOME") + "/.local/state"
  readonly property string cli: decodeURIComponent(String(Qt.resolvedUrl("bin/govee-climate")).replace("file://", ""))

  property var info: ({})
  property real now: Date.now() / 1000

  readonly property bool ready: !!info.settings && info.installed === true
  readonly property string unit: info.settings ? info.settings.unit : "C"
  readonly property var live: info.live || null
  readonly property bool stale: !live || now - live.ts > 3600

  readonly property bool outOfRange: {
    if (stale || !info.settings) return false
    var alerts = info.settings.alerts
    return ["temp", "humidity"].some(function(m) {
      return alerts[m].on && (live[m] < alerts[m].low || live[m] > alerts[m].high)
    })
  }
  readonly property string barText: live ? degrees(live.temp, 0) + "° " + Commons.I18n.formatNumber(live.humidity, 0) + "%" : ""
  readonly property string barTooltip: live
    ? degrees(live.temp, 1) + " °" + unit + "\n" + Commons.I18n.formatNumber(live.humidity, 1) + " %\n" + ago(live.ts)
    : strings.t("noData")

  function shown(celsius) { return unit === "F" ? celsius * 9 / 5 + 32 : celsius }
  function stored(value) { return unit === "F" ? Math.round((value - 32) * 500 / 9) / 100 : value }
  function degrees(celsius, decimals) { return Commons.I18n.formatNumber(shown(celsius), decimals) }
  function ago(ts) {
    var date = new Date(ts * 1000)
    var format = date.toDateString() === new Date().toDateString() ? "HH:mm" : "ddd d MMM HH:mm"
    return date.toLocaleString(Qt.locale(Commons.I18n.formatLocale), format)
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  function t(key) { return strings.t(key) }

  // ---- data ----

  Commons.WatchedFile {
    id: file
    path: root.stateHome + "/govee-climate/panel.json"
    onTextChanged: root.load(text)
  }

  function load(text) {
    root.now = Date.now() / 1000
    try {
      var parsed = JSON.parse(text)
      if (parsed && parsed.settings && parsed.views) root.info = parsed
    } catch (error) { }  // missing before setup
  }

  Component.onCompleted: load(file.text)

  // A file cannot be watched before its folder exists, and the folder appears
  // only once setup has run, here or in a terminal. Look again until then.
  Timer {
    interval: 3000
    repeat: true
    running: !root.ready
    onTriggered: file.reread()
  }

  onOpenedChanged: {
    if (opened) file.reread()
    now = Date.now() / 1000
    if (!opened) { message = ""; failed = false }
  }

  // Notices a service that has stopped publishing.
  Timer {
    interval: 300000
    repeat: true
    running: root.live !== null
    onTriggered: root.now = Date.now() / 1000
  }

  // ---- commands ----

  property string busy: ""     // which command is running: set, save-email, report, setup
  property string message: ""  // its outcome, for the user
  property bool failed: false
  property var queue: []
  readonly property bool syncing: syncProcess.running

  function run(args, payload, done) {
    queue = queue.concat([{ args: args, payload: payload, done: done || "" }])
    pump()
  }
  function pump() {
    if (command.running || queue.length === 0) return
    command.job = queue[0]
    queue = queue.slice(1)
    busy = command.job.args[0]
    message = ""
    errors.text = ""
    command.command = [cli].concat(command.job.args)
    command.running = true
  }
  function change(settings) { run(["set"], settings) }
  function saveEmail(form) { run(["save-email"], form, t("email.sent")) }
  function sendReport(kind) { run(["report", kind], null, t("reports.sent")) }
  function setup() { run(["setup"], null) }
  function sync() {
    if (syncProcess.running) return
    message = ""
    syncErrors.text = ""
    syncProcess.running = true
  }
  function finish(code, output, done) {
    failed = code !== 0
    var lines = output.trim().split("\n")
    message = failed ? lines[lines.length - 1].replace(/^govee-climate: /, "").slice(0, 300) : done
  }

  // Keeps a bounded tail of what a command prints.
  component Tail: SplitParser {
    property string text: ""
    splitMarker: ""
    onRead: function(data) { text = (text + data).slice(-4096) }
  }

  Process {
    id: command
    property var job: ({ args: [], payload: null, done: "" })
    stdinEnabled: true
    // Settings and the password go by stdin: arguments are visible to other users.
    onStarted: {
      var payload = job.payload
      if (payload) write(JSON.stringify(payload) + "\n")
      job = { args: job.args, payload: null, done: job.done }
    }
    stdout: Tail {}
    stderr: Tail { id: errors }
    onExited: function(code) {
      file.reread()
      root.finish(code, errors.text, job.done)
      root.busy = ""
      Qt.callLater(root.pump)
    }
  }

  Process {
    id: syncProcess
    command: [root.cli, "sync"]
    stdout: Tail {}
    stderr: Tail { id: syncErrors }
    onExited: function(code) {
      file.reread()
      root.finish(code, syncErrors.text, "")
    }
  }

  KeyboardPanel {
    id: popup
    anchorItem: root.anchorItem
    bar: root.bar
    owner: root.hostWidget || root
    open: root.opened
    popoutSwitchClosing: root.popoutSwitchClosing
    focusTarget: content
    contentWidth: popup.fittedContentWidth(Style.space(420))
    contentHeight: popup.fittedContentHeight(content.implicitHeight)

    PanelContent {
      id: content
      anchors.fill: parent
      panel: root
    }
  }
}
