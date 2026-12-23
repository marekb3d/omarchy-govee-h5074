"""Govee H5074 wire format: broadcasts, history packets and packet encryption.

Protocol documented by https://github.com/wcbonner/GoveeBTTempLogger (MIT).
Pure functions only, so all of it is testable without a sensor.
"""
import re
import struct
from functools import reduce

COMPANY_ID = 0xEC88
# Broadcast by anyone in range and shown on screen, so matched whole.
NAME = re.compile(r"Govee_H5074_[0-9A-F]{4}")
PACKET_SIZE = 20
MISSING = 0xFFFFFF
MAX_HISTORY_MINUTES = 28800  # the sensor keeps 20 days

# A fixed key shared by every sensor of this family, not a secret of the user.
PRE_SHARED_KEY = b"MakingLifeSmarte"

_GOVEE = "494e5445-4c4c-495f-524f-434b535f{}"
_AUTH = "00010203-0405-0607-0809-0a0b0c0d{}"
UUID_CONTROL = _GOVEE.format("2012")
UUID_DATA = _GOVEE.format("2013")
UUID_AUTH_SERVICE = _AUTH.format("1910")
UUID_AUTH_NOTIFY = _AUTH.format("2b10")
UUID_AUTH_WRITE = _AUTH.format("2b11")


class ProtocolError(Exception):
    """The sensor answered with something this code does not understand."""


def plausible(temp_c, humidity):
    return -40 <= temp_c <= 100 and 0 <= humidity <= 100


def decode_broadcast(data):
    """Manufacturer data -> (temp °C, humidity %, battery %), or None."""
    if len(data) != 7:
        return None
    temp, humidity, battery = struct.unpack_from("<hHB", data, 1)
    temp, humidity = temp / 100, humidity / 100
    if not plausible(temp, humidity) or battery > 100:
        return None
    return temp, humidity, battery


def checksum(packet):
    return reduce(lambda a, b: a ^ b, packet[: PACKET_SIZE - 1])


def build_packet(*data):
    packet = bytearray(PACKET_SIZE)
    packet[: len(data)] = bytes(data)
    packet[-1] = checksum(packet)
    return bytes(packet)


def history_request(minutes_back):
    minutes = max(1, min(MAX_HISTORY_MINUTES, int(minutes_back)))
    return build_packet(0x33, 0x01, minutes >> 8, minutes & 0xFF, 0x00, 0x01)


def decode_history(packet):
    """Data packet -> [(minutes ago, temp °C, humidity %)], unset slots skipped."""
    if len(packet) != PACKET_SIZE:
        raise ProtocolError(f"history packet of {len(packet)} bytes")
    offset = packet[0] << 8 | packet[1]
    readings = []
    for index in range(2, PACKET_SIZE, 3):
        if offset <= 0:
            break
        value = int.from_bytes(packet[index : index + 3], "big")
        if value != MISSING:
            sign = -1 if value & 0x800000 else 1
            value &= 0x7FFFFF
            temp, humidity = sign * (value // 1000) / 10, (value % 1000) / 10
            if plausible(temp, humidity):
                readings.append((offset, temp, humidity))
        offset -= 1
    return readings


def is_last_packet(packet):
    return (packet[0] << 8 | packet[1]) <= 6


def _rc4(key, data):
    state, j = list(range(256)), 0
    for i in range(256):
        j = (j + state[i] + key[i % len(key)]) & 0xFF
        state[i], state[j] = state[j], state[i]
    out, i, j = bytearray(), 0, 0
    for byte in data:
        i = (i + 1) & 0xFF
        j = (j + state[i]) & 0xFF
        state[i], state[j] = state[j], state[i]
        out.append(byte ^ state[(state[i] + state[j]) & 0xFF])
    return bytes(out)


class PacketCipher:
    """AES-128-ECB over the first 16 bytes, RC4 over the last 4."""

    def __init__(self, key):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        self._key = key
        self._cipher = Cipher(algorithms.AES(key), modes.ECB())

    def _run(self, context, packet):
        if len(packet) != PACKET_SIZE:
            raise ProtocolError(f"packet of {len(packet)} bytes")
        return context.update(packet[:16]) + context.finalize() + _rc4(self._key, packet[16:])

    def encrypt(self, packet):
        return self._run(self._cipher.encryptor(), bytes(packet))

    def decrypt(self, packet):
        return self._run(self._cipher.decryptor(), bytes(packet))


class PlainCipher:
    """Older firmware talks in the clear."""

    @staticmethod
    def encrypt(packet):
        return bytes(packet)

    decrypt = encrypt


def session_key(reply):
    """Key from the decrypted answer to the first handshake packet."""
    if reply[:2] != b"\xe7\x01" or checksum(reply) != reply[-1]:
        raise ProtocolError("the sensor rejected the handshake")
    return reply[2:18]
