"""Add-drive wizard (web UI): sign in, answer the provider's questions, add the drive. No terminal needed.

1. OAuth providers: `rclone authorize <backend> --auth-no-open-browser` runs here. Its sign-in link
   (http://127.0.0.1:53682/auth?state=...) redirects to the provider's authorize URL; the wizard reads that
   redirect (without following it), adds account-choice parameters (prompt=select_account, login_hint) for
   Google and Microsoft, and hands the result to the page as a plain link. rclone's own loopback server
   receives the provider's redirect and prints the token. The token stays in this process
   (memory only): it is passed to rclone with config/create and never sent to the browser or logged.
   Remote browser (Docker edition, or any browser not on this machine): the provider redirects to
   http://localhost:53682/?code=... on the user's own computer, where nothing listens. The page asks for the
   address of that failed page and forward() replays its query string to rclone's server on this machine's
   127.0.0.1:53682, which then prints the token as usual.
2. Key/password providers (S3, WebDAV, SFTP, iCloud, any other backend): the page renders a form.
3. config/create with opt {nonInteractive, obscure}: rclone answers with its next question (State + Option)
   until it is done; the page renders each Option as a form field and the answer goes back with config/update.
"""
import http.client, json, os, re, secrets, subprocess, threading, time, urllib.parse, urllib.request

import common as C

AUTH_TIMEOUT = 600          # seconds a sign-in may take before it is cancelled
AUTH_PORT = 53682           # rclone authorize's loopback server (fixed by rclone; tests point it elsewhere)
URL_RE = re.compile(r"(http://127\.0\.0\.1:53682/auth\?state=[\w\-.~%=&]+)")
TOKEN_RE = re.compile(r"Paste the following into your remote machine --->\s*(.+?)\s*<---End paste", re.S)

# provider grid: rclone backend -> how to connect. "oauth" = browser sign-in, "form" = fields below.
# Fields: (option name, label key, kind, required) — labels are translated by the page (wz.f.<key>).
CATALOGUE = [
    {"type": "drive", "name": "Google Drive", "auth": "oauth", "scope": "drive"},
    {"type": "onedrive", "name": "OneDrive", "auth": "oauth", "scope": "onedrive"},
    {"type": "dropbox", "name": "Dropbox", "auth": "oauth", "scope": "dropbox"},
    {"type": "box", "name": "Box", "auth": "oauth", "scope": "box"},
    {"type": "pcloud", "name": "pCloud", "auth": "oauth", "scope": "pcloud"},
    {"type": "iclouddrive", "name": "iCloud Drive", "auth": "form", "scope": "icloud",
     "fields": [("apple_id", "appleId", "text", True), ("password", "password", "password", True)]},
    {"type": "s3", "name": "S3", "auth": "form", "scope": "keys",
     "fields": [("provider", "s3provider", "select:AWS,Cloudflare,Wasabi,Minio,DigitalOcean,Backblaze,Other", True),
                ("access_key_id", "accessKey", "text", True), ("secret_access_key", "secretKey", "password", True),
                ("region", "region", "text", False), ("endpoint", "endpoint", "text", False),
                ("_path", "bucket", "text", False)]},
    {"type": "webdav", "name": "WebDAV", "auth": "form", "scope": "server",
     "fields": [("url", "url", "text", True), ("vendor", "vendor", "select:other,nextcloud,owncloud,sharepoint,fastmail", True),
                ("user", "user", "text", False), ("pass", "password", "password", False)]},
    {"type": "sftp", "name": "SFTP", "auth": "form", "scope": "server",
     "fields": [("host", "host", "text", True), ("user", "user", "text", False), ("port", "port", "text", False),
                ("pass", "password", "password", False), ("key_file", "keyFile", "text", False)]},
]
BY_TYPE = {p["type"]: p for p in CATALOGUE}
# questions rclone asks that the wizard answers itself (rclone 1.76 option names; see tests/test_wizard.py)
AUTO = {"config_refresh_token": "false",   # "token already configured - replace it?": we just signed in
        "config_drive_ok": "true",         # "Drive OK? Found drive root…": the drive was chosen one step earlier
        # Google Drive without own credentials: "rclone's shared client_id is being retired - continue anyway?"
        # (its default No leads to client_id/client_secret questions). The page offers own credentials before
        # sign-in instead; with them rclone does not ask this at all.
        "config_shared_client_id": "true",
        "client_id": "", "client_secret": "",   # only reachable through the question above: keep what was set
        "service_account_file": "",
        "config_advanced": "false", "config_fs_advanced": "false"}
