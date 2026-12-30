"""DrivePinner shared core: drives config, paths, settings, pins, rclone RC client, notifications.

Everything is Python stdlib. A *drive* is one rclone remote mounted at one folder:
    {"id": "gdrive", "remote": "gdrive:", "name": "Google Drive", "provider": "drive", "mount": "~/GoogleDrive"}
Paths inside DrivePinner are "keys": "<drive id>:<path relative to the drive root>", e.g. "gdrive:Docs/Reports".
"""
import base64, json, os, re, subprocess, sys, threading, time, urllib.request

HOME = os.path.expanduser("~")
APP = "DrivePinner"
MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
# Docker / CasaOS edition (docker/Dockerfile sets DRIVEPINNER_CONTAINER=1): core/supervisor.py replaces launchd,
# the web UI listens on all interfaces behind a token, there is no Finder, Keychain or menu bar
CONTAINER = os.environ.get("DRIVEPINNER_CONTAINER") == "1"
PLATFORM = "macos" if MAC else ("linux-docker" if CONTAINER else "linux")
_ENV = os.environ.get
# DRIVEPINNER_ROOT: run an isolated instance (tests) with its own config/logs/cache, ports and Keychain item
_ROOT = _ENV("DRIVEPINNER_ROOT", "")
if _ROOT:
    CONF, LOGDIR, CACHE_ROOT = f"{_ROOT}/config", f"{_ROOT}/logs", f"{_ROOT}/cache"
elif MAC:
    CONF, LOGDIR, CACHE_ROOT = f"{HOME}/.config/drivepinner", f"{HOME}/Library/Logs/DrivePinner", f"{HOME}/Library/Caches/DrivePinner"
else:  # Linux: XDG-like defaults; the container points them at /config and /cache
    CONF = _ENV("DRIVEPINNER_CONFIG_DIR") or f"{HOME}/.config/drivepinner"
    LOGDIR = _ENV("DRIVEPINNER_LOG_DIR") or f"{CONF}/logs"
    CACHE_ROOT = _ENV("DRIVEPINNER_CACHE_DIR") or f"{HOME}/.cache/drivepinner"
RCLONE_CACHE = f"{CACHE_ROOT}/rclone"          # rclone --cache-dir: vfs/<remote>/..., vfsMeta/<remote>/...
DRIVES_FILE = f"{CONF}/drives.json"
SETTINGS_FILE = f"{CONF}/settings.json"
STATE_FILE = f"{CONF}/state.json"               # written by the service: per-drive online/offline/error
SERVICE_WANT_FILE = f"{CONF}/service.state"   # desired service state: "running" (default) or "stopped"
PINS = f"{CONF}/pins.txt"                       # one key per line
EXCLUDES = f"{CONF}/excludes.txt"               # online-only exceptions inside offline folders
PENDING = f"{CONF}/pending.txt"                 # pins waiting for their first download
ACTIVE = f"{CONF}/active.txt"                   # pins downloading right now
RECENT = f"{CONF}/recent.txt"                   # keys whose last-30-day files are kept offline daily
REMOUNT = f"{CONF}/remount.txt"                # drive ids the service should remount (Retry in the web UI)
QUEUE = f"{CONF}/queue"                         # request files from the Finder extension / web UI
NOTIFY = f"{LOGDIR}/notify.jsonl"               # shown by the menu bar app
HISTORY = f"{LOGDIR}/history.jsonl"
LOG_RCLONE = f"{LOGDIR}/rclone.log"
LOG_APP = f"{LOGDIR}/drivepinner.log"
_PORT = int(os.environ.get("DRIVEPINNER_PORT_BASE", "0") or 0)  # e.g. 6500 -> rc 6572, gui 6580, web 6590
KEYCHAIN = "drivepinner-rc" + (f"-{_PORT}" if _PORT else "")
RC_ADDR = f"127.0.0.1:{_PORT + 72 if _PORT else 5572}"
GUI_ADDR = f"127.0.0.1:{_PORT + 80 if _PORT else 5580}"
WEB_PORT = _PORT + 90 if _PORT else 5590
RC_URL = f"http://{RC_ADDR}/"
RC_USER = "drivepinner"
# every drive in one folder (Finder on the Mac; in the container /drives, bound :rshared to the host)
UNIFIED = f"{_ROOT}/DrivePinner" if _ROOT else (_ENV("DRIVEPINNER_DRIVES_DIR") or f"{HOME}/DrivePinner")
RC_PASSWORD_FILE = f"{CONF}/.rc-password"       # Linux: the RC password (0600) instead of the Keychain
LABEL = "com.fxerkan.drivepinner"               # launchd label prefix and bundle id

