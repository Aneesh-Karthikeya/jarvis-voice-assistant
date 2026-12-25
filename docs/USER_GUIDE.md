# Jarvis user guide

Control this PC by voice. Speech recognition, voice matching, screen reading and the AI all run on the PC itself. Your voice, the camera, pictures of your screen and what Jarvis remembers are not sent anywhere. Two things use the internet when you ask for them: the weather (open-meteo.com gets the name of the city) and Claude.

## Use it

Jarvis starts with Windows and waits in the background. To start it yourself, double-click **Jarvis** (or **Start Jarvis.bat**). It takes about half a minute to load.

1. Say **"Hey Jarvis"**. It answers "Yes, Boss?" and the badge appears at the top right. If you say the command straight away, it skips the answer and does it. "Hey Jarvis" also works while it is talking: it stops and listens.
2. Give as many commands as you like without saying "Hey Jarvis" again.
3. Say **"stop listening"** when you're done. It also stops after 2 minutes without a command.

You can put several things in one command: "Open Edge and open YouTube", "Close Chrome, open Spotify and set the volume to 40".

You can also speak **Telugu**, also mixed with English: "YouTube open cheyyi", "volume penchu". See below.

Jarvis listens through the microphone that is set as default in Windows, and switches along when you change it or plug in a headset. If that one gives no sound at all, for example because the headset is off, it listens through the PC's own microphone until it does. You can also pick a fixed one in the window.

Until you say "Hey Jarvis", sound is only checked for the name. That happens on this PC, and nothing of it is kept.

You can also press **Ctrl + Alt + J** to start, and press it again to stop. Or click **Speak**, or type. Jarvis stays quiet when you can see that a command worked, and speaks when there is something to tell you.

The ring around the badge shows what Jarvis is doing: teal is listening or speaking, turning violet is thinking, amber is waiting for your yes.

If Jarvis ever breaks down, for example because a game fills the graphics memory, or the graphics card forgets everything while the PC sleeps, he starts again by himself. That takes about half a minute. You see that as a second small program in the Task Manager.

Closing the window keeps Jarvis running by the clock. Right-click its icon there to quit, or to turn off starting with Windows or the badge.

## Things to say

