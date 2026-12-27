"""Working in one window while the user does something else: the mouse never moves, and the window needn't be in front.

Things are pressed through the window's own accessibility interface, the one that screen readers use. What a window doesn't offer
there can't be done in the background, and then he says so instead of taking the mouse.
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes as w

from . import controls, winapi
from .actions import ActionError

INVOKE, SELECT, TOGGLE, EXPAND, DEFAULT, VALUE, SCROLL = 10000, 10010, 10015, 10005, 10018, 10002, 10004
_KEYS = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "backspace": 0x08, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "page_down": 0x22, "page_up": 0x21, "home": 0x24, "end": 0x23, "delete": 0x2E}
_gdi = ctypes.WinDLL("gdi32")
_user = ctypes.WinDLL("user32")
for call, back, takes in ((_user.GetWindowDC, w.HDC, [w.HWND]), (_user.ReleaseDC, ctypes.c_int, [w.HWND, w.HDC]), (_user.PrintWindow, w.BOOL, [w.HWND, w.HDC, w.UINT]), (_gdi.CreateCompatibleDC, w.HDC, [w.HDC]),
                          (_gdi.CreateCompatibleBitmap, w.HBITMAP, [w.HDC, ctypes.c_int, ctypes.c_int]), (_gdi.SelectObject, w.HGDIOBJ, [w.HDC, w.HGDIOBJ]), (_gdi.DeleteObject, w.BOOL, [w.HGDIOBJ]),
                          (_gdi.DeleteDC, w.BOOL, [w.HDC]), (_gdi.GetBitmapBits, w.LONG, [w.HBITMAP, w.LONG, ctypes.c_void_p]), (_user.PostMessageW, w.BOOL, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]),
                          (_user.FindWindowExW, w.HWND, [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR])):
    call.restype, call.argtypes = back, takes


def picture(hwnd: int):
    """A picture of one window, also if others lie over it. None if it is minimized or gives none."""
    from PIL import Image

    from .screen import PASSWORD_APPS, WIDTH, Picture, _packed
    window = next((one for one in winapi.list_windows() if one.hwnd == hwnd), None)
    if window is None or window.process in PASSWORD_APPS or winapi.user32.IsIconic(hwnd):
        return None
    place = w.RECT()
    _user.GetWindowRect(w.HWND(hwnd), ctypes.byref(place))
    wide, high = place.right - place.left, place.bottom - place.top
    whole = _user.GetWindowDC(hwnd)
    memory = _gdi.CreateCompatibleDC(whole)
    bitmap = _gdi.CreateCompatibleBitmap(whole, wide, high)
    try:
        _gdi.SelectObject(memory, bitmap)
        if not _user.PrintWindow(hwnd, memory, 2):
            return None
        data = ctypes.create_string_buffer(wide * high * 4)
        _gdi.GetBitmapBits(bitmap, len(data), data)
    finally:
        _gdi.DeleteObject(bitmap)
        _gdi.DeleteDC(memory)
        _user.ReleaseDC(hwnd, whole)
    full = Image.frombuffer("RGB", (wide, high), data, "raw", "BGRX", 0, 1)
    small = full if wide <= WIDTH else full.resize((WIDTH, round(high * WIDTH / wide)), Image.BILINEAR, reducing_gap=2.0)
    return Picture(_packed(small), (place.left, place.top, place.right, place.bottom), full)


def _pattern(element, number: int, name: str):
    module, _ = controls._api()
    try:
        offered = element.GetCurrentPattern(number)
        return offered.QueryInterface(getattr(module, name)) if offered else None
    except (OSError, ValueError):
        return None


def _at(hwnd: int, position: tuple[int, int]) -> list:
    """Everything in a window that lies at this place, the smallest first."""
    _, client = controls._api()
    cache = client.CreateCacheRequest()
    for item in (controls.NAME, controls.KIND, controls.BOX, controls.OFFSCREEN, controls.ENABLED):
        cache.AddProperty(item)
    found = client.ElementFromHandle(hwnd).FindAllBuildCache(controls.DESCENDANTS, client.CreateTrueCondition(), cache)
    x, y = position
    inside = []
    for element in (found.GetElement(number) for number in range(found.Length)):
        box = element.CachedBoundingRectangle
        if box.left <= x < box.right and box.top <= y < box.bottom and not element.CachedIsOffscreen and element.CachedIsEnabled:
            inside.append(((box.right - box.left) * (box.bottom - box.top), len(inside), element))
    return [element for *_, element in sorted(inside, key=lambda one: (one[0], -one[1]))]


def press(hwnd: int, position: tuple[int, int]) -> None:
    """Do what a click at this place would do."""
    for element in _at(hwnd, position)[:8]:
        if element.CachedControlType == controls.EDIT:
            return  # Clicking a box only puts the cursor into it. Filling it needs no cursor.
        if controls.quick_press(element):
            return
        for number, name, method in ((INVOKE, "IUIAutomationInvokePattern", "Invoke"), (SELECT, "IUIAutomationSelectionItemPattern", "Select"), (TOGGLE, "IUIAutomationTogglePattern", "Toggle"), (EXPAND, "IUIAutomationExpandCollapsePattern", "Expand")):
            if offered := _pattern(element, number, name):
                try:
                    getattr(offered, method)()
                    return
                except OSError:
                    continue
        offered = _pattern(element, DEFAULT, "IUIAutomationLegacyIAccessiblePattern")
        if offered and (offered.CurrentDefaultAction or "").lower() not in ("", "none", "clickancestor", "click ancestor"):
            offered.DoDefaultAction()
            return
    raise ActionError("that can't be pressed in the background. Try something else, or it needs the mouse")


def fill(hwnd: int, position: tuple[int, int], words: str) -> None:
    for element in _at(hwnd, position)[:6]:
        offered = _pattern(element, VALUE, "IUIAutomationValuePattern")
        if offered and not offered.CurrentIsReadOnly and not element.CurrentIsPassword:
            quick = _pattern(element, DEFAULT, "IUIAutomationLegacyIAccessiblePattern") if element.CurrentFrameworkId == "Chrome" else None
            (quick or offered).SetValue(words)
            for _ in range(12):
                if words.strip()[:40] in (offered.CurrentValue or ""):
                    return
                time.sleep(0.05)
            raise ActionError("the text didn't arrive in that box")
    raise ActionError("that box can't be filled in the background")


def key(hwnd: int, name: str) -> None:
    """Press a key in a window that isn't in front."""
    if name not in _KEYS:
        raise ActionError("that key can't be pressed in the background")
    goal = _user.FindWindowExW(hwnd, None, "Chrome_RenderWidgetHostHWND", None) or hwnd
    _user.PostMessageW(goal, 0x0100, _KEYS[name], 1)
    if name == "enter":
        _user.PostMessageW(goal, 0x0102, 0x0D, 1)
    _user.PostMessageW(goal, 0x0101, _KEYS[name], 0xC0000001)


