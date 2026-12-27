import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import phrases

CASES = {
    "volume 50": ("set_volume", {"level": 50}),
    "Set the volume to thirty five percent": ("set_volume", {"level": 35}),
    "set volume to one hundred": ("set_volume", {"level": 100}),
    "turn the volume down": ("set_volume", {"change": -10}),
    "turn up the volume by 20": ("set_volume", {"change": 20}),
    "increase brightness": ("set_brightness", {"change": 10}),
    "lower the brightness by twenty percent": ("set_brightness", {"change": -20}),
    "louder": ("set_volume", {"change": 10}),
    "quieter": ("set_volume", {"change": -10}),
    "mute": ("set_mute", {"muted": True}),
    "unmute": ("set_mute", {"muted": False}),
    "open Chrome": ("open_app", {"name": "Chrome"}),
    "open the calculator app": ("open_app", {"name": "calculator"}),
    "open YouTube": ("open_website", {"url": "youtube.com"}),
    "open my downloads folder": ("open_folder", {"name": "downloads"}),
    "open bluetooth settings": ("open_settings", {"page": "bluetooth"}),
    "open Wi-Fi settings": ("open_settings", {"page": "wifi"}),
    "close this window": ("close_app", {}),
    "close Notepad": ("close_app", {"name": "Notepad"}),
    "close the Microsoft Edge": ("close_app", {"name": "Microsoft Edge"}),
    "close Edge app": ("close_app", {"name": "Edge"}),
    "close Microsoft Edge browser": ("close_app", {"name": "Microsoft Edge browser"}),
    "close the browser": ("close_app", {"name": "browser"}),
    "close all Edge windows": ("close_app", {"name": "Edge"}),
    "exit Spotify completely": ("close_app", {"name": "Spotify"}),
    "Hey Jervis, open YouTube": ("open_website", {"url": "youtube.com"}),
    "Hi Jarwis open you tube": ("open_website", {"url": "youtube.com"}),
    "open your tube": ("open_website", {"url": "youtube.com"}),
    "open U-Tube": ("open_website", {"url": "youtube.com"}),
    "open Yutube": ("open_website", {"url": "youtube.com"}),
    "YouTube": ("open_website", {"url": "youtube.com"}),
    "and open YouTube": ("open_website", {"url": "youtube.com"}),
    "open YouTube in Microsoft Edge": ("open_website", {"url": "youtube.com", "browser": "edge"}),
    "open YouTube and play Shape of You": ("web_search", {"query": "Shape of You", "site": "youtube", "play": True}),
    "open YouTube and play the first video": None,
    "open Microsoft": None,
    "close Microsoft": None,
    "open Microsoft Edge": ("open_app", {"name": "Microsoft Edge"}),
    **{said: ("finger_control", {"on": True}) for said in (
        "start hand control", "turn on finger control", "hand control", "finger control on", "use my hands", "I want to control my screen with my fingers", "switch hand gestures on",
        "let me use my hand", "enable gesture control", "control the mouse with my hand", "start camera control")},
    **{said: ("finger_control", {"on": False}) for said in (
        "stop hand control", "turn off finger control", "turn finger control off", "stop using my hands", "turn off the camera", "close hand control", "hand control off")},
    "open camera": ("open_app", {"name": "camera"}),
    "save the screenshot": ("take_screenshot", {}),
    "Volume 50, volume 50.": ("set_volume", {"level": 50}),
    "Increased brightness by 20": ("set_brightness", {"change": 20}),
    "open my download folder": ("open_folder", {"name": "downloads"}),
    "set the timer for 5 minutes": ("set_timer", {"seconds": 300}),
    "close this tab": ("press_keys", {"keys": "ctrl+w"}),
    "minimise this window": ("window_action", {"action": "minimize"}),
    "maximize Chrome": ("window_action", {"action": "maximize", "name": "Chrome"}),
    "switch to Word": ("window_action", {"action": "switch_to", "name": "Word"}),
    "show desktop": ("window_action", {"action": "show_desktop"}),
    "take a screenshot": ("take_screenshot", {}),
    "pause the music": ("media", {"action": "play_pause"}),
    "next song": ("media", {"action": "next"}),
    "search for cats and dogs": ("web_search", {"query": "cats and dogs"}),
    "play lofi beats on YouTube": ("web_search", {"query": "lofi beats", "site": "youtube", "play": True}),
    "play Srivalli": ("web_search", {"query": "Srivalli", "site": "youtube", "play": True}), "play the song Naatu Naatu": ("web_search", {"query": "Naatu Naatu", "site": "youtube", "play": True}),
    "play శ్రీవల్లి": ("web_search", {"query": "శ్రీవల్లి", "site": "youtube", "play": True}), "play me some lofi": ("web_search", {"query": "lofi", "site": "youtube", "play": True}),
    "play the video again": None, "play Arijit Singh songs in YouTube": ("web_search", {"query": "Arijit Singh songs", "site": "youtube", "play": True}), "play Srivalli again": ("web_search", {"query": "Srivalli", "site": "youtube", "play": True}), "play cricket": None, "play with my friend": None, "play lofi beats on spotify": None, "play some music": None, "play video 3": None, "play the third video": ("open_item", {"position": 3, "kind": "video"}), "play it": ("media", {"action": "play_pause"}),
    "search youtube for python tutorials": ("web_search", {"query": "python tutorials", "site": "youtube"}),
    "type Hello, how are you and your family": ("type_text", {"content": "Hello, how are you and your family"}),
    "type I have two cats": ("type_text", {"content": "I have two cats"}),
    "set a timer for five minutes": ("set_timer", {"seconds": 300}),
    "set a timer for one minute": ("set_timer", {"seconds": 60}),
    "volume twenty one": ("set_volume", {"level": 21}),
    "set volume to one": ("set_volume", {"level": 1}),
    "set a 10 minute timer": ("set_timer", {"seconds": 600}),
    "remind me in an hour to call home": ("set_timer", {"seconds": 3600, "message": "Reminder: call home"}),
    "remind me to drink water in 20 minutes": ("set_timer", {"seconds": 1200, "message": "Reminder: drink water"}),
    "lock my computer": ("power", {"action": "lock"}),
    "shut down the pc": ("power", {"action": "shutdown"}),
    "cancel the shutdown": ("power", {"action": "cancel_shutdown"}),
    "go to sleep": ("power", {"action": "sleep"}),
    "what time is it": ("system_info", {"what": "time"}),
    "battery level": ("system_info", {"what": "battery"}),
    "copy that": ("press_keys", {"keys": "ctrl+c"}),
    "press enter": ("press_keys", {"keys": "enter"}),
    "turn off bluetooth": ("switch_wireless", {"device": "bluetooth", "on": False}),
    "switch my Wi-Fi on": ("switch_wireless", {"device": "wifi", "on": True}),
    "turn on dark mode": ("dark_mode", {"on": True}),
    "empty the recycle bin": ("empty_recycle_bin", {}),
    "click": ("mouse_click", {"action": "click"}),
    "double click here": ("mouse_click", {"action": "double_click"}),
    "click on the sign in button": ("click_on", {"name": "sign in"}),
    "click Subscribe": ("click_on", {"name": "Subscribe"}),
    "press the play button": ("click_on", {"name": "play"}),
    "play the first video": ("open_item", {"position": 1, "kind": "video"}),
    "okay play the first one what is on the screen": ("open_item", {"position": 1, "kind": "any"}),
    "OpenWhatsApp": ("open_app", {"name": "WhatsApp"}),
    "Increase brightness by twent": ("set_brightness", {"change": 20}),
    "write hello there": ("type_text", {"content": "hello there"}),
    "Play the second video which is a song": ("open_item", {"position": 2, "kind": "video"}),
    "open the 3rd result": ("open_item", {"position": 3, "kind": "link"}),
    "click on the last link on this page": ("open_item", {"position": -1, "kind": "link"}),
    "open X": ("open_website", {"url": "x.com"}),
    "go to youtube.com": ("open_website", {"url": "youtube.com"}),
    "go to Word": ("window_action", {"action": "switch_to", "name": "Word"}),
    "set brightness to max": ("set_brightness", {"level": 100}),
    "full volume": ("set_volume", {"level": 100}),
    "turn the sound all the way down": ("set_volume", {"level": 0}),
    "volume to half": ("set_volume", {"level": 50}),
    "turn the volume down to 20": ("set_volume", {"level": 20}),
    "skip this one": ("media", {"action": "next"}),
    "play that last one again": ("media", {"action": "previous"}),
    "play the last video": ("open_item", {"position": -1, "kind": "video"}),
    "take me to my downloads": ("open_folder", {"name": "downloads"}),
    "bring up YouTube": ("open_website", {"url": "youtube.com"}),
    "show me the desktop": ("window_action", {"action": "show_desktop"}),
    "snap this window to the left": ("arrange_window", {"side": "left"}),
    "put Chrome on the right half of the screen": ("arrange_window", {"side": "right", "name": "Chrome"}),
    "show my windows side by side": ("arrange_window", {"side": "both"}),
    "make this full screen": ("press_keys", {"keys": "f11"}),
    "go back": ("press_keys", {"keys": "alt+left"}),
    "zoom in a bit": ("press_keys", {"keys": "ctrl+plus"}),
    "reopen the tab I just closed": ("press_keys", {"keys": "ctrl+shift+t"}),
    "close everything except Chrome": ("close_windows", {"keep": "Chrome"}),
    "let me know when it's nine tonight": ("set_alarm", {"time": "9 tonight", "message": "It's 9 tonight now"}),
    "I need to be up by six thirty tomorrow": ("set_alarm", {"time": "6 30 tomorrow in the morning"}),
    "make the page a bit bigger": ("press_keys", {"keys": "ctrl+plus"}),
    "open that tab again, I closed it by mistake": ("press_keys", {"keys": "ctrl+shift+t"}),
    "take me one page back": ("press_keys", {"keys": "alt+left"}),
    "wake me up at seven": ("set_alarm", {"time": "7 in the morning"}),
    "wake me up at seven tomorrow morning": ("set_alarm", {"time": "7 tomorrow morning"}),
    "set an alarm for 6 30 pm": ("set_alarm", {"time": "6 30 pm"}),
    "remind me at 5 pm to call dad": ("set_alarm", {"time": "5 pm", "message": "Reminder: call dad"}),
    "remind me in 5 minutes to call dad": ("set_timer", {"seconds": 300, "message": "Reminder: call dad"}),
    "shut down the computer in 30 minutes": ("power", {"action": "shutdown", "minutes": 30}),
    "restart in an hour": ("power", {"action": "restart", "minutes": 60}),
    "shut down": ("power", {"action": "shutdown"}),
    "restore the last deleted file": ("restore_deleted", {}),
    "mute my microphone": ("microphone", {"on": False}),
    "unmute my mic": ("microphone", {"on": True}),
    "play the sound through my headphones": ("sound_output", {"name": "headphones"}),
    "turn on airplane mode": ("airplane_mode", {"on": True}),
    "turn on night light": ("open_settings", {"page": "night_light"}),
    "make a new text file called ideas": ("create_file", {"name": "ideas"}),
    "read what I copied": ("read_clipboard", {}),
    "what's my IP address": ("system_info", {"what": "ip"}),
    "which program uses the most memory": ("system_info", {"what": "busiest"}),
    "which app is slowing down my laptop": ("system_info", {"what": "busiest"}),
    "what's my graphics card": ("system_info", {"what": "graphics"}),
    "how much RAM do I have": ("system_info", {"what": "memory"}),
    "which programs start with Windows": ("system_info", {"what": "startup"}),
    "how big is my downloads folder": ("folder_info", {"name": "downloads", "what": "size"}),
    "how many files are in my college folder": ("folder_info", {"name": "college", "what": "count"}),
    "what's the newest file in my downloads": ("folder_info", {"name": "downloads", "what": "newest"}),
}
FOR_THE_AI = [
    "open Chrome and search for flights", "open Word then type hello", "open the file with my marks",
    "No, don't search, play the first video", "open the one with the mountains", "open this", "open the second email", "write a new email", "write to my brother", "open the email from the bank", "open my messages",
    "take me to the canteen", "show me the second one", "show me pictures of cats", "show me how to fix this", "bring up the mail from Sam", "half the class was asleep", "the volume of a sphere",
    "why is the sky blue", "go back to sleep", "turn off the light", "print hello", "remind me to call her", "put it in the bag", "don't shut down", "make my screen less harsh",
]


