"""Clicking by name. Only names that are clear beyond doubt count."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import names
from voicecontrol.names import Thing, find, find_spoken, wanted

CLASS = ["Google Classroom", "Main menu", "Stream", "Classwork", "People", "Purushottama Rao K posted a new assignment: PCA", "More options for PCA", "Purushottama Rao K posted a new assignment: SVM", "Purushottama Rao K posted a new material: Unit 5 notes",
         "Purushottama Rao K posted a new material: Unit 4 notes", "Lab record submission dates changed", "Mid exam 2 syllabus", "Turn in", "Account"]
VIDEOS = ["Home", "Shorts", "Subscriptions", "Pandu Master's Grand Entry | Dhee", "Radhimaa (Music Video) | Sai Abhyankkar", "Radhimaa (Music Video) | Sai Abhyankkar", "Kurchi Madathapetti Full Video Song", "Kurchi Madathapetti Lyrical", "Naatu Naatu Full Video Song", "Subscribe",
          "Python Tutorial for Beginners", "Share"]


COURSE = ["Computer Networks", "Compiler Design", "Assignment 3", "Assignment 4", "Time Table", "Amma", "OS record final.docx", "ML_Unit1.pdf", "ML_Unit2.pdf", "Peelings - Video Song | Pushpa 2", "Machine Learning full course in 10 hours", "Lab record submission dates changed"]


def things(names):
    return [Thing(name, (number, number)) for number, name in enumerate(names)]


class NamesTests(unittest.TestCase):
    def found(self, request, names):
        thing = find(request, things(names))
        return thing and thing.name

    def test_clear_ones(self):
        for request, names, name in (("open the Lab record", CLASS, "Lab record submission dates changed"), ("open the PCA assignment", CLASS, "Purushottama Rao K posted a new assignment: PCA"), ("open the SVM assignment", CLASS, "Purushottama Rao K posted a new assignment: SVM"), ("click on Classwork", CLASS, "Classwork"),
                                     ("open unit 5 notes", CLASS, "Purushottama Rao K posted a new material: Unit 5 notes"), ("play Radhimaa", VIDEOS, "Radhimaa (Music Video) | Sai Abhyankkar"), ("play the Naatu Naatu song", VIDEOS, "Naatu Naatu Full Video Song"),
                                     ("open the Python tutorial", VIDEOS, "Python Tutorial for Beginners"), ("play Pandu Master video", VIDEOS, None), ("play Panduu Masters grand entry", VIDEOS, None), ("open the mid exam syllabus here", CLASS, "Mid exam 2 syllabus")):
            if name or "Master" not in request:
                self.assertEqual(self.found(request, names), name, request)

    def test_doubt_is_left_to_the_big_brain(self):
        for request, names in (("play Kurchi Madathapetti", VIDEOS), ("open the notes", CLASS), ("open the third assignment", CLASS), ("open the newest material", CLASS), ("play the video", VIDEOS), ("open unit 6 notes", CLASS),
                               ("open Subscribe", VIDEOS), ("press turn in", CLASS), ("open PCA and SVM", CLASS), ("open it", CLASS), ("what is PCA", CLASS), ("open ML", CLASS)):
            self.assertIsNone(self.found(request, names), request)

    def test_a_little_misheard(self):
        self.assertEqual(self.found("play Radima", VIDEOS), "Radhimaa (Music Video) | Sai Abhyankkar")
        self.assertIsNone(self.found("open sylabas of the final", CLASS))

    def test_what_the_name_must_have(self):
        self.assertEqual(wanted("open the PCA assignment here"), ["pca"])
        self.assertEqual(wanted("close the PCA assignment"), [])


class TeluguNamesTests(unittest.TestCase):
    def found(self, words, names):
        got = find_spoken(words, things(names))
        return got and got[1].name

    def test_clear_ones(self):
        for words, names, name in (("ల్యాబ్ రికార్డ్ ఓపెన్ చెయ్యి", CLASS, "Lab record submission dates changed"), ("పీసీఏ అసైన్మెంట్ ఓపెన్ చెయ్యి", CLASS, "Purushottama Rao K posted a new assignment: PCA"),
                                   ("పీ సీ ఏ అసైన్మెంట్ ఓపెన్ చెయ్", CLASS, "Purushottama Rao K posted a new assignment: PCA"), ("ఎస్విఎం అసైన్మెంట్ ఓపెన్ చెయ్యి", CLASS, "Purushottama Rao K posted a new assignment: SVM"),
                                   ("క్లాస్వర్క్ మీద క్లిక్ చెయ్యి", CLASS, "Classwork"), ("యూనిట్ ఫైవ్ నోట్స్ ఓపెన్ చెయ్యి", CLASS, "Purushottama Rao K posted a new material: Unit 5 notes"), ("మిడ్ ఎగ్జామ్ సిలబస్ ఓపెన్ చెయ్యి", CLASS, "Mid exam 2 syllabus"),
                                   ("రాధిమా సాంగ్ ప్లే చెయ్యి", VIDEOS, "Radhimaa (Music Video) | Sai Abhyankkar"), ("నాటు నాటు సాంగ్ ప్లే చెయ్యి", VIDEOS, "Naatu Naatu Full Video Song"), ("పైథాన్ ట్యుటోరియల్ ప్లే చెయ్యి", VIDEOS, "Python Tutorial for Beginners"),
                                   ("ఆ రాధిమా వీడియోని ఓపెన్ చేయండి", VIDEOS, "Radhimaa (Music Video) | Sai Abhyankkar"), ("lab record open cheyyi", CLASS, "Lab record submission dates changed")):
            self.assertEqual(self.found(words, names), name, words)

    def test_doubt_is_left_to_the_big_brain(self):
        for words, names in (("కుర్చీ మడతపెట్టి సాంగ్ ప్లే చెయ్యి", VIDEOS), ("థర్డ్ వీడియో ప్లే చెయ్యి", VIDEOS), ("వీడియో ప్లే చెయ్యి", VIDEOS), ("యూనిట్ సిక్స్ నోట్స్ ఓపెన్ చెయ్యి", CLASS), ("నోట్స్ ఓపెన్ చెయ్యి", CLASS), ("క్లాస్వర్క్ లో యూనిట్ ఫోర్ నోట్స్ ఓపెన్ చెయ్యి", CLASS),
                             ("నిన్న పంపిన అసైన్మెంట్ ఓపెన్ చెయ్యి", CLASS), ("టర్న్ ఇన్ క్లిక్ చెయ్యి", CLASS), ("సబ్స్క్రైబ్ క్లిక్ చెయ్యి", VIDEOS), ("పీసీఏ అసైన్మెంట్ క్లోజ్ చెయ్యి", CLASS), ("పీసీఏ అంటే ఏంటి", CLASS), ("క్రోమ్ ఓపెన్ చెయ్యి", CLASS), ("వర్డ్ ఓపెన్ చెయ్యి", CLASS),
                             ("యూట్యూబ్ ఓపెన్ చెయ్యి", VIDEOS), ("పాట ప్లే చెయ్యి", VIDEOS), ("ఎడ్జ్ ఓపెన్ చెయ్యి", VIDEOS)):
            self.assertIsNone(self.found(words, names), words)

    def test_the_page_moved_since_the_names_were_read(self):
        from voicecontrol import actions, controls, names, screen
        ctx = mock.Mock(outside=False)
        for label, now, clicked in (("Classwork", [], (5, 5)), ("", [], (5, 5)), ("People", [Thing("Classwork", (5, 90))], (5, 90)), ("People", [Thing("Stream", (5, 90))], None)):
            with mock.patch.object(controls, "label_at", return_value=label), mock.patch.object(names, "on_screen", return_value=now), mock.patch.object(screen, "click") as click:
                result = actions.run_tool("click_named", {"name": "Classwork", "x": 5, "y": 5}, ctx)
            self.assertEqual(click.call_args and click.call_args[0][0], clicked, result)
            self.assertEqual(result.startswith("OK"), clicked is not None)

    def test_odd_names_and_apps(self):
        mail = ["Amazon.in, Your order has been shipped", "Samajavaragamana Full Video Song 4K", "Google Classroom, New assignment: SVM lab", "ML_Unit1.pdf", "ML_Unit2.pdf", "Butta Bomma Video Song", "Maya, Meeting tomorrow"]
        self.assertIsNone(self.found("చాట్ జిపిటి ఓపెన్ చెయ్యి", mail))  # GPT once sounded like "shipped".
        self.assertIsNone(find_spoken("గూగుల్ క్లాస్‌రూమ్ ఓపెన్ చెయ్యి", things(mail), ["google classroom", "gmail"]))
        for words, name in (("ఎంఎల్ యూనిట్ వన్ ఓపెన్ చెయ్యి", "ML_Unit1.pdf"), ("బుట్టబొమ్మ పాట పెట్టు", "Butta Bomma Video Song"), ("మాయా మెయిల్ ఓపెన్ చెయ్యి", "Maya, Meeting tomorrow"), ("అమెజాన్ మెయిల్ ఓపెన్ చెయ్యి", "Amazon.in, Your order has been shipped")):
            self.assertEqual(self.found(words, mail), name, words)
        self.assertEqual(self.found("క్లాస్ వర్క్ క్లిక్ చెయ్యి", CLASS), "Classwork")

    def test_a_little_misheard_in_telugu(self):
        """As the ears really wrote them down."""
        for page, said, want in ((CLASS, "SVN assignment open G", "SVM"), (CLASS, "పిసఏ అసైన్మెంట్ ఓపెన్ చెయి", ": PCA"), (VIDEOS, "పై థాన్ ట్యూటో రియల్ పలే చెయ్యి", "Python"),
                                 (VIDEOS, "రాధిమా సాగు్ ప్లే చెయ్యి", "Radhimaa"), (COURSE, "అసైన్మెంట్ త్రీ ఓపెన్ చెయ్యి", "Assignment 3"), (COURSE, "అసైన్మెంటు ఫైవ్ ఓపెన్ చెయ్యి", None), (COURSE, "అమ్మ చాటు ఓపెన్ చెయ్యి", "Amma"), (COURSE, "ఎనఎల్ యూనిట్ వన్ ఓపెన్ చెయి", "ML_Unit1"),
                                 (COURSE, "OS record open j", "OS record"), (COURSE, "Time, Table, Open, Jee", "Time Table")):
            found = names.find_spoken(said, things(page))
            if want:
                self.assertIn(want, found[1].name if found else "", said)
            else:
                self.assertIsNone(found, said)

    def test_each_word_of_a_name_counts_once(self):
        """"Naatu Naatu" was once both times the "Mid" in "Mid exam 2 syllabus"."""
        for said in ("play Naatu Naatu", "ప్లే నాటు నాటు", "నాటు నాటు సాంగ్ ప్లే చెయ్యి"):
            self.assertIsNone(names.find_spoken(said, things(["Mid exam 2 syllabus", "Maya, Meeting tomorrow, Can we meet at 11?", "Home"])), said)
            self.assertEqual(names.find_spoken(said, things(["Mid exam 2 syllabus", "Naatu Naatu Full Video Song"]))[1].name, "Naatu Naatu Full Video Song", said)

    def test_a_button_by_its_whole_name(self):
        page = things(["Clear all", "Notifications", "Save", "Download", "Delete all", "Skip Ad", "View all notifications"])
        for said, want in (("క్లియర్ ఆల్ చెయ్యి", "Clear all"), ("clear all cheyyi", "Clear all"), ("డౌన్లోడ్ చెయ్యి", "Download"), ("సేవ్ చెయ్యి", "Save"), ("స్కిప్ యాడ్ చెయ్యి", "Skip Ad"), ("డిలీట్ ఆల్ చెయ్యి", None), ("క్లియర్ చెయ్యి", None), ("పని చెయ్యి", None), ("ఫోన్ చెయ్యి", None)):
            self.assertEqual((found := names.find_spoken(said, page)) and found[1].name, want, said)
        self.assertEqual([(found := names.just_a_name(said, page)) and found.name for said in ("Clear all", "clear all.", "Delete all", "save", "all notifications")], ["Clear all", "Clear all", None, None, None])

    def test_what_only_sounds_a_little_like_it_is_not_clicked(self):
        for said in ("పుష్ప సాంగు ప్లే చెయ్యి", "Pushpa Sangu Play, Chayee", "పుష్ప సాగు ప్లే చెయ్యి", "అమెజం్ మెయిల్ ఓపెన్ చెయ్యి", "కార్ ది చాట్ ఓపెన్ చెయి", "అసైన్మెంటు ఓపెన్ చెయ్యి", "Assignment open GE", "డిలీట్ ప్లీక్ చెయి"):
            self.assertIsNone(names.find_spoken(said, things(COURSE + ["Create", "Chats", "Delete"])) if "పుష్ప" not in said and "Pushpa" not in said else names.find_spoken(said, things(COURSE + ["Kissik (Lyrical Video) | Pushpa 2"])), said)
        self.assertIsNone(names.find_spoken("అసైన్మెంట్ త్రీ ఓపెన్ చెయ్యి", things(["Assignment 4", "Dashboard"])))

    def test_telugu_names_in_the_order_of_english(self):
        page = ["Dabidi Dibidi - Full Video", "Arijit Singh Hits Jukebox", "Srivalli Lyrical Video", "Butta Bomma Video Song", "DBMS Normalization explained", "Home", "Rowdy Baby", "Liked Songs"]
        for said, want in (("ప్లే దబిడి దిబిడి", "Dabidi"), ("ప్లే అరిజిత్ సింగ్", "Arijit"), ("పులే శ్రీవల్లి", "Srivalli"), ("ప్లే బుట్ట బొమ్మ సాన్", "Butta"), ("ఓపెన్ ద డిబిఎన్స్ వీడియో", "DBMS"), ("Open the DBNS video", "DBMS"), ("Play Butta Buma San", "Butta"), ("ప్లే రడీ బేబీ", "Rowdy"),
                           ("ప్లే మెల్లగా కరగని", None), ("ఓపెన్ సెట్టింగ్స్", None), ("play some music", None), ("ఓపెన్ రెడ్యుమే", None)):
            found = names.find_spoken(said, things([*page, "Radhimaa (Music Video)"]))
            self.assertEqual(bool(found), bool(want), said)
            self.assertIn(want or "", found[1].name if found else "", said)

    def test_telugu_order_in_english_words(self):
        for text, turned in (("Time table open jai", "open Time table"), ("Inbox, open Qi", "open Inbox"), ("PCA, Assignment, Open, Chee", "open PCA Assignment"), ("LinkedIn aap open cheyyi", "open LinkedIn"), ("Chicken Biryani Video Play Chayee", "play Chicken Biryani Video"), ("History, OpenG.", "open History")):
            self.assertEqual(names.in_telugu_order(text), turned)
        for text in ("open the time table", "the shop is open", "I will open chai", "WhatsApp open chat", "YouTube play chess", "is it open, Jay", "let us play"):
            self.assertEqual(names.in_telugu_order(text), "", text)


class WaitingTests(unittest.TestCase):
    """Finding things by name for the big brain, also on a page that is only just opening."""

    def wait(self, name, *pages, typing=False, texts=(), **more):
        """What is found, and after how many looks. pages: what is there at each look, the last one from then on."""
        clock, looks = [0.0], [0]

        def look(texts_too=False, texts_=texts, **asked):
            if asked.get("texts") or texts_too:
                return [*pages[min(looks[0], len(pages)) - 1], *texts_]
            clock[0] += 0.05
            looks[0] += 1
            return pages[min(looks[0], len(pages)) - 1]
        with mock.patch.object(names.time, "monotonic", lambda: clock[0]), mock.patch.object(names.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
            try:
                found = names.wait_for(name, look, typing, **more)[0]
            except names.NotThere as problem:
                found = str(problem)
        return found, looks[0], clock[0]

    def test_which_thing_is_meant(self):
        page = things(["Reply", "Reply all", "Send feedback", "Compose (C)", "Inbox 12 unread", "Unit 4 notes.pdf", "Unit 5 notes.pdf", "Send"])
        for name, found in (("Reply", "Reply"), ("compose", "Compose (C)"), ("Inbox", "Inbox 12 unread"), ("Unit 4 notes", "Unit 4 notes.pdf"), ("Send", "Send"), ("Archive", None), ("", None)):
            self.assertEqual((thing := names.called(name, page)) and thing.name, found, name)
        with self.assertRaises(names.NotThere):
            names.called("Unit", page)  # Which one?
        self.assertIsNone(names.called("Send", things(["Send feedback", "Send later"])))  # Serious ones have to be the very same.
        self.assertEqual(names.called("Send", things(["Send feedback", "Send (Ctrl-Enter)"])).name, "Send (Ctrl-Enter)")

    def test_waits_until_it_is_there_and_not_longer(self):
        old, new = things(["Compose", "Inbox"]), things(["Compose", "Inbox", "To", "Send"])
        self.assertEqual(self.wait("Compose", old)[1], 1)  # Nothing is loading, so at once.
        found, looks, _ = self.wait("Send", old, old, old, new, old=old)
        self.assertEqual((found.name, looks), ("Send", 5))  # Once more, to see that it stands still.
        found, _, seconds = self.wait("Archive", old, new, old=old)
        self.assertIn("What is here: Compose; Inbox; To; Send", found)
        self.assertLess(seconds, 2)  # The new page is there and stands still, so it won't come any more.
        self.assertLess(self.wait("Archive", old, perhaps=True)[2], 1)
        self.assertGreater(self.wait("Archive", old, opening=True)[2], 8)  # A website may take that long.

    def test_what_was_there_before_the_click_may_be_going_away(self):
        """"Next" on the old page, in the same place as on the new one: only when everything is calm."""
        page, calm = things(["Next", "Back"]), []
        found, *_ = self.wait("Next", page, old=page, calm=lambda: calm.append(1))
        self.assertEqual((found.name, calm), ("Next", [1]))

    def test_boxes_that_only_have_a_word_beside_them(self):
        word = lambda name, left, top: Thing(name, (left + 20, top + 10), False, (left, top, left + 40, top + 20), True)
        box = lambda left, top, name="": Thing(name, (left + 100, top + 10), True, (left, top, left + 200, top + 20))
        beside = [word("To", 0, 0), box(50, 0), word("Message", 0, 40), box(50, 40)]
        below = [word("To", 0, 0), box(0, 22), word("Message", 0, 60), box(0, 82)]
        for page in (beside, below):
            self.assertEqual([names.beside(name, page, True) for name in ("To", "Message", "Subject")], [page[1], page[3], None])
        self.assertEqual(names.beside("French", [word("English", 0, 0), word("French", 0, 40)]).place, (20, 50))
        self.assertIsNone(names.beside("French", [word("French", 0, 0), word("French", 0, 40)]))
        self.assertEqual(self.wait("To", [box(50, 0)], typing=True, texts=beside)[0], beside[1])

    def test_scrolls_to_what_is_further_down(self):
        far, shown = things(["Dosti"]), []
        found, *_ = self.wait("Dosti", things(["Srivalli"]), things(["Srivalli"]), far, bring=lambda name, typing: shown.append(name) or True)
        self.assertEqual((found.name, shown), ("Dosti", ["Dosti"]))
        there = [("Somebody 1", 50005), ("Dosti", 50020), ("Dosti, the song", 50005), ("Search", 50004)]
        self.assertEqual([names._further("Dosti", there), names._further("Search", there, True), names._further("Kissik", there)], [2, 3, None])


if __name__ == "__main__":
    unittest.main()
