import QtQuick
import qs.Commons
import qs.Commons as Commons

// Two handles over one track; the filled part between them is the safe range.
// Emits `edited` once, when a handle is let go.
Item {
  id: root

  property real minimum: 0
  property real maximum: 100
  property real low: 0
  property real high: 100
  property real gap: 1            // the handles never come closer than this
  property real marker: NaN       // the current reading, drawn as a tick
  property color foreground: Commons.Color.foreground
  property color fillColor: Commons.Color.accent

  // What the handles show; follows low/high except during a drag.
  property real liveLow: low
  property real liveHigh: high
  property string held: ""

  signal edited(real low, real high)

  onLowChanged: if (held === "") liveLow = low
  onHighChanged: if (held === "") liveHigh = high

  readonly property real knob: Math.max(16, Style.space(16))
  readonly property bool mirrored: LayoutMirroring.enabled

  implicitHeight: knob + Style.space(10)

  function toX(value) {
    var f = Math.max(0, Math.min(1, (value - minimum) / (maximum - minimum)))
    return track.x + track.width * (mirrored ? 1 - f : f)
  }
  function toValue(x) {
    var f = Math.max(0, Math.min(1, (x - track.x) / Math.max(1, track.width)))
    return Math.round(minimum + (mirrored ? 1 - f : f) * (maximum - minimum))
  }
  function move(which, value) {
    if (which === "low") liveLow = Math.max(minimum, Math.min(value, liveHigh - gap))
    else liveHigh = Math.min(maximum, Math.max(value, liveLow + gap))
  }
  function nearest(x) {
    var toLow = Math.abs(x - toX(liveLow)), toHigh = Math.abs(x - toX(liveHigh))
    return toLow === toHigh ? (toValue(x) < liveLow ? "low" : "high") : toLow < toHigh ? "low" : "high"
  }

  Rectangle {
    id: track
    anchors.verticalCenter: parent.verticalCenter
    x: root.knob / 2
    width: root.width - root.knob
    height: Math.max(4, Style.space(4))
    radius: height / 2
    color: Util.alpha(root.foreground, 0.18)
  }

  Rectangle {
    anchors.verticalCenter: track.verticalCenter
    x: Math.min(root.toX(root.liveLow), root.toX(root.liveHigh))
    width: Math.abs(root.toX(root.liveHigh) - root.toX(root.liveLow))
    height: track.height
    color: root.fillColor
  }

  Rectangle {
    visible: !isNaN(root.marker)
    anchors.verticalCenter: track.verticalCenter
    x: (isNaN(root.marker) ? 0 : root.toX(root.marker)) - width / 2
    width: Math.max(2, Style.space(2))
    height: root.knob
    radius: 1
    color: root.foreground
  }

  Repeater {
    model: ["low", "high"]
    Rectangle {
      required property string modelData
      width: root.knob
      height: root.knob
      radius: root.knob / 2
      anchors.verticalCenter: track.verticalCenter
      x: root.toX(modelData === "low" ? root.liveLow : root.liveHigh) - width / 2
      color: root.foreground
      border.width: Math.max(1, Style.space(2))
      border.color: Commons.Color.popups.background
      scale: root.held === modelData || (keys.activeFocus && keys.which === modelData) ? 1.2 : 1
      Behavior on scale { NumberAnimation { duration: Style.duration(110); easing.type: Easing.OutCubic } }
    }
  }

  MouseArea {
    anchors.fill: parent
    cursorShape: Qt.PointingHandCursor
    preventStealing: true  // the panel scrolls; a drag here is the slider's
    onPressed: function(mouse) {
      root.held = root.nearest(mouse.x)
      root.move(root.held, root.toValue(mouse.x))
    }
    onPositionChanged: function(mouse) { if (root.held !== "") root.move(root.held, root.toValue(mouse.x)) }
    onReleased: {
      root.held = ""
      if (root.liveLow !== root.low || root.liveHigh !== root.high) root.edited(root.liveLow, root.liveHigh)
    }
    onCanceled: {
      root.held = ""
      root.liveLow = root.low
      root.liveHigh = root.high
    }
  }

  // Keyboard: Tab to the slider, Space swaps handles, Left and Right move one.
  Item {
    id: keys
    property string which: "low"
    anchors.fill: parent
    activeFocusOnTab: true
    Keys.onPressed: function(event) {
      var key = Util.readingKey(event)
      if (key === Qt.Key_Space) {
        which = which === "low" ? "high" : "low"
      } else if (key === Qt.Key_Left || key === Qt.Key_Right) {
        root.move(which, (which === "low" ? root.liveLow : root.liveHigh) + (key === Qt.Key_Right ? 1 : -1))
        settle.restart()
      } else {
        return
      }
      event.accepted = true
    }
  }

  Timer {
    id: settle
    interval: 600
    onTriggered: if (root.liveLow !== root.low || root.liveHigh !== root.high) root.edited(root.liveLow, root.liveHigh)
  }
}