for d in (CONF, LOGDIR, CACHE_ROOT, QUEUE):
    os.makedirs(d, exist_ok=True)

# provider type (rclone backend) -> display name, host probed for connectivity, web URL builder
PROVIDERS = {
    "drive":    {"name": "Google Drive", "host": "www.googleapis.com", "color": "#1a73e8"},
    "onedrive": {"name": "OneDrive", "host": "graph.microsoft.com", "color": "#0364b8"},
    "dropbox":  {"name": "Dropbox", "host": "api.dropboxapi.com", "color": "#0061fe"},
    "box":      {"name": "Box", "host": "api.box.com", "color": "#0061d5"},
    "pcloud":   {"name": "pCloud", "host": "api.pcloud.com", "color": "#17bed0"},
    "iclouddrive": {"name": "iCloud Drive", "host": "www.icloud.com", "color": "#1a82fb"},
    "s3":       {"name": "S3", "host": "", "color": "#e25444"},
    "webdav":   {"name": "WebDAV", "host": "", "color": "#5f6368"},
    "sftp":     {"name": "SFTP", "host": "", "color": "#5f6368"},
    "crypt":    {"name": "Encrypted", "host": "", "color": "#7b3fe4"},  # host: the base drive's (see host_of)
}
PAUSE_RATE = "1B"   # "paused" = rclone bandwidth limit of 1 byte/s (rclone has no transfer pause)


def host_of(d):
    """Host probed for a drive's connectivity; an encrypted drive depends on the drive it is stored in."""
    if d.get("provider") == "crypt" and d.get("base"):
        b = drive(d["base"])
        return provider(b)["host"] if b else ""
    return provider(d)["host"]


def provider(d):
    return PROVIDERS.get(d.get("provider", ""), {"name": d.get("provider", "rclone"), "host": "", "color": "#5f6368"})


def web_url(d, rel, file_id=""):
    """Best link to open an item in the provider's website."""
    p = d.get("provider")
    if p == "drive" and file_id:
        return f"https://drive.google.com/open?id={file_id}"
    if p == "dropbox":
        return "https://www.dropbox.com/home/" + urllib.request.quote(rel)
    if p == "onedrive":
        return f"https://onedrive.live.com/?id={file_id}" if file_id else "https://onedrive.live.com/"
    return ""


# ---------------------------------------------------------------- drives
def drives(enabled_only=True):
    try:
        ds = json.load(open(DRIVES_FILE))
    except (OSError, ValueError):
        ds = []
    return [d for d in ds if d.get("enabled", True) or not enabled_only]


def save_drives(ds):
    write_json(DRIVES_FILE, ds)


def drive(did):
    return next((d for d in drives(False) if d["id"] == did), None)


def mount_path(d):
    return os.path.expanduser(d["mount"])


def remote_dir(d):
    """rclone's cache sub-path for a remote: 'gdrive:' -> 'gdrive', 'gdrive:Sub' -> 'gdrive/Sub'."""
    return d["remote"].replace(":", "/", 1).strip("/")


def cache_dir(d):
    return f"{RCLONE_CACHE}/vfs/{remote_dir(d)}"


def meta_dir(d):
    return f"{RCLONE_CACHE}/vfsMeta/{remote_dir(d)}"


def fs_of(d, rel=""):
    """rclone fs string for a path inside a drive."""
    r = d["remote"]
    if not rel:
        return r
    return r + ("" if r.endswith(":") or r.endswith("/") else "/") + rel


def split_key(key):
    """'gdrive:a/b' -> (drive dict, 'a/b'); (None, None) if unknown/unsafe."""
    did, sep, rel = (key or "").partition(":")
    d = drive(did) if sep else None
    rel = clean_rel(rel)
    return (d, rel) if d and rel is not None else (None, None)


def key_of(d, rel):
    return f"{d['id']}:{rel}"