| Kind | Examples |
|---|---|
| On your screen | "Open the email from Priya", "Reply to this", "Play the one about cooking", "What does this say?" |
| Web pages | "Play the first video", "Open the third result", "Scroll down" |
| Apps and windows | "Open Chrome", "Close Notepad", "Switch to Word", "Minimize this window", "Show desktop" |
| Windows side by side | "Put Chrome on the left", "Show my windows side by side", "Make this full screen", "Close everything except Word", "New desktop" |
| In the browser | "Go back", "Refresh", "Zoom in", "Next tab", "Reopen the tab I just closed", "Open an incognito window", "Find the word exam on this page", "Print this" |
| Sound and screen | "Volume 40", "Full volume", "Mute", "Increase brightness by 20", "Turn on dark mode", "Change my wallpaper to beach", "Make the mouse faster" |
| Speakers and microphone | "Play the sound through my headphones", "Mute my microphone" (then he can't hear you either, so type "unmute my microphone") |
| Bluetooth and Wi-Fi | "Turn off Bluetooth", "Switch Wi-Fi on", "Airplane mode on", "Connect to the Wi-Fi called Home" |
| Media and web | "Pause the music", "Next song", "Play lofi beats on YouTube", "Search for cricket scores" |
| Files | "Open my downloads folder", "Find my resume", "Delete the file old notes", "Restore the last deleted file", "Make a new text file called ideas", "Zip the folder lab reports", "Unzip photos" |
| Typing | "Type hello everyone", "Press enter", "Copy that", "Read what I copied" |
| PC | "Take a screenshot", "Lock my computer", "Shut down", "Shut down in 30 minutes", "Battery level", "What's my IP address", "Start a screen recording" |
| Reminders and alarms | "Set a timer for 5 minutes", "Remind me in an hour to call home", "Wake me up at 7", "Remind me at 5 pm to call dad". They need Jarvis and the PC to stay on |
| Routines | "When I say study mode, open Word, turn on dark mode and set the volume to 20", then just "study mode". "What routines do I have?", "Delete the routine study mode" |
| Memory | "Remember that my exam is on 12 January", "When is my exam?", "Forget about my exam" |
| Selected text | Select it, then "Fix the grammar", "Make this shorter", "Make this formal", "Translate this to Hindi", "Summarize this", "Read this aloud" |
| Weather | "My city is Pune", then "What's the weather tomorrow?" |
| Longer jobs | "Reply that 11 is perfect", "Change the language to French and save it", "Add the cheapest one to my cart". Jarvis looks at the screen, does a step, and looks again until it is done. Say "stop" or click **Stop** to end it |
| Files and folders | "Move the lab report to my documents", "Rename lab report to final version", "Open the college folder" |
| Installing apps | "Install VLC media player", "Uninstall Zoom", "Force close Word" |
| Your fingers | "Start hand control", "use my hands", "stop hand control" |
| Your Claude | "Ask Claude to explain recursion", "Ask Claude about this" (with text selected), "Have Claude work on my attendance project and add a search box", "Open my history essay in Claude", then "send it" |
| Several steps | "Open Chrome and set the volume to 30" |

For night light, hotspot, battery saver, do not disturb, screen rotation and Windows updates, he opens the right page of Settings.

For anything else, the AI writes a PowerShell command. If it only looks something up, such as which program uses the most memory, it runs at once for your voice. If it changes anything, he asks first.

## In Telugu

| Kind | Examples |
|---|---|
| Apps and windows | "Chrome open cheyyi", "Edge close cheyyi", "ee window close cheyyi", "Word open cheyyi, volume tagginchu" |
| Sound and screen | "volume penchu", "volume koncham tagginchu", "volume yabhai cheyyi", "mute cheyyi", "brightness tagginchu" |
| Music and web | "song pause cheyyi", "next song play cheyyi", "tarvati pata", "YouTube lo Telugu songs play cheyyi", "Google lo cricket score search cheyyi" |
| PC | "screenshot teesuko", "Bluetooth on cheyyi", "computer lock cheyyi", "aidu nimishalaku timer pettu", "samayam enta", "battery enta undi", "repu weather ela untundi" |
| Done | "vinadam aapu" |

He also understands free sentences, in your own words: "ఇక్కడ చాలా చీకటిగా ఉంది, స్క్రీన్ వెలుగు పెంచు", "అమ్మకి ఫోన్ చేయాలని గుర్తు చెయ్యి పది నిమిషాల తర్వాత", "హైదరాబాద్ లో వాతావరణం ఎలా ఉంది".

- Jarvis answers in Telugu when you speak Telugu. You can answer "Shall I go ahead?" with "avunu" or "vaddu".
- A free sentence is written down, translated and then worked out by the AI. So now and then he gets one wrong, and before he shuts down, restarts or puts the PC to sleep because of one, he asks.
- Telugu talk that isn't a command is ignored. His window shows what it sounded like, which helps if he missed a command.

## In a noisy room

In a classroom or another place full of people, Jarvis notices how loud the room is, and listens only to a voice that is clearly louder. So speak towards the microphone, or use a headset. **Learn my voice** helps most, because then he ignores everyone else.

## What it asks about

Most things run at once. These wait for a **yes** by voice or click, and no answer counts as no:

| Asks everyone, every time | Asks until it knows your voice |
|---|---|
| Emptying the Recycle Bin | Deleting a file (it goes to the Recycle Bin) |
| Installing or removing apps | Shutting down or restarting |
| Forcing an app to close | Signing out |
| PowerShell commands that change something, and all administrator commands | PowerShell commands that only look something up |
| Clicking anything that may cost money | |

For administrator commands, Windows shows its own Yes or No box as well. Jarvis itself never runs as administrator.

Text on a web page or in an email can't give Jarvis orders. After reading the screen, it may only do harmless things, or what your own words asked for.

## Your voice

Click **Learn my voice** and read seven sentences in English and five in Telugu aloud, so Jarvis acts only on your voice. A voice sounds different in another language. If he already knows it in English, he asks only for the five in Telugu. Until then, harmless Telugu commands also work with a voice that matches only roughly. It saves numbers that describe your voice, not recordings, in `voice profile.dat`, encrypted for your Windows account.

- If it ignores you, learn your voice again in the room and with the microphone you normally use.
- It is not a perfect lock. A recording of you or a very similar voice could pass, and anyone at the keyboard can type commands.
- To let anyone use it, turn off **Only my voice**. To forget your voice, delete `voice profile.dat`.

## Finger control

Say "start hand control", or use the switch in the window. Hold one hand up in front of the camera, with your palm towards it.

| Do this | It does |
|---|---|
| Thumb and index finger open, the rest closed: move your finger | Moves the pointer. The tip of your index finger steers |
| Tap your index finger with your thumb | Clicks, right at the touch. A short tap is enough, and the finger may curl. Twice for a double-click |
| Keep them together for half a second and move | Drags |
| Open your middle finger too, and move up or down | Scrolls, like on a phone |
| With both fingers up, touch your thumb with your middle finger | Right-clicks |
| Close your hand | Nothing, so you can move your hand freely |

- The small box at the bottom right shows what Jarvis sees of your hand. If he doesn't see it, it says what helps: more light, or opening your whole hand for a moment.
- You can also point with your finger and say "click".
- When you switch it off, Jarvis's window shows how it went in numbers: how often your hand was seen, how dark it was and how many clicks there were. Only numbers, and nothing is saved.
- It works like a touchpad: a slow finger moves the pointer a little, for small buttons, and a quick one takes it across the screen. A finger that is held still doesn't move it.
- If your hand gets too far to one side, close it, move it back and open it again. The pointer waits for you.
- The camera is on only while finger control is on. It goes off by itself after 90 seconds without a hand. Pictures are looked at on this PC and never saved.
- With a lamp or window behind you, your hand is black in the picture. Jarvis makes the camera brighter until he can see your fingers, which takes about a second. When finger control goes off, he puts the camera's settings back, also if he was closed suddenly.
- Light from the front and a distance of about half a metre work best. Hold your hand beside your face, not in front of your body. Windows doesn't let any app control administrator windows this way.

## Your Claude

When you say "Claude", Jarvis opens your own Claude app with the message filled in. Nothing is sent until you say "send it" or press Enter. Jarvis doesn't have your Claude login.

- **Project folders:** programming folders open in Claude Code, others in Cowork. Claude asks you to allow the folder first.
- **Projects on claude.ai:** copy the project's link once and say "save this Claude project as physics". After that, "open my Claude project physics" works.

## Pictures

`my icon.png` is the app icon and `my badge.png` is what appears at the top right. Replace either file and restart Jarvis to change it. If they are missing, Jarvis uses its own robot face.

`routines.json` and `memory.json` hold your routines and what you asked Jarvis to remember, as plain text. Don't store passwords in them.

## Settings

Quit Jarvis, then edit `settings.json`.

| Setting | Meaning |
|---|---|
| `call_me` | What Jarvis calls you |
| `keep_listening_seconds` | How long it keeps listening after a command. 0 means one command per "Hey Jarvis" |
| `voice_match_threshold` | `null` = automatic. Lower (0.35) accepts you more easily, higher (0.55) is stricter |
| `hotkey` | Shortcut to start and stop listening, such as `ctrl+alt+j` |
| `wake_threshold` | Lower (0.3) hears "Hey Jarvis" more easily, higher (0.7) triggers less by accident |
| `telugu` | `false` to listen for English only |
| `voice_rate` | Speaking speed, -10 to 10 |
| `voice_effect` | `true` for the polished AI sound, `false` for the plain voice |

## Folder

Everything is kept in this folder, including the models, screenshots and voice notes. Two things are outside it: Python 3.12, and one entry in Windows' list of apps that start with the PC. Turning off **Start with Windows** removes that entry.

If OneDrive syncs this folder, right-click it in File Explorer and choose **Always keep on this device**, so Jarvis still works offline.

To rebuild it after moving the folder or losing `.venv`:

```powershell
py -3.12 -m venv --clear .venv
.\.venv\Scripts\python.exe install.py
```

Run the tests with `.\.venv\Scripts\python.exe -m unittest discover -s tests`. Eight slower checks use the real models without carrying anything out: `tests\check_hearing.py` (speech accuracy), `tests\check_listening.py` ("Hey Jarvis" and commands with accents, distance, music and people talking), `tests\check_telugu.py` (commands in Telugu, and other talk), `tests\check_classroom.py` (a room full of people talking), `tests\check_conversation.py` (a whole conversation, with interruptions), `tests\check_ai.py` (which actions the AI picks), `tests\check_jobs.py` (longer jobs, in a hidden browser) and `tests\check_speed.py` (time from the end of speech to the action). Quit Jarvis before running the speed check.

Licences: the hand-tracking models come from Google's MediaPipe, by way of OpenCV, and from OpenMMLab's RTMPose, retrained by tasmulaev (all Apache 2.0). The "Hey Jarvis" model (openWakeWord) and the Alan voice (Piper) are for non-commercial use. The voice-matching model comes from WeSpeaker (CC BY 4.0). The recordings behind the two Telugu voices (Piper) are also CC BY 4.0. Telugu speech recognition and translation are by AI4Bharat (MIT).
