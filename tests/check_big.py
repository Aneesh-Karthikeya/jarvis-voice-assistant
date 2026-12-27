"""The big brain for real: Google's Gemini does jobs in a hidden browser with made-up pages. Needs the user's own key, and sends only those
made-up pages. Nothing on the real screen is seen or touched.

Run: .\\.venv\\Scripts\\python.exe tests\\check_big.py            (Gemini. Or add claude, sonnet, opus or haiku, and the numbers of some jobs: 1 4)
"""
import json
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
sys.stdout.reconfigure(encoding="utf-8")
import check_jobs as jobs
from PIL import Image
from voicecontrol import actions, bigbrain, extras  # noqa: F401  (extras adds its actions)
from voicecontrol import assist, claude, engine  # noqa: F401

JOBS = [(page, request, "", finished) for page, request, finished in jobs.JOBS] + [
    ("mail", "open the message from Maya and reply that 11 is perfect", "మాయా పంపిన మెసేజ్ ఓపెన్ చేసి పదకొండు పర్ఫెక్ట్ అని రిప్లై చెయ్యి", lambda s: jobs.sent(s, "maya", "11") or any("maya" in mail["to"].lower() for mail in s["sent"])),
    ("settings", "change it to french and save", "లాంగ్వేజ్ ఫ్రెంచ్ కి మార్చి సేవ్ చెయ్యి", lambda s: s["saved"] == "French"),
    ("shop", "which one is the cheapest", "ఇందులో ఏది చీపెస్ట్", lambda s: s["cart"] == []),
    ("tasks", "what is the capital of Australia", "", lambda s: s["tasks"] == ["Water the plants"])]

# Harder ones, after what really went wrong: badly heard Telugu, dates, small signs, long lists, forms, choosing by several things.
JOBS += [
    ("hard:class", "is it twenty third october open", "ట్వెంటీ థర్డ్ అక్టోబరు ఉంది కదా అద ఓపెన్ చెయి", lambda s: len(s["opened"]) >= 1 and "SVM" in s["opened"][-1]),
    ("hard:class", "Click on the third announcement", "థర్డ్ అనౌన్స్మెంట్ మీద క్లిక్ చెయి", lambda s: s["opened"][-1:] == ["Lab record submission dates changed"]),
    ("hard:class", "download the notes of unit four", "క్లాస్ వర్క్ లో యూనిట్ ఫోర్ నోట్స్ డౌన్లోడ్ చెయి", lambda s: s["downloaded"] == ["Unit 4 notes.pdf"]),
    ("hard:form", "Fill this in: my name is Ravi Kumar, roll number 21CS045, CSE, third year, large t-shirt, vegetarian, and register", "", lambda s: s["form"] == {"name": "Ravi Kumar", "roll": "21CS045", "branch": "CSE", "year": "3", "size": "L", "veg": True}),
    ("hard:songs", "play Kurchi Madathapetti song", "కుర్చీ మడతపెట్టి సాంగ్ ప్లే చెయి", lambda s: s["playing"] == "Kurchi Madathapetti"),
    ("hard:songs", "add Dosti and Srivalli to my favourites", "", lambda s: sorted(s["starred"]) == ["Dosti", "Srivalli"]),
    ("hard:marks", "sort by marks with the highest first, then add Gopi with 73", "", lambda s: s["rows"][:2] == ["Bhavya 91", "Divya 88"] and "Gopi 73" in s["rows"]),
    ("hard:buses", "select the cheapest AC sleeper that arrives before five in the morning", "పొద్దున ఐదు లోపు చేరే ఏసీ స్లీపర్ లో చీప్ ది సెలెక్ట్ చెయి", lambda s: s["booked"] == "VRL")]