def resolve(path):
    """Absolute path inside a mount -> (drive, rel) or (None, None)."""
    p = os.path.realpath(os.path.expanduser(path))
    for d in drives():
        m = os.path.realpath(mount_path(d))
        if p == m:
            return d, ""
        if p.startswith(m + "/"):
            return d, p[len(m) + 1:]
    return None, None


def clean_rel(rel):
    """Syntax-only check of a drive-relative path (no traversal)."""
    rel = (rel or "").strip("/")
    norm = os.path.normpath(rel) if rel else ""
    return None if norm.startswith("..") or os.path.isabs(norm) or (rel and norm != rel) else rel


# ---------------------------------------------------------------- settings
DEFAULTS = {"cacheMaxSizeGB": 60, "cacheMaxAgeHours": 168, "writeBackSeconds": 5, "pollIntervalSeconds": 30,
            "chunkStreams": 4, "parallelDownloads": 4, "notifications": True, "dailyHour": 3, "dailyMinute": 30,
            "errorsClearedAt": "", "readChunkSizeMB": 128, "readAheadMB": 0, "attrTimeoutSec": 30, "transfers": 4,
            "fuseNoAppleDouble": True, "fuseNoAppleXattr": True, "fuseBackend": "smb",
            "offlineFallback": True, "probeSeconds": 5, "bwLimit": "", "language": "auto",
            "lanAccess": False, "lanToken": "", "transfersPaused": False,
            "maxDelete": 100, "scanMaxFiles": 100000, "scanMaxMinutes": 10, "theme": "auto",
            "organizeAi": "off", "alertLevel": "critical"}
LIMITS = {"cacheMaxSizeGB": (1, 2000), "cacheMaxAgeHours": (1, 87600), "writeBackSeconds": (1, 600),
          "pollIntervalSeconds": (10, 3600), "chunkStreams": (1, 16), "parallelDownloads": (1, 16),
          "dailyHour": (0, 23), "dailyMinute": (0, 59), "readChunkSizeMB": (1, 2048), "readAheadMB": (0, 4096),
          "attrTimeoutSec": (0, 3600), "transfers": (1, 32), "probeSeconds": (2, 120),
          "maxDelete": (1, 100000), "scanMaxFiles": (1000, 5000000), "scanMaxMinutes": (1, 240)}
CHOICES = {"fuseBackend": ("nfs", "smb"), "language": ("auto", "tr", "en"), "theme": ("auto", "light", "dark"),
           "organizeAi": ("off", "claude"), "alertLevel": ("critical", "warning")}
STRINGS = {"bwLimit": re.compile(r"^$|^\d+(\.\d+)?[KMG]?$|^off$", re.I)}


def settings():
    s = dict(DEFAULTS)
    try:
        s.update(json.load(open(SETTINGS_FILE)))
    except (OSError, ValueError):
        pass
    return s


def save_settings(new):
    s = settings()
    for k, v in new.items():
        if k not in DEFAULTS or k in ("errorsClearedAt", "lanToken"):
            continue
        if isinstance(DEFAULTS[k], bool):
            s[k] = bool(v)
        elif k in CHOICES:
            if v in CHOICES[k]:
                s[k] = v
        elif k in STRINGS:
            if STRINGS[k].match(str(v)):
                s[k] = str(v)
        else:
            lo, hi = LIMITS[k]
            s[k] = max(lo, min(hi, int(v)))
    write_json(SETTINGS_FILE, s)
    return s


# ---------------------------------------------------------------- small file helpers
def write_json(path, obj):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


def read_json(path, default):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return default


def lines(path):
    try:
        return [l for l in open(path).read().splitlines() if l.strip()]
    except OSError:
        return []


def write_lines(path, items):
    tmp = f"{path}.{os.getpid()}.{time.monotonic_ns()}.tmp"
    with open(tmp, "w") as f:
        f.write("".join(i + "\n" for i in items))
    os.replace(tmp, path)


def add_line(path, item):
    if item not in lines(path):
        with open(path, "a") as f:
            f.write(item + "\n")


def under(key, rule):
    """key is rule or inside it ('gdrive:' is the whole drive)."""
    return key == rule or key.startswith(rule if rule.endswith(":") else rule + "/")


