"""Drawing over the screen. Nothing is shown: only the marks themselves are looked at."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, engine, ink, phrases  # noqa: F401  (engine brings in every action)

SCREEN = (0, 0, 2880, 1800)


class DrawingTests(unittest.TestCase):
    def setUp(self):
        self.board = ink.Drawing()
        self.board.add(ink.Mark("circle", [(100, 100), (200, 200)]))
        self.board.add(ink.Mark("arrow", [(500, 500), (600, 500)]), ink.Mark("label", [(480, 500)] * 2, words="Save it here"), together=True)

    def kinds(self):
        return [mark.kind for mark in self.board.marks]

    def test_finds_the_mark_that_is_meant(self):
        self.assertEqual([mark.kind for mark in self.board.pick()], ["arrow", "label"])  # The last one, with what belongs to it.
        self.assertEqual([mark.kind for mark in self.board.pick("the circle")], ["circle"])
        self.assertEqual([mark.kind for mark in self.board.pick("save it")], ["arrow", "label"])
        self.assertEqual((len(self.board.pick("all")), self.board.pick("the diagram")), (3, []))

    def test_erase_move_resize_color(self):
        self.board.move(-50, 10, "circle")
        self.assertEqual(self.board.marks[0].points, [(50, 110), (150, 210)])
        self.board.resize(2, "circle")
        self.assertEqual(self.board.marks[0].points, [(0, 60), (200, 260)])
        self.board.recolor("blue")
        self.assertEqual([mark.color for mark in self.board.marks], ["red", "blue", "blue"])
        self.board.erase()
        self.assertEqual(self.kinds(), ["circle"])
        self.assertEqual((self.board.erase("arrow"), self.board.erase("all"), self.board.marks), (0, 1, []))

    def test_copy_cut_and_paste(self):
        self.assertEqual(self.board.paste(), 0)
        self.board.copy("circle")
        self.board.erase("circle")
        self.board.paste()
        self.assertEqual((self.kinds()[-1], self.board.marks[-1].points), ("circle", [(160, 160), (260, 260)]))
        self.board.paste((1000, 1000))
        self.assertEqual(self.board.marks[-1].middle(), (1000, 1000))

    def test_the_eraser_takes_what_is_under_it(self):
        self.board.add(ink.Mark("ink", [(1000, 1000), (1100, 1000), (1100, 1100)]))
        self.assertEqual(self.board.nearest(1060, 1010).kind, "ink")
        self.assertEqual(self.board.nearest(550, 510).kind, "arrow")
        self.assertIsNone(self.board.nearest(2000, 200))

    def test_marks_lie_around_the_thing_and_not_on_it(self):
        box = (1000, 600, 1200, 660)
        for kind in ("circle", "box"):
            (left, top), (right, bottom) = ink.around(kind, box, "red")[0].points
            self.assertTrue(left < 1000 and top < 600 and right > 1200 and bottom > 660, kind)
        for box in ((1000, 600, 1200, 660), (0, 0, 80, 40), (2800, 1700, 2880, 1800)):  # The arrow comes from where there is room.
            arrow, label = ink.around("arrow", box, "red", "Here", SCREEN)
            self.assertTrue(all(0 <= x <= 2880 and 0 <= y <= 1800 for x, y in arrow.points + label.points), box)
            x, y = arrow.points[1]
            self.assertFalse(box[0] < x < box[2] and box[1] < y < box[3])


class DiagramTests(unittest.TestCase):
    def test_reads_what_the_ai_wrote(self):
        title, arrows = ink.read_diagram("title: The water cycle\n- Sea -> Clouds: sun heats\nClouds => Rain\nnonsense\nRain -> Rain\nRain \u2192 Sea: flows back")
        self.assertEqual((title, arrows), ("The water cycle", [("Sea", "Clouds", "sun heats"), ("Clouds", "Rain", ""), ("Rain", "Sea", "flows back")]))

    def test_loose_ends_are_joined(self):
        self.assertEqual(ink.read_diagram("Sun -> Evaporation\nvapor -> Clouds\nclouds -> Rain")[1], [("Sun", "Evaporation", ""), ("Evaporation", "vapor", ""), ("vapor", "Clouds", ""), ("Clouds", "Rain", "")])

    def test_boxes_never_overlap_and_stay_on_the_screen(self):
        for wrote in ("A -> B\nB -> C\nC -> D\nD -> A", "A -> B\nA -> C\nA -> D\nB -> E\nC -> E\nD -> E: tests", "A -> B\nB -> C\nC -> D\nD -> E\nE -> F\nF -> G\nG -> H", "A -> B\nB -> A\nB -> C"):
            for area, scale in ((SCREEN, 2.0), ((0, 0, 1366, 768), 1.0)):
                marks = ink.lay_out("T", ink.read_diagram(wrote)[1], area, scale)
                boxes = [(*mark.points[0], *mark.points[1]) for mark in marks if mark.kind == "node"]
                panel = marks[0].points
                self.assertTrue(area[0] <= panel[0][0] and area[1] <= panel[0][1] and panel[1][0] <= area[2] and panel[1][1] <= area[3], (wrote, panel))
                for one in boxes:
                    for other in boxes:
                        self.assertTrue(one is other or one[2] <= other[0] or other[2] <= one[0] or one[3] <= other[1] or other[3] <= one[1], (wrote, one, other))


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.ctx = SimpleNamespace(read_outside_text=False, request="", confirm=lambda _: False, drawing=ink.Drawing(), show_drawing=lambda: self.events.append("show"), emit=lambda event, **data: self.events.append((event, data)),
                                   outline=lambda what, here=False: (None, None) if "nothing" in what else ((100, 100, 200, 140), SCREEN), sketch=lambda about: "title: X\nA -> B\nB -> C", screen_area=lambda: (SCREEN, 2.0))

    def do(self, name, **args):
        return actions.run_tool(name, args, self.ctx)

    def test_drawing_and_changing(self):
        self.assertEqual(self.do("mark_screen", shape="circle", what="the price"), "OK: Drew a circle")
        self.assertEqual(self.do("mark_screen", shape="label", what="the price", words="too much", color="blue"), "OK: Drew a label")
        self.assertEqual([mark.kind for mark in self.ctx.drawing.marks], ["circle", "arrow", "label"])
        self.assertEqual(self.do("change_drawing", action="clear"), "OK: It's all gone")
        self.assertIn("Nothing is drawn", self.do("change_drawing", action="bigger"))
        self.assertIn("can't see nothing", self.do("mark_screen", shape="circle", what="nothing"))
        self.assertTrue(self.do("draw_diagram", about="letters").startswith("OK"))
        self.assertEqual(self.ctx.drawing.marks[0].kind, "panel")

    def test_what_can_be_said(self):
        for words, step in {"circle the price": ("mark_screen", {"shape": "circle", "what": "the price"}), "highlight the title in green": ("mark_screen", {"shape": "highlight", "what": "the title", "color": "green"}),
                            "draw a red arrow from the menu to the logo": ("mark_screen", {"shape": "arrow", "what": "the menu", "to": "the logo", "color": "red"}), "clear the drawing": ("change_drawing", {"action": "clear"}),
                            "move the arrow to the left a bit": ("change_drawing", {"action": "left", "which": "arrow"}), "let me draw": ("draw_by_hand", {"on": True}), "stop drawing": ("draw_by_hand", {"on": False}),
                            "draw a diagram of the water cycle": ("draw_diagram", {"about": "the water cycle"})}.items():
            self.assertEqual(phrases.parse_steps(words), [step], words)
        for words in ("circle of friends", "highlight of the day", "he drew a circle around the wrong answer"):
            self.assertIsNone(phrases.parse_steps(words), words)
        self.assertEqual(phrases.about_mark("make it red"), ("change_drawing", {"action": "color", "color": "red"}))
        self.assertIsNone(phrases.about_mark("open it"))


if __name__ == "__main__":
    unittest.main()
