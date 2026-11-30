"""Shared page helpers (status line, safety confirmations) and the Settings page.
Home, People and the first-run setup live in home.py, people.py and setup.py."""

from __future__ import annotations

import os
import time

from PySide6 import QtCore, QtGui, QtWidgets

from .. import config, engine, session, store
from . import procs
from .theme import TONES
from .widgets import Segmented, ToggleSwitch, ask, button, hbox, label, rows_card, scroll_page, setting_row

RISK_TITLE = "Tested on a real account, at this slow pace"
RISK = ("About 1,500 unfollows and removals over two weeks on a real account, at this pace, without a block. "
        "Every step is checked live first, and it pauses by itself if Instagram ever pushes back. Instagram's "
        "rules don't allow automated actions, so no tool can promise anything: you use it on your own "
        "account.")



DYI_URL = "https://accountscenter.instagram.com/info_and_permissions/dyi/"   # Instagram's "Download your information"


def open_url(url):
    QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))


def ensure_risk_accepted(parent, ctx):
    if ctx.cfg.get("accepted_risk"):
        return True
    if ask(parent, RISK_TITLE, RISK, [("go", "Got it, go ahead", "primary"), ("no", "Not now", None)],
           icon="shield", color=4) != "go":
        return False
    ctx.cfg["accepted_risk"] = True
    ctx.save_cfg()
    return True


def removal_check(actions, typed):
    """None when no confirmation is needed or `typed` matches the number of removals, else that number."""
    n = sum(1 for a in actions if a.kind == "remove")
    if not n or typed.strip().replace(",", "").replace(".", "").replace(" ", "") == str(n):
        return None
    return n


def confirm_removals(parent, ctx, actions):
    """Removing a follower can't be undone, so the user types how many before anything is queued."""
    n = removal_check(actions, "")
    if n is None:
        return True
    per_day = sum(ctx.cfg["limits"]["per_day"]) / 2
    return ask(parent, "Removals can't be undone",
               f"This removes {n:,} followers. Instagram has no undo for that: they would have to follow you again "
               f"themselves. The whole list ({len(actions):,}) takes about {len(actions) / per_day:.0f} days, only "
               "while your PC is on.",
               [("no", "Cancel", None), ("yes", f"Remove {n:,} followers", "primary")],
               icon="remove_person", color=1, number=n) == "yes"


def status_of(ctx):
    """(tone, headline, detail) for the current account."""
    st = ctx.state()
    t = time.time()
    running = procs.running_for(ctx.account)
    left = st.get("queue_left", len(st.get("queue", [])))
    login = store.read_json_cached(store.file_in(ctx.account, "login.json"), {}) or {}
    if st.get("needs_human") == "language":
        return "red", "Needs you", ("Instagram is shown in a language SlowUnfollow can't read yet: it reads Instagram's "
                                    "buttons in English and French. On instagram.com open Settings → Language and "
                                    "choose English or Français; SlowUnfollow checks again every few minutes.")
    if st.get("needs_human"):
        what = {"login": "Instagram signed you out", "challenge": "Instagram wants a security check",
                "other_account": "Signed in to a different account"}.get(st["needs_human"], st["needs_human"])
        return "red", "Needs you", f"{what}. Press “Sign in to Instagram”."
    if os.path.exists(store.file_in(ctx.account, "PAUSE")):
        return "amber", "Paused", "Paused by you."
    if st.get("paused_until", 0) > t:
        return "amber", "Paused", f"{st.get('pause_reason')}. Resumes {engine.fmt_ts(st['paused_until'])}."
    if not ctx.queue():
        return "grey", "Nothing to do", "Choose a cleanup on the Cleanup page."
    if login.get("state") != "ok":
        return "red", "Sign in first", "Sign in to Instagram so the cleanup can start."
    if not running:
        return "red", "Not running", "The cleanup engine isn't running. Press Start."
    s = st.get("status", "starting")
    if s == "working":
        return "green", "Working", f"{left:,} left."
    if s == "gap":
        nxt = st.get("next_action_at", 0)
        return "green", "Working", f"Next action in about {max(0, int(nxt - t)) // 60 + 1} min. {left:,} left."
    if s in ("24 h limit reached", "hourly limit reached"):
        return "blue", "Resting", f"{s.capitalize()}. {left:,} left."
    if s == "outside active hours":
        return "grey", "Sleeping", f"Outside active hours ({' – '.join(ctx.cfg['active_hours'])})."
    if s == "nothing to do":
        return "grey", "All done", "The queue is empty."
    return "blue", s.capitalize(), f"{left:,} left."


