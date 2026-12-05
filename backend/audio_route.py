"""CoreAudio output routing for a single recording. No dependencies."""
from __future__ import annotations

import ctypes as C
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import os
import sys
import tempfile
import warnings


class AudioRoutingError(RuntimeError):
    """The output device could not be located, changed or restored."""


@dataclass(frozen=True)
class Device:
    id: int
    uid: str
    name: str


def _fourcc(s):
    return int.from_bytes(s.encode("ascii"), "big")


class _Address(C.Structure):
    _fields_ = [(name, C.c_uint32) for name in ("selector", "scope", "element")]


def _address(selector):
    return C.byref(_Address(_fourcc(selector), _fourcc("glob"), 0))


class CoreAudio:
    SYSTEM = 1

    def __init__(self):
        if sys.platform != "darwin":
            raise AudioRoutingError("Automatic audio routing requires macOS.")
        try:
            self._audio = C.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
            self._cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        except OSError as exc:
            raise AudioRoutingError("Could not load the macOS audio frameworks.") from exc
        uint = C.c_uint32
        common = [uint, C.POINTER(_Address), uint, C.c_void_p]
        for local, suffix, extra in [
            ("_size", "GetPropertyDataSize", [C.POINTER(uint)]),
            ("_get", "GetPropertyData", [C.POINTER(uint), C.c_void_p]),
            ("_set", "SetPropertyData", [uint, C.c_void_p]),
        ]:
            function = getattr(self._audio, "AudioObject" + suffix)
            function.argtypes = common + extra
            function.restype = C.c_int32
            setattr(self, local, function)
        for name, args, result in [
            ("CFStringGetLength", [C.c_void_p], C.c_long),
            ("CFStringGetMaximumSizeForEncoding", [C.c_long, uint], C.c_long),
            ("CFStringGetCString", [C.c_void_p, C.c_char_p, C.c_long, uint], C.c_ubyte),
            ("CFRelease", [C.c_void_p], None),
        ]:
            function = getattr(self._cf, name)
            function.argtypes, function.restype = args, result

    @staticmethod
    def _check(status, operation):
        if status:
            raise AudioRoutingError(f"{operation} failed (Core Audio status {status}).")

    def _read(self, object_id, selector, value):
        size = C.c_uint32(C.sizeof(value))
        self._check(
            self._get(object_id, _address(selector), 0, None, C.byref(size), C.byref(value)),
            f"Reading audio property {selector.strip()}",
        )
        return value.value

    def _string(self, object_id, selector):
        ref = self._read(object_id, selector, C.c_void_p())
        if not ref:
            raise AudioRoutingError("Core Audio returned a missing device name or identifier.")
        try:
            utf8 = 0x08000100
            length = self._cf.CFStringGetLength(ref)
            size = self._cf.CFStringGetMaximumSizeForEncoding(length, utf8)
            if size < 0:
                raise AudioRoutingError("Could not decode a Core Audio device identifier.")
            buffer = C.create_string_buffer(size + 1)
            if not self._cf.CFStringGetCString(ref, buffer, len(buffer), utf8):
                raise AudioRoutingError("Could not decode a Core Audio device identifier.")
            return buffer.value.decode("utf-8")
        finally:
            self._cf.CFRelease(ref)

    def _describe(self, object_id):
        return Device(object_id, self._string(object_id, "uid "), self._string(object_id, "lnam"))

    def devices(self):
        for _ in range(3):  # Devices may connect between the size query and the read.
            size = C.c_uint32()
            self._check(self._size(self.SYSTEM, _address("dev#"), 0, None, C.byref(size)),
                        "Finding audio devices")
            if not size.value:
                return []
            value = (C.c_uint32 * (size.value // C.sizeof(C.c_uint32)))()
            status = self._get(self.SYSTEM, _address("dev#"), 0, None, C.byref(size), C.byref(value))
            if not status:
                found = []
                for identifier in value[:size.value // C.sizeof(C.c_uint32)]:
                    try:
                        found.append(self._describe(identifier))
                    except AudioRoutingError:
                        continue  # Disconnected while enumerating.
                return found
        self._check(status, "Finding audio devices")

    def default_output(self):
        object_id = self._read(self.SYSTEM, "dOut", C.c_uint32())
        if not object_id:
            raise AudioRoutingError("No current default audio output. Select one in System Settings.")
        return self._describe(object_id)

    def set_default_output(self, device):
        if self._string(device.id, "uid ") != device.uid:
            raise AudioRoutingError("The audio output changed while selecting devices. Try again.")
        value = C.c_uint32(device.id)
        self._check(
            self._set(self.SYSTEM, _address("dOut"), 0, None, C.sizeof(value), C.byref(value)),
            "Changing the default audio output",
        )


@contextmanager
def _route_lock():
    """Don't let different LectureRelay processes claim the same output."""
    import fcntl

    path = os.path.join(tempfile.gettempdir(), f"lecture-relay-audio-{os.getuid()}.lock")
    try:
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        raise AudioRoutingError("Could not open the audio routing lock.") from exc
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise AudioRoutingError("Another LectureRelay recording is using audio routing.") from exc
        yield
    finally:
        os.close(fd)


def _blackhole(devices):
    known = [d for d in devices if d.uid == "BlackHole2ch_UID"]
    if len(known) == 1:
        return known[0]
    matches = [d for d in devices if d.name.casefold() == "blackhole 2ch"]
    if len(matches) == 1:
        return matches[0]
    if known or matches:
        raise AudioRoutingError("More than one BlackHole 2ch device was found.")
    raise AudioRoutingError("BlackHole 2ch is not installed. Install it before recording.")


def _restore(backend, original, target):
    if backend.default_output().uid != target.uid:
        return  # Respect a user change or automatic reroute after a disconnect.
    previous = next((d for d in backend.devices() if d.uid == original.uid), None)
    if previous is None:
        raise AudioRoutingError(
            "The previous audio output disconnected while recording. "
            "Select another output in System Settings > Sound."
        )
    # Re-check after enumeration rather than overwriting a recent manual change.
    if backend.default_output().uid != target.uid:
        return
    backend.set_default_output(previous)
    if backend.default_output().uid == target.uid:
        raise AudioRoutingError(
            "The previous audio output could not be restored. "
            "Select it in System Settings > Sound."
        )


@contextmanager
def automatic_output(backend=None):
    """Route media to BlackHole for capture, then restore the previous output.

    Does not change the default input or alert-sound output. If BlackHole is
    already selected it is treated as a deliberate choice; no device is guessed.
    Use with a graceful stop path. SIGKILL and power loss cannot run cleanup.
    """
    live = backend is None
    if live:
        backend = CoreAudio()
    with _route_lock() if live else nullcontext():
        target = _blackhole(backend.devices())
        original = backend.default_output()
        if original.uid == target.uid:
            yield target
            return
        failure = None
        try:
            backend.set_default_output(target)
            if backend.default_output().uid != target.uid:
                raise AudioRoutingError("macOS did not switch its output to BlackHole 2ch.")
            yield target
        except BaseException as exc:
            failure = exc
            raise
        finally:
            try:
                _restore(backend, original, target)
            except AudioRoutingError as exc:
                if failure is None:
                    raise
                if hasattr(failure, "add_note"):
                    failure.add_note(str(exc))
                else:
                    warnings.warn(str(exc), RuntimeWarning, stacklevel=2)