class PhraseTests(unittest.TestCase):
    def test_several_steps(self):
        youtube = ("open_website", {"url": "youtube.com"})
        for text, expected in {
            "open Microsoft Edge and open YouTube": [("open_website", {"url": "youtube.com", "browser": "edge"})],
            "open Chrome, then search for cats and dogs": [("web_search", {"query": "cats and dogs", "browser": "chrome"})],
            "open YouTube and search for cats": [("web_search", {"query": "cats", "site": "youtube"})],
            "open Edge and open YouTube and play Shape of You": [("web_search", {"query": "Shape of You", "site": "youtube", "play": True, "browser": "edge"})],
            "open Spotify and YouTube": [("open_app", {"name": "Spotify"}), youtube],
            "close Edge and Chrome": [("close_app", {"name": "Edge"}), ("close_app", {"name": "Chrome"})],
            "close Chrome, open YouTube and set the volume to 40": [("close_app", {"name": "Chrome"}), youtube, ("set_volume", {"level": 40})],
            "Open Spotify. Open YouTube.": [("open_app", {"name": "Spotify"}), youtube],
            "open YouTube": [youtube], "open YouTube and play the first video": None, "open YouTube and close this window": None,
            "open Edge and": None, "she opened the door and left": None, "open the file and read it": None,
        }.items():
            with self.subTest(text):
                self.assertEqual(phrases.parse_steps(phrases.clean(text)), expected)

    def test_hears_its_name_in_many_ways(self):
        for text in ["Hey Jarvis", "Hey Jervis", "Hey Jerwies", "Hi Jaros", "Jarvis,", "hey javis", "Hey Charvis", "Hey Jarvish"]:
            self.assertTrue(phrases.names_me(text), text)
            self.assertEqual(phrases.clean(text), "", text)
        for text in ["Hey Travis", "Hey Charles", "the service was good", "a good harvest", "two jars of jam", "Hey guys", "she drives us", "yes, boss", "George is here"]:
            self.assertFalse(phrases.names_me(text), text)

    def test_known_phrases(self):
        for text, expected in CASES.items():
            with self.subTest(text):
                self.assertEqual(phrases.parse(phrases.clean(text)), expected)

    def test_left_for_the_ai(self):
        for text in FOR_THE_AI:
            with self.subTest(text):
                self.assertIsNone(phrases.parse(phrases.clean(text)))

    def test_clean(self):
        self.assertEqual(phrases.clean("Hey Jarvis, can you please open Chrome?"), "open Chrome")
        self.assertEqual(phrases.clean("Jarvis. Volume 50, please."), "Volume 50")
        self.assertEqual(phrases.clean("Hey Jarvis."), "")

    def test_address(self):
        for reply, expected in {"Done": "Done, Boss", "Volume is at 40 percent.": "Volume is at 40 percent, Boss.",
                                "Which one?": "Which one, Boss?", "Certainly, Boss.": "Certainly, Boss.", "": ""}.items():
            self.assertEqual(phrases.address(reply, "Boss"), expected)
        self.assertEqual(phrases.address("Done", ""), "Done")

    def test_what_is_about_the_screen(self):
        for text in ["reply to this", "open the email from Priya", "write a new email", "play the one about cooking",
                     "type holiday in the search box up there", "get rid of this email", "I want to hear the song",
                     "No, don't search, play the first video", "I like the old city, open that", "press the blue button"]:
            self.assertIs(phrases.about_screen(text), True, text)
        for text in ["open Chrome and set the volume to 30", "my screen is too dark", "turn the computer off",
                     "which windows do I have open", "delete the file called old notes", "search the web for flights",
                     "lower the sound a bit and skip this song",
                     # Overheard talk must never lead to a click.
                     "yeah I know, my brother said the same thing yesterday", "I'm so tired today",
                     "and then she told him that the train had already left the station",
                     "so the mitochondria is the powerhouse of the cell and that will be on the test"]:
            self.assertIs(phrases.about_screen(text), False, text)
        for text in ["what is the capital of Japan", "when does the next trip leave", "what does this mean",
                     "are you coming for dinner tonight or should we eat without you, mom"]:
            self.assertIsNone(phrases.about_screen(text), text)

    def test_telling_is_not_asking(self):
        for text in ("She closed all the windows because it was cold", "he deleted the whole folder by mistake", "I have a class at nine tomorrow", "the wifi in the hostel is so bad", "my alarm didn't ring today",
                     "I copied the notes from her", "yesterday I slept at midnight", "open your books everyone", "let's meet at four near the gate", "come on, let's go to the canteen", "we should print the report before the deadline", "I ate rice (translated from Telugu: నేను అన్నం తిన్నాను)", "and then he said it's over"):
            self.assertTrue(phrases.is_telling(text), text)
        for text in ("I deleted the wrong file, get it back", "I'm heading out, lock it", "I'm on a plane, kill all the wireless", "the mouse crawls, speed it up", "I need to be up by six", "I want to hear a song", "I can't hear a thing",
                     "my battery dying?", "let's play some music", "let's watch a movie", "let's go to YouTube", "the sound should come out of my headset", "close all the windows", "get rid of this", "what did she say", "open Word and type hello", "no more bluetooth", "take me to my downloads",
                     "my eyes hurt, make everything dark", "Jarvis, the exam is on Friday"):
            self.assertFalse(phrases.is_telling(text), text)
        for text, only in (("my laptop is really slow these days", False), ("the letters are too small to read", False), ("my mouse stopped working last week", True), ("the pointer points to the next node", True), ("the movie was too long", True)):
            self.assertIs(phrases.is_only_told(text), only, text)

    def test_small_talk_is_only_clear_chatting(self):
        for text in ["good morning", "Tell me a joke.", "I'm bored", "are you smarter than me", "how are you today"]:
            self.assertTrue(phrases.is_small_talk(text), text)
        for text in ["yeah I know, my brother said the same thing yesterday", "I'm tired of this, close Word", "how are you going to pay for it",
                     "are you coming for dinner tonight or should we eat without you, mom", "open Chrome", "who are you calling"]:
            self.assertFalse(phrases.is_small_talk(text), text)

    def test_yes_or_no_needs_a_clear_answer(self):
        for text, expected in {"Yes.": True, "Yeah, go ahead": True, "No.": False, "cancel": False,
                               "don't do it": None, "yes no": None, "Thank you.": None, "": None,
                               "I know": None, "yesterday": None}.items():
            with self.subTest(text):
                self.assertEqual(phrases.yes_or_no(text), expected)


