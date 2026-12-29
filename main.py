import os
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.utils import platform

import common

Window.softinput_mode = "below_target"
HERE = os.path.dirname(os.path.abspath(__file__))

THEMES = {
    "dark": {"bg": (0.118, 0.118, 0.118, 1), "fg": (0.95, 0.95, 0.95, 1),
             "small": (0.2, 0.2, 0.2, 1), "check": (1, 1, 1, 1), "input": (0.2, 0.2, 0.2, 1)},
    "light": {"bg": (1, 1, 1, 1), "fg": (0.07, 0.07, 0.07, 1),
              "small": (0.9, 0.9, 0.9, 1), "check": (0, 0, 0, 1), "input": (0.93, 0.93, 0.93, 1)},
}
ORANGE = (1, 0.478, 0.27, 1)


def time_input(text):
    return TextInput(
        text=text, hint_text="22:00", multiline=False, size_hint=(None, 1), width=110,
        font_size="16sp", halign="center", padding=(8, 12), write_tab=False,
        background_normal="", background_active="",
        input_filter=lambda s, undo: "".join(c for c in s if c.isdigit() or c == ":"),
    )


class ControlPanel(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation="vertical", padding=24, spacing=14,
                         size_hint_y=None, **kw)
        self.bind(minimum_height=self.setter("height"))
        self.app = app
        self.busy = False
        self.labels = []
        self.inputs = []

        self.logo = Image(size_hint=(1, None), height=110)
        self.add_widget(self.logo)

        # ----- manual control -----
        self.chk = CheckBox(size_hint=(None, 1), width=48)
        self.chk_label = self.make_label("Enable Guest network", "16sp", halign="left")
        self.row(self.chk, self.chk_label, width=300)

        self.btn = Button(text="Apply and restart router", font_size="15sp", bold=True,
                          size_hint=(None, None), size=(280, 56), pos_hint={"center_x": 0.5},
                          background_normal="", background_color=ORANGE, color=(1, 1, 1, 1))
        self.btn.bind(on_release=self.on_apply)
        self.add_widget(self.btn)

        self.status = self.make_label("Ready", "14sp", height=50, add=True)

        # ----- schedule -----
        self.make_label("Auto schedule (runs in background)", "16sp", height=36, add=True, bold=True)
        cfg = common.load_json(common.CFG_FILE, {})
        self.off_in = time_input(cfg.get("off_time", ""))
        self.on_in = time_input(cfg.get("on_time", ""))
        self.inputs += [self.off_in, self.on_in]
        self.row(self.make_label("Turn OFF at", "15sp", halign="left"), self.off_in, width=300)
        self.row(self.make_label("Turn ON at", "15sp", halign="left"), self.on_in, width=300)

        self.sched_chk = CheckBox(size_hint=(None, 1), width=48, active=bool(cfg.get("enabled")))
        self.row(self.sched_chk, self.make_label("Enable schedule", "15sp", halign="left"), width=300)

        self.save_btn = Button(text="Save schedule", font_size="14sp", bold=True,
                               size_hint=(None, None), size=(200, 48), pos_hint={"center_x": 0.5},
                               background_normal="", background_color=ORANGE, color=(1, 1, 1, 1))
        self.save_btn.bind(on_release=self.on_save)
        self.add_widget(self.save_btn)

        self.sched_status = self.make_label("", "12sp", height=60, add=True)

        self.icon = Image(size_hint=(1, None), height=90)
        self.add_widget(self.icon)

        self.theme_btn = Button(font_size="13sp", size_hint=(None, None), size=(150, 44),
                                pos_hint={"center_x": 0.5}, background_normal="")
        self.theme_btn.bind(on_release=lambda *_: app.toggle_theme())
        self.add_widget(self.theme_btn)

    # ----- helpers -----
    def make_label(self, text, size, halign="center", height=None, add=False, bold=False):
        lbl = Label(text=text, font_size=size, halign=halign, valign="middle", bold=bold)
        if height:
            lbl.size_hint_y = None
            lbl.height = height
        lbl.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None if height else s[1])))
        self.labels.append(lbl)
        if add:
            self.add_widget(lbl)
        return lbl

    def row(self, *widgets, width=300, height=48):
        r = BoxLayout(size_hint=(None, None), size=(width, height), spacing=10,
                      pos_hint={"center_x": 0.5})
        for w in widgets:
            r.add_widget(w)
        self.add_widget(r)
        return r

    def apply_theme(self, name):
        t = THEMES[name]
        Window.clearcolor = t["bg"]
        self.logo.source = os.path.join(HERE, f"logo_{name}.png")
        self.icon.source = os.path.join(HERE, f"icon_{name}.png")
        for chk in (self.chk, self.sched_chk):
            chk.color = t["check"]
        for lbl in self.labels:
            lbl.color = t["fg"]
        for ti in self.inputs:
            ti.background_color = t["input"]
            ti.foreground_color = t["fg"]
            ti.cursor_color = t["fg"]
            ti.hint_text_color = (0.5, 0.5, 0.5, 1)
        self.theme_btn.text = "Light mode" if name == "dark" else "Dark mode"
        self.theme_btn.background_color = t["small"]
        self.theme_btn.color = t["fg"]

    # ----- manual apply -----
    def set_busy(self, busy):
        self.busy = busy
        self.btn.disabled = busy
        self.chk.disabled = busy

    def on_apply(self, *_):
        if self.busy:
            return
        self.set_busy(True)
        self.status.text = "Sending..."
        enable = self.chk.active
        threading.Thread(target=self.worker, args=(enable,), daemon=True).start()

    def worker(self, enable):
        err = common.apply_settings(enable)
        Clock.schedule_once(lambda dt: self.finish(err))

    def finish(self, err):
        if err:
            self.status.text = f"Error: {err}"
            self.set_busy(False)
        else:
            self.left = common.RESTART_SECONDS
            self.tick(0)
            self.ev = Clock.schedule_interval(self.tick, 1)

    def tick(self, dt):
        if dt:
            self.left -= 1
        if self.left <= 0:
            self.ev.cancel()
            self.status.text = "Done. The router should be back."
            self.set_busy(False)
            return False
        self.status.text = f"Router restarting... {self.left} s"

    # ----- schedule -----
    def on_save(self, *_):
        off = self.off_in.text.strip()
        on = self.on_in.text.strip()
        enabled = self.sched_chk.active
        for value in (off, on):
            if value and not common.valid_time(value):
                self.sched_status.text = "Use 24-hour format like 22:00 or 07:30"
                return
        if enabled and not (off or on):
            self.sched_status.text = "Enter at least one time"
            return
        common.save_json(common.CFG_FILE, {"enabled": enabled, "off_time": off, "on_time": on})
        common.save_json(common.STATE_FILE, {})
        if enabled:
            msg = self.app.restart_service()
            self.sched_status.text = msg or "Schedule saved. The service sleeps until the next set time."
        else:
            self.app.stop_service()
            self.sched_status.text = "Schedule turned off."

    def refresh_status(self, *_):
        text = common.get_status()
        if text and common.load_json(common.CFG_FILE, {}).get("enabled"):
            self.sched_status.text = text