GOOGLE_ID_RE = re.compile(r"^[\w\-.]{1,200}\.apps\.googleusercontent\.com$")
SECRET_RE = re.compile(r"^[\w\-.~]{6,200}$")
# rclone's OneDrive "type of connection" choices, in plain words (business accounts still get the question)
CONFIG_TYPE = {"onedrive": "My OneDrive (recommended)", "sharepoint": "My organisation's main SharePoint site",
               "url": "A SharePoint site by name or address", "search": "Search for a SharePoint site",
               "driveid": "Advanced: drive ID", "siteid": "Advanced: SharePoint site ID", "path": "Advanced: SharePoint path"}
ACCOUNT_PICK = {"drive", "onedrive"}         # providers whose sign-in page can be asked to show the account chooser
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")
# long identifiers rclone shows as choices (OneDrive drive ids "b!...", GUIDs, hex/base64 ids)
ID_RE = re.compile(r"\bb![\w\-]{10,}|\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|\b(?=[\w\-]*\d)[\w\-]{24,}\b|\b[0-9A-F]{12,}\b", re.I)


def backends():
    """rclone backends of this binary (names only), cached."""
    if not getattr(backends, "cache", None):
        out = subprocess.run([C.rclone_bin(), "help", "backends"], capture_output=True, text=True, timeout=20).stdout
        backends.cache = sorted({m.group(1) for m in re.finditer(r"^\s{2}(\w+)\s+\S", out, re.M)})
    return backends.cache


def catalogue():
    have = set(backends())
    out = []
    for p in CATALOGUE:
        if p["type"] in have:
            q = dict(p)
            q["fields"] = [{"name": n, "label": l, "kind": k, "required": r} for n, l, k, r in p.get("fields", [])]
            q["color"] = C.provider({"provider": p["type"]})["color"]
            q["builtinClient"] = bool(builtin_client(p["type"]))
            out.append(q)
    return {"providers": out, "backends": [b for b in sorted(have) if b not in ("memory", "local", "alias", "cache",
                                                                             "chunker", "combine", "union", "hasher",
                                                                             "compress", "archive", "crypt", "tardigrade")]}


def backend_options(btype):
    """Non-advanced options of any backend (for 'Other rclone remote'): names, help, examples; never values."""
    provs = C.rc("config/providers", timeout=20).get("providers", [])
    p = next((x for x in provs if x.get("Name") == btype or x.get("Prefix") == btype), None)
    if not p:
        raise C.NotFound("unknownBackend")
    out = []
    for o in p.get("Options", []):
        if o.get("Advanced") or o.get("Hide"):
            continue
        out.append({"name": o["Name"], "help": (o.get("Help") or "").split("\n")[0][:200], "required": bool(o.get("Required")),
                    "password": bool(o.get("IsPassword")), "default": o.get("DefaultStr", ""), "exclusive": bool(o.get("Exclusive")),
                    "examples": [{"value": e.get("Value", ""), "help": (e.get("Help") or "").split("\n")[0][:120]}
                                 for e in (o.get("Examples") or [])][:30]})
    return out[:25]


# ---------------------------------------------------------------- sign-in sessions (one per wizard)
SESS, LOCK = {}, threading.Lock()
CREATED = set()             # remotes made by the wizard in this process (only these may be discarded)
RTYPE = {}                  # remote -> backend type (for friendly choices on later questions)
TOKENS = {}                 # remote -> OAuth token while its questions are asked (memory only; friendly choices)
TEAM = set()                # Google Drive remotes the user wants as a Shared Drive (the wizard asks rclone's question)


def _session(sid):
    with LOCK:
        s = SESS.get(sid)
    if not s:
        raise C.NotFound("signinExpired")
    return s


