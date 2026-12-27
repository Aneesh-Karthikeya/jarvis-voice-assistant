"""Download everything Jarvis needs, all inside this folder.

Run with this folder's own Python:  .venv\\Scripts\\python.exe install.py
"Install Jarvis.bat" in the package for others does that, and adds --new, which asks two questions first.
Safe to run again: finished parts are skipped, and a download that was cut off goes on.
"""
import ctypes
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
TEMP_DIR = APP_DIR / ".temp"
PIP_CACHE = APP_DIR / ".pip-cache"

OLLAMA_ZIP = "https://github.com/ollama/ollama/releases/download/v0.40.25/ollama-windows-amd64.zip"
OLLAMA_SHA256 = "200af8fb0c11526e1f35fff6302edd18908e571da77d30a228eeed49a73b0ec1"
VOICE_MATCH_URL = ("https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/"
                   "f0c48c298fd835726c27956a5d617bad7115627e/voxceleb_resnet34_LM.onnx")
VOICE_MATCH_SHA256 = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"
SPEAKER_URL = ("https://huggingface.co/rhasspy/piper-voices/resolve/97f2183611472245675bc257b5849a85ad0e853e/"
               "en/en_GB/alan/medium/en_GB-alan-medium.onnx")
SPEAKER_SHA256 = "149984ff0aedb53d9d5a0051f5ce5d0532bca5237d7a8f16ec624d4d98904dd1"
TELUGU_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/97f2183611472245675bc257b5849a85ad0e853e/te/te_IN/"
TELUGU_VOICES = {  # The first one answers in Telugu. The second is only for the tests.
    "venkatesh": "dfaa5b7833cd48d946f3fe18c9c934aaa4e8590aac6922fddf34783a694c3c87",
    "padmavathi": "414aa5960d91ceb6e45bbdf8c27fdc71af09f205130d7be4e99470f3c2cfa57d"}
HUB = "https://huggingface.co/"
FREE_TELUGU = {  # By AI4Bharat (IIT Madras): writes down Telugu speech, and translates to and from English.
    "speech": (HUB + "OpenVoiceOS-Model-Exports/ai4bharat-indicconformer-te-onnx/resolve/d952dec2a1d256a1569cdfc9a9615cba05a1a2e3/", {
        "model.onnx": "3ed6bfab7afc58a7b6924c6f45c060c75e7d45172dd624e51c38482f882514cc", "model.onnx_data": "1339480ac6d25a25c044b372a6ade4b67122e2bf4287ec7aac7149f9e291b703",
        "vocab.txt": "dc0b7bbb9eca8d3c8aebf1eb86e3144c90d692b4008cf5a32d46437b942b23ac"}),
    "to english": (HUB + "AI-pro11/indictrans2-indic-en-ct2-int8/resolve/1caf7aa808aca6cc3daa776c9ab9c340ee3dd686/", {
        "model.bin": "939b67321795b73df4b58b2a2f42ebd0bec76123d0764e8347b9d3f846306ad2", "vocab/model.SRC": "ac9257c8e76b8b607705b959cc3d075656ea33032f7a974e467b8941df6e98d4",
        "config.json": "531f7f8d8bf8b73a1580b73c04b58bf134ac490284f4f7af6c20ad238499ae37", "source_vocabulary.txt": "e9f939a7c8c2bcf4d10ad8b992a26d557d0389a763c09b707bed479f9b50fde0",
        "target_vocabulary.txt": "b4087be777a19b028de20d4c1d428e52a79bf4fcf1fa4bf9481f1d0a7cccfe9d"}),
    "from english": (HUB + "zaidwhys/indictrans2-en-indic-dist-200M-ct2-int8/resolve/abf8512c45febe9cc9fbb30ee781bb3be4f18956/", {
        "model.bin": "c2cbf665f6a11655291641f6cf4bf047bd86bdec0c7ea368f948bc8a01b27c8d", "model.SRC": "3cedc5cbcc740369b76201942a0f096fec7287fee039b55bdb956f301235b914",
        "config.json": "fd782624788113fe180ddc1b8973919be65a77aa5654ef6edf96b6910b20b1a9", "source_vocabulary.json": "db69a05542e4af09355a524cd9dd421b5276d99a00e6cb29f0ff330dd4c2c9b6",
        "target_vocabulary.json": "2f0150b3d759c0fd58cbbcf17ee7caf34d3f19e59fc0ec5d7d7fb7508eddfa0b"})}