def offline(key, pins=None, excludes=None):
    """Is key kept offline? The deepest rule wins: inside a pin and not inside a deeper exclude (a pin inside an
    exclude wins again). Items added later inside a pin are offline; only the excluded paths stay online-only."""
    pins = lines(PINS) if pins is None else pins
    excludes = lines(EXCLUDES) if excludes is None else excludes
    rules = [(len(r), True) for r in pins if under(key, r)] + [(len(r), False) for r in excludes if under(key, r)]
    return max(rules, default=(0, False))[1]


def pin_key(key):
    """Make key offline: drop the exceptions at or inside it. An existing pin (Retry, warm) keeps its exceptions; an
    exception inside an offline folder just goes away (no extra pin under the folder)."""
    if key in lines(PINS):
        return
    ex = lines(EXCLUDES)
    if any(under(e, key) for e in ex):
        write_lines(EXCLUDES, [e for e in ex if not under(e, key)])
    if not offline(key):
        add_line(PINS, key)


def unpin_key(key):
    """Make key online-only: drop pins, pending downloads and exceptions at or inside it; if an offline folder
    above still covers it, add it as an exception."""
    for f in (PINS, PENDING, EXCLUDES):
        cur = lines(f)
        if any(under(x, key) for x in cur):
            write_lines(f, [x for x in cur if not under(x, key)])
    if offline(key):
        add_line(EXCLUDES, key)


def remove_line(path, item):
    cur = lines(path)
    if item in cur:
        write_lines(path, [l for l in cur if l != item])


def log(msg):
    with open(LOG_APP, "a") as f:
        # one line per entry: provider errors carry multi-line JSON (Google's 403 details)
        f.write(time.strftime("%F %T ") + re.sub(r"\s*\n\s*", " ", str(msg)).strip() + "\n")


# ---------------------------------------------------------------- notifications / i18n (backend strings)
_SYS_LANG = {"at": 0.0, "lang": "en"}


def lang():
    """Language of backend messages: the language setting (the web UI's TR/EN switch writes it), "auto" = macOS."""
    l = settings()["language"]
    if l != "auto":
        return l
    if not MAC:  # Linux / container: DRIVEPINNER_LANGUAGE, then the locale (LANG=tr_TR.UTF-8)
        env = (_ENV("DRIVEPINNER_LANGUAGE") or _ENV("LC_ALL") or _ENV("LANG") or "").lower()
        return "tr" if env.startswith("tr") else "en"
    if time.time() - _SYS_LANG["at"] > 60:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True).stdout
        _SYS_LANG.update(at=time.time(), lang="tr" if '"tr' in out or " tr" in out else "en")
    return _SYS_LANG["lang"]


def tr(en, tr_):
    return tr_ if lang() == "tr" else en


