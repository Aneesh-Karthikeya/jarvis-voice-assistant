"""Playing a song or video: the first result that fits is started, and the user can go on meanwhile."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, controls, quick


class PlayTests(unittest.TestCase):
    def test_which_result_is_meant(self):
        titles = ["Top 10 Telugu hits", "Srivalli Lyrical Video | Pushpa", "Srivalli dance cover"]
        for query, number in (("srivalli song", 2), ("top telugu hits", 1), ("something else", 1), ("శ్రీవల్లి", 2)):
            self.assertEqual(actions.best_video(query, titles), number, query)
        self.assertEqual(actions.best_video("srivalli", []), 0)

    def start(self, titles, links, request="play srivalli", asks=lambda ctx, looks: None):
        ctx, pressed, looks = SimpleNamespace(request="play srivalli"), [], [0]

        def window():
            looks[0] += 1
            asks(ctx, looks[0])
            return SimpleNamespace(process="chrome", hwnd=1, title=titles[min(looks[0], len(titles)) - 1])
        with mock.patch.object(actions.winapi, "current_window", window), mock.patch.object(controls, "page_links", lambda hwnd: links), mock.patch.object(controls, "quick_press", lambda element: pressed.append(element) or True), \
                mock.patch.object(actions.time, "sleep"):
            return actions._start_first(ctx, "srivalli", request, seconds=0.5), pressed

    def test_waits_for_the_results_and_starts_one(self):
        links = [("Home", "https://www.youtube.com/", "home"), ("Srivalli status", "https://www.youtube.com/shorts/5", "short"), ("Srivalli Lyrical", "https://www.youtube.com/watch?v=1", "video")]
        self.assertEqual(self.start(["YouTube", "New tab", "(2) srivalli - YouTube"], links), (True, ["video"]))
        self.assertEqual(self.start(["Lofi beats - YouTube"], links), (False, []))  # Another page.

    def test_something_new_ends_it(self):
        def asks(ctx, looks):
            ctx.request = "open Word" if looks == 2 else ctx.request
        self.assertEqual(self.start(["YouTube", "srivalli - YouTube"], [("Srivalli", "https://www.youtube.com/watch?v=1", "video")], asks=asks), (False, []))

    def test_opens_the_search_and_leaves_the_rest_to_the_background(self):
        ctx, threads, keys = SimpleNamespace(request="play x"), [], []
        for title, process, full, opened in (("Mail - Google Chrome", "chrome", False, True), ("Lofi - YouTube - Google Chrome", "chrome", False, False), ("Lofi - YouTube - Google Chrome", "chrome", True, True), ("My YouTube plan - Word", "winword", False, True),
                                             ("My YouTube plan - Google Docs - Google Chrome", "chrome", False, True), ("YouTube ideas - Google Docs", "chrome", False, True), ("Channel content - YouTube Studio - Google Chrome", "chrome", False, True),
                                             ("(3) YouTube - Google Chrome", "chrome", False, False), ("Srivalli - YouTube - Personal - Microsoft\u200b Edge", "msedge", False, False)):
            threads.clear(), keys.clear()
            with mock.patch.object(actions.winapi, "current_window", return_value=SimpleNamespace(process=process, title=title, hwnd=1)), mock.patch.object(actions.winapi, "fills_screen", return_value=full), mock.patch.object(actions.winapi, "focus"), \
                    mock.patch.object(actions, "_browse", return_value="") as browse, mock.patch.object(actions, "find_app", return_value=None), mock.patch.object(actions, "_press", keys.append), mock.patch.object(actions.time, "sleep"), \
                    mock.patch.object(actions.threading, "Thread", lambda **more: threads.append(more) or mock.Mock()), mock.patch("voicecontrol.extras._Clipboard", mock.MagicMock()):
                self.assertEqual(actions.web_search(ctx, "srivalli", "youtube", play=True), "Playing srivalli")
            self.assertEqual((browse.called, len(threads)), (opened, 1), title)
            self.assertEqual(keys, [] if opened else [["ctrl", "l"], ["ctrl", "v"], ["enter"]])  # In the same tab, so that two songs don't play at once.

    def test_a_game_is_opened(self):
        with mock.patch.object(actions, "find_app", return_value="VALORANT"), mock.patch.object(actions, "open_app", return_value="Opening it") as opened, mock.patch.object(actions, "_browse") as browse:
            actions.web_search(SimpleNamespace(request="play valorant"), "valorant", "youtube", play=True)
        opened.assert_called_once()
        browse.assert_not_called()

    def test_what_the_ai_planned_is_played_as_well(self):
        search = [("web_search", {"query": "play Telugu songs", "site": "youtube"})]
        self.assertEqual(quick.plays("put some Telugu songs", search), [("web_search", {"query": "Telugu songs", "site": "youtube", "play": True})])
        self.assertEqual(quick.plays("find Telugu songs on YouTube", search), search)


if __name__ == "__main__":
    unittest.main()