def scroll(hwnd: int, down: bool) -> None:
    place = w.RECT()
    _user.GetWindowRect(w.HWND(hwnd), ctypes.byref(place))
    for element in _at(hwnd, ((place.left + place.right) // 2, (place.top + place.bottom) // 2)):
        offered = _pattern(element, SCROLL, "IUIAutomationScrollPattern")
        if offered and offered.CurrentVerticallyScrollable:
            offered.Scroll(2, 3 if down else 0)  # Not sideways, and a page down or up.
            return
    raise ActionError("there is nothing to scroll there")


def step(ctx, hwnd: int, kind: str, details: dict) -> str:
    """One step of a longer job, without the mouse."""
    if not winapi.user32.IsWindow(hwnd):
        raise ActionError("the window was closed")
    if kind in ("click", "double"):
        press(hwnd, ctx.seen.position(details["x"], details["y"]))
        return f"Pressed {details['name']}"
    if kind == "fill":
        fill(hwnd, ctx.seen.position(details["x"], details["y"]), details["text"])
        return f"Filled in {details['name']}"
    if kind == "press":
        key(hwnd, details["keys"])
        return f"Pressed {details['keys']}"
    if kind == "scroll":
        scroll(hwnd, details["direction"] == "down")
        return "Scrolled"
    raise ActionError("that isn't possible in the background, only clicking, filling in, keys and scrolling")