# User-visible backend messages (errors, limits, hints). Every key has English and Turkish text with the same
# {placeholders}; tests/test_messages.py checks the catalogue and that every C.msg / UserError key exists here.
MSGS = {
    # requests
    "notFound": ("not found", "bulunamadı"),
    "noJob": ("no such job", "böyle bir işlem yok"),
    "noRunningJob": ("no such running job", "böyle süren bir işlem yok"),
    "localOnly": ("only from the Mac", "yalnız bu Mac'ten"),
    "macOnly": ("only available in the Mac version", "yalnız Mac sürümünde var"),
    "badJson": ("invalid request", "geçersiz istek"),
    "badRequest": ("bad request", "hatalı istek"),
    "unknownAction": ("unknown action", "bilinmeyen işlem"),
    "badRate": ("invalid speed limit", "geçersiz hız sınırı"),
    # organize
    "orgAiOff": ("AI suggestions are off (turn them on in Organize)", "AI önerileri kapalı (Düzenle sayfasından açın)"),
    "orgAiMissing": ("Claude Code CLI not found on this Mac", "Bu Mac'te Claude Code CLI bulunamadı"),
    "orgScanFirst": ("scan this drive first", "önce bu sürücüyü tarayın"),
    "orgAiFailed": ("AI suggestions failed: {e}", "AI önerileri alınamadı: {e}"),
    "orgNoPlan": ("the plan changed, refresh and select again", "plan değişti, yenileyip yeniden seçin"),
    "orgNoUndo": ("nothing to undo", "geri alınacak bir şey yok"),
    "noThumb": ("no thumbnail", "küçük resim yok"),
    "serviceNotLoaded": ("{label} is not loaded", "{label} yüklü değil"),
    "serviceControlFailed": ("could not change the service state", "servis durumu değiştirilemedi"),
    "interrupted": ("interrupted (web UI restarted)", "yarıda kaldı (panel yeniden başladı)"),
    "qrTooLong": ("text too long for a QR code", "metin QR kod için çok uzun"),
    # drives
    "unknownDrive": ("unknown drive", "bilinmeyen sürücü"),
    "unknownPath": ("unknown path {key}", "bilinmeyen yol {key}"),
    "driveOffline": ("drive offline", "sürücü çevrimdışı"),
    "notOnline": ("{name} is not online", "{name} çevrimiçi değil"),
    "wentOffline": ("drive went offline", "sürücü çevrimdışı oldu"),
    "onlineOnly": ("online-only drive", "yalnız çevrimiçi sürücü"),
    "wholeDrive": ("pin a folder inside the drive", "sürücünün içindeki bir klasörü seçin"),
    "finderMacOnly": ("Finder is only available on the Mac", "Finder yalnız bu Mac'te açılabilir"),
    "notSupported": ("not supported", "desteklenmiyor"),
    "notPinned": ("not in the offline list", "offline listesinde değil"),
    "badRemote": ("bad remote name", "geçersiz uzak sürücü adı"),
    "remoteMissing": ("rclone remote {name} not found", "rclone uzak sürücüsü {name} bulunamadı"),
    "mountPath": ("the folder must be an absolute path or start with ~/", "klasör tam yol olmalı ya da ~/ ile başlamalı"),
    "mountInUse": ("another drive already uses this folder", "bu klasörü başka bir sürücü kullanıyor"),
    "mountNotEmpty": ("the folder is not empty: choose an empty or new folder", "klasör boş değil: boş ya da yeni bir klasör seçin"),
    "cryptWhere": ("choose where the encrypted files are stored", "şifreli dosyaların nerede duracağını seçin"),
    "cryptBase": ("choose a folder of a normal drive", "normal bir sürücünün klasörünü seçin"),
    "badFolderName": ("bad folder name", "geçersiz klasör adı"),
    "passwordShort": ("use at least 8 characters", "en az 8 karakter kullanın"),
    "fuseFallback": ("FUSE-T unavailable, using rclone NFS", "FUSE-T kullanılamıyor, rclone NFS kullanılıyor"),
    "mountFailed": ("cloud mount failed", "bulut bağlantısı kurulamadı"),
    "offlineViewFailed": ("{reason}; offline view could not be mounted", "{reason}; offline görünüm bağlanamadı"),
    "noConnection": ("no connection to {host}", "bağlantı yok: {host}"),
    "noConnectionStart": ("no connection at start", "açılışta bağlantı yok"),
    # copy / move / delete / compare / scan / search
    "wholeDriveMove": ("a whole drive cannot be moved or deleted", "bir sürücünün tamamı taşınamaz ya da silinemez"),
    "wholeDriveCopy": ("a whole drive cannot be copied or moved; open it and select its items",
                       "bir sürücünün tamamı kopyalanamaz ya da taşınamaz; açıp içindekileri seçin"),
    "itemMissing": ("{rel} not found", "{rel} bulunamadı"),
    "noneExist": ("none of the selected items exist any more", "seçilen öğelerin hiçbiri artık yok"),
    "selectCount": ("select between 1 and 1000 items", "1 ile 1000 arasında öğe seçin"),
    "deleteCap": ("{files} files is more than the safety limit of {cap} (Settings > Safety)",
                  "{files} dosya, {cap} dosyalık güvenlik sınırından fazla (Ayarlar > Güvenlik)"),
    "selectionChanged": ("the selection changed since it was confirmed; confirm again",
                         "seçim onaylandıktan sonra değişti; yeniden onaylayın"),
    "badOp": ("unknown operation", "bilinmeyen işlem"),
    "destMissing": ("destination folder not found", "hedef klasör bulunamadı"),
    "intoItself": ("{rel}: cannot copy or move a folder into itself", "{rel}: bir klasör kendi içine kopyalanamaz ya da taşınamaz"),
    "alreadyHere": ("{rel} is already in this folder", "{rel} zaten bu klasörde"),
    "sameName": ("two selected items are named {name}", "seçilen iki öğenin adı aynı: {name}"),
    "existsAtDest": ("already in the destination: {names}", "hedefte zaten var: {names}"),
    "pickTwo": ("pick two different folders", "iki farklı klasör seçin"),
    "timeBudget": ("time budget of {min} min exceeded (Settings > Safety & scans)",
                   "{min} dakikalık süre sınırı aşıldı (Ayarlar > Güvenlik ve taramalar)"),
    "minChars": ("type at least 2 characters", "en az 2 karakter yazın"),
    # sync jobs
    "syncUnknown": ("no such sync job", "böyle bir eşitleme işi yok"),
    "syncUnknownDrive": ("a drive of this job was removed", "bu işin bir sürücüsü kaldırılmış"),
    "syncPickFolders": ("choose a source and a destination folder", "bir kaynak ve bir hedef klasör seçin"),
    "syncOverlap": ("source and destination must be different folders, not inside each other",
                    "kaynak ve hedef, biri diğerinin içinde olmayan farklı klasörler olmalı"),
    "syncBusy": ("this sync job is running already", "bu eşitleme işi zaten çalışıyor"),
    "syncOffline": ("skipped: {names} not online", "atlandı: {names} çevrimiçi değil"),
    "syncDeleteGuard": ("stopped before any change: it would delete {n} files, the limit of this job is {max}",
                        "hiçbir şey değişmeden durduruldu: {n} dosya silinecekti, bu işin sınırı {max}"),
    "syncFailedT": ("Sync job failed: {name}", "Eşitleme işi başarısız: {name}"),
    # WebDAV shares
    "servePickFolder": ("choose a folder to share", "paylaşılacak bir klasör seçin"),
    "serveUnknown": ("no such share", "böyle bir paylaşım yok"),
    "serveNoPort": ("no free network port for another share", "başka bir paylaşım için boş ağ portu yok"),
    # add-drive wizard
    "unknownBackend": ("unknown backend", "bilinmeyen sağlayıcı türü"),
    "unknownType": ("unknown provider type", "bilinmeyen sağlayıcı türü"),
    "signinExpired": ("sign-in expired: start again", "oturum açmanın süresi doldu: yeniden başlayın"),
    "noBrowserSignin": ("this provider does not use a browser sign-in", "bu sağlayıcı tarayıcıda oturum açma kullanmıyor"),
    "badEmail": ("invalid e-mail address", "geçersiz e-posta adresi"),
    "badClientId": ("check the client ID (…apps.googleusercontent.com) and the client secret",
                    "istemci kimliğini (…apps.googleusercontent.com) ve istemci gizli anahtarını kontrol edin"),
    "notSignedIn": ("not signed in yet", "henüz oturum açılmadı"),
    "signinUnfinished": ("Sign-in did not finish.", "Oturum açma tamamlanmadı."),
    "notWaiting": ("this sign-in is not waiting for the provider any more: start again",
                   "bu oturum açma artık sağlayıcıyı beklemiyor: yeniden başlayın"),
    "badRedirect": ("paste the whole address of the page that failed to load (it starts with http://127.0.0.1:53682/ or http://localhost:53682/ and contains code=)",
                    "yüklenemeyen sayfanın adresinin tamamını yapıştırın (http://127.0.0.1:53682/ ya da http://localhost:53682/ ile başlar, code= içerir)"),
    "noCode": ("this address has no sign-in code (code=): copy the address of the page that failed to load after you approved",
               "bu adreste oturum açma kodu (code=) yok: onayladıktan sonra yüklenemeyen sayfanın adresini kopyalayın"),
    "staleRedirect": ("you pasted the address of an older sign-in attempt: start the sign-in again and copy the new address",
                      "eski bir oturum açma denemesinin adresini yapıştırdınız: oturum açmayı yeniden başlatıp yeni adresi kopyalayın"),
    # web UI account
    "badLogin": ("wrong username or password", "kullanıcı adı ya da parola yanlış"),
    "tooManyLogins": ("too many attempts: wait a minute and try again", "çok fazla deneme: bir dakika bekleyip tekrar deneyin"),
    "accountExists": ("an account already exists: sign in", "zaten bir hesap var: oturum açın"),
    "badUsername": ("username: 1-64 letters, digits, dots, dashes or underscores", "kullanıcı adı: 1-64 harf, rakam, nokta, tire ya da alt çizgi"),
    "shortPassword": ("the password needs at least {n} characters", "parola en az {n} karakter olmalı"),
    "passwordMismatch": ("the two passwords do not match", "iki parola aynı değil"),
    "wrongPassword": ("the current password is wrong", "mevcut parola yanlış"),
    "setupOnMac": ("create the account in DrivePinner › Settings on this Mac first", "önce bu Mac'te DrivePinner › Ayarlar'da hesabı oluşturun"),
}