HAND_FILES = {
    "https://huggingface.co/opencv/palm_detection_mediapipe/resolve/233e619dcea1759bf6de707b9b904fe30881ea55/palm_detection_mediapipe_2023feb.onnx":
        "78ff51c38496b7fc8b8ebdb6cc8c1abb02fa6c38427c6848254cdaba57fcce7c",
    "https://huggingface.co/opencv/handpose_estimation_mediapipe/resolve/4b2a0b446e5cf2f11fb6b2c7251091c035d2c1f7/handpose_estimation_mediapipe_2023feb.onnx":
        "db0898ae717b76b075d9bf563af315b29562e11f8df5027a1ef07b02bef6d81c",
    "https://huggingface.co/tasmulaev/rtmpose-m-distill/resolve/ec0d56fdf55a350106671e763338a4a76372a888/onnx/rtmpose-m-distill-256x256.onnx":
        "6d50664e566fffee41a090c98f75e893b50846a753b802dbf5e2072a8dfd7784"}
SPEECH_VERSION = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
SPEECH_FILES = {
    "config.json": "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e", "preprocessor_config.json": "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711",
    "tokenizer.json": "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd", "vocabulary.json": "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1",
    "model.bin": "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"}
RUNTIME_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"  # By Microsoft. Most PCs already have it.
WAKE_FILES = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"


def step(text: str) -> None:
    print(f"\n== {text}", flush=True)


def download(url: str, target: Path, sha256: str | None = None) -> None:
    """Get a file. If the connection breaks, it goes on where it stopped, also after starting the installation again."""
    partial = target.with_name(target.name + ".part")
    for attempt in range(TRIES):
        done = partial.stat().st_size if partial.exists() else 0
        try:
            request = urllib.request.Request(url, headers={"Range": f"bytes={done}-"} if done else {})
            with urllib.request.urlopen(request, timeout=60) as response, partial.open("ab" if done and response.status == 206 else "wb") as file:
                done = file.tell()
                total, shown = done + int(response.headers.get("Content-Length") or 0), -10
                while chunk := response.read(1 << 20):
                    file.write(chunk)
                    done += len(chunk)
                    if total > 50 << 20 and 100 * done / total >= shown + 10:
                        shown = int(100 * done / total) // 10 * 10
                        print(f"   {shown}% of {total / 1e9:.1f} GB" if total > 1e9 else f"   {shown}% of {total >> 20} MB", flush=True)
            if done < total:
                raise ConnectionError("the connection was cut off")
            break
        except urllib.error.HTTPError as error:
            if error.code != 416:  # That means it is already complete.
                raise
            break
        except OSError as error:  # Also when there is no internet at all.
            if attempt == TRIES - 1:
                raise
            print(f"   The connection broke ({error}). Trying again.", flush=True)
            time.sleep(min(30, 3 * 2 ** attempt))
    if sha256:
        digest = hashlib.sha256()
        with partial.open("rb") as file:
            while chunk := file.read(1 << 20):
                digest.update(chunk)
        if digest.hexdigest() != sha256:
            partial.unlink()
            raise Problem(f"{target.name} arrived damaged, so it was not used. Please run the installation again.")
    partial.replace(target)


class Problem(Exception):
    """The message is shown as it is."""


TRIES = 8


def graphics_memory() -> float:
    """Gigabytes of the NVIDIA graphics card, or 0 if there is none that can be used."""
    try:
        card = ctypes.WinDLL("nvcuda.dll")
        version, count, memory = ctypes.c_int(), ctypes.c_int(), ctypes.c_size_t()
        if card.cuInit(0) or card.cuDriverGetVersion(ctypes.byref(version)) or version.value < 12000 or card.cuDeviceGetCount(ctypes.byref(count)) or not count.value:
            return 0.0
        return memory.value / 2**30 if not card.cuDeviceTotalMem_v2(ctypes.byref(memory), 0) else 0.0
    except (OSError, AttributeError):
        return 0.0


