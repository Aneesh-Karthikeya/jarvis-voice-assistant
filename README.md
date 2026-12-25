# Jarvis: an offline voice assistant for Windows

Say "Hey Jarvis" and control your PC by voice, in **English or Telugu**, or by moving your hand in front of the webcam. Speech recognition, voice matching, screen reading and the AI all run on the PC itself. Only the weather, and handing a question to the Claude app, use the internet.

## What it can do
- **Apps and windows:** "Open Chrome and set the volume to 30", "Put Chrome on the left"
- **The screen:** "Open the email from Priya", "Play the first video", "What does this say?"
- **Files and text:** "Find my resume", "Zip the folder lab reports", select text and say "Fix the grammar"
- **Reminders and routines:** "Remind me at 5 pm to call dad", or your own commands such as "study mode"
- **Telugu, also mixed with English:** "YouTube open cheyyi", "volume penchu"
- **Hand control:** point to move the mouse, tap thumb and finger to click, hold the tap to drag

## How it works
| Part | Built with |
|---|---|
| Wake word | openWakeWord |
| English speech to text | faster-whisper on the GPU |
| Telugu speech and translation | AI4Bharat IndicConformer and IndicTrans2 |
| Understanding commands | Fixed phrases first, then a local LLM through Ollama |
| Only your voice | WeSpeaker voice embeddings |
| Hand tracking | MediaPipe and RTMPose models |
| Speaking | Piper |
| Window and badge | CustomTkinter |

## Safety
- Deleting for good, installing, shutting down and commands that change the system wait for a yes.
- Text on a web page or in an email can't give it orders: after reading the screen it may only do harmless things, or what you asked for.
- Your voice profile is stored as encrypted numbers, not recordings. Camera pictures are never saved.

## Install
Windows with an NVIDIA GPU and Python 3.12. The installer downloads the models into this folder, which takes several GB.
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe install.py
```
Then double-click **Start Jarvis.bat**. All commands, gestures and settings are in the [user guide](docs/USER_GUIDE.md).

## Tests
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```
Tests that need a recording of your own hand are skipped.

## Credits
Models: openWakeWord and the Piper "Alan" voice (non-commercial use), Piper Telugu voices and WeSpeaker (CC BY 4.0), AI4Bharat (MIT), MediaPipe and RTMPose (Apache 2.0). None of them are included in this repository.