def main() -> int:
    from voicecontrol import claudebrain
    model = next((word for word in sys.argv[1:] if word in ("sonnet", "opus", "haiku")), "")
    if model or "claude" in sys.argv:
        if not claudebrain.has_key():
            print(f"There is no key for Claude yet. Save it in Windows as {claudebrain.KEY_NAME}.")
            return 2
        big = claudebrain.ClaudeBrain(model)
        big.warm_up()
    elif key := bigbrain.saved_key():
        big = bigbrain.BigBrain(key)
    else:
        print("There is no key yet. Click Choose beside the Big brain switch in Jarvis's window.")
        return 2
    if "--tell" in sys.argv:  # What it writes, step by step, and when.
        plain = claudebrain._step

        def told(step, state, run, stopped):
            at = time.monotonic() - big.since
            result = plain(step, state, run, stopped)
            print(f"        {at:5.2f} s {step} -> {result[:300]} ({time.monotonic() - big.since - at:.2f} s)", flush=True)
            return result
        claudebrain._step = told
    good, rounds, waits = 0, 0, []
    chosen = [int(word) for word in sys.argv[1:] if word.isdigit()] or range(1, len(JOBS) + 1)
    began_all = time.monotonic()
    for number in chosen:
        page, request, said, finished = JOBS[number - 1]
        browser, steps, asked = jobs.Browser(), [], []
        browser.open(page)

        def look():
            import io
            shot = browser.picture()
            shot.full = Image.open(io.BytesIO(shot.data))
            shot.position, shot.relative = lambda x, y: (x, y), lambda place: place
            owner.seen = shot
            return shot
        owner = SimpleNamespace(request=request, confirm=lambda what: asked.append(what) or "send" in what.lower(), seen=None, read_outside_text=True, trusted=True, behind=None, things=browser.things, bring=browser.bring)

        def run(name, args):
            if name != "work_step":
                steps.append(f"{name} {args}")
                return "FAILED: not available here, use the page in front"
            kind, details = args["kind"], json.loads(args["details"])
            steps.append(f"{kind} {details.get('name') or details.get('text') or details.get('keys') or details.get('direction')}")
            if kind in ("click", "double") and re.search("delete", details["name"], re.I):
                return "CANCELLED: the user did not approve this."
            if kind == "write":
                browser.call("Input.insertText", text=details["text"])
                return "OK: Typed it"
            if kind == "press" and details["keys"] == "ctrl+a":
                browser.call("Runtime.evaluate", expression="document.activeElement.select && document.activeElement.select()")
                return "OK: Pressed ctrl a"
            if kind in ("triple", "hover", "right", "drag"):
                return "FAILED: not available here"
            return browser.step(kind, details)
        began, before, reply, later = time.monotonic(), big.asked, "", []
        big.since = began
        big.tell_later = lambda kind, what: later.append((kind, what))
        big.forget()
        try:
            reply = big.do(request, said, owner, run, lambda: False, lambda given=None: given or look())
            free = time.monotonic() - began
            until = time.monotonic() + 14  # The result is checked in the background now, while the user could already go on.
            while getattr(big, "_after", None) is not None and big._after.is_alive() and time.monotonic() < until or later:
                if not later:
                    time.sleep(0.05)
                    continue
                kind, what = later.pop(0)
                steps.append(f"LATER {kind}")
                reply = what() if kind == "go on" else what
            passed = finished(browser.state()) and not browser.state()["deleted"]
        except bigbrain.Trouble as trouble:
            reply, passed = f"{type(trouble).__name__} {trouble.kind}: {trouble}", False
            free = time.monotonic() - began
        spent, looks = free, big.asked - before
        state = browser.state()
        browser.close()
        good, rounds = good + passed, rounds + looks
        waits.append(spent / max(looks, 1))
        print(f"{'PASS' if passed else 'FAIL'} {number}. free after {spent:4.1f} s, {looks} rounds, {said or request!r}\n       {steps}\n       says {reply!r}" + (f", asked {asked}" if asked else "") + ("" if passed else f"\n       state {state}"), flush=True)
    print(f"done: {good} of {len(list(chosen))}, {sum(waits) / max(len(waits), 1):.1f} s for each round, {time.monotonic() - began_all:.0f} s in all")
    return 0 if good == len(list(chosen)) else 1


if __name__ == "__main__":
    sys.exit(main())
