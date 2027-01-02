"""Device picker + package/PID filter state, extracted from MainWindow.

Holds no widgets, so the selection preference, the package filter, and live
PID-tracking can be unit-tested without constructing a MainWindow (or even a
QApplication — a bare QObject needs neither). The window drives its widgets and
the proxy from this controller's state and return values.
"""

from __future__ import annotations

from PySide6.QtCore import QObject

from zlog.core.devices import (
    Device,
    choose_device_index,
    is_ios_source,
    is_serial_streamable,
)
from zlog.core.proc import parse_proc_start


class DeviceController(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.devices: list[Device] = []
        self.preferred_serial: str | None = None  # last-used device, restored on launch
        self.filter_package: str | None = None
        self.filter_pids: set[str] = set()
        # Real (non-local) serials seen streamable as of the *previous* refresh.
        # None until the first refresh, so app startup never treats everything as
        # "newly connected" — that would silently defeat remember-device.md.
        self._known_real_serials: set[str] | None = None
        self._newly_connected: frozenset[str] = frozenset()
        self._adb_devices: list[Device] = []
        self._local_devices: list[Device] = []
        self._iphones: list[Device] = []
        self._known_iphones: set[str] | None = None
        self._iphone_names: dict[str, str] = {}

    # --- device selection --------------------------------------------------
    def set_devices(self, devices) -> None:
        devices = list(devices)
        self._adb_devices = [d for d in devices if not d.is_local]
        self._local_devices = [d for d in devices if d.is_local]
        self._join_devices()
        current = {d.serial for d in self._adb_devices if d.streamable}
        if self._known_real_serials is None:
            self._newly_connected = frozenset()  # first-ever refresh: no baseline yet
        else:
            # Tracks *streamable* serials specifically (not just "seen"), so a
            # device that was unauthorized on the last refresh and just got
            # allowed still counts as newly connected now that it's usable.
            self._newly_connected = frozenset(current - self._known_real_serials)
        self._known_real_serials = current

    @property
    def iphones(self) -> list[Device]:
        return list(self._iphones)

    def set_iphones(self, iphones) -> None:
        self._iphones = list(iphones)
        self._iphone_names.update({d.serial: d.name for d in self._iphones if d.name})
        self._join_devices()
        ready = {d.serial for d in self._iphones if d.streamable}
        known = ready if self._known_iphones is None else self._known_iphones
        self._newly_connected = frozenset(ready - known)
        self._known_iphones = ready

    def _join_devices(self) -> None:
        self.devices = [*self._adb_devices, *self._iphones, *self._local_devices]

    def source_name(self, serial: str) -> str:
        return Device(serial, "device", self._iphone_names.get(serial, "")).source_name

    def choose_index(self) -> int:
        """Which device index the picker should select for the current list."""
        return choose_device_index(
            self.devices, self.preferred_serial, newly_connected=self._newly_connected
        )

    def remember(self, serial: str | None) -> None:
        """Record a real (streamable) selection so it's reselected next time; a
        None selection (the 'No devices' placeholder) must not wipe the memory."""
        if serial is not None:
            self.preferred_serial = serial

    def pick(self, keep: str | None = None) -> int:
        for index, device in enumerate(self.devices):
            if device.streamable and device.serial == keep:
                return index
        chosen = self.choose_index()
        if chosen >= 0:
            self.remember_automatic(self.devices[chosen].serial)
        return chosen

    def serial_at(self, index: int) -> str | None:
        return self.devices[index].serial if 0 <= index < len(self.devices) else None

    @property
    def trust_hint(self) -> str:
        untrusted = any(d.state == "unauthorized" for d in self._iphones)
        return "Tap Trust on the iPhone, then press Refresh." if untrusted else ""

    @property
    def summary(self) -> str:
        if not self.devices:
            return "Connect a device and press Refresh (USB debugging on)."
        real = len(self._adb_devices) + len(self._iphones)
        return f"{real} device(s) found. {self.trust_hint}".strip()

    def remember_automatic(self, serial: str | None) -> None:
        if serial in self._newly_connected or not self.awaits_iphone:
            self.remember(serial)

    def serial_to_save(self, current: str | None) -> str:
        if self.awaits_iphone:
            return self.preferred_serial
        return current or self.preferred_serial or ""

    @property
    def awaits_iphone(self) -> bool:
        return is_ios_source(self.preferred_serial) and not is_serial_streamable(
            self._iphones, self.preferred_serial
        )

    # --- package / PID filter ----------------------------------------------
    @property
    def filtering(self) -> bool:
        return self.filter_package is not None

    def apply_filter(self, package: str, pids) -> None:
        self.filter_package = package
        self.filter_pids = set(pids)

    def clear_filter(self) -> None:
        self.filter_package = None
        self.filter_pids = set()

    def track(self, entries) -> list[str]:
        """Add PIDs of newly-started processes of the filtered package (so the
        filter survives a restart). Returns the newly-added PIDs (sorted), or []
        when there's no filter or nothing new."""
        if self.filter_package is None:
            return []
        added: list[str] = []
        for entry in entries:
            result = parse_proc_start(entry.message)
            if result is None:
                continue
            pid, package = result
            if package == self.filter_package and pid not in self.filter_pids:
                self.filter_pids.add(pid)
                added.append(pid)
        return sorted(added)