class EdimaxApp(App):
    title = "Edimax N300 Control Panel"

    def build(self):
        self.pref_file = os.path.join(self.user_data_dir, "theme.txt")
        self.theme = self.load_theme()
        self.panel = ControlPanel(self)
        self.panel.apply_theme(self.theme)
        root = ScrollView(do_scroll_x=False)
        root.add_widget(self.panel)
        Clock.schedule_interval(self.panel.refresh_status, 5)
        return root

    def on_start(self):
        if platform == "android":
            try:
                from android.permissions import request_permissions
                request_permissions(["android.permission.POST_NOTIFICATIONS"])
            except Exception:
                pass
            if common.load_json(common.CFG_FILE, {}).get("enabled"):
                self.start_service()

    def start_service(self):
        if platform != "android":
            return "Background service works on Android only."
        try:
            from android import AndroidService
            self.service = AndroidService("Edimax Control Panel", "Schedule is active")
            self.service.start("run")
        except Exception as e:
            return f"Could not start service: {e}"
        return None

    def restart_service(self):
        if platform != "android":
            return "Background service works on Android only."
        self.stop_service()
        Clock.schedule_once(lambda dt: self.start_service(), 1.5)
        return None

    def stop_service(self):
        if platform != "android":
            return
        try:
            from android import AndroidService
            AndroidService("Edimax Control Panel", "Schedule is active").stop()
        except Exception:
            pass

    def load_theme(self):
        try:
            with open(self.pref_file) as f:
                return "light" if f.read().strip() == "light" else "dark"
        except Exception:
            return "dark"

    def toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        self.panel.apply_theme(self.theme)
        try:
            with open(self.pref_file, "w") as f:
                f.write(self.theme)
        except Exception:
            pass


if __name__ == "__main__":
    EdimaxApp().run()
