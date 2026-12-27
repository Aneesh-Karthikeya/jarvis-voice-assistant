"""Drawing over the screen: circles, arrows, highlights, labels, freehand lines and small diagrams.

The marks lie on a layer of their own. What is under them never changes, clicks go straight through, and the layer isn't in the
pictures that Jarvis takes of the screen.
"""
from __future__ import annotations

import copy
import math
import re
import threading
from dataclasses import dataclass, field, replace

from .actions import ActionError, choice, text, tool

COLORS = {"red": "#FF4D4F", "green": "#2ECC71", "blue": "#3B9CFF", "yellow": "#FFD43B", "orange": "#FF9F43", "purple": "#A66BFF", "pink": "#FF7AA2", "white": "#FFFFFF", "black": "#202020", "turquoise": "#40E0D0"}
SHAPES = ("circle", "box", "highlight", "underline", "cross", "arrow", "line", "label")
MOST_MARKS = 200


@dataclass
class Mark:
    """points are places on the desktop, in pixels: two corners, two ends, or a whole freehand line."""
    kind: str  # one of SHAPES, or ink, panel, node.
    points: list[tuple[int, int]]
    color: str = "red"
    words: str = ""
    group: int = 0  # Marks of one diagram belong together.

    def middle(self) -> tuple[float, float]:
        xs, ys = zip(*self.points)
        return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


@dataclass
class Drawing:
    """All marks, the latest last."""
    marks: list[Mark] = field(default_factory=list)
    hidden: bool = False
    _copied: list[Mark] = field(default_factory=list)
    _groups: int = 0
    _lock: threading.RLock = field(default_factory=threading.RLock)

    def add(self, *marks: Mark, together: bool = False) -> None:
        with self._lock:
            self._groups += 1
            for mark in marks:
                mark.group = self._groups if together or not mark.group else mark.group
            self.marks = [*self.marks, *marks][-MOST_MARKS:]
            self.hidden = False

    def pick(self, which: str = "") -> list[Mark]:
        """The marks that are meant: all, a kind such as "the arrow", one with these words, or else the last one with what belongs to it."""
        which = re.sub(r"^(?:the|my|that|this)\s+", "", (which or "").lower().strip())
        if not self.marks:
            return []
        if which in ("all", "everything", "all of them", "them", "drawing", "drawings", "marks", "whole drawing"):
            return list(self.marks)
        kind = {"rectangle": "box", "square": "box", "text": "label", "note": "label", "x": "cross", "freehand line": "ink", "sketch": "ink", "scribble": "ink", "diagram": "panel"}.get(which.rstrip("s"), which.rstrip("s"))
        found = next((mark for mark in reversed(self.marks) if mark.kind == kind or which and len(which) > 2 and which in mark.words.lower()), None) if which not in ("", "it", "last", "last one", "mark") else self.marks[-1]
        return [mark for mark in self.marks if mark.group == found.group] if found else []

    def _change(self, which: str, change) -> int:
        with self._lock:
            chosen = self.pick(which)
            for mark in chosen:
                change(mark)
            return len(chosen)

    def erase(self, which: str = "") -> int:
        with self._lock:
            chosen = {id(mark) for mark in self.pick(which)}
            self.marks = [mark for mark in self.marks if id(mark) not in chosen]
            return len(chosen)

    def move(self, dx: float, dy: float, which: str = "") -> int:
        return self._change(which, lambda mark: setattr(mark, "points", [(round(x + dx), round(y + dy)) for x, y in mark.points]))

    def resize(self, by: float, which: str = "") -> int:
        with self._lock:
            chosen = self.pick(which)
            if chosen:
                xs, ys = zip(*(point for mark in chosen for point in mark.points))
                x0, y0 = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                for mark in chosen:
                    mark.points = [(round(x0 + (x - x0) * by), round(y0 + (y - y0) * by)) for x, y in mark.points]
            return len(chosen)

    def recolor(self, color: str, which: str = "") -> int:
        return self._change(which, lambda mark: setattr(mark, "color", color))

    def copy(self, which: str = "") -> int:
        with self._lock:
            self._copied = [copy.deepcopy(mark) for mark in self.pick(which)]
            return len(self._copied)

    def paste(self, at: tuple[int, int] | None = None) -> int:
        """At a place, or a little beside the original."""
        with self._lock:
            if not self._copied:
                return 0
            fresh = [replace(copy.deepcopy(mark), group=0) for mark in self._copied]
            xs, ys = zip(*(point for mark in fresh for point in mark.points))
            dx, dy = (at[0] - (min(xs) + max(xs)) / 2, at[1] - (min(ys) + max(ys)) / 2) if at else (60, 60)
            for mark in fresh:
                mark.points = [(round(x + dx), round(y + dy)) for x, y in mark.points]
            self.add(*fresh, together=True)
            return len(fresh)

    def nearest(self, x: float, y: float, reach: float = 40) -> Mark | None:
        """The mark at a place, for the eraser."""
        def away(mark):
            if mark.kind in ("ink", "line", "arrow", "underline"):
                return min(_to_line((x, y), one, other) for one, other in zip(mark.points, mark.points[1:] or mark.points))
            (left, top), (right, bottom) = mark.points[0], mark.points[-1]
            return math.hypot(max(min(left, right) - x, 0, x - max(left, right)), max(min(top, bottom) - y, 0, y - max(top, bottom)))
        best = min(self.marks, key=away, default=None)
        return best if best and away(best) <= reach else None

    def snapshot(self) -> list[Mark]:
        with self._lock:
            return [] if self.hidden else copy.deepcopy(self.marks)


