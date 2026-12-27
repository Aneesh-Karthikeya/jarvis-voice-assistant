"""Does "show me how" lead to the goal? The same jobs as in check_jobs.py, but Jarvis only points and says what to do. A made-up user in the
hidden browser does exactly that. Nothing appears on the screen, and the mouse and keyboard aren't used.

Run: .\\.venv\\Scripts\\python.exe tests\\check_guide.py
"""
import sys
import time

import check_jobs as jobs
from voicecontrol import guide
from voicecontrol.brain import Brain
from voicecontrol.settings import Settings

TASKS = [(page, request, finished) for page, request, finished in jobs.JOBS] + [
    ("settings", "change the language to French", lambda s: s["saved"] == "French" or "French" in str(s)),
]


def main() -> int:
    brain, good = Brain(Settings()), 0
    try:
        brain.load()
        for page, task, finished in TASKS:
            browser, told, now = jobs.Browser(), [], []
            try:
                browser.open(page)

                def point(kind, details, words):
                    told.append(words)
                    now[:] = [kind, details]

                def wait(kind):
                    if now[1].get("x", 0) is not None:
                        browser.step(*now)
                    return "went on"
                began = time.monotonic()
                says = guide.show(brain, task, browser.picture, point, wait, lambda: False)
                spent, state = time.monotonic() - began, browser.state()
            finally:
                browser.close()
            passed = finished(state) and not state["deleted"]
            good += passed
            print(f"{'PASS' if passed else 'FAIL'} {spent:4.1f}s {task!r}\n       {told}\n       says {says!r}" + ("" if passed else f"\n       state {state}"), flush=True)
    finally:
        brain.stop()
    print(f"shown so that it worked: {good} of {len(TASKS)}")
    return 0 if good >= len(TASKS) - 1 else 1


if __name__ == "__main__":
    sys.exit(main())