def _classify(text):
    t = text.lower()
    if "address already in use" in t or "bind:" in t:
        return "busy"
    if "admin" in t and ("consent" in t or "approv" in t) or "aadsts65001" in t or "aadsts90094" in t:
        return "adminConsent"
    if "access_denied" in t or "user denied" in t or "cancel" in t:
        return "denied"
    if "no such host" in t or "dial tcp" in t or "timeout" in t:
        return "network"
    return "failed"


def client_of(btype, client_id="", client_secret=""):
    """Own OAuth app credentials (optional): (id, secret) or None. Google: a 'Desktop app' OAuth client."""
    cid, sec = str(client_id or "").strip(), str(client_secret or "").strip()
    if not cid and not sec:
        return None
    if not cid or not sec or not SECRET_RE.match(sec) or (btype == "drive" and not GOOGLE_ID_RE.match(cid)) \
            or not re.fullmatch(r"[\w\-.]{6,250}", cid):
        raise C.UserError("badClientId")
    return cid, sec


# DrivePinner's own OAuth app (Google "Desktop app" client; per Google, installed-app client secrets are not
# confidential, which is why rclone ships its own too). Looked up in this order: environment (Docker:
# DRIVEPINNER_GOOGLE_CLIENT_ID / _SECRET), the config dir override written by `drivepinner set-google-client`,
# then core/oauth_clients.json shipped with the app (empty values = none: rclone's shared client is used).
SHIPPED_CLIENTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "oauth_clients.json")
USER_CLIENTS = os.path.join(C.CONF, "oauth_clients.json")
CLIENT_ENV = {"drive": ("DRIVEPINNER_GOOGLE_CLIENT_ID", "DRIVEPINNER_GOOGLE_CLIENT_SECRET")}


def builtin_client(btype):
    """DrivePinner's built-in OAuth client for btype: (id, secret) or None (not configured / invalid)."""
    env = CLIENT_ENV.get(btype)
    if not env:
        return None
    sources = [{"client_id": os.environ.get(env[0], ""), "client_secret": os.environ.get(env[1], "")}]
    for path in (USER_CLIENTS, SHIPPED_CLIENTS):
        try:
            with open(path) as f:
                sources.append((json.load(f) or {}).get(btype) or {})
        except (OSError, ValueError, AttributeError):
            pass
    for src in sources:
        try:
            c = client_of(btype, src.get("client_id", ""), src.get("client_secret", ""))
        except (C.UserError, AttributeError):
            c = None
        if c:
            return c
    return None


def set_builtin_client(btype, client_id, client_secret):
    """Write the config dir override (0600) so an installed app uses this client without a rebuild."""
    if btype not in CLIENT_ENV:
        raise C.UserError("badClientId")
    c = client_of(btype, client_id, client_secret)
    try:
        with open(USER_CLIENTS) as f:
            data = json.load(f) or {}
    except (OSError, ValueError):
        data = {}
    data[btype] = {"client_id": c[0] if c else "", "client_secret": c[1] if c else ""}
    os.makedirs(os.path.dirname(USER_CLIENTS), exist_ok=True)
    C.write_json_secret(USER_CLIENTS, data)
    return c


def signin_client(btype, client_id="", client_secret=""):
    """Client a new sign-in uses: the user's own (always wins), else DrivePinner's built-in one, else None
    (rclone's default client)."""
    return client_of(btype, client_id, client_secret) or builtin_client(btype)


