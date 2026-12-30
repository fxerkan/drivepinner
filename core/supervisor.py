"""DrivePinner supervisor: the container entrypoint of the Docker / Linux edition (launchd's job on the Mac).

- runs core/service.py (rclone + mounts) and core/web.py (web UI), restarts either when it exits
- processes the request queue (`cli.py queue`) whenever a request file is waiting (checked every 2 s)
- runs `cli.py daily` at the time set in Settings and `cli.py sync-due` every 5 minutes
- SIGTERM/SIGINT (docker stop): stops the web UI and jobs, lets the service unmount every drive, then lazily
  unmounts anything still mounted under the drives folder, so the host is never left with a stale mount

usage: python3 core/supervisor.py
"""
import os, signal, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import svccontrol

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable or "python3"
SYNC_EVERY = 300
STOP_WAIT = 50              # seconds the service gets to unmount (compose: stop_grace_period 60s)


def say(msg):
    print(time.strftime("%F %T ") + msg, flush=True)
    C.log("supervisor: " + msg)


class Supervisor:
    def __init__(self):
        self.procs = {}             # name -> Popen of a long-running part (service, web)
        self.jobs = {}              # name -> Popen of a one-shot job (queue, daily, sync-due)
        self.backoff = {}           # name -> (restart count, last start)
        self.stopping = False
        self.last_sync = 0
        self.daily_done = ""        # date of the last daily run
        self.last_want = None       # last service.state seen (running | stopped)

    def start(self, name, args):
        n, at = self.backoff.get(name, (0, 0))
        n = n + 1 if time.time() - at < 60 else 0          # dying again within a minute: wait longer
        delay = min(30, 2 ** n) if n else 0
        if delay and time.time() - at < delay:
            return
        self.backoff[name] = (n, time.time())
        log = open(f"{C.LOGDIR}/{name}.log", "a")
        self.procs[name] = subprocess.Popen([PY, "-u", *args], stdout=log, stderr=log, cwd=HERE)
        say(f"{name} started (pid {self.procs[name].pid})")

    def job(self, name, *args):
        p = self.jobs.get(name)
        if p and p.poll() is None:
            return False
        log = open(f"{C.LOGDIR}/{name}.log", "a")
        self.jobs[name] = subprocess.Popen([PY, "-u", os.path.join(HERE, "cli.py"), *args], stdout=log, stderr=log, cwd=HERE)
        return True

    def tick(self):
        want = svccontrol.wanted()
        if want != self.last_want:
            self.last_want = want
            if want == svccontrol.RUNNING:
                self.backoff.pop("service", None)  # an explicit start is immediate, not delayed by crash backoff
        p = self.procs.get("service")
        if want == svccontrol.STOPPED:
            if p and p.poll() is None:
                say("stopping service (requested)")
                p.terminate()
                try:
                    p.wait(STOP_WAIT)
                except subprocess.TimeoutExpired:
                    say("service did not stop in time; killing it")
                    p.kill()
                    try:
                        p.wait(5)
                    except subprocess.TimeoutExpired:
                        pass
            if p is not None and p.poll() is not None:
                self.procs.pop("service", None)
                say("service stopped (requested)")
        elif p is None or p.poll() is not None:
            if p is not None:
                say(f"service exited with {p.returncode}; restarting")
                self.procs.pop("service")
            self.start("service", [os.path.join(HERE, "service.py")])
        wp = self.procs.get("web")
        if wp is None or wp.poll() is not None:
            if wp is not None:
                say(f"web exited with {wp.returncode}; restarting")
                self.procs.pop("web")
            self.start("web", [os.path.join(HERE, "web.py")])
        if want == svccontrol.RUNNING:
            try:
                waiting = any(f.endswith(".req") for f in os.listdir(C.QUEUE))
            except OSError:
                waiting = False
            if waiting:
                self.job("queue", "queue")
            now = time.time()
            if now - self.last_sync >= SYNC_EVERY:
                self.last_sync = now
                self.job("sync-due", "sync-due")
            s, lt = C.settings(), time.localtime()
            today = time.strftime("%F", lt)
            if (lt.tm_hour, lt.tm_min) == (s["dailyHour"], s["dailyMinute"]) and self.daily_done != today:
                if self.job("daily", "daily"):
                    self.daily_done = today
                    say("daily job started")

    def stop(self, *_):
        if self.stopping:
            return
        self.stopping = True
        say("stopping: unmounting drives")
        for p in list(self.jobs.values()) + [self.procs.get("web")]:
            if p and p.poll() is None:
                p.terminate()
        svc = self.procs.get("service")
        if svc and svc.poll() is None:
            svc.terminate()   # the service unmounts every drive and stops rclone on SIGTERM
            try:
                svc.wait(STOP_WAIT)
            except subprocess.TimeoutExpired:
                say("service did not stop in time; killing it")
                svc.kill()
        left = leftover_mounts()
        for mp in left:
            for cmd in (["fusermount3", "-uz", mp], ["umount", "-l", mp]):
                try:
                    if subprocess.run(cmd, capture_output=True, timeout=10).returncode == 0:
                        break
                except (OSError, subprocess.TimeoutExpired):
                    pass
        say(f"stopped ({len(left)} leftover mounts cleaned)" if left else "stopped, all drives unmounted")
        sys.exit(0)

    def run(self):
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        login_banner()
        while not self.stopping:
            try:
                self.tick()
            except Exception as e:  # never let a bad settings file or a full disk end the container
                say(f"tick error: {e}")
            time.sleep(2)


def leftover_mounts():
    """FUSE mounts under the drives folder or the drives' own mount points (deepest first)."""
    roots = {os.path.realpath(C.UNIFIED)} | {os.path.realpath(C.mount_path(d)) for d in C.drives(False)}
    mps = [mp for mp, fstype, *_ in C.linux_mounts() if fstype.startswith("fuse")
           and any(mp == r or mp.startswith(r + "/") for r in roots)]
    return sorted(set(mps), key=len, reverse=True)


def login_banner():
    """Print where the web UI is and how to sign in (the recovery token is created if DRIVEPINNER_TOKEN is not set)."""
    import web, auth  # noqa: deferred: web.py starts nothing on import
    host = os.environ.get("DRIVEPINNER_HOST") or "<this-host>"
    web.access_token()
    how = "sign in with your account" if auth.exists() else "open it to create your DrivePinner account"
    say(f"DrivePinner {web.version()} ({C.PLATFORM}) — web UI: http://{host}:{C.WEB_PORT}/ ({how}; "
        f"recovery link: /?t=<token from DRIVEPINNER_TOKEN or {web.ACCESS_TOKEN_FILE}>)")


if __name__ == "__main__":
    Supervisor().run()
