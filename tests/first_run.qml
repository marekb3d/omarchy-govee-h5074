import QtQuick
import Quickshell

// Loads the real panel before anything has been set up, then reports whether
// it notices setup. Run by first_run.sh inside Omarchy's shell folder.
ShellRoot {
  id: root
  readonly property bool click: Quickshell.env("SETUP_BY") === "click"

  Loader {
    id: loader
    source: "file://" + Quickshell.env("PLUGIN") + "/Panel.qml"
    onStatusChanged: if (status === Loader.Error) { console.log("RESULT load-error"); Qt.quit() }
  }
  Timer {
    interval: 1500
    running: true
    onTriggered: {
      console.log("BEFORE ready=" + loader.item.ready)
      if (root.click) loader.item.setup()
      else Quickshell.execDetached([Quickshell.env("PLUGIN") + "/bin/govee-climate", "setup"])
    }
  }
  Timer {
    interval: 12000
    running: true
    onTriggered: {
      console.log("RESULT ready=" + loader.item.ready + " busy=[" + loader.item.busy + "]")
      Qt.quit()
    }
  }
}
