# Jarvis user guide

Control this PC by voice. Speech recognition, voice matching, screen reading and the AI all run on the PC itself. Your voice, the camera, pictures of your screen and what Jarvis remembers are not sent anywhere. The internet is used only for what you ask for: the weather (open-meteo.com gets the name of the city), research (your topic goes to a search engine and Wikipedia, and he reads the pages he finds), websites he opens, and Claude. If you turn on **Big brain**, hard requests also go to Claude or Google's Gemini (see below).

## Use it

Jarvis starts with Windows and waits in the background. To start it yourself, double-click **Jarvis** (or **Start Jarvis.bat**). It takes about half a minute to load.

1. Say **"Hey Jarvis"**. It answers "Yes, Boss?" and the badge appears at the top right. If you say the command straight away, it skips the answer and does it. "Hey Jarvis" also works while it is talking: it stops and listens.
2. Give as many commands as you like without saying "Hey Jarvis" again.
3. Say **"stop listening"** when you're done. It also stops after 2 minutes without a command.

You can put several things in one command: "Open Edge and open YouTube", "Close Chrome, open Spotify and set the volume to 40". Jarvis often does the first part while you are still speaking.

To stop him at any time, say "stop", click **Stop**, or press **Esc twice**.

You can also speak **Telugu**, also mixed with English: "YouTube open cheyyi", "volume penchu". See below.

Jarvis listens through the microphone that is set as default in Windows, and switches along when you change it or plug in a headset. If that one gives no sound at all, for example because the headset is off, it listens through another one until it does: first a headset with a cable, otherwise the PC's own. It changes between the two by itself if your voice is clearer through the other, for example because the headset lies on the table. You can also pick a fixed one in the window.

If the microphone is muted in Windows, often because its key on the keyboard was pressed, his window says so in red. When you press **Ctrl + Alt + J**, he offers to turn it on. You can also type "unmute my microphone".

Until you say "Hey Jarvis", sound is only checked for the name. That happens on this PC, and nothing of it is kept.

You can also press **Ctrl + Alt + J** to start, and press it again to stop. Or click **Speak**, or type. Jarvis stays quiet when a command worked, and only writes it in his window. He turns green again right after the last step, and checks the result in the background. He speaks when you asked something, when he needs your answer, for alarms and timers, and when something didn't work. You don't have to wait for him either: what you say while he is still working comes next.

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
| Which browser | "Open Google Classroom in Chrome, not in Edge", "I said Chrome, not Edge" (the same page again, in Chrome), "Always open websites in Chrome". If you name none, he uses the browser you have open. "Close YouTube" closes only that tab |
| Media and web | "Pause the music", "Next song", "Play Srivalli", "ప్లే శ్రీవల్లి" (finds it on YouTube and starts the first video that fits; a song that is on the screen goes first), "Search for cricket scores" |
| Files | "Open my downloads folder", "Find my resume", "Delete the file old notes", "Restore the last deleted file", "Make a new text file called ideas", "Zip the folder lab reports", "Unzip photos" |
| Typing | "Type hello everyone", "Press enter", "Copy that", "Read what I copied" |
| PC | "Take a screenshot", "Lock my computer", "Shut down", "Shut down in 30 minutes", "Battery level", "What's my IP address", "Start a screen recording" |
| Reminders and alarms | "Set a timer for 5 minutes", "Remind me in an hour to call home", "Wake me up at 7", "Remind me at 5 pm to call dad". They need Jarvis and the PC to stay on |
| Routines | "When I say study mode, open Word, turn on dark mode and set the volume to 20", then just "study mode". "What routines do I have?", "Delete the routine study mode" |
| Memory | "Remember that my exam is on 12 January", "When is my exam?", "Forget about my exam" |
| Selected text | Select it, then "Fix the grammar", "Make this shorter", "Make this formal", "Translate this to Hindi", "Summarize this", "Read this aloud" |
| Weather | "My city is Pune", then "What's the weather tomorrow?" |
| Longer jobs | "Reply that 11 is perfect", "Change the language to French and save it", "Add the cheapest one to my cart". Jarvis looks at the screen, does a step, and looks again until it is done. See below |
| Many files at once | "Sort my downloads folder by type", "Put the bills in a folder called Bills", "Put the files back", "Which file did I write about electrons", "Attach my maths notes to this mail" |
| Files and folders | "Move the lab report to my documents", "Rename lab report to final version", "Open the college folder" |
| Installing apps | "Install VLC media player", "Uninstall Zoom", "Force close Word" |
| Your fingers | "Start hand control", "use my hands", "stop hand control" |
| Your Claude | "Put this assignment in Claude and finish it" (with the text of the page), "Ask Claude to explain recursion", "Ask Claude about this" (with text selected), "Have Claude work on my attendance project and add a search box", "Open my history essay in Claude", then "send it" |
| Several steps | "Open Chrome and set the volume to 30" |
| The same again | "Again", "A bit more", "A bit less", "Undo that" |
| Show me how | "Show me how to change my wallpaper", "How do I connect a printer?", "Where is the Save button?" He points at each place and you click. Say "you do it" and he takes over |
| Drawing on the screen | "Circle the price", "Point an arrow at the Send button", "Highlight the due date", "Label the search box as type here", then "Make it red", "Make the circle bigger", "Move the arrow to the left", "Erase the arrow", "Clear the drawing". "Let me draw" lets you draw yourself. Nothing under it changes |
| Diagrams | "Draw a diagram of how a plant grows" |
| Research and writing | "Research electric cars and write a summary" (with its sources), "Write a leave letter to my principal", "Write a Python program that sorts a list" (it is only shown to you, never run) |
| Email and calendar | "Draft an email to Priya about the lab report" (you send it), "Put a dentist appointment in my calendar on Monday at 10" |
| Keeping watch | "Tell me when the download is done", "Tell me when Ravi replies", "What are you watching for?", "Stop watching" |
| In the background | "Fill in this form in the background". He works in that window without your mouse, so you can go on with something else. Not every app allows it |
| How he should be | "From now on, answer in short sentences", "What are my rules?", "Look only at Chrome", "Look at everything again", "Tell me what you will do first", "Do things straight away" |
| What he did | "What did you just do?", "What did you do today?", "Check yourself", "Forget what we talked about" |