def _to_line(point, one, other) -> float:
    dx, dy = other[0] - one[0], other[1] - one[1]
    size = dx * dx + dy * dy
    part = 0 if not size else min(1, max(0, ((point[0] - one[0]) * dx + (point[1] - one[1]) * dy) / size))
    return math.hypot(point[0] - one[0] - part * dx, point[1] - one[1] - part * dy)


def around(kind: str, box: tuple[int, int, int, int], color: str, words: str = "", screen=(0, 0, 1920, 1080)) -> list[Mark]:
    """The mark of this kind for a thing with this outline: left, top, right, bottom."""
    left, top, right, bottom = box
    wide, high = right - left, bottom - top
    if kind == "circle":
        x, y = max(14, round(wide * 0.16)), max(12, round(high * 0.3))
        return [Mark("circle", [(left - x, top - y), (right + x, bottom + y)], color)]
    if kind == "box":
        return [Mark("box", [(left - 8, top - 8), (right + 8, bottom + 8)], color)]
    if kind == "highlight":
        return [Mark("highlight", [(left - 4, top - 4), (right + 4, bottom + 4)], color)]
    if kind == "underline":
        return [Mark("underline", [(left, bottom + 6), (right, bottom + 6)], color)]
    if kind == "cross":
        return [Mark("cross", [(left, top), (right, bottom)], color)]
    # An arrow or a label beside it, from the side with the most room.
    x, y = (left + right) / 2, (top + bottom) / 2
    far = 170
    room = {(-1, 0): left - screen[0], (1, 0): screen[2] - right, (0, -1): top - screen[1], (0, 1): screen[3] - bottom}
    dx, dy = max(room, key=lambda way: min(room[way], 400) + (30 if way[0] else 0))
    edge = (x + dx * (wide / 2 + 10), y + dy * (high / 2 + 10))
    start = (edge[0] + dx * far, edge[1] + dy * far)
    marks = [Mark("arrow", [(round(start[0]), round(start[1])), (round(edge[0]), round(edge[1]))], color)]
    if words:
        marks.append(Mark("label", [(round(start[0] + dx * 12), round(start[1] + dy * 26))] * 2, color, words))
    return marks


# --- Diagrams ------------------------------------------------------------------

def read_diagram(wrote: str) -> tuple[str, list[tuple[str, str, str]]]:
    """What the AI wrote, as a title and the arrows: from, to, label."""
    title, arrows = "", []
    for line in wrote.splitlines():
        line = line.strip(" -*\t")
        if found := re.match(r"title[: ]+(.+)", line, re.I):
            title = found[1].strip()[:60]
        elif found := re.match(r"(.+?)\s*(?:->|=>|\u2192)\s*(.+?)(?:\s*:\s*(.*))?$", line):
            one, other, label = found[1].strip()[:28], found[2].strip()[:28], (found[3] or "").strip()[:28]
            if one and other and one.lower() != other.lower() and "->" not in other:
                known = {name.lower(): name for arrow in arrows for name in arrow[:2]}
                one, other = known.get(one.lower(), one), known.get(other.lower(), other)
                if arrows and one not in known.values() and other not in known.values():
                    arrows.append((arrows[-1][1], one, ""))  # A loose end. It goes on from the box before.
                arrows.append((one, other, label))
    return title, arrows[:10]


