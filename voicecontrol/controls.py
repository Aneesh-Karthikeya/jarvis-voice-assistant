"""Finds and presses buttons, links and boxes in other apps by their visible name.

Uses Windows UI Automation, the same system screen readers use.
"""
from __future__ import annotations

import re
from _ctypes import COMError

GONE = (OSError, ValueError, COMError)  # What happens if a page changes while it is read.
NAME, KIND, BOX, OFFSCREEN, ENABLED = 30005, 30003, 30001, 30022, 30010
ADDRESS = 30045  # For a link, its value is the web address.
EDIT, LINK, COMBO, TEXT = 50004, 50005, 50003, 50020
KINDS = (50000, 50002, 50003, EDIT, LINK, 50007, 50011, 50013, 50019, 50024, 50031)
# button, check box, combo box, text box, link, list item, menu item, radio button, tab, tree item, split button
DESCENDANTS = 4


def _api():
    from comtypes.client import CreateObject, GetModule
    module = GetModule("UIAutomationCore.dll")
    return module, CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=module.IUIAutomation)


def named_controls(hwnd: int, texts: bool = False) -> list[tuple[str, object]]:
    """(name, element) for everything pressable that is visible in a window. texts: also plain words, and boxes without a name."""
    _, client = _api()
    cache = client.CreateCacheRequest()
    for item in (NAME, KIND, BOX, OFFSCREEN, ENABLED):
        cache.AddProperty(item)
    condition = client.CreatePropertyCondition(KIND, KINDS[0])
    for kind in (*KINDS[1:], *([TEXT] if texts else [])):
        condition = client.CreateOrCondition(condition, client.CreatePropertyCondition(KIND, kind))
    found = client.ElementFromHandle(hwnd).FindAllBuildCache(DESCENDANTS, condition, cache)
    elements = [found.GetElement(i) for i in range(found.Length)]
    named = []
    for e in elements:
        try:
            name = (e.CachedName or "").strip()
            if (name or texts and e.CachedControlType in (EDIT, COMBO)) and e.CachedIsEnabled and not e.CachedIsOffscreen:
                named.append((name, e))
        except GONE:
            pass  # Only this one has just gone away.
    return named


def bring_into_view(hwnd: int, pick) -> bool:
    """Scroll to something that is further up or down on the page. pick gets [(name, kind)] of all that isn't visible now, and returns a number or None."""
    module, client = _api()
    cache = client.CreateCacheRequest()
    for item in (NAME, KIND, OFFSCREEN):
        cache.AddProperty(item)
    condition = client.CreatePropertyCondition(KIND, TEXT)
    for kind in KINDS:
        condition = client.CreateOrCondition(condition, client.CreatePropertyCondition(KIND, kind))
    condition = client.CreateAndCondition(condition, client.CreatePropertyCondition(OFFSCREEN, True))
    found = client.ElementFromHandle(hwnd).FindAllBuildCache(DESCENDANTS, condition, cache)
    elements = [found.GetElement(number) for number in range(found.Length)]
    chosen = pick([((one.CachedName or "").strip(), one.CachedControlType) for one in elements])
    if chosen is None:
        return False
    offered = elements[chosen].GetCurrentPattern(10017)
    if not offered:
        return False
    offered.QueryInterface(module.IUIAutomationScrollItemPattern).ScrollIntoView()
    return True


def _all_of(hwnd: int, kind: int) -> list:
    _, client = _api()
    found = client.ElementFromHandle(hwnd).FindAll(DESCENDANTS, client.CreatePropertyCondition(KIND, kind))
    return [found.GetElement(number) for number in range(found.Length)]


def tabs(hwnd: int) -> list[tuple[str, object, bool]]:
    """(title, tab, is it in front) for the tabs of a browser window."""
    module, _ = _api()
    found = []
    for element in _all_of(hwnd, 50019):
        chosen = element.GetCurrentPattern(10010)
        if (element.CurrentName or "").strip():
            found.append((element.CurrentName.strip(), element, bool(chosen and chosen.QueryInterface(module.IUIAutomationSelectionItemPattern).CurrentIsSelected)))
    return found


def show_tab(tab) -> None:
    module, _ = _api()
    tab.GetCurrentPattern(10010).QueryInterface(module.IUIAutomationSelectionItemPattern).Select()


def close_tab(tab) -> bool:
    """Press the small cross on a tab. False if it has none."""
    _, client = _api()
    try:
        cross = tab.FindFirst(DESCENDANTS, client.CreatePropertyCondition(KIND, 50000))
        if not cross:
            return False
        if not quick_press(cross):
            press(cross)
        return True
    except GONE:
        return False


