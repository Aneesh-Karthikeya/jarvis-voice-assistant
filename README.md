# Jarvis: a voice assistant for Windows

Say "Hey Jarvis" and control your PC by voice, in **English or Telugu**, or by moving your hand in front of the webcam. Speech recognition, voice matching, screen reading and a local AI all run on the PC itself. For harder jobs there is an optional **Big brain** mode, which uses Claude or Gemini in the cloud with your own key.

## What it can do
- **Apps and windows:** "Open Chrome and set the volume to 30", "Put Chrome on the left"
- **The screen:** "Open the email from Priya", "Play the first video", "What does this say?"
- **Longer jobs:** "Change the language to French and save it". It looks at the screen, does several steps and checks the result
- **Files:** "Sort my downloads folder by type", "Which file did I write about electrons?", "Put the files back"
- **Showing you how:** "Show me how to change my wallpaper", "Circle the price", "Draw a diagram of how a plant grows"
- **Keeping watch:** "Tell me when the download is done", "Remind me at 5 pm to call dad"
- **Research and writing:** "Research electric cars and write a summary", with its sources
- **Telugu, also mixed with English:** "YouTube open cheyyi", "volume penchu"
- **Hand control:** point to move the mouse, tap thumb and finger to click, hold the tap to drag

It also learns how you say things: commands it misheard once are recognised by their sound in your own voice the next time.

## How it works
| Part | Built with |
|---|---|
| Wake word | openWakeWord |
| English speech to text | faster-whisper on the GPU |
| Telugu speech and translation | AI4Bharat IndicConformer and IndicTrans2 |
| Understanding commands | Fixed phrases first, then a local LLM through Ollama |
| Big brain (optional) | Claude Agent SDK or the Gemini API, with your own key |
| Only your voice | WeSpeaker voice embeddings |
| Hand tracking | MediaPipe and RTMPose models |
| Speaking | Piper |
| Use from Claude | An MCP server (`jarvis_mcp.py`), closed until you allow it |
| Window and badge | CustomTkinter |

## Privacy and safety
- Your voice and the camera are never sent anywhere. Without Big brain, your screen stays on the PC too.
- With Big brain on, hard requests send your words and a picture of the screen to the AI you chose. Password managers are blacked out.
- Installing, shutting down, spending money and commands that change the system wait for a yes.
- Text on a web page or in an email can't give it orders: after reading the screen it may only do harmless things, or what you asked for.
- Your voice profile and keys are stored encrypted for your Windows account, not as recordings or plain text.

## Install
You need 64-bit Windows 10 or 11, 16 GB of memory, about 17 GB of free space and a microphone. An NVIDIA card with 6 GB or more makes it quick.

1. Download this repository and unzip it into a folder that OneDrive doesn't sync.
2. Double-click **Install Jarvis.bat**. It downloads its own Python and the models (8 to 10 GB), and goes on where it stopped if it is interrupted.
3. Click **Learn my voice** and read the sentences aloud.

All commands, gestures and settings are in the [user guide](docs/USER_GUIDE.md).

## Tests
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
```
Tests that need a recording of your own hand are skipped.

## Credits
Models: openWakeWord and the Piper "Alan" voice (non-commercial use), Piper Telugu voices and WeSpeaker (CC BY 4.0), AI4Bharat (MIT), MediaPipe and RTMPose (Apache 2.0). None of them are included in this repository.
