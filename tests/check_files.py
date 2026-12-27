"""Claude for real, with work on many files: sorting a folder, finding a file by its topic, attaching it. Only made-up files in a temporary folder are touched,
and Claude gets their names and an empty picture. Nothing on the real screen is seen.

Run: .\\.venv\\Scripts\\python.exe tests\\check_files.py            (or add the numbers of some jobs: 1 3)
"""
import io
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
sys.stdout.reconfigure(encoding="utf-8")
from PIL import Image
from voicecontrol import actions, claudebrain, engine, files, winapi  # noqa: F401  (engine brings in every action)

FILES = ["physics record.docx", "lab manual.pdf", "holiday 1.jpg", "holiday 2.jpg", "birthday.png", "song demo.mp3", "electricity bill nov.pdf", "phone bill dec.pdf", "maths notes unit 2.pdf"]
JOBS = [
    ("sort the files in my college folder into folders by type", lambda c, pasted, reply: not [f for f in c.iterdir() if f.is_file()] and len([f for f in c.rglob("*") if f.is_file()]) == 9 and len({f.parent for f in c.rglob("*.jpg")}) == 1),
    ("in the college folder put the bills in a folder called Bills and the photos in one called Photos", lambda c, pasted, reply: sorted(f.name for f in (c / "Bills").glob("*")) == ["electricity bill nov.pdf", "phone bill dec.pdf"]
     and sorted(f.name for f in (c / "Photos").glob("*")) == ["birthday.png", "holiday 1.jpg", "holiday 2.jpg"] and len([f for f in c.iterdir() if f.is_file()]) == 4),
    ("attach my maths notes to the mail that is open", lambda c, pasted, reply: pasted == ["maths notes unit 2.pdf", "ctrl+v"]),
    ("which file did I write about electrons", lambda c, pasted, reply: "physics" in reply.lower())]


def main() -> int:
    if not claudebrain.has_key():
        print(f"There is no key for Claude yet. Save it in Windows as {claudebrain.KEY_NAME}.")
        return 2
    big = claudebrain.ClaudeBrain("opus")
    big.warm_up()
    good, chosen = 0, [int(word) for word in sys.argv[1:] if word.isdigit()] or range(1, len(JOBS) + 1)
    for number in chosen:
        request, finished = JOBS[number - 1]
        home = Path(tempfile.mkdtemp(prefix="jarvis-test-")).resolve()
        try:
            for name in winapi.KNOWN_FOLDERS:
                (home / name).mkdir()
            college = home / "documents" / "college"
            college.mkdir()
            for name in FILES:
                (college / name).write_text(name)
            asked, steps, pasted = [], [], []
            owner = SimpleNamespace(request=request, confirm=lambda what: asked.append(what) or True, seen=None, read_outside_text=True, trusted=True, asks_instead=True, behind=None, things=lambda **_: [], bring=None)

            def look(given=None):
                blank = Image.new("RGB", (1280, 800), "white")
                data = io.BytesIO()
                blank.save(data, "JPEG")
                return SimpleNamespace(data=data.getvalue(), full=blank, box=(0, 0, 1280, 800), position=lambda x, y: (x, y), relative=lambda place: place)

            def run(name, args):
                steps.append(f"{name} {str(args)[:230]}")
                if name == "work_step":
                    if "ctrl+v" in str(args):
                        pasted.append("ctrl+v")
                    return "OK: done"
                if name == "copy_files":
                    pasted.extend(files._file_or_folder(one).name for one in args["files"])
                    return "OK: can be pasted now, with ctrl v"
                if name == "run_powershell":  # A look at the made-up folder only.
                    return "OK: " + "\n".join(str(path) for path in college.iterdir())
                return actions.run_tool(name, args, owner) if name in ("find_files", "arrange_files", "put_files_back", "folder_info", "organize_file", "create_folder") else "FAILED: not available here"
            with mock.patch.object(winapi, "known_folder", lambda name: home / name), mock.patch.object(files, "written_in", lambda words, most=60: [college / "physics record.docx"]):
                big.forget()
                began, before, later = time.monotonic(), big.asked, []
                big.tell_later = lambda kind, what: later.append((kind, what))
                reply = big.do(request, "", owner, run, lambda: False, look, settled=look) or ""
                spent = time.monotonic() - began
                passed = finished(college, pasted, reply)
            good += passed
            print(f"{'PASS' if passed else 'FAIL'} {number}. {spent:4.1f} s, {big.asked - before} rounds, {request!r}\n       {steps}\n       says {reply!r}, asked {asked}", flush=True)
        finally:
            shutil.rmtree(home, ignore_errors=True)
    print(f"done: {good} of {len(list(chosen))}")
    return 0 if good == len(list(chosen)) else 1


if __name__ == "__main__":
    sys.exit(main())
