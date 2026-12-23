"""Bluetooth access. Everything that needs a radio is in this file."""
import asyncio
import time
from dataclasses import dataclass

from . import protocol as p

SCAN_SECONDS = 45
CONNECT_SECONDS = 30
IDLE_SECONDS = 15  # no data for this long means the transfer has died
KEEPALIVE_EVERY = 75
BATCH = 1440


class SensorError(Exception):
    """A problem worth showing to the user as it is."""


@dataclass(frozen=True)
class Broadcast:
    name: str
    address: str
    rssi: int
    temp: float
    humidity: float
    battery: int
    device: object = None


def _bleak():
    try:
        import bleak
        import cryptography  # noqa: F401
    except ImportError as error:
        raise SensorError(
            f"Missing package {error.name}. Run: omarchy pkg add python-bleak python-cryptography python-pillow"
        ) from error
    return bleak


async def scan(name="", seconds=SCAN_SECONDS):
    """The named sensor's broadcast, or the strongest H5074 when unnamed.

    The H5074 sends its readings only in answer to an active scan, which is
    what BlueZ and Bleak do by default.
    """
    bleak = _bleak()
    found, named = {}, asyncio.Event()

    def heard(device, advert):
        label = advert.local_name or device.name or ""
        data = advert.manufacturer_data.get(p.COMPANY_ID)
        reading = p.decode_broadcast(data) if data else None
        if not reading or not p.NAME.fullmatch(label):
            return
        found[label] = Broadcast(label, device.address, advert.rssi, *reading, device)
        if label == name:
            named.set()

    try:
        async with bleak.BleakScanner(heard):
            if name:
                try:
                    await asyncio.wait_for(named.wait(), seconds)
                except asyncio.TimeoutError:
                    pass
            else:
                # Long enough for every sensor in the room to be heard.
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    await asyncio.sleep(10)
                    if found:
                        break
    except (bleak.exc.BleakError, OSError) as error:
        raise SensorError(f"Bluetooth is not available: {error}") from error
    if name:
        if name not in found:
            raise SensorError(f"{name} was not heard. Is it in range and is its battery good?")
        return found[name]
    if not found:
        raise SensorError("No Govee H5074 was heard. Move it closer to this computer.")
    return max(found.values(), key=lambda b: b.rssi)


async def download(broadcast, minutes_back, on_batch):
    """Read stored minutes, oldest first. `on_batch` gets [(unix time, temp, humidity)].

    Batches are handed over as they arrive, so a transfer cut short keeps what
    it got and the next sync resumes from there.
    """
    bleak = _bleak()
    try:
        async with bleak.BleakClient(broadcast.device, timeout=CONNECT_SECONDS) as client:
            cipher = await _handshake(client)
            return await _transfer(client, cipher, minutes_back, on_batch)
    except asyncio.TimeoutError as error:
        raise SensorError("The sensor stopped answering. Is the Govee phone app connected to it?") from error
    except (bleak.exc.BleakError, p.ProtocolError, OSError, EOFError) as error:
        raise SensorError(f"Could not read the sensor's history: {error}") from error


async def _handshake(client):
    if client.services.get_service(p.UUID_AUTH_SERVICE) is None:
        return p.PlainCipher()
    shared, replies = p.PacketCipher(p.PRE_SHARED_KEY), asyncio.Queue()
    await client.start_notify(p.UUID_AUTH_NOTIFY, lambda _, data: replies.put_nowait(bytes(data)))

    async def ask(step):
        packet = shared.encrypt(p.build_packet(0xE7, step))
        await client.write_gatt_char(p.UUID_AUTH_WRITE, packet)
        return shared.decrypt(await asyncio.wait_for(replies.get(), IDLE_SECONDS))

    key = p.session_key(await ask(0x01))
    await ask(0x02)
    return p.PacketCipher(key)


async def _transfer(client, cipher, minutes_back, on_batch):
    packets = asyncio.Queue()

    def control(_, data):
        if cipher.decrypt(data)[:2] == b"\xee\x01":
            packets.put_nowait(None)

    await client.start_notify(p.UUID_CONTROL, control)
    await client.start_notify(p.UUID_DATA, lambda _, data: packets.put_nowait(bytes(data)))
    # Offsets in the reply count back from the minute of the request.
    now = int(time.time()) // 60 * 60
    await client.write_gatt_char(p.UUID_CONTROL, cipher.encrypt(p.history_request(minutes_back)))

    batch, total, count = [], 0, 0
    try:
        while True:
            packet = await asyncio.wait_for(packets.get(), IDLE_SECONDS)
            if packet is None:
                break
            packet = cipher.decrypt(packet)
            batch += [(now - 60 * ago, temp, hum) for ago, temp, hum in p.decode_history(packet)]
            count += 1
            if count % KEEPALIVE_EVERY == 0:
                await client.write_gatt_char(p.UUID_CONTROL, cipher.encrypt(p.build_packet(0xAA, 0x01)))
            if len(batch) >= BATCH:
                on_batch(batch)
                total, batch = total + len(batch), []
            if p.is_last_packet(packet):
                break
    finally:
        if batch:
            on_batch(batch)
            total += len(batch)
    return total
