"""The camera's own settings, such as how bright its pictures are.

With a lamp or window behind the user, a hand is black in the picture, and no hand tracker can see its fingers. While finger
control is on, the camera is set so that the hand is well lit. Afterwards everything is put back, also if Jarvis was closed suddenly.
"""
from __future__ import annotations

import ctypes
import json
import threading
from ctypes import POINTER, byref, c_long, c_ulong, c_void_p, c_wchar_p

import comtypes
import comtypes.client
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
from comtypes.automation import VARIANT

from .settings import APP_DIR

BEFORE = APP_DIR / "camera before.json"  # What the settings were. Only there while they are changed.
SLOW_IN_THE_DARK = 19  # Windows calls it "auto exposure priority".


class IMoniker(IUnknown):
    _iid_ = GUID("{0000000F-0000-0000-C000-000000000046}")
    _methods_ = [COMMETHOD([], HRESULT, n) for n in ("GetClassID", "IsDirty", "Load", "Save", "GetSizeMax")] + [
        COMMETHOD([], HRESULT, "BindToObject", (["in"], c_void_p, "a"), (["in"], c_void_p, "b"), (["in"], POINTER(GUID), "iid"), (["in"], POINTER(c_void_p), "out")),
        COMMETHOD([], HRESULT, "BindToStorage", (["in"], c_void_p, "a"), (["in"], c_void_p, "b"), (["in"], POINTER(GUID), "iid"), (["in"], POINTER(c_void_p), "out"))]


class IEnumMoniker(IUnknown):
    _iid_ = GUID("{00000102-0000-0000-C000-000000000046}")
    _methods_ = [COMMETHOD([], HRESULT, "Next", (["in"], c_ulong, "n"), (["in"], POINTER(POINTER(IMoniker)), "out"), (["in"], POINTER(c_ulong), "got"))]


class ICreateDevEnum(IUnknown):
    _iid_ = GUID("{29840822-5B84-11D0-BD3B-00A0C911CE86}")
    _methods_ = [COMMETHOD([], HRESULT, "CreateClassEnumerator", (["in"], POINTER(GUID), "kind"), (["in"], POINTER(POINTER(IEnumMoniker)), "out"), (["in"], c_ulong, "flags"))]


class IPropertyBag(IUnknown):
    _iid_ = GUID("{55272A00-42CB-11CE-8135-00AA004BB851}")
    _methods_ = [COMMETHOD([], HRESULT, "Read", (["in"], c_wchar_p, "name"), (["in"], POINTER(VARIANT), "value"), (["in"], c_void_p, "log"))]


class IAMCameraControl(IUnknown):
    _iid_ = GUID("{C6E13370-30AC-11D0-A18C-00A0C9118956}")
    _methods_ = [COMMETHOD([], HRESULT, "GetRange", (["in"], c_long, "p"), *[(["in"], POINTER(c_long), n) for n in ("low", "high", "step", "normal", "ways")]),
                 COMMETHOD([], HRESULT, "Set", (["in"], c_long, "p"), (["in"], c_long, "value"), (["in"], c_long, "way")),
                 COMMETHOD([], HRESULT, "Get", (["in"], c_long, "p"), (["in"], POINTER(c_long), "value"), (["in"], POINTER(c_long), "way"))]


class IAMVideoProcAmp(IUnknown):
    _iid_ = GUID("{C6E13360-30AC-11D0-A18C-00A0C9118956}")
    _methods_ = IAMCameraControl._methods_


# Which of the two interfaces a setting belongs to, and its number there.
SETTINGS = {"brightness": (IAMVideoProcAmp, 0), "contrast": (IAMVideoProcAmp, 1), "gamma": (IAMVideoProcAmp, 5), "backlight": (IAMVideoProcAmp, 8),
            "gain": (IAMVideoProcAmp, 9), "exposure": (IAMCameraControl, 4), "slow in the dark": (IAMCameraControl, SLOW_IN_THE_DARK)}
AUTO, MANUAL = 1, 2