def start_auth(btype, email="", pick=True, remote=False, client_id="", client_secret=""):
    """Start `rclone authorize`. email: optional account hint; pick: ask the provider to show its account chooser
    (Google/Microsoft), so a browser already signed in to another account (personal vs work) is not used silently.
    client_id/client_secret: the user's own OAuth app (Google: avoids the shared client's rate limits)."""
    if btype not in BY_TYPE or BY_TYPE[btype]["auth"] != "oauth":
        raise C.UserError("noBrowserSignin")
    email = str(email or "").strip()
    if email and not EMAIL_RE.match(email):
        raise C.UserError("badEmail")
    client = signin_client(btype, client_id, client_secret)
    with LOCK:  # rclone's sign-in server always listens on 127.0.0.1:53682: one sign-in at a time
        for s in SESS.values():
            if s["state"] in ("starting", "waiting"):
                _stop(s, "canceled")
    sid = secrets.token_urlsafe(12)
    proc = subprocess.Popen([C.rclone_bin(), "authorize", btype, *(client or ()), "--auth-no-open-browser"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    s = {"id": sid, "type": btype, "proc": proc, "state": "starting", "url": "", "token": None, "error": "",
         "code": "", "at": time.time(), "email": email, "pick": bool(pick), "remote": bool(remote), "client": client}
    with LOCK:
        SESS[sid] = s
    threading.Thread(target=_pump, args=(s,), daemon=True).start()
    return sid


def _pump(s):
    buf, proc = [], s["proc"]
    for line in proc.stdout:
        buf.append(line)
        if not s["url"]:
            m = URL_RE.search(line)
            if m:
                s["local"] = m.group(1)
                s["url"] = provider_url(m.group(1), s["type"], s.get("email", ""), s.get("pick", True),
                                        s.get("remote", False))
                s["expect"], s["redirect"] = _url_facts(s["url"])
                if not s["expect"]:
                    s["expect"] = _url_facts(m.group(1))[0]
                s["state"] = "waiting"
        if time.time() - s["at"] > AUTH_TIMEOUT:
            break
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        proc.kill()
    if s["state"] == "canceled":
        return
    text = "".join(buf)
    m = TOKEN_RE.search(text)
    if m and proc.returncode == 0:
        s["token"], s["state"] = m.group(1).strip(), "done"
        return
    # never keep rclone's output around: it may contain the token
    err = "\n".join(l for l in text.splitlines() if re.search(r"error|failed|denied|consent|CRITICAL", l, re.I))
    s["error"] = C.msg("signinUnfinished") if not err else err[-300:]
    s["code"] = "timeout" if time.time() - s["at"] > AUTH_TIMEOUT else _classify(err or text[-400:])
    s["state"] = "error"


def account_url(url, email="", pick=True):
    """Add account-choice parameters to a Google/Microsoft authorize URL; every original parameter (state,
    redirect_uri, client_id, scope...) is kept as it was."""
    u = urllib.parse.urlsplit(url)
    q = urllib.parse.parse_qsl(u.query, keep_blank_values=True)
    if pick:
        prompts = next((v for k, v in q if k == "prompt"), "").split()
        if "select_account" not in prompts:
            # Microsoft accepts a single prompt value: select_account replaces consent there
            prompts = (prompts + ["select_account"]) if "google" in u.netloc else ["select_account"]
        q = [(k, v) for k, v in q if k != "prompt"] + [("prompt", " ".join(prompts))]
    if email:
        q = [(k, v) for k, v in q if k != "login_hint"] + [("login_hint", email)]
    return urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, urllib.parse.urlencode(q, quote_via=urllib.parse.quote), u.fragment))


def provider_url(local, btype, email="", pick=True, remote=False):
    """rclone's local sign-in link -> the provider's authorize URL (read from the redirect, not followed), with
    the account chooser for Google/Microsoft. Falls back to the local link if anything is unexpected.
    remote: the browser cannot open 127.0.0.1 links of this machine, so every provider's URL is resolved."""
    if not remote and (btype not in ACCOUNT_PICK or not (pick or email)):
        return local
    u, loc = urllib.parse.urlsplit(local), ""
    for _ in range(10):  # rclone prints the link while its loopback server starts
        try:
            c = http.client.HTTPConnection(u.hostname, u.port, timeout=5)  # loopback: no proxy, no redirect following
            c.request("GET", u.path + "?" + u.query)
            r = c.getresponse()
            loc = r.getheader("Location", "") if r.status in (301, 302, 303, 307, 308) else ""
            c.close()
            break
        except OSError:
            time.sleep(0.3)
    if btype in ACCOUNT_PICK and re.match(r"^https://(login\.microsoftonline\.com|accounts\.google\.com)/", loc):
        return account_url(loc, email, pick) if (pick or email) else loc
    if remote and loc.startswith("https://"):
        return loc
    return local


def _url_facts(url):
    """state= and the redirect host (127.0.0.1:53682 for Google, localhost:53682 for most others) of an authorize URL."""
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url or "").query)
    redirect = urllib.parse.urlsplit((q.get("redirect_uri") or [""])[0]).netloc
    return (q.get("state") or [""])[0], redirect or f"127.0.0.1:{AUTH_PORT}"