def address(hwnd: int) -> str:
    """The web address of the tab in front, as the browser shows it."""
    module, _ = _api()
    for element in _all_of(hwnd, EDIT):
        offered = element.GetCurrentPattern(10002)
        value = offered.QueryInterface(module.IUIAutomationValuePattern).CurrentValue if offered else ""
        if value and " " not in value and "." in value:
            return value.lower()  # The first box with an address in it is the bar at the top.
    return ""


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
        except GONE:
            continue
        if kind in KINDS and 0 < box.right - box.left <= 420 and 0 < box.bottom - box.top <= 160:
            return (box.left + box.right) // 2, (box.top + box.bottom) // 2
        if (dx, dy) == (0, 0) and kind in KINDS:
            return position  # On something large, such as an email row, so any point in it will do.
    return None


def box_near(position: tuple[int, int]) -> tuple[int, int, int, int] | None:
    """The outline of the control at a point, as its app gives it."""
    from ctypes import wintypes
    try:
        box = _api()[1].ElementFromPoint(wintypes.tagPOINT(*position)).CurrentBoundingRectangle
        return (box.left, box.top, box.right, box.bottom) if box.right > box.left and box.bottom > box.top else None
    except GONE:
        return None


def focused_text() -> str | None:
    """What is in the box that is being typed into. None if its app doesn't say, or if it is for a password: those are never read."""
    module, client = _api()
    try:
        element = client.GetFocusedElement()
        if element.CurrentIsPassword:
            return None
        for pattern, interface, read in ((10002, module.IUIAutomationValuePattern, lambda it: it.CurrentValue),
                                         (10014, module.IUIAutomationTextPattern, lambda it: it.DocumentRange.GetText(20000))):
            offered = element.GetCurrentPattern(pattern)
            if offered:
                return read(offered.QueryInterface(interface)) or ""
    except (*GONE, AttributeError):
        pass
    return None


def page_text(hwnd: int, most: int = 30000) -> str:
    """The text of the page or document in a window, also what has to be scrolled to. "" if its app doesn't give it."""
    module, _ = _api()
    best = ""
    for element in _all_of(hwnd, 50030)[:6]:  # Pages and documents.
        try:
            offered = element.GetCurrentPattern(10014)
            words = offered.QueryInterface(module.IUIAutomationTextPattern).DocumentRange.GetText(most) if offered else ""
        except (*GONE, AttributeError):
            continue
        best = max(best, (words or "").replace("\ufffc", " ").strip(), key=len)
    return re.sub(r"[ \t]*[\r\n]\s*", "\n", best)


def in_password() -> bool:
    """Is the user's cursor in a box for a password?"""
    try:
        return bool(_api()[1].GetFocusedElement().CurrentIsPassword)
    except (*GONE, AttributeError):
        return False


def label_at(position: tuple[int, int]) -> str:
    """What the button, link or box at this place is called, or ""."""
    from ctypes import wintypes
    _, client = _api()
    try:
        element = client.ElementFromPoint(wintypes.tagPOINT(*position))
        for _ in range(3):  # The words on a button can be a thing of their own inside it.
            if element.CurrentControlType in KINDS:
                return (element.CurrentName or "").strip()[:80]
            element = client.ControlViewWalker.GetParentElement(element)
            if not element:
                break
    except (*GONE, AttributeError):
        pass
    return ""


def in_one_line() -> bool:
    """Is the box that is being typed into only one line high, such as a name or an address? Texts and documents are higher."""
    import ctypes
    try:
        box = _api()[1].GetFocusedElement().CurrentBoundingRectangle
        return 0 < box.bottom - box.top <= 52 * ctypes.windll.user32.GetDpiForSystem() / 96
    except (*GONE, AttributeError):
        return False


def quick_press(element) -> bool:
    """In browsers and the many apps that are built like one, "Invoke" can take effect as late as two seconds after it was asked for.
    Their default action does the same in 40 milliseconds."""
    module, _ = _api()
    try:
        if element.CurrentFrameworkId != "Chrome":
            return False
        offered = element.GetCurrentPattern(10018)
        action = offered and offered.QueryInterface(module.IUIAutomationLegacyIAccessiblePattern)
        if not action or (action.CurrentDefaultAction or "").lower().replace(" ", "") in ("", "none", "clickancestor", "clickancestorofthisnode"):
            return False
        action.DoDefaultAction()
        return True
    except GONE:
        return False


def press(element) -> None:
    """Press a control the way its app offers, or click it with the mouse."""
    module, _ = _api()
    if element.CachedControlType == EDIT:
        element.SetFocus()
        return
    if quick_press(element):
        return
    for pattern, interface, method in ((10000, module.IUIAutomationInvokePattern, "Invoke"),
                                       (10010, module.IUIAutomationSelectionItemPattern, "Select"),
                                       (10015, module.IUIAutomationTogglePattern, "Toggle")):
        try:
            offered = element.GetCurrentPattern(pattern)
            if offered:
                getattr(offered.QueryInterface(interface), method)()
                return
        except GONE:
            continue
    from pynput.mouse import Button, Controller
    box = element.CachedBoundingRectangle
    mouse = Controller()
    mouse.position = ((box.left + box.right) // 2, (box.top + box.bottom) // 2)
    mouse.click(Button.left)
