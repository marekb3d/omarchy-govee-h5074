import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Ui

// The latest temperature and humidity; click for the panel.
BarWidget {
  id: root
  moduleName: "marekb3d.govee-climate"

  readonly property var panel: panelLoader.item
  readonly property bool opened: panel ? panel.opened === true : false
  readonly property bool popoutSwitchClosing: panel ? panel.popoutSwitchClosing === true : false

  // The bar finds and drives a widget's panel through these.
  function open() { if (panel) panel.open() }
  function close() { if (panel) panel.close() }
  function toggle() { if (panel) panel.toggle() }
  function closeForPopoutSwitch() { if (panel) panel.closeForPopoutSwitch() }

  function injectPanel() {
    if (!panel) return
    panel.bar = root.bar
    panel.anchorItem = button
    panel.hostWidget = root
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  onBarChanged: injectPanel()

  Loader {
    id: panelLoader
    source: Qt.resolvedUrl("Panel.qml")
    visible: false
    onLoaded: root.injectPanel()
  }

  IpcHandler {
    target: "marekb3d.govee-climate"
    function open(): void { root.open() }
    function close(): void { root.close() }
    function toggle(): void { root.toggle() }
    function sync(): void { if (root.panel) root.panel.sync() }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    // A side bar has room for the icon only; the tooltip has the figures.
    text: root.panel && root.panel.barText !== "" && !root.vertical ? "󰔏 " + root.panel.barText : "󰔏"
    tooltipText: root.panel ? root.panel.barTooltip : ""
    active: root.panel ? root.panel.outOfRange : false
    dimmed: root.panel ? root.panel.stale : true
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.MiddleButton) { if (root.panel) root.panel.sync() }
      else root.toggle()
    }
  }
}
