"""WebDAV shares: serve a drive folder over WebDAV (rclone serve/start) for Finder, Files apps and other devices.

A share: {"id", "key": "<drive>:<path>", "readOnly", "port", "user", "created"} in serves.json. Its password is
random, shown once in the web UI and kept only in the Keychain (written through stdin, never on a command line);
it is never logged, stored in a file or returned again (a new one can be made). Binding follows the LAN setting:
0.0.0.0 when LAN access is on, 127.0.0.1 otherwise. rclone forgets its servers when it restarts, so the service
calls ensure() regularly: it (re)starts missing shares, rebinds after a LAN change and stops strays on our ports.
Shares of a drive that is not online are not started (no rc call that could wait on an unreachable provider). The
serve uses no VFS disk cache (the mount owns the drive's cache directory; a second VFS cache on it is unsafe).
"""
import fcntl, json, os, re, secrets, socket, subprocess, time, uuid

import common as C

FILE = f"{C.CONF}/serves.json"
LOCK = f"{C.CONF}/serves.lock"
PORT_FIRST = C._PORT + 100 if C._PORT else 5600   # isolated instance 7200 -> 7300..; normal install 5600..
PORT_COUNT = 50


def load():
    return [s for s in C.read_json(FILE, []) if isinstance(s, dict) and s.get("id")]


def save(items):
    C.write_json(FILE, items)
    os.chmod(FILE, 0o600)


def _kc_name(sid):
    return C.KEYCHAIN.replace("drivepinner-rc", "drivepinner-serve", 1) + f"-{sid}"


SECRETS = f"{C.CONF}/serve-passwords.json"   # Linux: share passwords (0600) instead of the Keychain


def _file_secrets():
    return C.read_json(SECRETS, {})


def _file_save(data):
    C.write_secret(SECRETS, json.dumps(data))


def _kc_set(sid, pw):
    if not C.MAC:
        _file_save(_file_secrets() | {sid: pw}); return
    # password through stdin: `security -w <pw>` would show it in ps
    r = subprocess.run(["security", "add-generic-password", "-U", "-s", _kc_name(sid), "-a", os.environ.get("USER", ""),
                        "-l", "DrivePinner WebDAV share", "-w"], input=f"{pw}\n{pw}\n", capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("keychain: " + (r.stderr.strip().splitlines() or ["error"])[-1][:120])


def _kc_get(sid):
    if not C.MAC:
        return _file_secrets().get(sid, "")
    return subprocess.run(["security", "find-generic-password", "-s", _kc_name(sid), "-w"],
                          capture_output=True, text=True).stdout.strip()


def _kc_del(sid):
    if not C.MAC:
        data = _file_secrets(); data.pop(sid, None); _file_save(data); return
    subprocess.run(["security", "delete-generic-password", "-s", _kc_name(sid)], capture_output=True)


def _free_port(taken):
    for p in range(PORT_FIRST, PORT_FIRST + PORT_COUNT):
        if p in taken:
            continue
        with socket.socket() as s:
            try:
                s.bind(("0.0.0.0", p))
                return p
            except OSError:
                continue
    raise C.UserError("serveNoPort")


def _host():
    return "0.0.0.0" if C.settings()["lanAccess"] else "127.0.0.1"


def _mode(d):
    return C.state().get(d["id"], {}).get("mode", "stopped")


def running():
    """{port: rclone serve id} of the webdav servers on our ports (serve/list params carry the password: not kept)."""
    out = {}
    for e in C.rc("serve/list", timeout=10).get("list") or []:
        m = re.search(r":(\d+)$", e.get("addr", ""))
        if m and PORT_FIRST <= int(m.group(1)) < PORT_FIRST + PORT_COUNT:
            host = e.get("addr", "").rsplit(":", 1)[0].strip("[]")
            out[int(m.group(1))] = {"id": e.get("id"), "lan": host not in ("127.0.0.1", "localhost", "::1")}
    return out


def _start(s, pw=None):
    d, rel = C.split_key(s["key"])
    if d is None or _mode(d) != "online":
        return False
    pw = pw or _kc_get(s["id"])
    if not pw:
        raise RuntimeError("password missing in the Keychain")
    C.rc("serve/start", timeout=30, type="webdav", fs=C.fs_of(d, rel), addr=f"{_host()}:{s['port']}",
         user=s["user"], **{"pass": pw}, read_only=bool(s.get("readOnly", True)), vfs_cache_mode="off")
    C.log(f"webdav share {s['id']} started on {_host()}:{s['port']} ({s['key']})")
    return True


def ensure():
    """Make rclone's servers match serves.json and the LAN setting (service loop, web after changes)."""
    with open(LOCK, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        run = running()
        want = {s["port"]: s for s in load()}
        lan = C.settings()["lanAccess"]
        for port, r in list(run.items()):
            if port not in want or r["lan"] != bool(lan):  # removed share, stray server, or LAN setting changed
                C.rc("serve/stop", timeout=10, id=r["id"])
                run.pop(port)
        for port, s in want.items():
            if port not in run:
                try:
                    _start(s)
                except Exception as e:
                    C.log(f"webdav share {s['id']}: {e}")


def create(key, read_only=True):
    d, rel = C.split_key(str(key))
    if d is None:
        raise C.UserError("servePickFolder")
    if _mode(d) != "online":
        raise C.UserError("notOnline", name=d["name"])
    items = load()
    s = {"id": uuid.uuid4().hex[:8], "key": C.key_of(d, rel), "readOnly": bool(read_only),
         "port": _free_port({x["port"] for x in items}), "user": "dp-" + secrets.token_hex(3), "created": int(time.time())}
    pw = secrets.token_urlsafe(18)
    _kc_set(s["id"], pw)
    save(items + [s])
    try:
        ensure()
    except Exception as e:
        C.log(f"webdav share {s['id']}: {e}")
    return s, pw


def new_password(sid):
    s = _get(sid)
    pw = secrets.token_urlsafe(18)
    _kc_set(sid, pw)
    r = running().get(s["port"])
    if r:
        C.rc("serve/stop", timeout=10, id=r["id"])
    ensure()
    return s, pw


def remove(sid):
    s = _get(sid)
    save([x for x in load() if x["id"] != sid])
    _kc_del(sid)
    r = running().get(s["port"])
    if r:
        C.rc("serve/stop", timeout=10, id=r["id"])


def _get(sid):
    s = next((x for x in load() if x["id"] == sid), None)
    if not s:
        raise C.NotFound("serveUnknown")
    return s


def public(items=None, hosts=None):
    """Shares for the web UI: addresses and state, never the password."""
    try:
        run = running()
    except Exception:
        run = {}
    host, ips = hosts or ("", [])
    lan = C.settings()["lanAccess"]
    out = []
    for s in items if items is not None else load():
        d, _ = C.split_key(s["key"])
        urls = [f"http://127.0.0.1:{s['port']}/"]
        if lan:
            urls = ([f"http://{host}.local:{s['port']}/"] if host else []) + [f"http://{i}:{s['port']}/" for i in ips]
        out.append(s | {"running": s["port"] in run, "driveMode": _mode(d) if d else "removed", "lan": bool(lan), "urls": urls})
    return out
