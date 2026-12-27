"""The app window and tray icon."""
from __future__ import annotations

import queue
import webbrowser

import customtkinter as ctk

from . import bigbrain, face, startup
from .attention import EscapeTwice
from .engine import Engine
from .settings import VOICE_PROFILE, Settings
from .winapi import Hotkey

ACCENT, GREEN, AMBER, RED, GREY = "#3B82F6", "#22C55E", "#F59E0B", "#EF4444", "#6B7280"
DEFAULT_MIC = "Windows default microphone"


class App(ctk.CTk):
    def __init__(self, settings: Settings, background: bool = False, show_signal=None):
        super().__init__()
        self.settings = settings
        self._show_signal = show_signal
        self.events: queue.Queue = queue.Queue()
        self.engine = Engine(settings, lambda event, **data: self.events.put((event, data)))
        self.tray = None
        self._told_about_tray = False
        self._checked_mic, self._silent_polls = None, 0
        shortcut = settings.hotkey.replace("+", " + ").title()
        self._states = {
            "loading": ("Starting up...", AMBER),
            "ready": (f'Say "{settings.wake_phrase}" or press {shortcut}', GREEN),
            "typing_only": ("Voice is off. You can type commands", GREY),
            "paused": ("Microphone is off", GREY),
            "listening": (f'Listening. Say "stop listening" or press {shortcut} to end', ACCENT),
            "thinking": ("Working on it...", AMBER),
            "busy": ("Working. You can already say the next thing", ACCENT),
            "speaking": ("Speaking...", ACCENT),
            "confirming": ("Waiting for your yes or no", RED),
            "learning": ("Learning your voice. Read aloud", ACCENT),
        }
        self._build()
        self.badge = face.Badge(self, lambda: self.engine.mic.level if self.engine.mic else 0.0)
        self.hand_view = face.HandView(self)
        self.pointer = face.Pointer(self)
        self.board = face.Board(self, self.engine.drawing)
        self._start_tray()
        if background and self.tray:
            self.withdraw()
            self._told_about_tray = True  # It was meant to start hidden, so there is nothing to explain.
        self.protocol("WM_DELETE_WINDOW", self._hide)
        self.hotkey = Hotkey(settings.hotkey, self.engine.toggle,
                             lambda text: self.events.put(("error", {"text": text})))
        self.hotkey.start()
        self.escape = EscapeTwice(lambda: self.engine.active or self.board.drawing_by_hand, lambda: (self.events.put(("pen", {"on": False})), self.engine.active and self.engine.escape()))
        self.escape.start()
        self.engine.start()
        self.after(50, self._poll)

    # --- Layout ---

    def _build(self) -> None:
        self.title("Jarvis")
        self.after(300, self._brand)  # The toolkit sets its own icon first.
        scale = self._get_window_scaling()
        left = (self.winfo_screenwidth() - 460 * scale) / 2
        top_edge = max(0, (self.winfo_screenheight() - 690 * scale) / 2 - 40 * scale)  # Clear of the taskbar.
        self.geometry(f"460x690+{int(left)}+{int(top_edge)}")
        self.minsize(400, 480)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self, corner_radius=12)
        top.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))
        top.grid_columnconfigure(1, weight=1)
        self.dot = ctk.CTkLabel(top, text="●", font=("Segoe UI", 20), text_color=AMBER)
        self.dot.grid(row=0, column=0, padx=(14, 8), pady=(10, 2))
        self.status = ctk.CTkLabel(top, text="Starting up...", anchor="w", font=("Segoe UI Semibold", 15))
        self.status.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=(10, 2))
        self.level = ctk.CTkProgressBar(top, height=6, progress_color=GREEN)
        self.level.set(0)
        self.level.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 12))

        self.log = ctk.CTkTextbox(self, wrap="word", font=("Segoe UI", 13), state="disabled", corner_radius=12)
        self.log.grid(row=1, column=0, sticky="nsew", padx=14)
        for tag, color in {"you": ACCENT, "error": RED, "muted": GREY}.items():
            self.log.tag_config(tag, foreground=color)

        self.confirm_box = ctk.CTkFrame(self, corner_radius=12, border_width=2, border_color=RED)
        self.confirm_box.grid_columnconfigure((0, 1), weight=1)
        self.confirm_text = ctk.CTkTextbox(self.confirm_box, height=90, wrap="word", font=("Segoe UI", 13))
        self.confirm_text.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(12, 6))
        ctk.CTkButton(self.confirm_box, text="Cancel", fg_color=GREY, hover_color="#4B5563",
                      command=lambda: self.engine.answer(False)).grid(row=1, column=0, sticky="ew", padx=(12, 6), pady=(0, 12))
        ctk.CTkButton(self.confirm_box, text="Allow", fg_color=RED, hover_color="#B91C1C",
                      command=lambda: self.engine.answer(True)).grid(row=1, column=1, sticky="ew", padx=(6, 12), pady=(0, 12))

        self.learn_box = ctk.CTkFrame(self, corner_radius=12, border_width=2, border_color=ACCENT)
        self.learn_box.grid_columnconfigure(0, weight=1)
        self.learn_step = ctk.CTkLabel(self.learn_box, text="", anchor="w", text_color=ACCENT)
        self.learn_step.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 0))
        ctk.CTkButton(self.learn_box, text="Cancel", width=70, height=26, fg_color=GREY, hover_color="#4B5563",
                      command=self.engine.interrupt).grid(row=0, column=1, padx=12, pady=(10, 0))
        self.learn_text = ctk.CTkLabel(self.learn_box, text="", wraplength=390, justify="left", anchor="w",
                                       font=("Segoe UI Semibold", 17))
        self.learn_text.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 14))

        entry_row = ctk.CTkFrame(self, fg_color="transparent")
        entry_row.grid(row=3, column=0, sticky="ew", padx=14, pady=(8, 4))
        entry_row.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(entry_row, placeholder_text="Or type a command, then press Enter", height=36)
        self.entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.entry.bind("<Return>", self._send)
        ctk.CTkButton(entry_row, text="Speak", width=70, height=36, command=self.engine.listen).grid(row=0, column=1, padx=(0, 8))
        ctk.CTkButton(entry_row, text="Stop", width=60, height=36, fg_color=GREY, hover_color="#4B5563",
                      command=self.engine.interrupt).grid(row=0, column=2)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=4, column=0, sticky="ew", padx=14, pady=(4, 12))
        bottom.grid_columnconfigure(0, weight=1)
        self.mic_menu = ctk.CTkOptionMenu(bottom, values=self._microphones(), command=self._pick_mic, dynamic_resizing=False)
        self.mic_menu.set(self.settings.microphone or DEFAULT_MIC)
        self.mic_menu.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(bottom, text="Learn my voice", width=120, command=self.engine.learn_voice).grid(row=0, column=1)
        switches = ctk.CTkFrame(bottom, fg_color="transparent")
        switches.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        switches.grid_columnconfigure((0, 1, 2, 3), weight=1)

        def switch(column, text, on, command):
            made = ctk.CTkSwitch(switches, text=text, width=50, switch_width=32, command=command)
            made.select() if on else made.deselect()
            made.grid(row=0, column=column, sticky="w")
            return made
        self.mic_switch = switch(0, "Mic", True, self._toggle_mic)
        self.voice_switch = switch(1, "Replies", self.settings.voice_replies, self._toggle_voice)
        self.owner_switch = switch(2, "Only my voice", self.settings.only_my_voice and VOICE_PROFILE.exists(), self._toggle_owner)
        self.screen_switch = switch(3, "See screen", self.settings.see_screen, self._toggle_screen)
        self.hands_switch = ctk.CTkSwitch(switches, text="Finger control (uses the camera while it's on)", switch_width=32, command=self._toggle_hands)
        self.hands_switch.grid(row=1, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ctk.CTkButton(switches, text="Practice", width=70, height=26, fg_color=GREY, hover_color="#4B5563", command=self.engine.practice).grid(row=1, column=3, sticky="e", pady=(10, 0))
        self.big_switch = ctk.CTkSwitch(switches, text="Big brain (hard requests go online)", switch_width=32, command=self._toggle_big)
        self.big_switch.grid(row=2, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ctk.CTkButton(switches, text="Choose", width=70, height=26, fg_color=GREY, hover_color="#4B5563", command=self._ask_brain).grid(row=2, column=3, sticky="e", pady=(10, 0))
        if self.settings.big_brain and self._has_big():
            self.big_switch.select()

    def _has_big(self) -> bool:
        return self.settings.use_claude or bigbrain.KEY_FILE.exists()

    def _brand(self) -> None:
        icon = face.write_icon()
        self.iconbitmap(icon)
        try:
            startup.brand_window(int(self.wm_frame(), 16), icon)
        except Exception as error:  # Only looks are affected.
            self._write(f"The taskbar name couldn't be set: {error}", "muted")

    @staticmethod
    def _microphones() -> list[str]:
        try:
            from .speech import microphones
            return [DEFAULT_MIC, *microphones()]
        except Exception:
            return [DEFAULT_MIC]

    # --- User actions ---

    def _send(self, _event=None) -> None:
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            self.engine.submit(text)

    def _pick_mic(self, name: str) -> None:
        self.engine.use_microphone(None if name == DEFAULT_MIC else name)

    def _toggle_mic(self) -> None:
        self.engine.set_paused(not self.mic_switch.get())

    def _toggle_voice(self) -> None:
        self.settings.voice_replies = bool(self.voice_switch.get())
        self.settings.save()

    def _toggle_screen(self) -> None:
        self.settings.see_screen = bool(self.screen_switch.get())
        self.settings.save()

    def _toggle_big(self) -> None:
        if self.big_switch.get() and not self._has_big():
            self.big_switch.deselect()  # Turned on once one works.
            self._ask_brain()
            return
        self.settings.big_brain = bool(self.big_switch.get())
        self.settings.save()

    def _ask_brain(self) -> None:
        """A small window for choosing the big brain: Claude with an API key, or a free key for Google's Gemini."""
        if getattr(self, "key_box", None) is not None and self.key_box.winfo_exists():
            self.key_box.lift()
            return
        box = self.key_box = ctk.CTkToplevel(self)
        box.title("Big brain")
        box.geometry("460x500")
        box.transient(self)
        box.grid_columnconfigure((0, 1), weight=1)

        def words(row, text, bold=False, color=None):
            made = ctk.CTkLabel(box, text=text, wraplength=420, justify="left", anchor="w", font=("Segoe UI Semibold", 15) if bold else None, **({"text_color": color} if color else {}))
            made.grid(row=row, column=0, columnspan=2, sticky="ew", padx=18, pady=(14 if bold else 2, 2))
            return made
        words(0, "Claude, with your own API key (the cleverest)", bold=True)
        words(1, "Create a key at platform.claude.com, save it in Windows as the environment variable ANTHROPIC_API_KEY and restart Jarvis. What Jarvis asks is billed to that key.")
        ctk.CTkButton(box, text="Use Claude" if not self.settings.use_claude else "Stop using Claude", command=self._use_claude).grid(row=2, column=0, columnspan=2, sticky="ew", padx=18, pady=(4, 2))
        words(3, "Google's Gemini (free)", bold=True)
        words(4, "Click Get a key, sign in, click Create API key, copy it and paste it here. " + ("There is a key already." if bigbrain.KEY_FILE.exists() else "It helps out when Claude can't."))
        entry = ctk.CTkEntry(box, show="\u2022", height=34, placeholder_text="Paste your key here")
        entry.grid(row=5, column=0, columnspan=2, sticky="ew", padx=18, pady=(4, 2))

        def save(_event=None):
            if entry.get().strip():
                self.key_note.configure(text="Trying it. A new key can need up to a minute...", text_color=GREY)
                self.engine.use_key(entry.get().strip())
        entry.bind("<Return>", save)
        ctk.CTkButton(box, text="Get a key", fg_color=GREY, hover_color="#4B5563", command=lambda: webbrowser.open(bigbrain.KEY_PAGE)).grid(row=6, column=0, sticky="ew", padx=(18, 6), pady=6)
        ctk.CTkButton(box, text="Save", command=save).grid(row=6, column=1, sticky="ew", padx=(6, 18), pady=6)
        self.key_note = words(7, "", color=RED)
        words(8, "For hard requests, your words and a picture of your screen go to the one you choose. Password managers are always black in it. Simple commands and the sound of your voice stay on this PC.", color=GREY)
        box.after(120, lambda: box.winfo_exists() and box.lift())

    def _use_claude(self) -> None:
        on = not self.settings.use_claude
        self.key_note.configure(text="One moment...", text_color=GREY)
        self.engine.use_claude(on)

    def _on_big(self, on: bool, text: str) -> None:
        self._write(text, "muted" if on else "error")
        self.big_switch.select() if on else self.big_switch.deselect()
        box = getattr(self, "key_box", None)
        if box is not None and box.winfo_exists():
            box.destroy() if on else self.key_note.configure(text=text, text_color=RED)

    def _toggle_hands(self) -> None:
        self.engine.use_hands(bool(self.hands_switch.get()))

    def _toggle_owner(self) -> None:
        if self.owner_switch.get() and not VOICE_PROFILE.exists():
            self.owner_switch.deselect()  # Turned on once a voice has been learned.
            self.engine.learn_voice()
            return
        self.settings.only_my_voice = bool(self.owner_switch.get())
        self.settings.save()

    # --- Tray ---

    def _start_tray(self) -> None:
        try:
            import pystray
            self.tray = pystray.Icon("Jarvis", face.icon_picture(64), "Jarvis", pystray.Menu(
                pystray.MenuItem("Open", lambda: self.events.put(("show", {})), default=True),
                pystray.MenuItem("Start with Windows", lambda: self.events.put(("toggle_startup", {})),
                                 checked=lambda _item: self.settings.start_with_windows),
                pystray.MenuItem("Show badge when active", lambda: self.events.put(("toggle_face", {})),
                                 checked=lambda _item: self.settings.show_face),
                pystray.MenuItem("Quit", lambda: self.events.put(("quit", {})))))
            self.tray.run_detached()
        except Exception:
            self.tray = None

    def _hide(self) -> None:
        if self.tray is None:
            self._quit()
            return
        self.withdraw()
        if not self._told_about_tray:
            self._told_about_tray = True
            self.tray.notify(f'I\'m still here. Just say "{self.settings.wake_phrase}". Right-click this icon to quit.', "Jarvis")

    def _show(self) -> None:
        self.deiconify()
        self.lift()

    def _quit(self) -> None:
        self.engine.shutdown()
        self.hotkey.stop()
        self.escape.close()
        if self.tray:
            self.tray.stop()
        self.engine.join(timeout=5)
        self.destroy()

    # --- Updates from the engine ---

    def _write(self, text: str, tag: str | None = None) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag or ())
        self.log.configure(state="disabled")
        self.log.see("end")

    def _poll(self) -> None:
        try:
            while True:
                event, data = self.events.get_nowait()
                if event == "quit":
                    self._quit()
                    return
                try:
                    getattr(self, f"_on_{event}")(**data)
                except Exception as error:  # One thing that can't be shown must not stop everything after it.
                    self._write(f"Couldn't show something: {type(error).__name__}: {error}", "error")
        except queue.Empty:
            pass
        if self._show_signal and self._show_signal.received():
            self._show()
        mic = self.engine.mic
        self.level.set(min(1.0, mic.level * 8) if mic else 0)
        self._warn_if_silent(mic)
        if self.engine.hands.on != self.hand_view.shown:
            self.hands_switch.select() if self.engine.hands.on else self.hands_switch.deselect()
        if self.engine.hands.report:
            self._write(self.engine.hands.report, "muted")
            self.engine.hands.report = ""
        self.hand_view.follow(self.engine.hands)
        self.after(50, self._poll)

    def _warn_if_silent(self, mic) -> None:
        """A working microphone always picks up some room noise, so pure silence means a problem."""
        using = mic and (mic, mic.using)
        if using != self._checked_mic:
            self._checked_mic, self._silent_polls = using, 0
        if mic is None or not mic.on or not mic.name or self._silent_polls is None:  # With the default, the engine finds another one.
            return
        if mic.level > 0.0001:
            self._silent_polls = None  # It works; stop checking.
            return
        self._silent_polls += 1
        if self._silent_polls == 100:  # 5 seconds
            self._write(f"No sound is coming from {mic.called or 'your default microphone'}. It may be off, not connected or muted. "
                        "Turn it on, choose another default in Windows, or pick a microphone below.", "error")

    def _on_show(self) -> None:
        self._show()

    def _on_status(self, state: str) -> None:
        text, color = self._states[state]
        self.status.configure(text=text)
        self.dot.configure(text_color=color)
        self.badge.show_state(state if self.settings.show_face else "ready")

    def _on_toggle_startup(self) -> None:
        self.settings.start_with_windows = not self.settings.start_with_windows
        self.settings.save()
        startup.set_start_with_windows(self.settings.start_with_windows)

    def _on_toggle_face(self) -> None:
        self.settings.show_face = not self.settings.show_face
        self.settings.save()

    def _on_loading(self, part: str) -> None:
        self.status.configure(text=f"Loading: {part.lower()}...")

    def _on_heard(self, text: str) -> None:
        self._write(f"\nYou: {text}", "you")

    def _on_action(self, name: str, result: str) -> None:
        outcome = "not approved" if result.startswith("CANCELLED") else result.split(": ", 1)[-1][:200]
        self._write(f"  {name.replace('_', ' ')}: {outcome}", "muted")

    def _on_reply(self, text: str) -> None:
        self._write(text)

    def _on_hands(self, on: bool) -> None:
        self.hands_switch.select() if on else self.hands_switch.deselect()

    def _on_drawing(self) -> None:
        self.board.refresh()

    def _on_pen(self, on: bool) -> None:
        self.board.pen(on)

    def _on_point(self, place, text: str) -> None:
        self.pointer.show(place, text)

    def _on_info(self, text: str) -> None:
        self._write(text, "muted")

    def _on_error(self, text: str) -> None:
        self._write(text, "error")

    def _on_confirm(self, text: str) -> None:
        self.confirm_text.configure(state="normal")
        self.confirm_text.delete("1.0", "end")
        self.confirm_text.insert("1.0", text)
        self.confirm_text.configure(state="disabled")
        self.confirm_box.grid(row=2, column=0, sticky="ew", padx=14, pady=(8, 0))
        self._show()
        self.attributes("-topmost", True)
        self.after(300, lambda: self.attributes("-topmost", False))

    def _on_confirm_done(self) -> None:
        self.confirm_box.grid_remove()

    def _on_learn(self, text: str, number: int, total: int) -> None:
        self.learn_step.configure(text=f"Read this aloud ({number} of {total})")
        self.learn_text.configure(text=text)
        self.learn_box.grid(row=2, column=0, sticky="ew", padx=14, pady=(8, 0))

    def _on_learned(self, scores: list) -> None:
        self.owner_switch.select()
        self._write(f"Learned your voice. Your samples matched each other from {min(scores):.2f} to {max(scores):.2f}.")

    def _on_learn_done(self) -> None:
        self.learn_box.grid_remove()