def lay_out(title: str, arrows: list, area: tuple[int, int, int, int], scale: float = 1.0) -> list[Mark]:
    """The marks of a diagram, in the middle of the screen: a ring if it goes round, otherwise from top to bottom."""
    names = list(dict.fromkeys(name for one, other, _ in arrows for name in (one, other)))
    after = {name: [other for one, other, _ in arrows if one == name] for name in names}
    wide, high = round(230 * scale), round(56 * scale)
    first, seen = names[0], []
    while first not in seen:  # Does it come back to where it began?
        seen.append(first)
        first = (after[first] or [first])[0]
    ring = len(seen) >= 3 and len(seen) == len(names) and after[seen[-1]] and first == seen[0]
    places = {}
    if ring:
        rx, ry = wide * 0.62 + 34 * scale * len(names), high * 1.1 + 34 * scale * len(names)
        for number, name in enumerate(seen):
            angle = 2 * math.pi * number / len(seen) - math.pi / 2
            places[name] = rx * math.cos(angle), ry * math.sin(angle)
    else:
        level = {name: 0 for name in names}
        for _ in names:
            for one, other, _label in arrows:
                if level[one] + 1 > level[other] and level[one] + 1 < len(names):
                    level[other] = level[one] + 1
        rows = {}
        for name in names:
            rows.setdefault(level[name], []).append(name)
        for down, row in enumerate(rows[key] for key in sorted(rows)):
            for number, name in enumerate(row):
                places[name] = (number - (len(row) - 1) / 2) * wide * 1.35, down * high * (3.0 if any(label for *_, label in arrows) else 2.1)
    xs, ys = [x for x, _ in places.values()], [y for _, y in places.values()]
    shrink = min(1.0, (area[2] - area[0]) * 0.9 / (max(xs) - min(xs) + wide * 1.4), (area[3] - area[1]) * 0.8 / (max(ys) - min(ys) + high * 3))
    x0, y0 = (area[0] + area[2]) / 2 - (min(xs) + max(xs)) / 2 * shrink, (area[1] + area[3]) / 2 - (min(ys) + max(ys)) / 2 * shrink + 14 * scale
    boxes = {name: (x0 + x * shrink - wide * shrink / 2, y0 + y * shrink - high * shrink / 2, x0 + x * shrink + wide * shrink / 2, y0 + y * shrink + high * shrink / 2) for name, (x, y) in places.items()}
    edge = 36 * scale
    left, top = min(b[0] for b in boxes.values()) - edge, min(b[1] for b in boxes.values()) - edge - 40 * scale
    right, bottom = max(b[2] for b in boxes.values()) + edge, max(b[3] for b in boxes.values()) + edge
    marks = [Mark("panel", [(round(left), round(top)), (round(right), round(bottom))], "black", title)]
    for one, other, label in arrows:
        (a, b), (c, d) = _between(boxes[one], boxes[other]), _between(boxes[other], boxes[one])
        marks.append(Mark("arrow", [(round(a), round(b)), (round(c), round(d))], "turquoise"))
        if label:
            marks.append(Mark("caption", [(round((a + c) / 2), round((b + d) / 2))] * 2, "white", label))
    colors = ("blue", "green", "orange", "purple", "pink", "red")
    marks += [Mark("node", [(round(b[0]), round(b[1])), (round(b[2]), round(b[3]))], colors[number % len(colors)], name) for number, (name, b) in enumerate(boxes.items())]
    return marks


def _between(box, other) -> tuple[float, float]:
    """Where the line from the middle of one box to another leaves it."""
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    dx, dy = (other[0] + other[2]) / 2 - x, (other[1] + other[3]) / 2 - y
    part = min((box[2] - box[0] + 10) / 2 / abs(dx) if dx else 9, (box[3] - box[1] + 10) / 2 / abs(dy) if dy else 9)
    return x + dx * part, y + dy * part


# --- What can be said ------------------------------------------------------------

