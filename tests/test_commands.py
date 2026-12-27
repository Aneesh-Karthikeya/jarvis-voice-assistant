"""Common commands by their sound: what two ears wrote down, neither of them right."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import commands, phrases


class CommandTests(unittest.TestCase):
    def test_every_one_is_understood_by_the_rules(self):
        for command, sound in commands.catalog():
            self.assertTrue(phrases.parse_steps(command) or phrases.is_goodbye(command), command)
            self.assertGreater(len(sound), 2, command)

    def test_as_it_was_really_heard(self):
        for hearings, command in ((("Data Relayable", "బ్యాటరీ లెవెల్"), "battery level"), (("Part of the Music", "పాదు ద మ్యూజిక్"), "pause the music"), (("", "ఓపెం ఇమ్ స్టాగ్రా"), "open instagram"), (("Stroll down", "స్ప్రోల్ డౌమ్"), "scroll down"),
                                  (("Decrease the break name", "దక్రీజ్ ద బ్రైట్ న"), "decrease the brightness"), (("Open set-in", "ఓపెన్ సెట్టిన్"), "open settings"), (("Fold the volume", "పుల్ళ వాల్యుం", "Full volume"), "full volume"), (("What time we zip?", "వాట్ టైం విీజిప్"), "what time is it")):
            self.assertEqual(commands.certain(*hearings), command, hearings)

    def test_the_apps_on_this_pc(self):
        self.addCleanup(commands.know_apps, [])
        self.assertEqual(commands.certain("Open Valerant", "ఓపెన్ వాలరెంట్"), "")
        commands.know_apps(["VALORANT", "Discord", "Uninstall Discord", "Jarvis", "Windows Security", "Git FAQs (Frequently Asked Questions)", "Python 3.12 (64-bit)"])
        self.assertEqual(commands._installed, ("discord", "python", "valorant"))
        self.assertEqual((commands.certain("Open Valerant", "ఓపెన్ వాలరెంట్"), commands.certain("Open discard", "ఓపెన్ డిస్కార్డ్"), commands.certain("Open the assignment", "ఓపెన్ ద అసైన్మెంట్")), ("open valorant", "open discord", ""))

    def test_what_two_ears_make_of_an_accent(self):
        for hearings, command in ((("Scroll down", "కళ డావు"), "scroll down"), (("Gobia", ""), "go back"), (("Gobyan", "గో బ్యా"), "go back"), (("Oopim, Edi, and Oopim, YouTube", "ఓపెం ఎడి అండ ఓపెం యూట్యూబ్"), "open edge and open youtube"),
                                  (("Bread and butter", "బ్రెడ్ అండ్ బటర్"), ""), (("Go buy milk", "గో బై మిల్క్"), "")):
            self.assertEqual(commands.certain(*hearings) or commands.several(*hearings), command, hearings)

    def test_mute_in_telugu(self):
        for hearings, command in ((("Mute G", ""), "mute"), (("Mute jay.", "మ్యూట్"), "mute"), (("Mute Edge", ""), ""), (("Mute G and sing", ""), "")):
            self.assertEqual(commands.certain(*hearings), command, hearings)

    def test_on_and_off_are_opposites(self):
        for one, other, against in (("Turn on WiFi", "టర్న్ ఆఫ్ వైఫై", True), ("Turn on WiFi", "టర్న్ ఆన్ వైఫై", False), ("Turn off Bluetooth", "టర్న్ ఆన్ బ్లూటూత్", True), ("Turn off Bluetooth", "ట బ్లూటూత్", False), ("Turn on WiFi", "turn off wifi", True)):
            self.assertEqual(commands.other_way(one, other), against, (one, other))
        self.assertTrue(commands.switches("Turn on WiFi"))
        self.assertFalse(commands.switches("Open Word on the left"))

    def test_any_app_in_telugu(self):
        self.addCleanup(commands.know_apps, [])
        commands.know_apps(["VALORANT", "Discord", "Copilot"])
        for words, command in (("లింక్డ్ ఇన్ యాప్ ఓపెన్ చెయ్యి", "open linkedin"), ("LinkedIn aap open cheyyi", "open linkedin"), ("వాలరెంట్ ఓపెన్ చెయ్యి", "open valorant"), ("కోపైలట్ తెరువు", "open copilot"), ("స్పాటిఫై క్లోజ్ చెయ్యి", "close spotify"),
                               ("తలుపు ఓపెన్ చెయ్యి", ""), ("డోర్ క్లోజ్ చెయ్యి", ""), ("పుస్తకం తెరువు", ""), ("అటెండెన్స్ ఓపెన్ చెయ్యి", ""), ("ల్యాబ్ రికార్డ్ ఓపెన్ చెయ్యి", ""), ("నువ్వు ఎక్కడ ఉన్నావు", ""),
                               ("వాల రెంట్ ఓపెన్ చెయ్యి", "open valorant"), ("ప్లింక్డ్ ఇన్ ఫ్ ఓపెన్ చెయి", "open linkedin"), ("ఎస్యన్ అసైన్మెంటు ఓపెన్ చెయ్యి", ""), ("యూనిట్ సిక్స్ నోట్స్ ఓపెన్ చెయ్యి", ""),
                               ("లింటెయిన్యాప్ ఓపెన్ చెయ్యి", "open linkedin"), ("లింటయన్నియాప్ ఓపెన్ చెయ్యి", "open linkedin"), ("వాలా రెంట పెన్ చెయ్యి", "open valorant"), ("ప్లాడ్ యాప్ ఓపెన్ చెయి", ""), ("పెన్ ఓపెన్ చెయ్యి", ""), ("అమెజాన్ మెయిల్ ఓపెన్ చెయ్యి", ""),
                               ("ఎడ్జ్ లో కాదు క్రోమ్ లో జీమెయిల్ ఓపెన్ చెయ్యి", "")):
            self.assertEqual(commands.in_telugu(words), command, words)

    def test_two_ears_that_agree(self):
        for one, other, same in (("Volume 45", "వాల్యూమ్ ఫార్టీ ఫైవ్", True), ("Open Edge", "ఓపెన్ ఎడ్జ్", True), ("Volume 5", "వాల్యూమ్ పెంచు", False), ("Mute", "మ్యూట్ చెయ్యి", False), ("Open YouTube", "యూట్యూబ్ ఓపెన్ చెయ్యి", False), ("", "", False)):
            self.assertEqual(commands.agree(one, other), same, one)

    def test_words_that_come_out_wrong_again_and_again(self):
        for hearings, command in ((("Warping Chrome", ""), "open chrome"), (("Voping YouTube", ""), "open youtube"), (("Mew", "మీ ఊ"), "mute"), (("Newt", ""), "mute"), (("A newt is an animal", ""), ""), (("Warp speed", ""), "")):
            self.assertEqual(commands.certain(*hearings), command, hearings)

    def test_what_only_begins_like_a_command(self):
        for hearings in (("Summarize this page", "సమరైజ్ దిస్ పేజ్"), ("Rise this page", "సమరైజ్ దిస్ పేజ్"), ("Close the deal", "క్లోజ్ ద డీల్"), ("Open, Amma chaat", "ఓపెన్ అమ్మ చాట్"), ("Open Sigh, Teja Chat", "ఓపెన్ సాయి తేజచాటు"), ("Open Karthik chart", "ఓపెన్ కార్తీక్ చాట్"), ("Play Butta Buma San", "ప్లే బుట్ట బొమ్మ సాన్"), ("", "వాల్యూమ్ పెంచు"), ("Did you finish the assignment", ""),
                         ("", ""), ("Pass me the charger when you are done", ""), ("", "క్రోమ్ క్లోజ్ చెయ్యి"), ("", "నువ్వు ఎక్కడ ఉన్నావు"), ("The bus was late again", "")):
            self.assertEqual(commands.certain(*hearings), "", hearings)


if __name__ == "__main__":
    unittest.main()