class Controls:
    """The settings of one camera. Missing ones are left out, so every camera works, only not equally well."""

    def __init__(self, name: str):
        self.name, self.ranges, self._own = name, {}, threading.local()
        for setting, (kind, number) in SETTINGS.items() if self.there else ():
            low, high, step, normal, ways = (c_long() for _ in range(5))
            try:
                self._part(kind).GetRange(number, *map(byref, (low, high, step, normal, ways)))
                if high.value > low.value and self.get(setting):
                    self.ranges[setting] = low.value, high.value
            except (comtypes.COMError, OSError):
                pass

    @property
    def there(self) -> bool:
        """Is the camera connected? Windows wants every thread to look it up for itself."""
        if not hasattr(self._own, "camera"):
            comtypes.CoInitialize()
            self._own.camera = _control(self.name)
        return self._own.camera is not None

    def _part(self, kind):
        if not self.there:
            raise OSError("the camera is not connected")
        return self._own.camera.QueryInterface(kind)

    def get(self, setting: str) -> tuple[int, int] | None:
        """The value now, and whether the camera chooses it itself (AUTO) or not (MANUAL)."""
        kind, number = SETTINGS[setting]
        value, way = c_long(), c_long()
        try:
            self._part(kind).Get(number, byref(value), byref(way))
            return value.value, way.value
        except (comtypes.COMError, OSError):
            return None

    def set(self, setting: str, value: int, way: int = MANUAL) -> bool:
        kind, number = SETTINGS[setting]
        if setting in self.ranges:
            low, high = self.ranges[setting]
            value = min(high, max(low, round(value)))
        try:
            self._part(kind).Set(number, value, way)
            return True
        except (comtypes.COMError, OSError):
            return False

    def remember(self) -> None:
        """Note how everything is now, before changing it."""
        put_back(self.name)  # In case the last time ended suddenly.
        now = {setting: found for setting in SETTINGS if (found := self.get(setting))}
        BEFORE.write_text(json.dumps({"camera": self.name, "settings": now}), encoding="utf-8")

    def restore(self) -> None:
        put_back(self.name, self)


def put_back(name: str | None = None, controls: Controls | None = None) -> bool:
    """Give the camera the settings it had before finger control, if they are still changed."""
    try:
        before = json.loads(BEFORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if name and before["camera"] != name:
        return False
    controls = controls or Controls(before["camera"])
    if not controls.there:
        return False  # Not connected now. Next time.
    done = []
    for setting, (value, way) in before["settings"].items():
        if way == AUTO:  # The camera goes on from this value by itself.
            controls.set(setting, value, MANUAL)
        done.append(controls.set(setting, value, way or MANUAL))
    BEFORE.unlink(missing_ok=True)
    return all(done)


def _control(name: str):
    maker = comtypes.client.CreateObject(GUID("{62BE5D10-60EB-11D0-BD3B-00A0C911CE86}"), interface=ICreateDevEnum)
    found = POINTER(IEnumMoniker)()
    maker.CreateClassEnumerator(byref(GUID("{860BB310-5D01-11D0-BD3B-00A0C911CE86}")), byref(found), 0)
    while found:
        moniker, got = POINTER(IMoniker)(), c_ulong()
        found.Next(1, byref(moniker), byref(got))
        if not got.value:
            return None
        bag, called = c_void_p(), VARIANT()
        moniker.BindToStorage(None, None, byref(IPropertyBag._iid_), byref(bag))
        ctypes.cast(bag, POINTER(IPropertyBag)).Read("FriendlyName", byref(called), None)
        if called.value == name:
            camera = c_void_p()
            moniker.BindToObject(None, None, byref(GUID("{56A86895-0AD4-11CE-B03A-0020AF0BA770}")), byref(camera))
            return ctypes.cast(camera, POINTER(IUnknown)).QueryInterface(IAMCameraControl)
    return None


class Light:
    """Makes the hand bright enough to see its fingers, also with the light behind it, by changing the camera's settings step by step.

    Measured on a real hand in front of a bright wall: as the camera is normally, the hand was black and seen in a third of the
    pictures. At the fifth step it was seen in nearly all of them.
    """
    STEPS = ({"backlight": 0, "gamma": 100, "gain": 0}, {"backlight": 1, "gamma": 100, "gain": 0}, {"backlight": 1, "gamma": 170, "gain": 3},
             {"backlight": 1, "gamma": 230, "gain": 5}, {"backlight": 1, "gamma": 300, "gain": 8}, {"backlight": 1, "gamma": 400, "gain": 8})
    WAIT = 0.4  # Seconds until a change shows in the pictures.
    usual = 2  # The step that was right the last time.

    def __init__(self, controls: Controls):
        self._controls, self.step, self._changed = controls, None, 0.0
        self._use(Light.usual, 0.0)

    def _use(self, step: int, now: float) -> None:
        for setting, value in self.STEPS[step].items():
            if setting in self._controls.ranges and (self.step is None or self.STEPS[self.step][setting] != value):
                self._controls.set(setting, value)
        self.step, self._changed = step, now
        Light.usual = step

    def look(self, picture, points, now: float) -> None:
        """Called with every picture, and the points of the hand if it was found."""
        if now - self._changed < self.WAIT:
            return
        dark, bright = 10, 115
        if points is not None:
            x, y = points[[0, 5, 9, 13, 17], :2].mean(0).astype(int)
            part = picture[max(0, y - 30):y + 30:3, max(0, x - 30):x + 30:3]
            if not part.size:
                return
            level, dark = float(part.mean()), 14
        else:
            small = picture[::12, ::12].mean(2)
            level = float(sorted(small.ravel())[small.size // 4])  # Someone in front of the light is the darkest quarter of the picture.
            if (small > 250).mean() > 0.3:
                level = 255.0
        if level < dark and self.step < len(self.STEPS) - 1:
            self._use(self.step + 1, now)
        elif level > bright and self.step > 0:
            self._use(self.step - 1, now)