# Provider/rclone error text -> kind. The web UI shows one plain sentence per kind (perr.<kind>) and keeps the raw
# text under "Technical details". "rateLimit" is transient: the service retries the cloud mount with backoff.
_ERR_KINDS = (
    ("storageFull", r"storagequotaexceeded|storage quota|insufficient ?storage|quota.?limit.?reached|not enough (free )?space|no space left"),
    ("rateLimit", r"ratelimitexceeded|userratelimitexceeded|quota exceeded for quota metric|too many requests|\b429\b|"
                  r"rate.?limit|throttl|requests per minute"),
    ("auth", r"invalid_grant|invalid_client|unauthori[sz]ed_client|couldn't fetch token|empty token|oauth2: "),
    # A stale access token (typically right after the Mac wakes): rclone renews it from the still-valid refresh
    # token on the next call, so the sign-in itself is fine. A dead refresh token shows up as invalid_grant above.
    ("authRetry", r"invalid authentication credentials|invalidauthenticationtoken"),
    ("auth", r"\b401\b|unauthori[sz]ed|token (has )?expired"),
    ("forbidden", r"\b403\b|accessdenied|access denied|forbidden|permission denied"),
    ("network", r"no such host|dial tcp|i/o timeout|timeout|network is unreachable|connection refused|connection reset|"
                r"tls handshake|no connection to"),
)