class BrowserTests(unittest.TestCase):
    """Which browser is meant, wherever in the sentence it is named. He once opened Classroom in Edge after "in Chrome, not in Edge"."""

    def test_in_that_browser(self):
        classroom = [("open_website", {"url": "classroom.google.com", "browser": "chrome"})]
        for text in ("open Google Classroom in Chrome", "open Google Classroom in Google Chrome itself", "open Google Classroom in Chrome, not in Edge", "not in Edge, open Classroom in Chrome", "go to Classroom on Chrome only",
                     "use Chrome to open Classroom", "open Classroom in Chrome instead of Edge", "open my classroom in chrome browser", "open Chrome and go to Google Classroom"):
            self.assertEqual(phrases.parse_steps(phrases.clean(text)), classroom, text)
        self.assertEqual(phrases.parse_steps("open YouTube in Chrome and open Gmail in Edge"), [("open_website", {"url": "youtube.com", "browser": "chrome"}), ("open_website", {"url": "mail.google.com", "browser": "edge"})])
        self.assertEqual(phrases.parse_steps("open WhatsApp in Chrome"), [("open_website", {"url": "web.whatsapp.com", "browser": "chrome"})])
        self.assertEqual(phrases.parse_steps("open YouTube in the browser"), [("open_website", {"url": "youtube.com"})])
        self.assertEqual(phrases.parse_steps("open a new tab in Chrome")[0], ("window_action", {"action": "switch_to", "name": "Chrome"}))

    def test_the_browser_itself(self):
        for text in ("open Chrome", "don't open Edge, open Chrome", "open Chrome instead of Edge", "open Chrome, not Edge"):
            self.assertEqual(phrases.parse_steps(phrases.clean(text)), [("open_app", {"name": "Chrome"})], text)
            self.assertIsNone(phrases.other_browser("open Chrome"))
        self.assertEqual(phrases.parse_steps("close everything but Chrome"), [("close_windows", {"keep": "Chrome"})])

    def test_only_the_browser_was_wrong(self):
        for text in ("I said Chrome, not Edge", "in Chrome", "open it in Chrome", "no, in Chrome", "Chrome, not Edge", "I meant in Google Chrome"):
            self.assertEqual(phrases.other_browser(text), "chrome", text)
        for text in ("open Chrome", "Chrome", "close Chrome", "I like Chrome", "open YouTube in Chrome", "how do I do that in Chrome"):
            self.assertIsNone(phrases.other_browser(text), text)

    def test_always(self):
        for text in ("always open websites in Chrome", "use Chrome from now on", "make Chrome my default browser", "from now on, open everything in Chrome", "always use Chrome"):
            self.assertEqual(phrases.parse_steps(phrases.clean(text)), [("set_browser", {"browser": "chrome"})], text)

    def test_questions_about_a_browser_stay_whole(self):
        for text in ("how do I clear the history in Chrome", "type hello in Chrome", "search how to add extensions in Chrome"):
            self.assertEqual(phrases.which_browser(text), (None, text))


class NameFirstTests(unittest.TestCase):
    def test_the_name_before_the_verb(self):
        for text, step in {"Microsoft Edge & Close": ("close_app", {"name": "Microsoft Edge"}), "Chrome and close": ("close_app", {"name": "Chrome"}), "YouTube close": ("close_app", {"name": "YouTube"}), "WhatsApp open": ("open_app", {"name": "WhatsApp"}),
                           "Google Classroom open": ("open_website", {"url": "classroom.google.com"})}.items():
            self.assertEqual(phrases.parse_steps(phrases.clean(text)), [step], text)
        self.assertIsNone(phrases.parse_steps("the shop is close"))


if __name__ == "__main__":
    unittest.main()
