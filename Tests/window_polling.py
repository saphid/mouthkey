"""Headless window regression tests. Pass --measure for virtual-minute counts."""
from contextlib import contextmanager
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import MouthKey as app


class Window:
    @contextmanager
    def open(self, platform, installed=False):
        self.timers = []
        self.workers = []
        self.root = Mock()
        self.root.after.side_effect = lambda ms, callback: self.timers.append((ms, callback))
        buttons = []
        tk = Mock()
        tk.Tk.return_value = self.root
        def button(parent, command, **kwargs):
            buttons.append(command)
            return Mock()

        tk.ttk.Button.side_effect = button
        model = Mock()
        model.__truediv__ = Mock(return_value=model)
        model.exists.return_value = installed

        def thread(target, args, daemon):
            def start():
                if target is app.windows_key:
                    self.emit = args[0]
                else:
                    self.workers.append(lambda: target(*args))
            return SimpleNamespace(start=start)

        with patch.dict(sys.modules, tkinter=tk), patch.object(app.sys, "platform", platform), \
                patch.object(app.threading, "Thread", thread):
            app.window(SimpleNamespace(model=model, camera=0))
            self.toggle, self.cancel = buttons[:2]
            self.close = self.root.protocol.call_args.args[1]
            yield self

    def minute(self):
        count = 0
        for _ in range(60_000 // 50):
            if not self.timers:
                break
            self.tick()
            count += 1
        return count

    def tick(self):
        assert len(self.timers) == 1, self.timers
        delay, callback = self.timers.pop()
        assert delay == 50
        callback()

    def finish(self, error=None):
        with patch.object(app, "install"), patch.object(app, "Model", side_effect=error), \
                patch.object(app, "transcribe", return_value="hello", side_effect=error):
            self.workers.pop(0)()


def measure(platform):
    with Window().open(platform) as window:
        counts = [window.minute()]
        window.toggle()
        counts.append(window.minute())
        window.finish()
        window.tick()
        counts.append(window.minute())
        window.toggle()
        counts.append(window.minute())
        window.toggle()
        counts.append(window.minute())
        window.finish()
        window.tick()
        counts.append(window.minute())
        return counts


class PollingTest(unittest.TestCase):
    def test_cadence(self):
        for platform in ("darwin", "linux", "win32"):
            idle = 1200 if platform == "win32" else 0
            self.assertEqual(measure(platform), [idle, 1200, idle, 1200, 1200, idle])

    def test_autoload_retry_and_cancel(self):
        w = self.enterContext(Window().open("linux", installed=True))
        for error in (ValueError("load"), None):
            w.finish(error)
            w.tick()
            self.assertFalse(w.timers)
            w.toggle()
        w.cancel()
        w.tick()
        w.finish()
        w.tick()
        self.assertFalse(w.timers)
        w.toggle()
        w.finish(ValueError("camera"))
        w.tick()
        self.assertFalse(w.timers)

    def test_windows_shortcut_during_drain(self):
        w = self.enterContext(Window().open("win32", installed=True))
        w.finish()
        w.emit("toggle", "")
        w.tick()
        self.assertEqual(len(w.workers), 1)
        w.emit("toggle", "")
        w.tick()
        w.finish()
        w.tick()
        w.tick()

    def test_cancel_download_and_restart(self):
        w = self.enterContext(Window().open("darwin"))
        w.toggle()
        w.cancel()
        w.toggle()  # Ignored while waiting for cancellation.
        w.tick()
        w.finish()
        w.tick()
        self.assertFalse(w.workers)
        self.assertFalse(w.timers)
        w.toggle()
        w.finish()
        w.tick()
        self.assertFalse(w.timers)

    def test_close_idle(self):
        for installed in (False, True):
            with Window().open("linux", installed=installed) as w:
                if installed:
                    w.finish()
                    w.tick()
                w.close()
                w.root.destroy.assert_called_once()
                self.assertFalse(w.timers)

    def test_close_waits_for_worker(self):
        w = self.enterContext(Window().open("linux", installed=True))
        w.close()
        delay, _ = w.timers.pop()
        self.assertEqual(delay, 35000)
        w.tick()
        w.root.destroy.assert_not_called()
        w.finish()
        w.tick()
        w.root.destroy.assert_called_once()
        self.assertFalse(w.timers)


if __name__ == "__main__":
    if sys.argv[1:] == ["--measure"]:
        print("platform setup loading ready active wait ready")
        for platform in ("darwin", "linux", "win32"):
            print(platform, *measure(platform))
    else:
        unittest.main()