def error_kind(text):
    """'' for no error; otherwise storageFull | rateLimit | auth | authRetry | forbidden | network | other."""
    t = str(text or "").lower()
    if not t.strip():
        return ""
    for kind, rx in _ERR_KINDS:
        if re.search(rx, t, re.I):
            return kind
    return "other"


def transient(text):
    return error_kind(text) == "rateLimit"


def backoff(tries, first=15, cap=300):
    """Seconds before retry number `tries` (1, 2, ...): 15, 30, 60, 120, 240, 300, 300..."""
    return min(cap, first * 2 ** max(0, int(tries) - 1))


def msg(key, **params):
    """Localized backend message (language of the settings, which the web UI's TR/EN switch keeps in sync)."""
    en, tr_ = MSGS[key]
    return (tr_ if lang() == "tr" else en).format(**params)


class _Keyed:
    """Exception with a message key: str() is the localized text, .key/.params go to the web UI as msg/params."""
    def __init__(self, key, **params):
        self.key, self.params = key, params
        super().__init__(msg(key, **params))


class UserError(_Keyed, ValueError):
    pass


class NotFound(_Keyed, LookupError):
    pass


class OverLimit(_Keyed, PermissionError):
    pass


class Exists(_Keyed, FileExistsError):
    pass


def notify(title, text, kind="info"):
    """Queue a Mac notification; the menu bar app posts it under DrivePinner's name and icon. kind: info | error |
    warning (DrivePinner is dealing with it: shown only when Settings > alert level includes warnings)."""
    s = settings()
    if not s["notifications"] or (kind == "warning" and s["alertLevel"] != "warning"):
        return
    with open(NOTIFY, "a") as f:
        f.write(json.dumps({"kind": kind, "title": title, "body": text[:300]}) + "\n")


# ---------------------------------------------------------------- rclone
def rclone_bin():
    for p in (os.environ.get("DRIVEPINNER_RCLONE", ""), f"{HOME}/bin/rclone-fuse", "/opt/homebrew/bin/rclone", "/usr/local/bin/rclone"):
        if p and os.access(p, os.X_OK):
            return p
    return "rclone"


def rc_password():
    if not MAC:  # Linux: a 0600 file next to the config, written by the service on every start
        try:
            return open(RC_PASSWORD_FILE).read().strip()
        except OSError:
            return ""
    return subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN, "-w"],
                          capture_output=True, text=True).stdout.strip()


def set_rc_password(pw):
    """Keep the RC password where rc_password() finds it (Keychain on the Mac, a 0600 file on Linux)."""
    if MAC:
        subprocess.run(["security", "add-generic-password", "-U", "-s", KEYCHAIN, "-a", os.environ.get("USER", ""),
                        "-w", pw], check=True, capture_output=True)
        return
    write_secret(RC_PASSWORD_FILE, pw)


