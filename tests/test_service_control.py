"""python3 -m unittest tests/test_service_control.py — a user-requested stop keeps the service stopped."""
import os, signal, sys, tempfile, time, types, unittest
from unittest import mock

ROOT = tempfile.mkdtemp(prefix="dp-svc-")
os.environ.setdefault("DRIVEPINNER_ROOT", ROOT)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import supervisor  # noqa: E402
import svccontrol  # noqa: E402


class Wanted(unittest.TestCase):
    def setUp(self):
        self.real = C.SERVICE_WANT_FILE
        self.path = os.path.join(ROOT, "service.state")
        self.c = types.SimpleNamespace(SERVICE_WANT_FILE=self.path, MAC=False, CONTAINER=False,
                                       state=lambda: {"_service": {"pid": 4321, "at": time.time()}})
        self.patches = [mock.patch.object(svccontrol, "ISOLATED", False), mock.patch.object(svccontrol, "C", self.c)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        try:
            os.remove(self.path)
        except OSError:
            pass

    def test_default_is_running(self):
        self.assertEqual(svccontrol.wanted(), svccontrol.RUNNING)
        self.assertEqual(svccontrol.status()["wanted"], "running")

    def test_stop_writes_state_and_signals_service(self):
        with mock.patch.object(svccontrol.os, "kill") as kill:
            self.assertTrue(svccontrol.stop_service())
        self.assertEqual(svccontrol.wanted(), "stopped")
        kill.assert_called_once_with(4321, signal.SIGTERM)
        self.assertEqual(svccontrol.status()["wanted"], "stopped")

    def test_start_writes_state_for_supervisor(self):
        with mock.patch.object(svccontrol.os, "kill"):
            svccontrol.stop_service()
        with mock.patch.object(svccontrol.os, "kill") as kill:
            self.assertTrue(svccontrol.start_service())
        self.assertEqual(svccontrol.wanted(), "running")
        kill.assert_not_called()

    def test_restart_does_nothing_while_stopped(self):
        svccontrol.set_wanted(svccontrol.STOPPED)
        with mock.patch.object(svccontrol.os, "kill") as kill:
            self.assertFalse(svccontrol.restart_service())
        kill.assert_not_called()
        self.assertEqual(svccontrol.wanted(), "stopped")   # restart never turns an explicitly stopped service back on

    def test_restart_signals_running_service(self):
        with mock.patch.object(svccontrol.os, "kill") as kill, mock.patch.object(svccontrol, "wanted", lambda: "running"):
            self.assertTrue(svccontrol.restart_service())
        kill.assert_called_once_with(4321, signal.SIGTERM)

    def test_mac_launchctl_start_and_stop(self):
        self.c.MAC = True
        calls = []
        loaded = [False]
        def lc(*a):
            calls.append(a)
            if a[0] == "bootout":
                loaded[0] = False
            return True
        with mock.patch.object(svccontrol.os.path, "exists", lambda p: True), \
                mock.patch.object(svccontrol, "_launchctl", lc), \
                mock.patch.object(svccontrol, "_loaded", lambda: loaded[0]):
            self.assertTrue(svccontrol.start_service())
            self.assertEqual([c[0] for c in calls], ["enable", "bootstrap"])
            loaded[0] = True
            calls.clear()
            self.assertTrue(svccontrol.stop_service())
            self.assertEqual([c[0] for c in calls], ["disable", "bootout"])
        self.assertEqual(svccontrol.wanted(), "stopped")

    def test_isolated_never_touches_service(self):
        with mock.patch.object(svccontrol, "ISOLATED", True), mock.patch.object(svccontrol.os, "kill") as kill:
            self.assertFalse(svccontrol.stop_service())
            self.assertFalse(svccontrol.start_service())
            self.assertFalse(svccontrol.restart_service())
        kill.assert_not_called()
        self.assertEqual(svccontrol.wanted(), "running")


class FakeProc:
    def __init__(self, alive=True):
        self.alive, self.terminated, self.killed, self.returncode = alive, False, False, None

    def poll(self):
        return None if self.alive else self.returncode

    def terminate(self):
        self.terminated, self.alive, self.returncode = True, False, -15

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        self.killed, self.alive, self.returncode = True, False, -9


class Tick(unittest.TestCase):
    def setUp(self):
        self.old = svccontrol.wanted
        self.want = svccontrol.RUNNING
        svccontrol.wanted = lambda: self.want
        self.sup = supervisor.Supervisor()
        self.started = []
        self.sup.start = lambda name, args: self.started.append(name)
        self.sup.job = lambda *a: False

    def tearDown(self):
        svccontrol.wanted = self.old

    def procs(self, svc, web=None):
        self.sup.procs = {"service": svc, "web": web or FakeProc()}

    def test_stopped_terminates_and_never_restarts(self):
        svc = FakeProc()
        self.procs(svc)
        self.want = "stopped"
        self.sup.tick()
        self.assertTrue(svc.terminated)
        self.assertNotIn("service", self.sup.procs)
        self.sup.tick()
        self.assertEqual(self.started, [])
        self.assertNotIn("service", self.sup.procs)

    def test_running_starts_last_stopped_service(self):
        self.procs(None, None)
        self.sup.procs["web"] = FakeProc()
        self.want = "stopped"
        self.sup.tick()
        self.assertEqual(self.started, [])
        self.want = "running"
        self.sup.tick()
        self.assertEqual(self.started, ["service"])

    def test_web_keeps_running_while_service_stopped(self):
        svc, web = FakeProc(), FakeProc()
        self.procs(svc, web)
        self.want = "stopped"
        self.sup.tick()
        self.assertTrue(svc.terminated)
        self.assertFalse(web.terminated)


if __name__ == "__main__":
    unittest.main()
