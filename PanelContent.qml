import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// What the popup shows. `panel` is Panel.qml, which holds the state.
FocusScope {
  id: root

  required property var panel
  property string tab: "stats"
  property string view: "day"

  readonly property color foreground: panel.bar ? panel.bar.foreground : Commons.Color.foreground
  readonly property color dim: Qt.darker(foreground, 1.55)
  readonly property color warn: panel.bar ? panel.bar.urgent : Commons.Color.urgent
  readonly property string fontFamily: panel.bar ? panel.bar.fontFamily : Style.font.family
  readonly property var settings: panel.info.settings || null
  // Blue and orange steps that hold up on dark and on light themes.
  readonly property bool darkTheme: Commons.Color.popups.background.hslLightness < 0.5
  readonly property var hues: darkTheme ? ({ temp: "#e76624", humidity: "#338ced" }) : ({ temp: "#f47230", humidity: "#257de0" })

  implicitHeight: column.implicitHeight
  function t(key) { return panel.t(key) }
  function number(value, decimals) { return Commons.I18n.formatNumber(value, decimals) }

  Keys.onEscapePressed: panel.close()

  component Label: Text {
    textFormat: Text.PlainText
    color: root.foreground
    font.family: root.fontFamily
    font.pixelSize: Style.font.body
  }
  component Hint: Label {
    width: parent ? parent.width : implicitWidth
    color: root.dim
    font.pixelSize: Style.font.bodySmall
    wrapMode: Text.WordWrap
  }
  component Choice: ButtonGroup {
    foreground: root.foreground
    fontFamily: root.fontFamily
    fontSize: Style.font.bodySmall
  }
  component Action: Button {
    foreground: root.foreground
    fontFamily: root.fontFamily
    fontSize: Style.font.bodySmall
    bordered: true
    focusable: true
    activeFocusOnTab: true
    opacity: enabled ? 1 : 0.45
    Keys.onReturnPressed: clicked()
    Keys.onSpacePressed: clicked()
  }
  component Switch: ToggleSwitch {
    foreground: root.foreground
    activeFocusOnTab: true
    hasCursor: activeFocus
    Keys.onReturnPressed: toggled()
    Keys.onSpacePressed: toggled()
  }
  component Field: Column {
    property alias label: caption.text
    property alias text: input.text
    property alias password: input.password
    property alias input: input
    signal accepted()
    spacing: Style.space(4)
    Hint { id: caption }
    TextField {
      id: input
      width: parent.width
      foreground: root.foreground
      font.family: root.fontFamily
      maximumLength: 254
      onAccepted: parent.accepted()
    }
  }

  Flickable {
    anchors.fill: parent
    contentHeight: column.implicitHeight
    interactive: contentHeight > height
    clip: true

    Column {
      id: column
      width: parent.width
      spacing: Style.space(12)

      // ---- header: the reading now ----
      Item {
        width: parent.width
        height: figures.implicitHeight

        Column {
          id: figures
          spacing: Style.space(2)
          Row {
            spacing: Style.space(16)
            Label {
              text: root.panel.live ? root.panel.degrees(root.panel.live.temp, 1) + " °" + root.panel.unit : "–"
              font.pixelSize: Style.font.title
              font.bold: true
            }
            Label {
              text: root.panel.live ? root.number(root.panel.live.humidity, 1) + " %" : "–"
              font.pixelSize: Style.font.title
              font.bold: true
            }
          }
          Label {
            color: root.panel.stale && root.panel.live ? root.warn : root.dim
            font.pixelSize: Style.font.bodySmall
            text: !root.panel.live ? root.t("noData")
              : (root.panel.stale ? root.t("stale") : root.t("synced")).arg(root.panel.ago(root.panel.live.ts))
                + " · " + root.t("battery").arg(root.number(root.panel.live.battery, 0))
          }
        }

        Action {
          anchors.right: parent.right
          anchors.top: parent.top
          visible: root.panel.ready
          text: root.panel.syncing ? root.t("syncing") : root.t("sync")
          enabled: !root.panel.syncing
          onClicked: root.panel.sync()
        }
      }

      Column {
        visible: !root.panel.ready
        width: parent.width
        spacing: Style.space(8)
        Hint { text: root.t("setup.text") }
        Action {
          text: root.panel.busy === "setup" ? root.t("setup.busy") : root.t("setup.button")
          enabled: root.panel.busy === ""
          onClicked: root.panel.setup()
        }
      }

      Choice {
        visible: root.panel.ready
        value: root.tab
        options: ["stats", "reports", "alerts", "email"].map(function(k) { return { value: k, label: root.t("tab." + k) } })
        onChanged: function(value) { root.tab = value }
      }

      Loader {
        width: parent.width
        active: root.panel.ready
        visible: active
        sourceComponent: ({ stats: statsPage, reports: reportsPage, alerts: alertsPage, email: emailPage })[root.tab]
      }

      Label {
        width: parent.width
        wrapMode: Text.WordWrap
        visible: text !== ""
        font.pixelSize: Style.font.bodySmall
        color: root.panel.failed || root.panel.message === "" ? root.warn : root.foreground
        text: {
          if (root.panel.message !== "") return root.panel.message
          if (root.panel.syncing || root.panel.busy !== "") return ""
          return root.panel.info.error || root.panel.info.mailError || ""
        }
      }
      Hint {
        visible: root.panel.syncing && !root.panel.info.lastSync
        text: root.t("syncingHint")
      }
    }
  }

  // ---- stats ----
  Component {
    id: statsPage
    Column {
      id: stats
      width: parent ? parent.width : 0
      spacing: Style.space(10)
      readonly property var data_: root.panel.info.views[root.view]

      Choice {
        value: root.view
        options: ["day", "week", "month"].map(function(k) { return { value: k, label: root.t("view." + k) } })
        onChanged: function(value) { root.view = value }
      }

      Repeater {
        model: [{ metric: "temp", at: 1, key: "t" }, { metric: "humidity", at: 4, key: "h" }]
        Column {
          id: measure
          required property var modelData
          readonly property bool isTemp: modelData.metric === "temp"
          readonly property var figures: stats.data_.stats
          readonly property var alert: root.settings.alerts[modelData.metric]
          function show(value) { return isTemp ? root.panel.shown(value) : value }
          width: stats.width
          spacing: Style.space(4)

          Item {
            width: parent.width
            height: name.implicitHeight
            Label { id: name; text: root.t(measure.modelData.metric); font.bold: true }
            Label {
              anchors.right: parent.right
              anchors.baseline: name.baseline
              color: root.dim
              font.pixelSize: Style.font.bodySmall
              text: measure.figures
                ? root.t("stats").arg(root.number(measure.show(measure.figures[measure.modelData.key + "Avg"]), 1))
                    .arg(root.number(measure.show(measure.figures[measure.modelData.key + "Min"]), 1))
                    .arg(root.number(measure.show(measure.figures[measure.modelData.key + "Max"]), 1))
                : root.t("noData")
            }
          }
          ClimateChart {
            width: parent.width
            start: stats.data_.start
            end: stats.data_.end
            bucket: stats.data_.bucket
            rows: stats.data_.rows.map(function(r) {
              var i = measure.modelData.at
              return [r[0], measure.show(r[i]), measure.show(r[i + 1]), measure.show(r[i + 2])]
            })
            safe: measure.alert.on ? [measure.show(measure.alert.low), measure.show(measure.alert.high)] : null
            suffix: measure.isTemp ? "°" : " %"
            lineColor: root.hues[measure.modelData.metric]
            foreground: root.foreground
            fontFamily: root.fontFamily
          }
        }
      }
    }
  }

  // ---- reports ----
  Component {
    id: reportsPage
    Column {
      id: reports
      width: parent ? parent.width : 0
      spacing: Style.space(10)

      Hint { text: root.t("reports.note") }
      Hint { visible: !root.panel.info.emailReady; color: root.warn; text: root.t("needEmail") }

      Repeater {
        model: ["daily", "weekly", "monthly"]
        Item {
          id: reportRow
          required property string modelData
          readonly property bool on: root.settings.reports[modelData]
          width: reports.width
          height: Math.max(words.implicitHeight, toggle.implicitHeight)
          Column {
            id: words
            anchors.verticalCenter: parent.verticalCenter
            Label { text: root.t("reports." + reportRow.modelData) }
            Label { color: root.dim; font.pixelSize: Style.font.bodySmall; text: root.t("reports." + reportRow.modelData + ".hint") }
          }
          Action {
            anchors.right: toggle.left
            anchors.rightMargin: Style.space(10)
            anchors.verticalCenter: parent.verticalCenter
            text: root.t("reports.send")
            enabled: root.panel.info.emailReady === true && root.panel.busy === ""
            onClicked: root.panel.sendReport(reportRow.modelData)
          }
          Switch {
            id: toggle
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            checked: reportRow.on
            onToggled: {
              var change = {}
              change[reportRow.modelData] = !reportRow.on
              root.panel.change({ reports: change })
            }
          }
        }
      }

      Item {
        width: parent.width
        height: hourRow.implicitHeight
        Label { text: root.t("reports.time"); anchors.verticalCenter: parent.verticalCenter }
        Row {
          id: hourRow
          anchors.right: parent.right
          spacing: Style.space(8)
          function step(by) { root.panel.change({ reports: { hour: (root.settings.reports.hour + by + 24) % 24 } }) }
          Action { text: "−"; enabled: root.panel.busy === ""; onClicked: hourRow.step(-1) }
          Label {
            anchors.verticalCenter: parent.verticalCenter
            text: ("0" + root.settings.reports.hour).slice(-2) + ":00"
          }
          Action { text: "+"; enabled: root.panel.busy === ""; onClicked: hourRow.step(1) }
        }
      }
    }
  }

  // ---- alerts ----
  Component {
    id: alertsPage
    Column {
      id: alerts
      width: parent ? parent.width : 0
      spacing: Style.space(12)

      Hint { text: root.t("alerts.note") }
      Hint { visible: !root.panel.info.emailReady; color: root.warn; text: root.t("needEmail") }

      Repeater {
        model: ["humidity", "temp"]
        Column {
          id: rule
          required property string modelData
          readonly property bool isTemp: modelData === "temp"
          readonly property var alert: root.settings.alerts[modelData]
          readonly property string suffix: isTemp ? " °" + root.panel.unit : " %"
          function show(value) { return isTemp ? root.panel.shown(value) : value }
          function change(fields) {
            var alerts = {}
            alerts[modelData] = fields
            root.panel.change({ alerts: alerts })
          }
          width: alerts.width
          spacing: Style.space(4)

          Item {
            width: parent.width
            height: Math.max(ruleName.implicitHeight, ruleSwitch.implicitHeight)
            Label { id: ruleName; anchors.verticalCenter: parent.verticalCenter; text: root.t(rule.modelData); font.bold: true }
            Label {
              anchors.right: ruleSwitch.left
              anchors.rightMargin: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              text: root.t("alerts.safe").arg(root.number(slider.liveLow, 0) + rule.suffix).arg(root.number(slider.liveHigh, 0) + rule.suffix)
            }
            Switch {
              id: ruleSwitch
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              checked: rule.alert.on
              onToggled: rule.change({ on: !rule.alert.on })
            }
          }
          RangeSlider {
            id: slider
            width: parent.width
            opacity: rule.alert.on ? 1 : 0.5
            minimum: rule.isTemp ? rule.show(-20) : 0
            maximum: rule.isTemp ? rule.show(60) : 100
            low: Math.round(rule.show(rule.alert.low))
            high: Math.round(rule.show(rule.alert.high))
            marker: root.panel.live ? rule.show(root.panel.live[rule.modelData]) : NaN
            foreground: root.foreground
            fillColor: root.hues[rule.modelData]
            onEdited: function(low, high) {
              rule.change(rule.isTemp ? { low: root.panel.stored(low), high: root.panel.stored(high) } : { low: low, high: high })
            }
          }
          Item {
            width: parent.width
            height: least.implicitHeight
            Label { id: least; color: root.dim; font.pixelSize: Style.font.caption; text: root.number(slider.minimum, 0) + rule.suffix }
            Label { anchors.right: parent.right; color: root.dim; font.pixelSize: Style.font.caption; text: root.number(slider.maximum, 0) + rule.suffix }
          }
        }
      }

      Item {
        width: parent.width
        height: unitChoice.implicitHeight
        Label { text: root.t("unit"); anchors.verticalCenter: parent.verticalCenter }
        Choice {
          id: unitChoice
          anchors.right: parent.right
          anchors.rightMargin: Style.space(2)  // the row rounds down and would lose its border
          value: root.panel.unit
          options: [{ value: "C", label: "°C" }, { value: "F", label: "°F" }]
          onChanged: function(value) { root.panel.change({ unit: value }) }
        }
      }
    }
  }

  // ---- email ----
  Component {
    id: emailPage
    Column {
      id: email
      width: parent ? parent.width : 0
      spacing: Style.space(10)

      readonly property var servers: ({ gmail: ["smtp.gmail.com", 465], icloud: ["smtp.mail.me.com", 587],
                                        fastmail: ["smtp.fastmail.com", 465] })
      property string provider: "gmail"

      function save() {
        if (root.panel.busy !== "") return
        var server = servers[provider] || [host.text.trim(), parseInt(port.text) || 0]
        root.panel.saveEmail({ host: server[0], port: server[1], user: from.text.trim(), to: to.text.trim(), password: secret.text })
        secret.text = ""
      }

      Component.onCompleted: {
        var saved = root.settings.email
        from.text = saved.user
        to.text = saved.to
        host.text = saved.host
        port.text = String(saved.port)
        if (saved.host === "") return
        provider = Object.keys(servers).filter(function(k) { return servers[k][0] === saved.host })[0] || "custom"
      }

      Label { text: root.t("email.provider") }
      Choice {
        value: email.provider
        options: [{ value: "gmail", label: "Gmail" }, { value: "icloud", label: "iCloud" },
                  { value: "fastmail", label: "Fastmail" }, { value: "custom", label: root.t("email.custom") }]
        onChanged: function(value) { email.provider = value }
      }
      Row {
        visible: email.provider === "custom"
        width: parent.width
        spacing: Style.space(10)
        Field { id: host; width: parent.width - port.width - parent.spacing; label: root.t("email.host") }
        Field { id: port; width: Style.space(80); label: root.t("email.port") }
      }
      Field { id: from; width: parent.width; label: root.t("email.from") }
      Field {
        id: secret
        width: parent.width
        password: true
        label: root.panel.info.emailReady ? root.t("email.passwordSaved") : root.t("email.password")
      }
      Field { id: to; width: parent.width; label: root.t("email.to"); onAccepted: email.save() }
      Hint { text: root.t("email.note") }
      Action {
        text: root.panel.busy === "save-email" ? root.t("email.sending") : root.t("email.save")
        enabled: root.panel.busy === ""
        onClicked: email.save()
      }
    }
  }
}