def check_pc(telugu: bool) -> None:
    """Say what won't work before anything is downloaded."""
    import platform
    if platform.machine().upper() != "AMD64" or sys.getwindowsversion().build < 19041:
        raise Problem("Jarvis needs Windows 10 (2004 or newer) or Windows 11 on a normal PC, not one with an ARM processor.")
    if not str(APP_DIR).isascii():
        raise Problem(f"Some of Jarvis's parts can't work in a folder with letters other than English ones:\n{APP_DIR}\n"
                      "Please move the whole Jarvis folder somewhere else, such as C:\\Jarvis, and run Install Jarvis there.")
    if not (APP_DIR / "models" / "ai" / "manifests").exists():
        need, free = 17 if telugu else 15, shutil.disk_usage(APP_DIR).free / 1e9
        if free < need:
            raise Problem(f"Jarvis needs {need} GB of free space while it installs, and there are only {free:.0f} GB.")
    card = graphics_memory()
    if card >= 5.5:
        print(f"Your NVIDIA graphics card has {card:.0f} GB, so Jarvis will be quick.")
    elif card:
        print(f"Your NVIDIA graphics card has only {card:.0f} GB, so the AI will be slower. Simple commands will be quick.")
    else:
        print("There is no NVIDIA graphics card that Jarvis can use, or its driver is too old. He works, but he will be slow:\n"
              "simple commands take a few seconds, and what needs the AI takes much longer.")


def ask_new_user():
    """Two questions, before anything starts, so that nobody has to stay at the PC."""
    from voicecontrol.settings import SETTINGS_FILE, Settings
    if SETTINGS_FILE.exists():
        return Settings.load()
    name = ""
    while True:
        name = input("\nWhat should Jarvis call you? Press Enter for \"Boss\": ").strip() or "Boss"
        if len(name) <= 20 and all(letter.isalpha() or letter in " .'-" for letter in name) and name.isascii():
            break
        print("Please use up to 20 English letters, so that he can say it.")
    while (answer := input("Should Jarvis also understand Telugu? That is 1.9 GB more to download. Type Y or N: ").strip().lower()[:1]) not in ("y", "n"):
        pass
    settings = Settings(call_me=name, telugu=answer == "y")
    settings.save()
    return settings


def install_runtime() -> None:
    """Some packages need Microsoft's C++ files. Windows asks before they are installed."""
    try:
        ctypes.WinDLL(str(Path(os.environ["SystemRoot"], "System32", "msvcp140.dll")))
        return
    except OSError:
        pass
    step("Microsoft Visual C++ (25 MB). Windows will ask you to allow it")
    file = TEMP_DIR / "vc_redist.x64.exe"
    download(RUNTIME_URL, file)
    check = (f"$s = Get-AuthenticodeSignature -LiteralPath '{file}'; if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {{ exit 9 }}; "
             f"$p = Start-Process -FilePath '{file}' -ArgumentList '/install','/passive','/norestart' -Verb RunAs -Wait -PassThru; exit $p.ExitCode")
    code = subprocess.run(["powershell", "-NoProfile", "-Command", check]).returncode
    if code not in (0, 1638, 3010):  # Done, a newer one is there, or done after a restart.
        raise Problem("Microsoft Visual C++ could not be installed. Please run Install Jarvis again and choose Yes when Windows asks.")


