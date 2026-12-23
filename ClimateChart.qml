import QtQuick
import qs.Commons
import qs.Commons as Commons

// One measure over time: the average as a line, lowest to highest as a wash,
// the safe range as two hairlines. Hover for the figures at a moment.
Item {
  id: root

  property var rows: []           // [[ts, average, lowest, highest]], already in the shown unit
  property real start: 0
  property real end: 1
  property real bucket: 600
  property var safe: null         // [low, high] or null
  property color lineColor: Commons.Color.accent
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family
  property string suffix: ""

  readonly property color dim: Qt.darker(foreground, 1.55)
  readonly property real plotLeft: Style.space(34)
  readonly property real axisHeight: Style.space(18)
  readonly property real plotWidth: Math.max(1, width - plotLeft - Style.space(8))
  readonly property real plotHeight: Math.max(1, height - axisHeight - Style.space(8))
  readonly property real plotTop: Style.space(6)

  readonly property var ticks: {
    if (rows.length === 0) return [0, 1]
    var low = Infinity, high = -Infinity
    for (var i = 0; i < rows.length; i++) {
      low = Math.min(low, rows[i][2])
      high = Math.max(high, rows[i][3])
    }
    var raw = Math.max(high - low, 0.5) / 3
    var power = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10))
    var step = [1, 2, 5, 10].map(function(m) { return m * power }).filter(function(s) { return s >= raw - 1e-9 })[0]
    var out = []
    for (var t = Math.floor(low / step); t <= Math.ceil(high / step); t++) out.push(t * step)
    return out.length > 1 ? out : [out[0], out[0] + step]
  }
  readonly property real floor: ticks[0]
  readonly property real ceiling: ticks[ticks.length - 1]
  readonly property int hovered: {
    if (!mouse.containsMouse || rows.length === 0) return -1
    var best = -1, distance = Infinity
    for (var i = 0; i < rows.length; i++) {
      var d = Math.abs(toX(rows[i][0]) - mouse.mouseX)
      if (d < distance) { distance = d; best = i }
    }
    return distance < Style.space(20) ? best : -1
  }

  function toX(ts) { return plotLeft + (ts - start) / (end - start) * plotWidth }
  function toY(value) { return plotTop + (1 - (value - floor) / (ceiling - floor)) * plotHeight }
  function clock(ts, format) { return new Date(ts * 1000).toLocaleString(Qt.locale(Commons.I18n.formatLocale), format) }
  readonly property string axisFormat: end - start <= 2 * 86400 ? "HH:mm" : end - start <= 8 * 86400 ? "ddd d" : "d MMM"

  implicitHeight: Style.space(118)

  onRowsChanged: canvas.requestPaint()
  onSafeChanged: canvas.requestPaint()
  onLineColorChanged: canvas.requestPaint()
  onForegroundChanged: canvas.requestPaint()

  Repeater {
    model: root.ticks
    Text {
      required property real modelData
      textFormat: Text.PlainText
      text: Commons.I18n.formatNumber(modelData, modelData % 1 === 0 ? 0 : 1)
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      x: root.plotLeft - width - Style.space(6)
      y: root.toY(modelData) - height / 2
    }
  }

  Repeater {
    model: 5
    Text {
      required property int index
      textFormat: Text.PlainText
      text: root.clock(root.start + (root.end - root.start) * index / 4, root.axisFormat)
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      x: Math.max(root.plotLeft, Math.min(root.width - width, root.plotLeft + root.plotWidth * index / 4 - width / 2))
      y: root.height - height
    }
  }

  Canvas {
    id: canvas
    anchors.fill: parent
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
      var c = getContext("2d")
      c.reset()
      function level(value, color) {
        c.strokeStyle = color
        c.lineWidth = 1
        c.beginPath()
        var y = Math.round(root.toY(value)) + 0.5
        c.moveTo(root.plotLeft, y)
        c.lineTo(root.plotLeft + root.plotWidth, y)
        c.stroke()
      }
      for (var t = 0; t < root.ticks.length; t++) level(root.ticks[t], Util.alpha(root.foreground, 0.1))
      for (var s = 0; root.safe && s < 2; s++)
        if (root.safe[s] >= root.floor && root.safe[s] <= root.ceiling) level(root.safe[s], Util.alpha(root.foreground, 0.55))

      // A gap in the readings is a gap in the line.
      var runs = []
      for (var i = 0; i < root.rows.length; i++) {
        if (i === 0 || root.rows[i][0] - root.rows[i - 1][0] > root.bucket * 2.5) runs.push([])
        runs[runs.length - 1].push(root.rows[i])
      }
      for (var r = 0; r < runs.length; r++) {
        var run = runs[r]
        c.beginPath()
        for (var a = 0; a < run.length; a++) c.lineTo(root.toX(run[a][0]), root.toY(run[a][3]))
        for (var b = run.length - 1; b >= 0; b--) c.lineTo(root.toX(run[b][0]), root.toY(run[b][2]))
        c.closePath()
        c.fillStyle = Util.alpha(root.lineColor, 0.2)
        c.fill()
        c.beginPath()
        for (var p = 0; p < run.length; p++) c.lineTo(root.toX(run[p][0]), root.toY(run[p][1]))
        c.strokeStyle = root.lineColor
        c.lineWidth = 2
        c.lineJoin = "round"
        c.lineCap = "round"
        c.stroke()
      }
    }
  }

  Rectangle {
    visible: root.hovered >= 0
    x: root.hovered >= 0 ? root.toX(root.rows[root.hovered][0]) : 0
    y: root.plotTop
    width: 1
    height: root.plotHeight
    color: Util.alpha(root.foreground, 0.4)
  }

  Rectangle {
    visible: root.hovered >= 0
    readonly property var row: root.hovered >= 0 ? root.rows[root.hovered] : [0, 0, 0, 0]
    x: root.toX(row[0]) - width / 2
    y: root.toY(row[1]) - height / 2
    width: Style.space(8)
    height: width
    radius: width / 2
    color: root.lineColor
    border.width: 1
    border.color: Commons.Color.popups.background
  }

  Rectangle {
    visible: root.hovered >= 0
    readonly property var row: root.hovered >= 0 ? root.rows[root.hovered] : [0, 0, 0, 0]
    readonly property real at: root.toX(row[0])
    width: tip.implicitWidth + Style.space(12)
    height: tip.implicitHeight + Style.space(8)
    x: at + width + Style.space(10) > root.width ? at - width - Style.space(8) : at + Style.space(8)
    y: root.plotTop
    color: Commons.Color.tooltip.background
    border.width: 1
    border.color: Commons.Color.tooltip.border
    radius: Style.cornerRadius
    Text {
      id: tip
      anchors.centerIn: parent
      textFormat: Text.PlainText
      color: Commons.Color.tooltip.text
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      text: root.clock(parent.row[0], "ddd d MMM HH:mm") + "\n" + Commons.I18n.formatNumber(parent.row[1], 1) + root.suffix
        + "  (" + Commons.I18n.formatNumber(parent.row[2], 1) + "–" + Commons.I18n.formatNumber(parent.row[3], 1) + ")"
    }
  }

  MouseArea {
    id: mouse
    anchors.fill: parent
    hoverEnabled: true
    acceptedButtons: Qt.NoButton
  }
}
