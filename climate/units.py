"""Celsius is stored everywhere; the user's unit exists only on display."""


def convert(celsius, unit):
    return celsius * 9 / 5 + 32 if unit == "F" else celsius


def temp_text(celsius, unit):
    return f"{convert(celsius, unit):.1f} °{unit}"


def humidity_text(value):
    return f"{value:.1f} %"


def metric_text(metric, value, unit):
    return temp_text(value, unit) if metric == "temp" else humidity_text(value)
