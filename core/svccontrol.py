"""Start, stop and restart the DrivePinner service.

C.SERVICE_WANT_FILE ("running" by default, or "stopped") is the requested state. On the Mac the launchd job is
booted out/disabled and enabled/bootstrapped; in Docker/Linux core/supervisor.py follows the file and keeps the web
UI (and itself) running while the service is stopped. The web UI watchdog also reads it, so a stopped service is
never loaded back by accident.
"""
import os, signal, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

SERVICE_LABEL = f"{C.LABEL}.service"
PLIST = f"{C.HOME}/Library/LaunchAgents/{SERVICE_LABEL}.plist"
ISOLATED = bool(os.environ.get("DRIVEPINNER_ROOT"))
RUNNING, STOPPED = "running", "stopped"


def wanted():
    try:
        with open(C.SERVICE_WANT_FILE) as f:
            state = f.read().strip()
    except OSError:
        return RUNNING
    return STOPPED if state == STOPPED else RUNNING


def set_wanted(state):
    state = STOPPED if state == STOPPED else RUNNING
    os.makedirs(os.path.dirname(C.SERVICE_WANT_FILE), exist_ok=True)
    tmp = f"{C.SERVICE_WANT_FILE}.{os.getpid()}.{time.monotonic_ns()}.tmp"
    with open(tmp, "w") as f:
        f.write(state + "\n")
    os.replace(tmp, C.SERVICE_WANT_FILE)
    return state


def alive():
    """True while the service's state.json heartbeat is fresh."""
    st = (C.state().get("_service") or {})
    return bool(st) and time.time() - st.get("at", 0) < 120


def _target():
    return f"gui/{os.getuid()}/{SERVICE_LABEL}"


def _loaded():
    try:
        return subprocess.run(["launchctl", "print", _target()], capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _launchctl(*args):
    try:
        return subprocess.run(["launchctl", *args], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _service_pid():
    try:
        return int((C.state().get("_service") or {}).get("pid"))
    except (TypeError, ValueError):
        return 0


def status():
    """{"wanted": running|stopped, "running": heartbeat, "loaded": launchd loaded (Mac) / heartbeat}."""
    on_mac = C.MAC and not C.CONTAINER and not ISOLATED
    return {"wanted": wanted(), "running": alive(), "loaded": _loaded() if on_mac else alive()}


def start_service():
    if ISOLATED:  # tests never touch a real service
        return False
    if not (C.MAC and not C.CONTAINER):
        set_wanted(RUNNING)
        return True  # Docker/Linux: the supervisor starts it from the state file within a second
    if not os.path.exists(PLIST):
        return False
    prev = wanted()
    set_wanted(RUNNING)
    _launchctl("enable", _target())
    if _loaded():
        return True
    for _ in range(5):
        if _launchctl("bootstrap", f"gui/{os.getuid()}", PLIST) or _loaded():
            return True
        time.sleep(0.5)
    set_wanted(prev)
    return False


def stop_service():
    if ISOLATED:
        return False
    prev = wanted()
    set_wanted(STOPPED)
    if not (C.MAC and not C.CONTAINER):
        pid = _service_pid()
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)  # the supervisor also sees the state file and will not restart it
            except OSError:
                pass
        return True
    _launchctl("disable", _target())
    if not _loaded():
        return True
    if _launchctl("bootout", _target()):
        return True
    # bootout reports an error when the job is already going away
    for _ in range(10):
        if not _loaded():
            return True
        time.sleep(0.2)
    set_wanted(prev)
    return False


def restart_service():
    if ISOLATED or wanted() == STOPPED:
        return False
    if not (C.MAC and not C.CONTAINER):
        pid = _service_pid()
        if not pid:
            return False
        try:
            os.kill(pid, signal.SIGTERM)
            return True
        except OSError:
            return False
    if _loaded():
        return _launchctl("kickstart", "-k", _target())
    return start_service()