def write_secret(path, text):
    """Write a small secret file readable by its owner only (created 0600, replaced atomically)."""
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text + "\n")
    os.replace(tmp, path)


def write_json_secret(path, obj):
    write_secret(path, json.dumps(obj, indent=2))


_PW = {"v": None, "at": 0}


def rc(path, timeout=10, **params):
    if not _PW["v"] or time.time() - _PW["at"] > 30:  # the service rotates the password on every start
        _PW.update(v=rc_password(), at=time.time())
    req = urllib.request.Request(RC_URL + path, data=json.dumps(params).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Basic " + base64.b64encode(f"{RC_USER}:{_PW['v']}".encode()).decode()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            _PW["v"] = None
        try:
            msg = json.load(e).get("error", str(e))
        except ValueError:
            msg = str(e)
        raise RuntimeError(msg) from None


def _unescape(field):
    """/proc/self/mountinfo escapes space, tab, newline and backslash as \\ooo."""
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), field)


def linux_mounts():
    """[(mount point, fs type, source, options)] from /proc/self/mountinfo (reading it never touches a mount)."""
    out = []
    try:
        with open("/proc/self/mountinfo") as f:
            for l in f:
                a, _, b = l.rstrip("\n").partition(" - ")
                left, right = a.split(" "), b.split(" ")
                if len(left) >= 6 and len(right) >= 2:
                    out.append((_unescape(left[4]), right[0], _unescape(right[1]), left[5]))
    except OSError:
        pass
    return out


def state():
    """Per-drive service state: {"gdrive": {"mode": "online|offline|connecting|error", "since": t, "error": ""}}."""
    return read_json(STATE_FILE, {})


def disk_usage(path):
    """Bytes really allocated on disk (cache files are sparse until fully downloaded)."""
    try:
        return os.stat(path).st_blocks * 512
    except OSError:
        return 0


def local_state(d, rel, size):
    """('ok' | 'partial' | 'stale' | 'none', disk bytes) of one file in the drive's VFS cache."""
    if size == 0:
        return "ok", 0  # empty file: nothing to download, rclone keeps no cache record for it
    meta, data = os.path.join(meta_dir(d), rel), os.path.join(cache_dir(d), rel)
    try:
        m = json.load(open(meta))
    except (OSError, ValueError):
        return "none", 0
    if not os.path.exists(data):
        return "none", 0
    disk = disk_usage(data)
    if m.get("Dirty"):
        return "ok", disk  # local edit waiting for upload: the local copy is the newest
    have = sum(r.get("Size", 0) for r in m.get("Rs") or [])
    if size < 0:  # Google Docs/Sheets: exported on read, the provider reports no size
        return ("ok" if have else "none"), disk
    if m.get("Size") != size:
        return "stale", disk
    return ("ok" if have >= size else "partial"), disk


def rclone_open_files():
    """Inodes of the files rclone holds open: a cached copy in use must not be deleted under an edit. DP-77
    Inodes, not names: lsof escapes non-ASCII names without a UTF-8 locale. Empty when lsof is missing (Docker)."""
    try:
        out = subprocess.run(["lsof", "-c", "rclone", "-Fi"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {int(l[1:]) for l in out.splitlines() if l[:1] == "i" and l[1:].isdigit()}


def office_open_files():
    """Paths that Word, Excel and PowerPoint hold open (an open document stays open while it is edited), NFC.
    None when lsof fails: callers then keep every Office owner file. DP-73"""
    import unicodedata
    try:
        out = subprocess.run(["lsof", "-c", "Microsoft", "-Fn"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return {unicodedata.normalize("NFC", l[1:]) for l in out.splitlines() if l.startswith("n/")}


def owner_in_use(owner, open_files):
    """Is the document of Office owner file ~$name open? Word drops 2 more characters of long names
    (~$ + name[2:]), Excel keeps the whole name, so the document's name ends with the owner name minus "~$"."""
    import unicodedata
    if open_files is None:
        return True
    d, n = os.path.split(unicodedata.normalize("NFC", owner))
    return any(os.path.dirname(p) == d and os.path.basename(p).endswith(n[2:]) for p in open_files)
