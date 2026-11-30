"""The SlowUnfollow desktop app (PySide6): onboarding, insights, cleanup, requests, changes, safe list."""

import atexit
import threading


def _delete_windows_before_exit():
    """Windows still alive when Python exits are destroyed during its final clean-up, after parts of
    Qt are gone: with PySide6 6.12 that crashes the process (an access violation as it quits, so
    Windows may report the app as crashed; CI failed on it, 2026-11-29). Delete them while Qt is
    whole. Runs at exit for the app, the preview and the tests alike."""
    import sys
    if "PySide6.QtWidgets" not in sys.modules:
        return
    from PySide6 import QtCore, QtWidgets
    app = QtWidgets.QApplication.instance()
    if not isinstance(app, QtWidgets.QApplication):   # none, or a QGuiApplication (build.py's icon)
        return
    for w in app.topLevelWidgets():
        w.deleteLater()                  # not close(): the main window would only hide to the tray
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


# It must run before PySide's own exit handler, which destroys the QApplication; atexit handlers run
# newest first, and PySide registers its handler when the first QApplication is made, usually after
# this import. threading's hook runs before every atexit handler (concurrent.futures uses it the same
# way); it's internal, so fall back to atexit if it's ever missing.
try:
    threading._register_atexit(_delete_windows_before_exit)
except (AttributeError, RuntimeError):
    atexit.register(_delete_windows_before_exit)
