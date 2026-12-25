"""Finds and presses buttons, links and boxes in other apps by their visible name.

Uses Windows UI Automation, the same system screen readers use.
"""
from __future__ import annotations

NAME, KIND, BOX, OFFSCREEN, ENABLED = 30005, 30003, 30001, 30022, 30010
ADDRESS = 30045  # For a link, its value is the web address.
EDIT, LINK = 50004, 50005
KINDS = (50000, 50002, 50003, EDIT, LINK, 50007, 50011, 50013, 50019, 50024, 50031)
# button, check box, combo box, text box, link, list item, menu item, radio button, tab, tree item, split button
DESCENDANTS = 4


def _api():
    from comtypes.client import CreateObject, GetModule
    module = GetModule("UIAutomationCore.dll")
    return module, CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=module.IUIAutomation)


def named_controls(hwnd: int) -> list[tuple[str, object]]:
    """(name, element) for everything pressable that is visible in a window."""
    _, client = _api()
    cache = client.CreateCacheRequest()
    for item in (NAME, KIND, BOX, OFFSCREEN, ENABLED):
        cache.AddProperty(item)
    condition = client.CreatePropertyCondition(KIND, KINDS[0])
    for kind in KINDS[1:]:
        condition = client.CreateOrCondition(condition, client.CreatePropertyCondition(KIND, kind))
    found = client.ElementFromHandle(hwnd).FindAllBuildCache(DESCENDANTS, condition, cache)
    elements = [found.GetElement(i) for i in range(found.Length)]
    return [(e.CachedName.strip(), e) for e in elements
            if (e.CachedName or "").strip() and e.CachedIsEnabled and not e.CachedIsOffscreen]


def page_links(hwnd: int) -> list[tuple[str, str, object]]:
    """(text, address, element) for the links visible on a web page, in reading order."""
    _, client = _api()
    cache = client.CreateCacheRequest()
    for item in (NAME, KIND, BOX, OFFSCREEN, ADDRESS):
        cache.AddProperty(item)
    condition = client.CreatePropertyCondition(KIND, LINK)
    found = client.ElementFromHandle(hwnd).FindAllBuildCache(DESCENDANTS, condition, cache)
    links = []
    for element in (found.GetElement(i) for i in range(found.Length)):
        box, text = element.CachedBoundingRectangle, (element.CachedName or "").strip()
        address = element.GetCachedPropertyValue(ADDRESS) or ""
        if text and address and not element.CachedIsOffscreen and box.right > box.left:
            links.append((box.top // 40, box.left, text, address, element))  # 40 pixels counts as one row
    return [link[2:] for link in sorted(links, key=lambda link: link[:2])]


def button_near(position: tuple[int, int], reach: int = 24) -> tuple[int, int] | None:
    """The center of the small button, link or icon at or right next to a point, or None if there isn't one."""
    from ctypes import wintypes
    _, client = _api()
    x, y = position
    for dx, dy in ((0, 0), (reach, 0), (-reach, 0), (0, reach), (0, -reach), (reach, reach), (-reach, -reach), (reach, -reach), (-reach, reach)):
        try:
            element = client.ElementFromPoint(wintypes.tagPOINT(x + dx, y + dy))
            kind, box = element.CurrentControlType, element.CurrentBoundingRectangle
        except (OSError, ValueError):
            continue
        if kind in KINDS and 0 < box.right - box.left <= 420 and 0 < box.bottom - box.top <= 160:
            return (box.left + box.right) // 2, (box.top + box.bottom) // 2
        if (dx, dy) == (0, 0) and kind in KINDS:
            return position  # On something large, such as an email row, so any point in it will do.
    return None


def press(element) -> None:
    """Press a control the way its app offers, or click it with the mouse."""
    module, _ = _api()
    if element.CachedControlType == EDIT:
        element.SetFocus()
        return
    for pattern, interface, method in ((10000, module.IUIAutomationInvokePattern, "Invoke"),
                                       (10010, module.IUIAutomationSelectionItemPattern, "Select"),
                                       (10015, module.IUIAutomationTogglePattern, "Toggle")):
        try:
            offered = element.GetCurrentPattern(pattern)
            if offered:
                getattr(offered.QueryInterface(interface), method)()
                return
        except (OSError, ValueError):
            continue
    from pynput.mouse import Button, Controller
    box = element.CachedBoundingRectangle
    mouse = Controller()
    mouse.position = ((box.left + box.right) // 2, (box.top + box.bottom) // 2)
    mouse.click(Button.left)
