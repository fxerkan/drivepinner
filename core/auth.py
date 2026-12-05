"""Web UI account: one username + password, server-side sessions, failed-login rate limit.

Used for every request that is not from this machine (Docker edition: anything from outside the container; Mac: LAN
access). The Mac's own browser (loopback) needs no login.

- account: <config>/account.json (0600) {"user", "salt", "hash", "iterations", "created"}: PBKDF2-HMAC-SHA256
- sessions: <config>/sessions.json (0600) {sha256(session id): {"user", "exp", "created"}}; the browser keeps the
  random 32-byte id in an HttpOnly, SameSite=Lax cookie; 30 days; a password change ends every other session
- preseed: env DRIVEPINNER_USER + DRIVEPINNER_PASSWORD create the account when none exists (compose)
- reset: delete account.json (and sessions.json), or `drivepinner reset-account`; the next visit shows the setup page
"""
import base64, hashlib, hmac, os, re, secrets, threading, time
from collections import defaultdict, deque

import common as C

ACCOUNT_FILE = f"{C.CONF}/account.json"
SESSIONS_FILE = f"{C.CONF}/sessions.json"
ITERATIONS = 310_000            # OWASP 2023 for PBKDF2-HMAC-SHA256
MIN_PASSWORD = 8
SESSION_DAYS = 30
COOKIE = "dp_session"
FAILS_PER_MIN = 5
USER_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_LOCK = threading.Lock()
_FAILS = defaultdict(deque)     # client ip -> times of failed logins in the last minute
_DUMMY = {"salt": base64.b64encode(b"\0" * 16).decode(), "iterations": ITERATIONS, "hash": ""}


def _b64(b):
    return base64.b64encode(b).decode()


def hash_password(pw, salt=None, iterations=ITERATIONS):
    salt = salt if salt is not None else secrets.token_bytes(16)
    return {"salt": _b64(salt), "iterations": iterations,
            "hash": _b64(hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, iterations))}


def _check(rec, pw):
    calc = hashlib.pbkdf2_hmac("sha256", str(pw).encode(), base64.b64decode(rec["salt"]), int(rec["iterations"]))
    return bool(rec.get("hash")) and hmac.compare_digest(_b64(calc), rec["hash"])


def account():
    a = C.read_json(ACCOUNT_FILE, None)
    return a if isinstance(a, dict) and a.get("user") and a.get("hash") else None


def exists():
    preseed()
    return account() is not None


def _write_account(user, pw):
    C.write_json_secret(ACCOUNT_FILE, {"user": user, **hash_password(pw), "created": time.strftime("%F %T")})


def validate(user, pw, pw2=None):
    if not USER_RE.match(user or ""):
        raise C.UserError("badUsername")
    if len(pw or "") < MIN_PASSWORD:
        raise C.UserError("shortPassword", n=MIN_PASSWORD)
    if pw2 is not None and pw != pw2:
        raise C.UserError("passwordMismatch")


def preseed():
    """DRIVEPINNER_USER + DRIVEPINNER_PASSWORD (compose) create the account once, when there is none."""
    user, pw = os.environ.get("DRIVEPINNER_USER", "").strip(), os.environ.get("DRIVEPINNER_PASSWORD", "")
    if user and pw and account() is None:
        with _LOCK:
            if account() is None:
                validate(user, pw)
                _write_account(user, pw)
                C.log(f"web account '{user}' created from DRIVEPINNER_USER/DRIVEPINNER_PASSWORD")


def setup(user, pw, pw2):
    """First run: create the one account. Refused once an account exists."""
    user = str(user or "").strip()
    validate(user, str(pw or ""), str(pw2 or ""))
    with _LOCK:
        if account() is not None:
            raise C.UserError("accountExists")
        _write_account(user, pw)
    C.log(f"web account '{user}' created")
    return user


def limited(ip):
    q = _FAILS[ip]
    while q and time.time() - q[0] > 60:
        q.popleft()
    return len(q) >= FAILS_PER_MIN


def login(user, pw, ip):
    """True when user/password match. Wrong, unknown and rate-limited all raise the same kind of generic error."""
    with _LOCK:
        if limited(ip):
            raise C.UserError("tooManyLogins")
    a = account() or None
    ok_user = a is not None and hmac.compare_digest(str(user or "").strip().lower().encode(), a["user"].lower().encode())
    ok = _check(a if a else _DUMMY, pw) and ok_user        # same work for an unknown user
    if not ok:
        with _LOCK:
            _FAILS[ip].append(time.time())
        C.log(f"web login failed from {ip}")
        raise C.UserError("badLogin")
    with _LOCK:
        _FAILS.pop(ip, None)
    return a["user"]


def change_password(current, new, new2, keep_sid=""):
    a = account()
    if a is None or not _check(a, current):
        raise C.UserError("wrongPassword")
    validate(a["user"], str(new or ""), str(new2 or ""))
    with _LOCK:
        _write_account(a["user"], new)
        keep = _sid_hash(keep_sid) if keep_sid else None
        sessions = {k: v for k, v in _sessions().items() if k == keep}
        C.write_json_secret(SESSIONS_FILE, sessions)
    C.log("web account password changed; other sessions ended")


# ---------------------------------------------------------------- sessions
def _sid_hash(sid):
    return hashlib.sha256(str(sid).encode()).hexdigest()


def _sessions():
    s = C.read_json(SESSIONS_FILE, {})
    now = time.time()
    return {k: v for k, v in (s if isinstance(s, dict) else {}).items() if isinstance(v, dict) and v.get("exp", 0) > now}


def new_session(user):
    sid = secrets.token_urlsafe(32)          # 32 random bytes
    with _LOCK:
        s = _sessions()
        s[_sid_hash(sid)] = {"user": user, "exp": int(time.time() + SESSION_DAYS * 86400), "created": int(time.time())}
        C.write_json_secret(SESSIONS_FILE, dict(list(s.items())[-50:]))
    return sid


def session_user(sid):
    if not sid or len(sid) > 200:
        return None
    a = account()
    rec = _sessions().get(_sid_hash(sid))
    return rec["user"] if rec and a and rec["user"] == a["user"] else None


def end_session(sid):
    with _LOCK:
        s = _sessions()
        if s.pop(_sid_hash(sid), None) is not None:
            C.write_json_secret(SESSIONS_FILE, s)


def reset():
    """Forget the account and every session: the next visit shows 'Create your DrivePinner account'."""
    n = 0
    for f in (ACCOUNT_FILE, SESSIONS_FILE):
        try:
            os.remove(f); n += 1
        except FileNotFoundError:
            pass
    return n


def cookie_header(sid, secure=False):
    return (f"{COOKIE}={sid}; Path=/; Max-Age={SESSION_DAYS * 86400}; HttpOnly; SameSite=Lax"
            + ("; Secure" if secure else ""))


def clear_cookie_header():
    return f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"