_HERE = re.compile(r"(?:right |over )?(?:here|this|that|it|there|my mouse|the mouse|the pointer|where (?:my|the) (?:mouse|pointer|cursor) is)", re.I)


@tool("Draw on the screen, over what is there: circle, highlight, underline or cross out something, point an arrow at it, or put a label beside it.",
      {"shape": choice("What to draw", *SHAPES), "what": text("The thing on the screen to mark, or 'here' for where the mouse is"),
       "to": text("For a line or arrow between two things: the second one"), "words": text("For a label: what it says"), "color": choice("Its color", *COLORS)},
      optional=["to", "words", "color"])
def mark_screen(ctx, shape, what, to=None, words=None, color=None):
    color = color or ("yellow" if shape == "highlight" else "red")
    box, area = ctx.outline(what, bool(_HERE.fullmatch(what.strip())))
    if box is None:
        raise ActionError(f"I can't see {what} on the screen")
    if to and shape in ("arrow", "line"):
        goal, _ = ctx.outline(to, bool(_HERE.fullmatch(to.strip())))
        if goal is None:
            raise ActionError(f"I can't see {to} on the screen")
        marks = [Mark(shape, [tuple(map(round, _between(box, goal))), tuple(map(round, _between(goal, box)))], color)]
    elif shape == "label":
        if not words:
            raise ActionError("What should the label say?")
        marks = [Mark("label", [(round((box[0] + box[2]) / 2), round((box[1] + box[3]) / 2))] * 2, color, words)] if _HERE.fullmatch(what.strip()) else around("arrow", box, color, words, area)
    else:
        marks = around("arrow" if shape == "line" else shape, box, color, words or "", area)
    ctx.drawing.add(*marks, together=True)
    ctx.show_drawing()
    return f"Drew a {shape}"


@tool("Change what was drawn on the screen: clear it, erase, move, resize, recolor, copy, cut, paste, hide or show it.",
      {"action": choice("What to do", "clear", "erase", "left", "right", "up", "down", "bigger", "smaller", "color", "copy", "cut", "paste", "hide", "show"),
       "which": text("Which mark, such as 'the arrow' or 'all'. Without it, the last one"), "color": choice("The new color", *COLORS)}, optional=["which", "color"])
def change_drawing(ctx, action, which="", color=None):
    drawing, step = ctx.drawing, 120
    if action in ("hide", "show"):
        drawing.hidden = action == "hide"
        done = 1
    elif action == "clear":
        done = drawing.erase("all")
    elif action in ("erase", "cut"):
        if action == "cut":
            drawing.copy(which)
        done = drawing.erase(which)
    elif action in ("left", "right", "up", "down"):
        done = drawing.move({"left": -step, "right": step}.get(action, 0), {"up": -step, "down": step}.get(action, 0), which)
    elif action in ("bigger", "smaller"):
        done = drawing.resize(1.35 if action == "bigger" else 1 / 1.35, which)
    elif action == "color":
        done = drawing.recolor(color or "red", which)
    elif action == "copy":
        done = drawing.copy(which)
    else:
        done = drawing.paste()
    if not done:
        raise ActionError("There is nothing to paste" if action == "paste" else "There is nothing like that on the screen" if which and drawing.marks else "Nothing is drawn on the screen")
    ctx.show_drawing()
    return {"clear": "It's all gone", "copy": "Copied"}.get(action, "Done")


@tool("Let the user draw on the screen by hand, with the mouse or their finger.", {"on": {"type": "boolean", "description": "true to start, false when they are done"}})
def draw_by_hand(ctx, on):
    ctx.emit("pen", on=on)
    return "Go ahead and draw. Click Done, or say stop drawing, when you're finished" if on else "Your drawing stays until you say clear the drawing"


@tool("Explain something with a small diagram of boxes and arrows on the screen.", {"about": text("What the diagram should show")})
def draw_diagram(ctx, about):
    title, arrows = read_diagram(ctx.sketch(about))
    if len(arrows) < 2:
        raise ActionError("I couldn't make a diagram of that")
    area, scale = ctx.screen_area()
    ctx.drawing.erase("diagram")
    ctx.drawing.add(*lay_out(title or about[:1].upper() + about[1:], arrows, area, scale), together=True)
    ctx.show_drawing()
    return "Here it is. Say clear the drawing when you're done"
