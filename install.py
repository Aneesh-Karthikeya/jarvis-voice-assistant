"""Download everything VoiceControl needs, all inside this folder.

Run with this folder's own Python:  .venv\\Scripts\\python.exe install.py
Safe to run again: finished parts are skipped.
"""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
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
WAKE_FILES = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"


def step(text: str) -> None:
    print(f"\n== {text}", flush=True)


def download(url: str, target: Path, sha256: str | None = None) -> None:
    partial = target.with_name(target.name + ".part")
    digest, done, shown = hashlib.sha256(), 0, 0
    with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as file:
        while chunk := response.read(1 << 20):
            file.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if done - shown >= 200 << 20:
                shown = done
                print(f"   {done >> 20} MB", flush=True)
    if sha256 and digest.hexdigest() != sha256:
        partial.unlink()
        raise SystemExit(f"{target.name} did not match its published checksum, so it was not used.")
    partial.replace(target)


def install_packages() -> None:
    step("Python packages")
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
                    "--cache-dir", str(PIP_CACHE), "--progress-bar", "off", "--quiet",
                    "-r", str(APP_DIR / "requirements.txt")], check=True)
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
    step("Two Telugu voices (121 MB)")
    for name, sha256 in TELUGU_VOICES.items():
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
    from huggingface_hub import snapshot_download
    snapshot_download(SPEECH_REPO, local_dir=SPEECH_DIR,
                      allow_patterns=["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"])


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
        for model in (settings.ai_model,):
            shown = 0
            for progress in brain.client.pull(model, stream=True):
                if (progress.completed or 0) - shown >= 200 << 20:
                    shown = progress.completed
                    print(f"   {shown >> 20} MB", flush=True)
    finally:
        brain.stop()


def main() -> None:
    if Path(sys.prefix) != APP_DIR / ".venv":
        raise SystemExit("Run this with .venv\\Scripts\\python.exe so nothing is installed elsewhere.")
    # Point every tool's temporary and cache folder at this folder.
    TEMP_DIR.mkdir(exist_ok=True)
    os.environ.update(TEMP=str(TEMP_DIR), TMP=str(TEMP_DIR), HF_HOME=str(TEMP_DIR / "hf"), HF_HUB_DISABLE_XET="1",
                      HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_OFFLINE="0")
    install_packages()
    install_wake_word()
    install_voice_matching()
    install_speaker()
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
    main()