def install_packages() -> None:
    step("Python packages (1.4 GB with an NVIDIA graphics card, otherwise 0.2 GB)")
    TEMP_DIR.mkdir(exist_ok=True)
    wanted, card = TEMP_DIR / "packages.txt", graphics_memory()
    lines = (APP_DIR / "requirements.txt").read_text(encoding="utf-8").splitlines()
    wanted.write_text("\n".join(line for line in lines if card or not line.startswith("nvidia")), encoding="utf-8")
    exact = APP_DIR / "constraints.txt"  # The versions that Jarvis was tested with, also of the packages behind the packages.
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:", "--retries", "8", "--timeout", "60",
                    "--cache-dir", str(PIP_CACHE), "--progress-bar", "on" if sys.stdout.isatty() else "off", *([] if "--new" in sys.argv else ["--quiet"]),
                    "-r", str(wanted), *(["-c", str(exact)] if exact.exists() else [])], check=True)
    # Without this folder, pywin32 keeps its generated files in the user's Temp folder.
    (Path(sys.prefix) / "Lib" / "site-packages" / "win32com" / "gen_py").mkdir(exist_ok=True)


def remove_folder(folder: Path) -> None:
    def make_writable_and_retry(function, path, _error):  # OneDrive marks folders read-only.
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        function(path)
    if folder.exists():
        shutil.rmtree(folder, onexc=make_writable_and_retry)


def install_wake_word() -> None:
    from voicecontrol.settings import WAKE_DIR, Settings
    step("Wake word")
    WAKE_DIR.mkdir(parents=True, exist_ok=True)
    for name in (f"{Settings.load().wake_word}_v0.1.onnx", "melspectrogram.onnx", "embedding_model.onnx"):
        if not (WAKE_DIR / name).exists():
            download(WAKE_FILES + name, WAKE_DIR / name)


def install_voice_matching() -> None:
    from voicecontrol.settings import VOICE_MODEL
    step("Voice matching model (25 MB)")
    VOICE_MODEL.parent.mkdir(parents=True, exist_ok=True)
    if not VOICE_MODEL.exists():
        download(VOICE_MATCH_URL, VOICE_MODEL, VOICE_MATCH_SHA256)


def install_speaker() -> None:
    from voicecontrol.settings import SPEAKER_MODEL
    step("Jarvis's voice (60 MB)")
    SPEAKER_MODEL.parent.mkdir(parents=True, exist_ok=True)
    settings_file = SPEAKER_MODEL.with_name(SPEAKER_MODEL.name + ".json")
    if not settings_file.exists():
        download(SPEAKER_URL + ".json", settings_file)
    if not SPEAKER_MODEL.exists():
        download(SPEAKER_URL, SPEAKER_MODEL, SPEAKER_SHA256)


def install_telugu() -> None:
    from voicecontrol.settings import SPEAKER_MODEL
    voices = TELUGU_VOICES if (APP_DIR / "tests").exists() else {"venkatesh": TELUGU_VOICES["venkatesh"]}
    step(f"Telugu voices ({len(voices) * 61} MB)")
    for name, sha256 in voices.items():
        target = SPEAKER_MODEL.with_name(f"te_IN-{name}-medium.onnx")
        url = f"{TELUGU_URL}{name}/medium/{target.name}"
        if not target.with_name(target.name + ".json").exists():
            download(url + ".json", target.with_name(target.name + ".json"))
        if not target.exists():
            download(url, target, sha256)


def install_free_telugu() -> None:
    from voicecontrol import indic
    from voicecontrol.settings import TELUGU_DIR, TELUGU_VOICE
    step("Understanding free Telugu (1.7 GB)")
    for folder, (url, files) in FREE_TELUGU.items():
        (TELUGU_DIR / folder).mkdir(parents=True, exist_ok=True)
        for name, sha256 in files.items():
            target = TELUGU_DIR / folder / name.rsplit("/", 1)[-1]
            if not target.exists():
                download(url + name, target, sha256)
    if not indic.LEAD.exists():
        import numpy as np
        from piper_tts import PiperVoice
        chunks = list(PiperVoice.load(TELUGU_VOICE).synthesize(indic.LEAD_WORDS))
        indic.make_lead(lambda text: (np.concatenate([chunk.audio_int16_array for chunk in chunks]), chunks[0].sample_rate))


