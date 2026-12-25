"""Commands in Telugu as the speech model writes them, and answers in Telugu. No sound or models."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import phrases, telugu


class CommandTests(unittest.TestCase):
    def test_commands_become_english_ones(self):
        for said, meant in {
            "YouTube open cheyyi": "open youtube", "Chrome close chey": "close chrome", "volume penchu": "volume up", "volume koncham tagginchu": "volume down", "volume yabhai cheyyi": "volume 50",
            "brightness tagginchu": "brightness down", "Bluetooth on cheyyi": "turn on bluetooth", "WiFi off chey": "turn off wifi", "screenshot teesuko": "take a screenshot", "song pause chey": "pause",
            "next song play cheyyi": "next song", "mute cheyyi": "mute", "ee window close cheyyi": "close this window", "aidu nimishalaku timer pettu": "set a timer for 5 minutes",
            "Dark mode, on cheyyi": "turn on dark mode", "YouTube lo Telugu songs play cheyyi": "play telugu songs on youtube", "computer lock cheyyi": "lock the computer",
            "Google lo cricket score search cheyyi": "search for cricket score", "samayam entha": "what time is it", "vinadam aapu": "stop listening"}.items():
            self.assertEqual(telugu.to_english(said), meant, said)
            self.assertTrue(phrases.parse_steps(phrases.clean(meant)) or phrases.is_goodbye(meant), meant)

    def test_odd_spellings_are_compared_by_sound(self):
        """All of these were really written down by the speech model."""
        for said, meant in {"Velo turu tagginchu": "brightness down", "chabdom tagginchu": "volume down", "Pata Aapu": "pause", "Tervati Pata": "next song", "battery yantta undi": "battery",
                            "volume conchon tagginchu": "volume down", "Samai aminti": "what time is it", "ee kittiki umus ee": "close this window", "Repu, weather yelda, untaundi": "what is the weather tomorrow"}.items():
            self.assertEqual(telugu.to_english(said), meant, said)

    def test_up_and_down_are_never_mixed_up(self):
        for thing in ("volume", "sound", "shabdam", "brightness", "veluturu"):
            for word in ("penchu", "penchandi", "pinchu"):
                self.assertTrue(telugu.to_english(f"{thing} {word}").endswith("up"), (thing, word))
            for word in ("tagginchu", "tagginchandi", "taginchu", "thagginchu"):
                self.assertTrue(telugu.to_english(f"{thing} {word}").endswith("down"), (thing, word))

    def test_two_commands_at_once(self):
        meant = telugu.to_english("Word open cheyyi, volume tagginchu")
        self.assertEqual([name for name, _ in phrases.parse_steps(meant)], ["open_app", "set_volume"])

    def test_talk_is_not_a_command(self):
        for said in ("Vadoo Rebu, Vastanu, Annadu", "Nenu annam tinnanu", "Amma market ki vellindi", "ee cinema chala bhaagundi", "Nuvvu ekkada unnavu", "phone charging aipoyindi", "Naa pennu itu ivvu",
                     "the harvest was good this year", "I have a class at 9 tomorrow", "she closed the door and left", "open the third video"):
            self.assertIsNone(telugu.to_english(said), said)

    def test_the_ai_gets_english_words(self):
        self.assertIsNone(telugu.to_english("Chrome lo kotta page chupinchu"))
        self.assertEqual(telugu.gloss("Chrome lo kotta page chupinchu"), "chrome in new page show")
        for said in ("Nenu annam tinnanu", "I have a class at 9 tomorrow", "ee cinema chala bhaagundi"):
            self.assertIsNone(telugu.gloss(said), said)


class DictionaryTests(unittest.TestCase):
    def test_commands_in_telugu_letters(self):
        for said, english in {
            "కంప్యూటర్ని ఆఫ్ చెయ్యి": "shut down the computer", "కంప్యూటర్ లాక్ చెయ్యి": "lock the computer", "కంప్యూటర్ రీస్టార్ట్ చెయ్యి": "restart the computer", "నాకు నోట్ ప్యాడు కావాలి తెరువు": "open notepad",
            "వార్డు మూసేసి యూట్యూబ్ తెరువు": "close word and open youtube", "వర్డు ఓపెన్ చేసి వాల్యూం తగ్గించు": "open word and turn volume down", "వాల్యూం కొంచెం పెంచండి": "volume up", "వాల్యూమ్ ఇరవై ఐదు చెయ్యి": "volume 25",
            "సౌండ్ ఫుల్ పెట్టు": "volume maximum", "వెలుగు పెంచు": "brightness up", "బ్లూటూత్ ని ఆపే": "turn off bluetooth", "నా డౌన్లోడ్స్ చూపించు": "show me downloads", "అరగంటకి టైమర్ పెట్టు": "set a timer for 30 minutes",
            "ఈ రోజు వాతావరణం ఎలా ఉంది": "what is the weather", "రేపు వెదర్ ఎలా ఉంటుంది": "what is the weather tomorrow", "పాట మార్చు": "next song", "ఇంక చాలు": "stop listening"}.items():
            self.assertEqual(telugu.by_heart(said), english, said)

    def test_words_that_run_together(self):
        for said, english in {"నీ ఊరి చెయ్యి": "mute", "న ఊడి చెయ్యి": "mute", "మీయు చెయ్యి": "mute", "బ్లూటూత్ నీ నాపే": "turn off bluetooth", "వైప్పై ఆపు చెయ్యి": "turn off wifi", "వై పై ఆఫ్ చెయ్యి": "turn off wifi", "స్టీన్ నిల్లాక్ చేసే": "lock the computer", "వై పై ఆఫర్ చెయ్యి": "turn off wifi", "సాన్ పాత్ చెయ్": "pause", "క్రోముఖలోజు చెయ్యి": "close chrome", "ఎడ్జిక్కులో చెయ్యి": "close edge"}.items():
            self.assertEqual(telugu.by_heart(said), english, said)
        for said in ("నీ ఊరు ఎక్కడ", "నీ పని చెయ్యి", "మీరు చెయ్యి", "మీ ఇల్లు ఎక్కడ"):
            self.assertIsNone(telugu.by_heart(said), said)

    def test_one_unknown_word_is_enough_to_leave_it(self):
        for said in ("తలుపు మూసెయ్యి", "పుస్తకం తెరువు", "ఫ్యాన్ ఆపు", "లైట్ ఆఫ్ చెయ్యి", "టీవీ సౌండ్ తగ్గించు", "వర్డ్ మూసెయ్యి వద్దు", "ఫోన్ లాక్ చెయ్యి", "సౌండ్ ఎక్కువగా ఉంది", "క్రోముల్లో కొత్త టాబ్ ఓపెన్ చెయ్యి", "పాట బాగుంది", ""):
            self.assertIsNone(telugu.by_heart(said), said)

    def test_off_is_never_taken_for_lock(self):
        self.assertEqual(telugu.to_english("computer ne off cheyyi"), "shut down the computer")
        self.assertIsNone(telugu.to_english("computer nì, aapu cheyyi"))  # Not sure enough for a shutdown, and surely not "lock".
        self.assertEqual(telugu.to_english("computer lock cheyi"), "lock the computer")


class AnswerTests(unittest.TestCase):
    def test_usual_answers_are_in_telugu(self):
        for english in ("I'll be right here, Boss", "Sorry, I didn't catch that. Say it again?", "It's 6:05 PM", "It's 12:00 AM, Boss", "Battery is at 80 percent, charging", "Timer set for 5 minutes", "Your timer is done", "Okay, I left it alone"):
            self.assertTrue(telugu.is_telugu(telugu.answer(english) or ""), english)

    def test_never_says_less_than_the_english_answer(self):
        self.assertIsNone(telugu.answer("Timer set for 1 hour 30 minutes"))
        self.assertIsNone(telugu.answer("It's 21 degrees now in Hyderabad"))
        self.assertIn("80", telugu.answer("Battery is at 80 percent"))
        self.assertNotEqual(telugu.answer("Battery is at 80 percent"), telugu.answer("Battery is at 80 percent, charging"))


if __name__ == "__main__":
    unittest.main()
