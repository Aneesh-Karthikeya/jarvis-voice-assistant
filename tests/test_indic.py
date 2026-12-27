"""Free speech in Telugu: what surrounds the models. Uses no models or sound."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import indic, telugu


class EarTests(unittest.TestCase):
    def ear(self, steps):
        """An ear whose model hears these pieces, one every 40 ms, after a lead-in of one second."""
        ear = indic.Ear.__new__(indic.Ear)
        ear._pieces, ear._lead = ["<unk>", "▁నమ", "▁వా", "ల్యూమ్", "▁పెంచు", "<blk>"], np.zeros(16000, np.int16)
        chances = np.full((len(steps), 6), np.log(0.02), np.float32)
        chances[np.arange(len(steps)), steps] = np.log(0.9)
        ear._model = mock.Mock(run=lambda *_: [chances[None]])
        return ear

    def test_the_lead_in_is_cut_off_and_repeated_steps_count_once(self):
        words, sure = self.ear([5, 1, 1, 5] + [5] * 21 + [2, 2, 3, 5, 5, 4, 4, 5]).write(np.ones(16000, np.int16))
        self.assertEqual(words, "వాల్యూమ్ పెంచు")
        self.assertAlmostEqual(sure, 0.9, places=2)

    def test_silence_is_nothing(self):
        self.assertEqual(self.ear([5] * 40).write(np.zeros(16000, np.int16)), ("", 0.0))

    def test_features_have_the_shape_the_model_expects(self):
        found = indic.features((np.sin(np.arange(16000) / 5) * 8000).astype(np.int16))
        self.assertEqual((found.shape, found.dtype), ((1, 80, 101), np.float32))
        np.testing.assert_allclose(found.mean(axis=2), 0, atol=1e-3)


class TranslatorTests(unittest.TestCase):
    def translator(self, to_english, answer):
        translator = indic.Translator.__new__(indic.Translator)
        translator._to_english, translator._spell = to_english, mock.Mock(encode=lambda text, out_type: text.split())
        translator._model = mock.Mock(translate_batch=mock.Mock(return_value=[mock.Mock(hypotheses=[answer])]))
        return translator

    def test_telugu_goes_in_as_devanagari_and_comes_out_as_telugu(self):
        to = self.translator(True, ["▁set", "▁it", "▁to", "▁seven", "▁a", ".", "▁m", ".", "▁,", "▁ok"])
        self.assertEqual(to.translate("వెలుగు పెంచు"), "set it to seven am, ok")
        self.assertEqual(to._model.translate_batch.call_args[0][0], [["tel_Telu", "eng_Latn", "वॆलुगु", "पॆंचु"]])
        self.assertEqual(self.translator(False, ["▁वॆलुगु", "▁24"]).translate("light 24"), "వెలుగు 24")

    def test_file_names_are_not_translated(self):
        both = indic.Telugu.__new__(indic.Telugu)
        both._from_english = mock.Mock(translate=lambda text: "తెలుగు")
        self.assertIsNone(both.say("Delete the file notes.txt"))
        self.assertIsNone(both.say("Opening youtube.com"))
        self.assertEqual(both.say("It will rain tomorrow."), "తెలుగు")


class CityTests(unittest.TestCase):
    def test_a_city_keeps_its_name(self):
        self.assertEqual(indic.keep_city("హైదరాబాదులో వాతావరణం ఎలా ఉంది", "what is the weather like in new york"), "what is the weather like in Hyderabad")
        self.assertEqual(indic.keep_city("విజయవాడలో వాతావరణం", "weather in Vijayawada"), "weather in Vijayawada")
        self.assertEqual(indic.keep_city("వాతావరణం ఎలా ఉంది", "what is the weather like in Delhi"), "what is the weather like in Delhi")
        self.assertEqual(indic.keep_city("హైదరాబాద్ నుంచి ముంబై", "from London to Mumbai"), "from London to Mumbai")  # Two cities: not sure which.


class AnswerTests(unittest.TestCase):
    def test_only_a_clear_yes_is_a_yes(self):
        for text in ("అవును", "సరే", "అవును చెయ్యి", "చెయ్యి"):
            self.assertTrue(indic.yes_or_no(text), text)
        for text in ("వద్దు", "చెయ్యి వద్దు", "కాదు", "ఆపు"):
            self.assertIs(indic.yes_or_no(text), False, text)
        for text in ("", "సరే కానీ రేపు వెళ్దాం", "వాడు రేపు వస్తాను అన్నాడు"):
            self.assertIsNone(indic.yes_or_no(text), text)

    def test_a_few_unsure_words_are_not_enough(self):
        self.assertTrue(indic.is_clear("ఇక్కడ చాలా చీకటిగా ఉంది", 0.8))
        self.assertFalse(indic.is_clear("కవోమ చెయ్యి", 0.75))
        self.assertFalse(indic.is_clear("నువ్వు", 0.99))


class KeepTests(unittest.TestCase):
    """What the translator loses, taken from the Telugu words."""

    def test_the_exact_time(self):
        for words, english, right in (("అలారం పెట్టు ఉదయం ఆరున్నరకి", "set an alarm for six am", "set an alarm for 6:30 am"), ("ఎనిమిదింపావుకి అలారం పెట్టు", "set an alarm for eight thirty", "set an alarm for 8:15"),
                                      ("పావు తక్కువ ఏడుకి అలారం పెట్టు", "set an alarm for quarter to seven", "set an alarm for 6:45"), ("పదిన్నరకి అలారం పెట్టు", "set an alarm for ten thirty", "set an alarm for 10:30"),
                                      ("పదకొండున్నరకి గుర్తు చెయ్యి", "remind me at 11:30 pm", "remind me at 11:30"), ("రెండున్నర గంటలు టైమర్ పెట్టు", "set a timer for two and a half hours", "set a timer for two and a half hours"),
                                      ("ఆరు గంటలకి అలారం పెట్టు", "set an alarm for six", "set an alarm for six"), ("సాయంత్రం ఐదు గంటలకి", "at five pm", "at five pm")):
            self.assertEqual(indic.keep_time(words, english), right, words)

    def test_up_or_down(self):
        for words, english in {"ఈ శబ్దం చాలా ఎక్కువగా ఉందీ తగ్గించు": "volume down", "సౌండ్ తక్కువగా ఉంది పెంచు": "volume up", "ఇక్కడ చాలా చీకటిగా ఉంది, స్క్రీన్ వెలుగు పెంచు": "brightness up", "వాల్యూమ్ ఎనభై కి పెంచు": None, "ధర తగ్గించు": None,
                               "వర్డ్ ఓపెన్ చేసి వాల్యూమ్ తగ్గించు": None, "టీవీ సౌండ్ తగ్గించు": None}.items():
            self.assertEqual(indic.up_or_down(words), english, words)

    def test_the_language(self):
        self.assertEqual(indic.keep_language("తెలుగు పాటలు ప్లే చెయ్యి", "play tamil songs"), "play Telugu songs")
        self.assertEqual(indic.keep_language("తెలుగు నుంచి హిందీ లోకి", "from Telugu to Hindi"), "from Telugu to Hindi")

    def test_a_song_by_name_is_not_the_next_song(self):
        for words, english in (("కిస్ సిట్ సాంగ్ ప్లే చెయ్యి", "play కిస్ సిట్"), ("ప్లే శ్రీవల్లి", "play శ్రీవల్లి"), ("ప్లే బుట్ట బొమ్మ సాన్", "play బుట్ట బొమ్మ"), ("యూట్యూబ్ లో అరిజిత్ సింగ్ సాంగ్స్ ప్లే చెయ్యి", "play అరిజిత్ సింగ్ songs"), ("శ్రీవల్లి పాట పెట్టు", "play the song srivalli")):  # YouTube finds names in Telugu letters.
            self.assertEqual(indic.keep_song(words, "Next song"), english)
        for words in ("నెక్స్ట్ సాంగ్ ప్లే చెయ్యి", "తర్వాతి పాట పెట్టు", "ఈ పాట ప్లే చెయ్యి", "తెలుగు పాటలు ప్లే చెయ్యి", "యూట్యూబ్ లో తెలుగు సాంగ్స్ ప్లే చెయ్యి", "థర్డ్ వీడియో ప్లే చెయ్యి", "వీడియో ప్లే చెయ్యి", "క్రికెట్ స్కోర్ చూపించు"):
            self.assertEqual(indic.keep_song(words, "whatever it was"), "whatever it was", words)

    def test_a_name_and_its_kind_written_as_one_word(self):
        for words, better in (("మాయామెయిల్ ఓపెన్ చెయి", "మాయా మెయిల్ ఓపెన్ చెయి"), ("పుష్పసాంగ్ ప్లే చెయి", "పుష్ప సాంగ్ ప్లే చెయి"), ("యూని టుూ ఓపెన్ చెయ్యి", "యూనిట్ టూ ఓపెన్ చెయ్యి"), ("యూనిట్టు ఓపెన్ చెయి", "యూనిట్ టూ ఓపెన్ చెయి"), ("వాలరెంటోపెన్ చెయ్యి", "వాలరెంట్ ఓపెన్ చెయ్యి"), ("డిస్కార్డ్ యాపోపం చెయ్యి", "డిస్కార్డ్ యాప్ ఓపెన్ చెయ్యి"), ("జీమెయిల్ ఓపెన్ చెయ్యి", None), ("ఈమెయిల్ రాయి", None), ("వీడియో ప్లే చెయ్యి", None)):
            self.assertEqual(telugu.apart(words), better or words)


if __name__ == "__main__":
    unittest.main()
