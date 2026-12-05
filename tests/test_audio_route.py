"""Output route lifecycle tests using only synthetic devices."""
import unittest
from audio_route import AudioRoutingError, Device, automatic_output

SPEAKERS = Device(1, "speakers", "Mac Speakers")
HEADPHONES = Device(2, "headphones", "Headphones")
BLACKHOLE = Device(3, "BlackHole2ch_UID", "BlackHole 2ch")


class FakeAudio:
    def __init__(self, selection=SPEAKERS, devices=(SPEAKERS, HEADPHONES, BLACKHOLE)):
        self.selection, self.connected = selection, list(devices)
        self.changes = []
        self.failure = None

    def devices(self):
        return list(self.connected)

    def default_output(self):
        return self.selection

    def set_default_output(self, device):
        self.changes.append(device)
        if self.failure == device:
            raise AudioRoutingError("rejected")
        self.selection = device


class AudioRoutingTests(unittest.TestCase):
    def test_selects_blackhole_only_inside_context(self):
        backend = FakeAudio(selection=HEADPHONES)
        with automatic_output(backend) as recording_device:
            self.assertEqual(BLACKHOLE, recording_device)
            self.assertEqual(BLACKHOLE, backend.selection)
        self.assertEqual([BLACKHOLE, HEADPHONES], backend.changes)

    def test_cancellation_and_error_restore_original(self):
        for failure in (KeyboardInterrupt, RuntimeError):
            with self.subTest(failure=failure):
                backend = FakeAudio()
                with self.assertRaises(failure):
                    with automatic_output(backend):
                        raise failure()
                self.assertEqual(SPEAKERS, backend.selection)

    def test_manual_reroute_is_untouched(self):
        backend = FakeAudio()
        with automatic_output(backend):
            backend.selection = HEADPHONES
        self.assertEqual([BLACKHOLE], backend.changes)
        self.assertEqual(HEADPHONES, backend.selection)

    def test_already_blackhole_is_untouched(self):
        backend = FakeAudio(selection=BLACKHOLE)
        with automatic_output(backend):
            pass
        self.assertEqual([], backend.changes)

    def test_name_fallback_and_missing_driver(self):
        custom = Device(6, "custom", "BlackHole 2ch")
        sixteen = Device(7, "BlackHole16ch_UID", "BlackHole 16ch")
        with automatic_output(FakeAudio(devices=(SPEAKERS, custom, sixteen))) as selected:
            self.assertEqual(custom, selected)
        backend = FakeAudio(devices=(SPEAKERS, sixteen))
        with self.assertRaisesRegex(AudioRoutingError, "not installed"):
            with automatic_output(backend):
                self.fail("can't capture")
        self.assertEqual([], backend.changes)

    def test_disconnected_previous_device_does_not_guess(self):
        backend = FakeAudio()
        with self.assertRaisesRegex(AudioRoutingError, "disconnected"):
            with automatic_output(backend):
                backend.connected.remove(SPEAKERS)
        self.assertEqual([BLACKHOLE], backend.changes)

    def test_reconnected_device_is_matched_by_uid(self):
        backend = FakeAudio()
        new_speakers = Device(19, SPEAKERS.uid, SPEAKERS.name)
        with automatic_output(backend):
            backend.connected.remove(SPEAKERS)
            backend.connected.append(new_speakers)
        self.assertEqual([BLACKHOLE, new_speakers], backend.changes)

    def test_rejected_switch_does_not_change_default(self):
        backend = FakeAudio()
        backend.failure = BLACKHOLE
        with self.assertRaisesRegex(AudioRoutingError, "rejected"):
            with automatic_output(backend):
                self.fail("can't capture")
        self.assertEqual(SPEAKERS, backend.selection)
        self.assertEqual([BLACKHOLE], backend.changes)


if __name__ == "__main__":
    unittest.main()