**During a longer job** you can correct him ("no, the second one"), say "pause", and later "go on". If you use the mouse or keyboard yourself, he waits and then looks again. You can start something else in between and ask "What were you doing?". Before he sends something at the end of such a job, he shows it for two seconds, so that Esc or "stop" can still prevent it. He asks before he sends the same thing twice.

For night light, hotspot, battery saver, do not disturb, screen rotation and Windows updates, he opens the right page of Settings.

For anything else, the AI writes a PowerShell command. If it only looks something up, such as which program uses the most memory, it runs at once for your voice. If it changes anything, he asks first.

## Big brain

The AI on this PC is quick and private, but small. With the switch **Big brain**, requests that have no simple rule go to a large AI: what is on your screen, long or unusual jobs, free sentences in Telugu, and questions. It looks at the screen, does several steps, and looks again until all is done. Click **Choose** beside the switch to pick one, or both:

- **Claude, with your own API key.** Create a key at platform.claude.com, save it in Windows as the environment variable `ANTHROPIC_API_KEY`, restart Jarvis and click **Use Claude**. This is the cleverest: in 18 test jobs, in English and Telugu, it did all right, in 1 to 14 seconds each. What Jarvis asks is billed to that key. He uses the strongest one, Opus, and Sonnet if only Opus has reached its limit.
- **Google's Gemini, free.** Click **Get a key**, sign in at Google AI Studio, create an API key and paste it into the field. It is kept in `gemini key.dat`, encrypted for your Windows account. It helps out when Claude can't, but it can be slow.

What you should know:

- **What leaves this PC:** your words as text, pictures of your screen, and what he looks up for the job, such as the names of files, or of the buttons and links in front of you, only for such requests. He asks before he reads what is written in a file that way. Your voice is never sent, password managers are black in the pictures, and what he recognises as talk that isn't for him stays here. Simple commands stay here as well. On Gemini's free plan, Google may use what it gets to improve its products. For Claude, Anthropic's terms for the API apply.
- **Names need no big brain:** if exactly one link or button in the window in front has the name you say, as in "open the PCA assignment", Jarvis clicks it by himself, in about half a second. It works in Telugu too, by sound: "పీసీఏ అసైన్మెంట్ ఓపెన్ చెయ్యి". A name may be heard a little bent ("ఎస్యన్" for SVM), and sentences that were written down in English words but in Telugu order ("Time table open jai") count as Telugu. Every word has to fit, and only one name may, otherwise the big brain looks. English sentences with Telugu names work the same way ("play Dabidi Dibidi"). In tests with computer voices, 100 of 110 Telugu sentences were clicked at once, and none wrongly. He reads the names while you speak, and checks that the thing is still there before he clicks. Buttons such as Send, Pay and Delete are never clicked this way.
- **How quick it is:** the first click comes about 2 seconds after your last word, because Claude itself needs about 1.4 seconds to start. It plans the whole job in one go, also for pages that aren't open yet: Jarvis waits until each button or box is there, finds it by its name, and scrolls to it if it has to. So a reply to a message takes about 3 seconds in tests, and a form about 4. Jarvis asks it while you are finishing your sentence, but only after he has recognised your voice, and does nothing before the sentence is over.
- **Live screen:** while you speak, Jarvis takes a picture of the screen twice a second, so a fresh one is ready the moment you stop. They stay in memory on this PC, and each one replaces the one before. Only if a request needs Claude, one is sent. Claude takes still pictures and no video. Sending them ahead was tried: it was 0.1 seconds quicker, for twice the cost.
- **Files:** what is written in your files is only searched by Windows' own index, on this PC. Claude gets names, places and dates. Before many files are moved, he asks once and says what goes where. Nothing is ever replaced, and "put the files back" undoes the last sorting.
- **What Claude has worked out:** if the same words led Claude to the same clicks twice, Jarvis does them himself from then on, in a fraction of a second. If a button isn't there any more, Claude looks again. Words like "latest", "this" or "tomorrow" mean something else each time, so those always go to Claude, and so does everything that sends, deletes or closes something.
- **Practice:** click **Practice**, or say "practice with me". He shows 23 short commands, one after the other, and you read them aloud. Nothing is carried out. He keeps how each one sounds in your voice, and knows it again even if the words come out wrong. With two test voices with an accent, he understood 29 of 46 commands before and 44 after. He also keeps learning while you use him, from commands that he understood clearly. How they sound is kept in `my voice patterns.dat`: numbers that can't be played, locked for your Windows account, and never sent. What he heard in the last practice is in `practice result.txt`. Delete these files to start afresh.
- **How you say things:** if he misses something and you say it again within 12 seconds, he remembers what the first one had sounded like, and understands it the next time. Only from your own voice, and never for closing, deleting, sending or switching something on or off. If it was wrong, say "no" straight after it. The words are kept in `my way of speaking.json`. Delete that file to start afresh.
- **What he asks about** stays the same. Whatever the big brain wants to do passes the same checks, by what a button is really called. It never types passwords.
- **Without internet**, or when all limits are reached, the AI on this PC takes over, and his window says so.
- **To stop it**, turn the switch off. **Choose**, then **Stop using Claude**, ends the use of Claude.

## In Telugu

| Kind | Examples |
|---|---|
| Apps and windows | "Chrome open cheyyi", "Edge close cheyyi", "ee window close cheyyi", "Word open cheyyi, volume tagginchu" |
| Sound and screen | "volume penchu", "volume koncham tagginchu", "volume yabhai cheyyi", "mute cheyyi", "brightness tagginchu" |
| Music and web | "song pause cheyyi", "next song play cheyyi", "tarvati pata", "YouTube lo Telugu songs play cheyyi", "Google lo cricket score search cheyyi" |
| PC | "screenshot teesuko", "Bluetooth on cheyyi", "computer lock cheyyi", "aidu nimishalaku timer pettu", "samayam enta", "battery enta undi", "repu weather ela untundi" |
| The same again | "malli", "inka koncham", "koncham takkuva" |
| Everything else in the list above | "వాల్‌పేపర్ ఎలా మార్చాలి", "ధర చుట్టూ సర్కిల్ గీయి", "డౌన్‌లోడ్ అయిపోయాక చెప్పు", "ప్రిన్సిపాల్ కి లీవ్ లెటర్ రాయి", "సోమవారం పది గంటలకి డెంటిస్ట్ అపాయింట్‌మెంట్ క్యాలెండర్ లో పెట్టు" |
| Done | "vinadam aapu" |

He also understands free sentences, in your own words: "ఇక్కడ చాలా చీకటిగా ఉంది, స్క్రీన్ వెలుగు పెంచు", "అమ్మకి ఫోన్ చేయాలని గుర్తు చెయ్యి పది నిమిషాల తర్వాత", "హైదరాబాద్ లో వాతావరణం ఎలా ఉంది".