def parse_redirect(pasted, expected_state=""):
    """What the user pasted -> the query string to replay. Accepted: the whole address (http://127.0.0.1:53682/?...
    or http://localhost:53682/?..., with or without http://), only the part after '?', or only the code (the state of
    this sign-in is added). Raises UserError badRedirect / noCode / staleRedirect."""
    text = "".join(str(pasted or "").split())   # phones may wrap a long address over lines
    if not text or len(text) > 8192:
        raise C.UserError("badRedirect")
    if not re.search(r"[=?:]", text) and re.fullmatch(r"[\w\-./~%]{10,}", text):   # Google codes: 4/0Ab...
        if not expected_state:   # a bare code needs this sign-in's state
            raise C.UserError("badRedirect")
        text = "?" + urllib.parse.urlencode({"state": expected_state, "code": urllib.parse.unquote(text)})
    u = urllib.parse.urlsplit(text if "://" in text else "http://localhost/" + text.lstrip("/"))
    query = u.query or (text.lstrip("?") if "=" in text and "/" not in text else "")
    q = urllib.parse.parse_qs(query)
    if not q:
        raise C.UserError("badRedirect")
    if not (q.get("code") or q.get("error")):
        raise C.UserError("noCode")
    got = (q.get("state") or [""])[0]
    if not got:
        if not expected_state:
            raise C.UserError("badRedirect")
        query += "&" + urllib.parse.urlencode({"state": expected_state})
    elif expected_state and got != expected_state:
        raise C.UserError("staleRedirect")
    return query


def forward(sid, pasted):
    """Remote sign-in: replay the provider's redirect (the address of the page that failed to load on the user's
    computer, http://127.0.0.1:53682/?state=...&code=...) to rclone's loopback server here. Only the query string
    is used: whatever host the user pasted, the request goes to 127.0.0.1:AUTH_PORT and nowhere else."""
    s = _session(sid)
    if s["state"] != "waiting":
        raise C.UserError("notWaiting")
    query = parse_redirect(pasted, s.get("expect", ""))
    c = http.client.HTTPConnection("127.0.0.1", AUTH_PORT, timeout=15)
    try:
        c.request("GET", "/?" + query)
        r = c.getresponse()
        r.read()
        status = r.status
    except OSError:
        raise C.UserError("signinExpired") from None
    finally:
        c.close()
    s["forwarded"] = time.time()
    return {"ok": 200 <= status < 400, "status": status}


def _stop(s, state):
    s["state"] = state
    p = s.get("proc")
    if p and p.poll() is None:
        p.terminate()


def auth_status(sid):
    s = _session(sid)
    if s["state"] in ("starting", "waiting") and time.time() - s["at"] > AUTH_TIMEOUT:
        _stop(s, "error"); s["code"] = "timeout"
    return {"id": sid, "state": s["state"], "url": s["url"], "error": s["error"], "code": s["code"],
            "signedIn": bool(s["token"]), "remote": s.get("remote", False),
            "redirect": s.get("redirect", ""), "forwarded": bool(s.get("forwarded"))}


def cancel(sid):
    with LOCK:
        s = SESS.pop(sid, None)
    if s:
        _stop(s, "canceled"); s["token"] = None


# ---------------------------------------------------------------- friendly choices and errors on question steps
GRAPH = "https://graph.microsoft.com/v1.0"
DRIVE_KIND = {"personal": "personal", "business": "business", "documentlibrary": "library"}


def error_code(msg):
    """rclone/provider error text -> what the page explains (wz.err.<code>)."""
    t = str(msg or "").lower()
    if not t:
        return ""
    if C.error_kind(t) in ("rateLimit", "storageFull"):
        return C.error_kind(t)
    if "objecthandle is invalid" in t or "failed to query root for drive" in t or \
            ("drive" in t and re.search(r"\b400\b|bad request|itemnotfound|invalidrequest", t)):
        return "driveInvalid"
    if "aadsts65001" in t or "aadsts90094" in t or ("admin" in t and ("consent" in t or "approv" in t)):
        return "adminConsent"
    if re.search(r"invalidauthenticationtoken|invalid_grant|\b401\b|unauthori[sz]ed|token (has )?expired", t):
        return "auth"
    if re.search(r"\b403\b|accessdenied|access denied|forbidden", t):
        return "forbidden"
    if re.search(r"no such host|dial tcp|timeout|network is unreachable|connection refused", t):
        return "network"
    return "failed"