def set_signin_button(b, signed_in, text):
    """Signed in: a quiet "Sign in again" (to switch or refresh), not a call to action."""
    b.setText("Sign in again" if signed_in else text)
    name = "" if signed_in else "primary"
    if b.objectName() != name:
        b.setObjectName(name)
        b.style().unpolish(b)
        b.style().polish(b)


# ===================================================================== Settings

class SettingsPage(QtWidgets.QWidget):
    PACE_HINT = {"gentle": "60–100 a day, 10–20 an hour", "normal": "150–200 a day, 30–50 an hour",
                 "fast": "200–250 a day: more risk of action blocks"}

    def __init__(self, ctx, go, on_change=None, on_theme=None, on_start_over=None):
        super().__init__()
        self.ctx, self.go, self.on_change, self.on_theme = ctx, go, on_change, on_theme
        self.on_start_over = on_start_over
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("Settings", "h1"))
        # Instagram
        self.login_state = label("", "rowHint", wrap=True)
        self.signin_b = button("Sign in to Instagram", "primary", self.sign_in)
        login_row = setting_row("Instagram account", "", self.signin_b)
        login_row.layout().itemAt(0).layout().addWidget(self.login_state)
        c, _ = rows_card("Instagram", [
            login_row,
            setting_row("Your password", "You sign in on Instagram's own page, in a browser window SlowUnfollow uses only "
                        "for this. SlowUnfollow never sees or stores your password; Instagram's sign-in stays in that "
                        "browser's folder on this PC.", None),
            setting_row("Newer download", "Lists update by themselves when a new download lands in Downloads. "
                        "Or pick the files here.",
                        button("Import…", slot=lambda: go("import")))])
        lay.addWidget(c)
        from .chrome import ChromeCard
        self.chrome = ChromeCard()                 # only while Google Chrome is missing
        self.chrome.ready.connect(lambda: self.signin_b.setEnabled(not self.timer.isActive()))
        lay.addWidget(self.chrome)
        self.chrome.check()
        # Cleanup
        self.pace = Segmented([("gentle", "Gentle"), ("normal", "Normal"), ("fast", "Fast")])
        self.pace.changed.connect(self._set_pace)
        self.pace_row = setting_row("Pace", "", self.pace)
        self.start_t, self.end_t = QtWidgets.QTimeEdit(), QtWidgets.QTimeEdit()
        for w in (self.start_t, self.end_t):
            w.setDisplayFormat("HH:mm")
            w.editingFinished.connect(self._save_hours)
        hours = hbox(self.start_t, label("to", "muted"), self.end_t, spacing=8, stretch_end=False)
        self.hide = ToggleSwitch()
        self.hide.toggled.connect(lambda v: self._set("hide_browser", v))
        c, _ = rows_card("Cleanup", [
            self.pace_row,
            setting_row("Active hours", "It only acts between these times. Can run past midnight (08:00 → 02:00).",
                        hours),
            setting_row("Hide the cleanup's browser", "The Chrome window it uses stays out of sight.", self.hide)])
        lay.addWidget(c)
        # Notifications
        self.win = ToggleSwitch()
        self.win.toggled.connect(lambda v: self._set_notify("windows", v))
        self.hook = QtWidgets.QLineEdit()
        self.hook.setPlaceholderText("https://discord.com/api/webhooks/…")
        self.hook.setMinimumWidth(280)
        self.hook.setEchoMode(QtWidgets.QLineEdit.PasswordEchoOnEdit)
        self.hook.editingFinished.connect(lambda: self._set_notify("discord_webhook", self.hook.text().strip()))
        self.remind = Segmented([("0", "Off"), ("7", "7 days"), ("14", "14 days"), ("30", "30 days")])
        self.remind.changed.connect(lambda v: self._set("fresh_reminder_days", int(v)))
        c, _ = rows_card("Fresh lists", [
            setting_row("Remind me to get fresh lists", "After this many days, Home and the tray say so. Getting "
                        "them takes about 2 minutes; SlowUnfollow updates by itself when the zip lands in "
                        "Downloads.", self.remind)])
        lay.addWidget(c)
        c, _ = rows_card("Notifications", [
            setting_row("Windows notifications", "Blocks, pauses, sign-in needed, daily summary.", self.win),
            setting_row("Discord webhook", "Optional, to get the same messages on your phone.",
                        hbox(self.hook, button("Send a test", slot=self.test_notify), stretch_end=False))])
        lay.addWidget(c)
        # Appearance and this PC
        self.theme_seg = Segmented([("dark", "Dark"), ("light", "Light")])
        self.theme_seg.changed.connect(self._set_theme)
        self.boot = ToggleSwitch()
        self.boot.toggled.connect(self._boot)
        self.updates_t = ToggleSwitch()
        self.updates_t.toggled.connect(lambda v: self.ctx.set_app_setting("check_updates", v))
        c, _ = rows_card("Appearance and this PC", [
            setting_row("Theme", "", self.theme_seg),
            setting_row("Start with Windows", "SlowUnfollow waits in the tray and restarts the cleanup after a reboot.",
                        self.boot),
            setting_row("Check for updates", "Once a day it asks GitHub for the newest version. Nothing about you "
                        "is sent. Help → Check for updates works either way.", self.updates_t)])
        lay.addWidget(c)
        # Data
        self.data_dir = label("", "rowHint", wrap=True)
        folder_row = setting_row("Data folder", "", button("Open", slot=lambda: open_folder(store.account_dir(ctx.account))))
        folder_row.layout().itemAt(0).layout().addWidget(self.data_dir)
        c, _ = rows_card("Your data", [
            folder_row,
            setting_row("Activity log", "Every lookup and action, with times.",
                        button("Open", slot=lambda: open_url(QtCore.QUrl.fromLocalFile(
                            store.file_in(ctx.account, "activity.log")).toString()))),
            setting_row("Bug report", "Copies the end of the logs with every username replaced by @user.",
                        button("Copy log", slot=self.copy_log)),
            setting_row("Stop the cleanup", "Press Start on Home to continue later where it left off.",
                        button("Stop", slot=self.stop)),
            setting_row("Start over", "Removes everything SlowUnfollow saved on this PC, as if you had just "
                        "installed it: your lists, the cleanup and its history, stars, settings, logs and the "
                        "Instagram sign-in. Nothing on Instagram changes.",
                        button("Start over…", "danger", self.start_over))])
        lay.addWidget(c)
        lay.addStretch(1)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._login_poll)

    def refresh(self, focus=None):
        ctx = self.ctx
        if not ctx.cfg:
            return
        widgets = (self.pace, self.start_t, self.end_t, self.win, self.hook, self.hide, self.boot,
                   self.theme_seg, self.updates_t)
        for w in widgets:
            w.blockSignals(True)
        pace = ctx.cfg.get("pace", "normal")
        self.pace.set_value(pace)
        self._pace_hint(pace)
        a, b = ctx.cfg["active_hours"]
        self.start_t.setTime(QtCore.QTime.fromString(a, "HH:mm"))
        self.end_t.setTime(QtCore.QTime.fromString(b, "HH:mm"))
        self.win.setChecked(ctx.cfg["notify"].get("windows", True))
        self.hook.setText(ctx.cfg["notify"].get("discord_webhook", ""))
        self.hide.setChecked(ctx.cfg["hide_browser"])
        self.boot.setChecked(procs.startup_installed())
        self.updates_t.setChecked(ctx.app_settings().get("check_updates", True))
        from . import theme
        self.theme_seg.set_value(theme.MODE)
        self.remind.set_value(str(ctx.cfg.get("fresh_reminder_days", 7)))
        for w in widgets:
            w.blockSignals(False)
        self._show_login()
        self.data_dir.setText(f"Everything for @{ctx.account} is in {store.account_dir(ctx.account)} and nowhere "
                              "else. Nothing about you is sent anywhere (except to your Discord webhook, if you "
                              "set one).")
        if focus == "signin":
            self.sign_in()

    def _pace_hint(self, k):
        hint = self.pace_row.findChild(QtWidgets.QLabel, "rowHint")
        if hint is None:
            hint = label("", "rowHint", wrap=True)
            self.pace_row.layout().itemAt(0).layout().addWidget(hint)
        hint.setText(self.PACE_HINT.get(k, ""))

    def _set_theme(self, mode):
        self.ctx.set_app_setting("theme", mode)
        if self.on_theme:
            self.on_theme(mode)

    def _show_login(self):
        s = session.status(self.ctx.account)
        state = s.get("state")
        text = {"ok": f"<span style='color:{TONES['green']}'>●</span> Signed in as @{s.get('user')}",
                "other_account": f"<span style='color:{TONES['red']}'>●</span> That window was signed in as "
                                 f"@{s.get('user')}, not @{self.ctx.account}",
                "closed": "The sign-in window was closed before signing in.",
                "timeout": "The sign-in took too long; try again.",
                "error": "The sign-in window couldn't start. Close every Chrome window and try again.",
                "no_chrome": "Google Chrome isn't installed: install it, then sign in."}.get(
            state, "Not signed in yet.")
        if procs.running_for(self.ctx.account) and (self.ctx.state().get("needs_human")):
            text += f"<br><span style='color:{TONES['amber']}'>The cleanup is waiting for you to sign in.</span>"
        self.login_state.setText(text)
        set_signin_button(self.signin_b, session.signed_in(self.ctx.account), "Sign in to Instagram")

    def sign_in(self):
        if not self.chrome.check():
            return
        from .chrome import ChromeOpening
        procs.start_login(self.ctx.account)
        self.login_state.setText("A Chrome window is opening on Instagram's login page. Sign in there "
                                 "(and finish any code step). This page updates when it's done.")
        self.signin_b.setEnabled(False)
        self.started = time.time()
        self.timer.start(3000)
        self.opening = ChromeOpening(self, self.ctx.account)
        self.opening.finished.connect(self._chrome_opened)
        self.opening.start()

    def _chrome_opened(self, reason):
        if reason == "timeout":
            self.login_state.setText("Chrome is taking long to open. If no window shows up, close every Chrome "
                                     "window and try again.")
            self.signin_b.setEnabled(True)

    def _login_poll(self):
        s = session.status(self.ctx.account)
        if s.get("at", 0) >= self.started - 1 and s.get("state") in ("ok", "closed", "timeout", "error", "no_chrome"):
            self.timer.stop()
            self.signin_b.setEnabled(self.chrome.check())
            self._show_login()
            if self.on_change:
                self.on_change()
        elif s.get("at", 0) >= self.started - 1 and s.get("state") == "other_account":
            self._show_login()
        if time.time() - self.started > 960:
            self.timer.stop()
            self.signin_b.setEnabled(True)

    def _set(self, k, v):
        self.ctx.cfg[k] = v
        self.ctx.save_cfg()

    def _set_notify(self, k, v):
        self.ctx.cfg["notify"][k] = v
        self.ctx.save_cfg()

    def _set_pace(self, k):
        config.set_pace(self.ctx.cfg, k)
        self.ctx.save_cfg()
        self._pace_hint(k)

    def _save_hours(self):
        self.ctx.cfg["active_hours"] = [self.start_t.time().toString("HH:mm"), self.end_t.time().toString("HH:mm")]
        self.ctx.cfg["active_hours_set"] = True        # chosen here: kept even if it equals an old default
        self.ctx.save_cfg()

    def _boot(self, on):
        try:
            procs.install_startup() if on else procs.uninstall_startup()
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, "Start with Windows", str(e))

    def stop(self):
        running = engine.running_account()
        if not procs.stop_engine(self.ctx.account):
            QtWidgets.QMessageBox.information(self, "Stop", "The cleanup isn't running.")
        else:
            QtWidgets.QMessageBox.information(self, "Stop", f"The cleanup for @{running} stops within a minute. "
                                              "Press Start on Home to continue later where it left off.")

    def copy_log(self):
        from .menus import redacted_log
        text = redacted_log(self.ctx)
        QtWidgets.QApplication.clipboard().setText(text)
        QtWidgets.QMessageBox.information(
            self, "Copied", f"The end of SlowUnfollow's logs ({len(text.splitlines())} lines) is on the clipboard, with "
            "every username replaced by @user. Read it before you paste it into a bug report.")

    def test_notify(self):
        from ..notify import Notifier
        Notifier(self.ctx.cfg).send("SlowUnfollow test", "If you see this, notifications work.")

    def start_over(self):
        if ask(self, "Start over from zero?",
               "Everything SlowUnfollow saved on this PC is removed: the lists from your download, the cleanup and "
               "what it already did, stars, settings, logs, Start with Windows and the Instagram sign-in. Then "
               "SlowUnfollow opens as if you had just installed it.<br><br>Nothing on Instagram changes: who you "
               "unfollowed or removed stays that way. The daily limits start from zero too, so if the cleanup "
               "ran today, start it again tomorrow.",
               [("no", "Cancel", None), ("yes", "Remove everything", "danger")], icon="warn", color=1) != "yes":
            return
        if self.on_start_over:
            self.on_start_over()