def install_finger_control() -> None:
    from voicecontrol.settings import HANDS_DIR
    step("Hand tracking for finger control (61 MB)")
    HANDS_DIR.mkdir(parents=True, exist_ok=True)
    for url, sha256 in HAND_FILES.items():
        target = HANDS_DIR / url.rsplit("/", 1)[-1]
        if not target.exists():
            download(url, target, sha256)


def install_speech_model() -> None:
    from voicecontrol.settings import SPEECH_DIR, SPEECH_REPO
    step("Speech model (1.6 GB)")
    if (SPEECH_DIR / "model.bin").exists():
        return
    SPEECH_DIR.mkdir(parents=True, exist_ok=True)
    for name, sha256 in SPEECH_FILES.items():  # The large one comes last, because it shows that all are there.
        if not (SPEECH_DIR / name).exists():
            download(f"{HUB}{SPEECH_REPO}/resolve/{SPEECH_VERSION}/{name}", SPEECH_DIR / name, sha256)


def install_ai_model() -> None:
    from voicecontrol.brain import Brain
    from voicecontrol.settings import OLLAMA_DIR, Settings
    step("Ollama, portable version (1.7 GB)")
    OLLAMA_DIR.mkdir(exist_ok=True)
    if not (OLLAMA_DIR / "ollama.exe").exists():
        archive = TEMP_DIR / "ollama.zip"
        download(OLLAMA_ZIP, archive, OLLAMA_SHA256)
        with zipfile.ZipFile(archive) as files:
            files.extractall(OLLAMA_DIR)
        archive.unlink()
    settings = Settings.load()
    step(f"AI model {settings.ai_model} (3.3 GB)")
    brain = Brain(settings)
    try:
        brain.start_server()
        for attempt in range(TRIES):  # It goes on where it stopped.
            shown = 0
            try:
                for progress in brain.client.pull(settings.ai_model, stream=True):
                    if (progress.total or 0) > 1 << 30 and 100 * (progress.completed or 0) / progress.total >= shown + 10:
                        shown = int(100 * progress.completed / progress.total) // 10 * 10
                        print(f"   {shown}% of {progress.total / 1e9:.1f} GB", flush=True)
                break
            except Exception as error:
                if attempt == TRIES - 1:
                    raise
                print(f"   The connection broke ({error}). Trying again.", flush=True)
                time.sleep(min(30, 3 * 2 ** attempt))
    finally:
        brain.stop()


def main() -> None:
    if Path(sys.prefix) != APP_DIR / ".venv":
        raise Problem("Run this with .venv\\Scripts\\python.exe so nothing is installed elsewhere.")
    # Point every tool's temporary and cache folder at this folder.
    TEMP_DIR.mkdir(exist_ok=True)
    os.environ.update(TEMP=str(TEMP_DIR), TMP=str(TEMP_DIR), HF_HOME=str(TEMP_DIR / "hf"), HF_HUB_DISABLE_XET="1",
                      HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_OFFLINE="0")
    from voicecontrol.settings import Settings
    settings = ask_new_user() if "--new" in sys.argv else Settings.load()
    check_pc(settings.telugu)
    if "--new" in sys.argv:
        print("\nThat's all I need to know. The rest takes a while and works by itself. Keep the PC on and connected.")
    install_runtime()
    install_packages()
    install_wake_word()
    install_voice_matching()
    install_speaker()
    if settings.telugu:
        install_telugu()
        install_free_telugu()
    install_finger_control()
    install_speech_model()
    install_ai_model()
    step("Cleaning up temporary files")
    for folder in (TEMP_DIR, PIP_CACHE):
        remove_folder(folder)
    print("\nFinished. Double-click 'Start Jarvis.bat'.")


if __name__ == "__main__":
    try:
        main()
    except (Problem, KeyboardInterrupt) as problem:
        print(f"\n{problem or 'Stopped.'}")
        sys.exit(1)
    except Exception as error:
        (APP_DIR / "install error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        print(f"\nIt didn't work: {error}\nNothing is broken. Check the internet connection and run the installation again: it goes on where it stopped.\n"
              "If it stops at the same place again, the file 'install error.txt' in this folder says why.")
        sys.exit(1)