def _graph(token, path):
    """GET a Microsoft Graph path with the sign-in token (this process only; nothing is logged)."""
    access = json.loads(token).get("access_token", "")
    req = urllib.request.Request(GRAPH + path, headers={"Authorization": "Bearer " + access, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def _owner(d):
    o = d.get("owner") or {}
    for k in ("user", "group", "application"):
        v = o.get(k) or {}
        if v.get("displayName") or v.get("email"):
            return v.get("displayName") or v.get("email")
    return ""


def onedrive_drives(token, ids, fetch=_graph):
    """For rclone's drive choices: drive id (lower case) -> {name, kind, owner, usable}, and the id of the user's own
    default drive (/me/drive). Personal accounts can list extra "b!..." drives in /me/drives that cannot be opened
    (400 "ObjectHandle is Invalid"): each other choice is checked with GET /drives/{id}/root, and one the provider
    refuses (HTTP 4xx) is marked usable=False. Network trouble marks nothing: rclone's list is kept as it is."""
    info, mine = {}, ""
    sel = "?$select=id,name,driveType,owner"
    try:
        me = fetch(token, "/me/drive" + sel) or {}
        mine = str(me.get("id", "")).lower()
        if mine:
            info[mine] = me
    except Exception:
        pass
    try:
        lst = (fetch(token, "/me/drives" + sel) or {}).get("value") or []
    except Exception:
        lst = []
    for d in lst:
        k = str(d.get("id", "")).lower()
        info[k] = {**d, **{f: v for f, v in info.get(k, {}).items() if v}}  # merge with /me/drive's answer
    out = {}
    for i in ids[:15]:
        k, d = i.lower(), info.get(i.lower())
        usable = True
        if k != mine:
            try:
                fetch(token, "/drives/" + urllib.parse.quote(i, safe="!") + "/root?$select=id")
            except Exception as e:
                code = getattr(e, "code", 0) or 0
                usable = not (400 <= int(code) < 500 and int(code) != 429)
            if d is None and usable:  # e.g. a SharePoint library: one lookup for its name
                try:
                    d = fetch(token, "/drives/" + urllib.parse.quote(i, safe="!") + sel) or {}
                except Exception:
                    d = {}
        d = d or {}
        out[k] = {"name": d.get("name", ""), "kind": DRIVE_KIND.get(str(d.get("driveType", "")).lower(), ""),
                  "owner": _owner(d), "usable": usable}
    return out, mine


def _plain(help_text):
    """rclone's help for a choice without long ids: 'AEEE...1 (personal)' -> ('', 'personal')."""
    h = (help_text or "").split("\n")[0].strip()
    kind = ""
    m = re.match(r"^(.*?)\s*\((personal|business|documentLibrary)\)$", h, re.I)
    if m:
        h, kind = m.group(1), DRIVE_KIND[m.group(2).lower()]
    return ID_RE.sub("", h).strip(" ()-—·:,"), kind


def friendly(q, btype, token=None, fetch=_graph):
    """Readable labels for choices whose values are ids (never the id as the main label; it goes to 'details').
    OneDrive drive choices are named from Microsoft Graph and the user's own drive is preselected."""
    o = q["option"]
    ex = o.get("examples") or []
    if not ex:
        return q
    graph, mine = {}, ""
    if btype == "onedrive" and token and o.get("name") == "config_driveid":
        graph, mine = onedrive_drives(token, [e["value"] for e in ex], fetch)
        ok = [e for e in ex if graph.get(e["value"].lower(), {}).get("usable", True)]
        if ok and len(ok) < len(ex):  # drives this account cannot open are not offered (never all of them)
            o["hidden"] = len(ex) - len(ok)
            ex[:] = ok
        ex.sort(key=lambda e: e["value"].lower() != mine)  # the account's own drive first
    if o.get("name") == "config_type" and btype == "onedrive":
        for e in ex:
            if e.get("value") in CONFIG_TYPE:
                e["label"], e["details"], e["help"] = CONFIG_TYPE[e["value"]], e.get("help", ""), ""
        o["help"] = "What do you want to connect?"
        return q
    for e in ex:
        v = e.get("value", "")
        g = graph.get(v.lower())
        if not g and not ID_RE.search(v):
            continue  # plain values (e.g. 'onedrive', 'sharepoint') are readable as they are
        name, kind = _plain(e.get("help", ""))
        if g:
            name, kind = g["name"] or name, g["kind"] or kind
            e["owner"] = g["owner"]
        e["label"], e["kind"], e["details"] = name, kind, v + (f" · {e['help']}" if e.get("help") else "")
        e["help"] = ""
    own = next((e["value"] for e in ex if e["value"].lower() == mine), "") if mine else ""
    if own:
        o["default"] = own
        for e in ex:
            e["mine"] = e["value"] == own
    return q


# ---------------------------------------------------------------- remote creation (rclone config state machine)
def remote_name(display):
    base = re.sub(r"[^a-z0-9]+", "-", display.lower()).strip("-")[:30] or "drive"
    conf = set(json.loads(subprocess.run([C.rclone_bin(), "config", "dump"], capture_output=True, text=True,
                                         timeout=20).stdout or "{}"))
    name, n = base, 2
    while name in conf:
        name = f"{base}-{n}"; n += 1
    return name


def _question(r, name):
    o = r.get("Option") or {}
    return {"remote": name, "state": r.get("State", ""), "error": r.get("Error", ""),
            "option": {"name": o.get("Name", ""), "help": o.get("Help", ""), "type": o.get("Type", "string"),
                       "default": o.get("DefaultStr", ""), "required": bool(o.get("Required")),
                       "password": bool(o.get("IsPassword")), "exclusive": bool(o.get("Exclusive")),
                       "examples": [{"value": e.get("Value", ""), "help": e.get("Help", "")} for e in (o.get("Examples") or [])]}}


def _auto_result(o, btype, token, team=False):
    """Answer for a question the wizard can decide itself, or None to ask the user."""
    n = o.get("Name")
    if n == "config_change_team_drive":   # "Configure this as a Shared Drive?": only when the user asked for one
        return "true" if team else "false"
    if n in AUTO:
        return AUTO[n]
    if n == "config_type" and btype == "onedrive" and token:
        try:  # a personal Microsoft account has no SharePoint: the only sensible answer is its own OneDrive
            if (_graph(token, "/me/drive?$select=driveType") or {}).get("driveType") == "personal":
                return "onedrive"
        except Exception:
            pass
    return None


def _answer_auto(r, name, btype="", token=None):
    """Answer questions the wizard knows; returns rclone's next reply."""
    for _ in range(12):
        if not r.get("State"):
            return r
        res = _auto_result(r.get("Option") or {}, btype, token, name in TEAM)
        if res is None:
            return r
        r = C.rc("config/update", timeout=120, name=name, parameters={},
                 opt={"nonInteractive": True, "obscure": True, "continue": True, "state": r["State"], "result": res})
    return r


def _scrub(msg, secret):
    msg = str(msg)
    return msg.replace(secret, "***") if secret else msg


def create(body):
    """Create the rclone remote. body: {type, name, params, auth} (auth = sign-in id for OAuth providers).
    Returns {"done": True, remote} or the next question {"done": False, remote, state, option}."""
    btype = str(body.get("type", "")).strip()
    if btype not in backends():
        raise C.UserError("unknownType")
    params = {str(k): str(v) for k, v in (body.get("params") or {}).items() if not str(k).startswith("_") and str(v) != ""}
    token = None
    if body.get("auth"):
        s = _session(str(body["auth"]))
        if not s["token"]:
            raise C.UserError("notSignedIn")
        token = s["token"]
        params["token"] = token
        if s.get("client"):  # signed in with the user's own OAuth app: the remote must use the same one
            params["client_id"], params["client_secret"] = s["client"]
    name = remote_name(str(body.get("name", "")) or BY_TYPE.get(btype, {}).get("name", btype))
    CREATED.add(name)
    RTYPE[name] = btype
    if body.get("teamDrive") and btype == "drive":
        TEAM.add(name)
    if token:
        TOKENS[name] = token
    try:
        r = C.rc("config/create", timeout=120, name=name, type=btype, parameters=params,
                 opt={"nonInteractive": True, "obscure": True})
        r = _answer_auto(r, name, btype, token)
    except RuntimeError as e:
        _delete_quiet(name)
        raise ValueError(_scrub(e, token)) from None
    finally:
        if body.get("auth"):
            cancel(str(body["auth"]))  # the token now lives only in rclone.conf
    return _reply(r, name, token, btype)


def answer(body):
    name, state = str(body.get("remote", "")), str(body.get("state", ""))
    if name not in CREATED or not state:
        raise C.UserError("badRequest")
    try:
        r = C.rc("config/update", timeout=120, name=name, parameters={},
                 opt={"nonInteractive": True, "obscure": True, "continue": True, "state": state,
                      "result": str(body.get("result", ""))})
        r = _answer_auto(r, name, RTYPE.get(name, ""), TOKENS.get(name))
    except RuntimeError as e:
        raise ValueError(_scrub(e, TOKENS.get(name))) from None
    return _reply(r, name, TOKENS.get(name), RTYPE.get(name, ""))


def _reply(r, name, secret, btype=""):
    if r.get("Error") and not r.get("State"):
        _delete_quiet(name)
        raise ValueError(_scrub(r["Error"], secret))
    if r.get("State"):
        q = _question(r, name)
        q["error"] = _scrub(q["error"], secret)[:1500]
        q["errorCode"] = error_code(q["error"])
        try:
            friendly(q, btype, TOKENS.get(name))
        except Exception:
            pass  # labels are a convenience: rclone's own choices still work
        return {"done": False, **q}
    TOKENS.pop(name, None)
    return {"done": True, "remote": name}


def reclient(body):
    """Drives page: switch an existing Google Drive remote to the user's own OAuth client or DrivePinner's
    built-in one. body: {remote, auth} where auth is a finished sign-in made with that client
    (start_auth(..., client_id, client_secret); no client given = the built-in one). Writes
    client_id, client_secret and the new token to the remote; other settings (team drive, root folder) stay."""
    name = str(body.get("remote", "")).split(":")[0]
    s = _session(str(body.get("auth", "")))
    if not s["token"] or not s.get("client"):
        raise C.UserError("notSignedIn")
    conf = C.rc("config/get", name=name) if name else {}
    if conf.get("type") != s["type"]:
        cancel(s["id"])
        raise C.UserError("badRemote")
    token = s["token"]
    params = {"client_id": s["client"][0], "client_secret": s["client"][1], "token": token}
    try:
        r = C.rc("config/update", timeout=120, name=name, parameters=params, opt={"nonInteractive": True, "obscure": True})
        team = bool(conf.get("team_drive"))
        for _ in range(12):  # same questions as a new remote; a Shared Drive keeps its team_drive setting
            if not r.get("State"):
                break
            o = r.get("Option") or {}
            res = "false" if o.get("Name") == "config_change_team_drive" else _auto_result(o, s["type"], token, team)
            if res is None:
                break
            r = C.rc("config/update", timeout=120, name=name, parameters={},
                     opt={"nonInteractive": True, "obscure": True, "continue": True, "state": r["State"], "result": res})
    except RuntimeError as e:
        raise ValueError(_scrub(e, token)) from None
    finally:
        cancel(s["id"])
    if r.get("Error"):
        raise ValueError(_scrub(r["Error"], token))
    return {"ok": True, "remote": name}


def _delete_quiet(name):
    TOKENS.pop(name, None)
    TEAM.discard(name)
    try:
        C.rc("config/delete", timeout=20, name=name)
    except Exception:
        pass


def discard(name):
    """Wizard closed half-way: remove the remote it created (only names this wizard could have made)."""
    used = {d["remote"].split(":")[0] for d in C.drives(False)}
    if name in CREATED and name not in used:
        CREATED.discard(name)
        _delete_quiet(name)
    TOKENS.pop(name, None)