- Jarvis answers in Telugu when you speak Telugu. You can answer "Shall I go ahead?" with "avunu" or "vaddu".
- A free sentence is written down, translated and then worked out by the AI. So now and then he gets one wrong, and before he shuts down, restarts or puts the PC to sleep because of one, he asks.
- Telugu talk that isn't a command is ignored. His window shows what it sounded like, which helps if he missed a command.

## In a noisy room

English with an accent: two ears listen, one for English and one for Telugu. If neither writes down a command, what both heard is compared with the sound of about 250 common commands and the apps on this PC, and only a clear winner counts. "Data relayable" and దాటరిలేవల్ together are "battery level".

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

Password managers are blacked out in the pictures of the screen that the AI sees.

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

When you say "Claude", Jarvis opens your own Claude app with the message filled in, adds the text of the page if you mean that, shows it for two seconds and sends it. Esc or "stop" prevents that. If he can't be sure that the cursor is in the new chat, he leaves it to you: then say "send it" or press Enter. Jarvis doesn't have your Claude login.

- **Project folders:** programming folders open in Claude Code, others in Cowork. Claude asks you to allow the folder first.
- **The other way round:** your Claude can also use this PC through Jarvis, but only if you want it. Say "let my Claude use this PC" and answer yes. Then connect it once, with this command in a terminal: `claude mcp add jarvis -- ".venv\Scripts\python.exe" "jarvis_mcp.py"`, with the full paths of these two files in Jarvis's folder. Jarvis asks you before Claude sees your screen, every time, and before anything that isn't harmless. "Don't let my Claude use this PC" closes the door again.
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
| `browser` | Where websites open: `chrome`, `edge`, `firefox` or `brave`. Empty means the one you have open |
| `big_brain` | `false` to keep everything on this PC |
| `claude_model` | `opus`, `sonnet` or `haiku` (weaker, but quicker and cheaper). Empty means Opus, then Sonnet |
| `hotkey` | Shortcut to start and stop listening, such as `ctrl+alt+j` |
| `wake_threshold` | Lower (0.3) hears "Hey Jarvis" more easily, higher (0.7) triggers less by accident |
| `telugu` | `false` to listen for English only |
| `voice_rate` | Speaking speed, -10 to 10 |
| `voice_effect` | `true` for the polished AI sound, `false` for the plain voice |

## Folder

Everything is kept in this folder, including the models, screenshots and voice notes. One thing is outside it: an entry in Windows' list of apps that start with the PC. Turning off **Start with Windows** removes that entry.

If OneDrive syncs this folder, right-click it in File Explorer and choose **Always keep on this device**, so Jarvis still works offline.

If you move the folder, double-click **Install Jarvis** once in the new place. What was downloaded stays.

Run the tests with `.\.venv\Scripts\python.exe -m unittest discover -s tests -t .`. Nineteen slower checks, most of them with the real models, carry nothing out: `tests\check_hearing.py` (speech accuracy), `tests\check_listening.py` ("Hey Jarvis" and commands with accents, distance, music and people talking), `tests\check_telugu.py` (commands in Telugu, and other talk), `tests\check_accent.py` (English commands with an Indian accent), `tests\check_classroom.py` (a room full of people talking), `tests\check_conversation.py` (a whole conversation, with interruptions), `tests\check_ai.py` (which actions the AI picks), `tests\check_jobs.py` (longer jobs, in a hidden browser), `tests\check_guide.py` ("show me how"), `tests\check_background.py` (work without the mouse), `tests\check_telugu_sense.py` (what Telugu sentences mean), `tests\check_window.py` (his window, on a desktop nobody sees), `tests\check_big.py` (the big brain, with your key and made-up pages), `tests\check_names.py` (clicking by name in a real browser), `tests\check_steps.py` (pages that only open after a click, scrolling and playing, in a real browser), `tests\check_no_window.py` (no black window for Claude), `tests\check_tabs.py` (closing one tab in a real browser), `tests\check_mixed.py` (exactly the right action for about 200 sentences in both languages) and `tests\check_speed.py` (time from the end of speech to the action). Quit Jarvis before running the speed check, and don't run the ones with a hidden browser at the same time.

Licences: the hand-tracking models come from Google's MediaPipe, by way of OpenCV, and from OpenMMLab's RTMPose, retrained by tasmulaev (all Apache 2.0). The "Hey Jarvis" model (openWakeWord) and the Alan voice (Piper) are for non-commercial use. The voice-matching model comes from WeSpeaker (CC BY 4.0). The recordings behind the two Telugu voices (Piper) are also CC BY 4.0. Telugu speech recognition and translation are by AI4Bharat (MIT).
