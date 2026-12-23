import unittest

from climate import protocol as p


class Broadcast(unittest.TestCase):
    def test_real_capture(self):
        self.assertEqual(p.decode_broadcast(bytes.fromhex("00490923196402")), (23.77, 64.35, 100))

    def test_below_zero(self):
        self.assertEqual(p.decode_broadcast(bytes.fromhex("000cfe88136402"))[0], -5.0)

    def test_rejects_other_sizes_and_nonsense(self):
        self.assertIsNone(p.decode_broadcast(b"\x00" * 6))
        self.assertIsNone(p.decode_broadcast(bytes.fromhex("00ff7f23196402")))

    def test_names_are_matched_whole(self):
        self.assertTrue(p.NAME.fullmatch("Govee_H5074_461D"))
        self.assertFalse(p.NAME.fullmatch("Govee_H5074_461D<img src=x>"))


class History(unittest.TestCase):
    def test_documented_packet(self):
        rows = p.decode_history(bytes.fromhex("007b033e78034260033e780336a80336a8033e78"))
        self.assertEqual(rows[0], (123, 21.2, 60.0))
        self.assertEqual([r[0] for r in rows], [123, 122, 121, 120, 119, 118])

    def test_negative_and_missing(self):
        packet = bytes.fromhex("0002") + (0x800000 | 55432).to_bytes(3, "big") + b"\xff" * 15
        self.assertEqual(p.decode_history(packet), [(2, -5.5, 43.2)])

    def test_stops_at_the_present(self):
        self.assertEqual(len(p.decode_history(bytes.fromhex("0002") + bytes.fromhex("033e78") * 6)), 2)

    def test_request(self):
        self.assertEqual(p.history_request(180).hex(), "330100b400010000000000000000000000000087")
        self.assertEqual(p.history_request(10**6)[2:4], (28800).to_bytes(2, "big"))


class Encryption(unittest.TestCase):
    def test_round_trip(self):
        cipher = p.PacketCipher(p.PRE_SHARED_KEY)
        packet = p.build_packet(0xE7, 0x01)
        self.assertNotEqual(cipher.encrypt(packet), packet)
        self.assertEqual(cipher.decrypt(cipher.encrypt(packet)), packet)

    def test_rc4_known_vector(self):
        self.assertEqual(p._rc4(b"Key", b"Plaintext").hex(), "bbf316e8d940af0ad3")

    def test_session_key_from_documented_reply(self):
        reply = bytes.fromhex("e701b52d7ce81b9b5206e1e9880407171ee20056")
        self.assertEqual(p.session_key(reply).hex(), "b52d7ce81b9b5206e1e9880407171ee2")
        with self.assertRaises(p.ProtocolError):
            p.session_key(reply[:-1] + b"\x00")
