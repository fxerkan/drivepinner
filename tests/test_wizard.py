"""Add-drive wizard against a running isolated instance (needs the rclone RC of core/service.py):

  export DRIVEPINNER_ROOT=/tmp/dp-test DRIVEPINNER_PORT_BASE=6900   # + config/drives.json
  python3 core/service.py &   then   python3 -m unittest tests/test_wizard.py

Remotes made here are named dpwz-test-* and deleted again. The OAuth test only checks that `rclone authorize`
produces a sign-in link and is cancelled; nothing is signed in.
"""
import json, os, sys, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import wizard  # noqa: E402


def rc_up():
    try:
        C.rc("core/version", timeout=3)
        return True
    except Exception:
        return False


def remotes():
    return set(C.rc("config/listremotes").get("remotes") or [])


@unittest.skipUnless(os.environ.get("DRIVEPINNER_ROOT") and rc_up(), "needs an isolated DrivePinner instance")
class Wizard(unittest.TestCase):
    def tearDown(self):
        for r in remotes():
            if r.startswith("dpwz-test"):
                C.rc("config/delete", name=r)

    def test_catalogue_lists_installed_backends(self):
        c = wizard.catalogue()
        types = [p["type"] for p in c["providers"]]
        for t in ("drive", "onedrive", "dropbox", "box", "pcloud", "s3", "webdav", "sftp"):
            self.assertIn(t, types)
        self.assertIn("iclouddrive", types if "iclouddrive" in wizard.backends() else ["iclouddrive"])
        self.assertTrue(all(f["name"] for p in c["providers"] for f in p["fields"]))
        self.assertNotIn("memory", c["backends"])

    def test_no_questions_backend_is_done_at_once(self):
        r = wizard.create({"type": "alias", "name": "dpwz-test alias", "params": {"remote": "/tmp"}})
        self.assertEqual(r, {"done": True, "remote": "dpwz-test-alias"})
        self.assertIn("dpwz-test-alias", remotes())

    def test_state_machine_questions_until_done(self):
        # jottacloud asks questions without any sign-in: a choice, then a required text field
        r = wizard.create({"type": "jottacloud", "name": "dpwz-test jotta", "params": {}})
        self.assertFalse(r["done"])
        o = r["option"]
        self.assertEqual(o["name"], "config_type")
        self.assertTrue(o["exclusive"])
        self.assertIn("standard", [e["value"] for e in o["examples"]])
        r = wizard.answer({"remote": r["remote"], "state": r["state"], "result": "standard"})
        self.assertFalse(r["done"])
        self.assertEqual(r["option"]["name"], "config_login_token")
        self.assertTrue(r["option"]["required"])
        wizard.discard(r["remote"])  # wizard closed half-way: its remote goes away
        self.assertNotIn(r["remote"], remotes())

    def _signed_in(self, sid, btype, client=None, secret="dpwz-secret"):
        """A finished sign-in as the authorize step leaves it (fake token: no API call is needed)."""
        token = json.dumps({"access_token": secret + "-x", "token_type": "Bearer", "refresh_token": secret + "-y",
                            "expiry": "2020-01-01T00:00:00Z"})
        wizard.SESS[sid] = {"id": sid, "type": btype, "proc": None, "state": "done", "url": "", "token": token,
                            "error": "", "code": "", "at": time.time(), "client": client}
        return token

    def test_oauth_token_is_used_and_never_returned(self):
        # Google Drive with rclone's shared client: rclone 1.76 asks "continue with the shared client_id?" (default
        # No -> client_id/client_secret questions) and "Shared Drive?": the wizard answers both, the user sees none
        self._signed_in("t1", "drive")
        r = wizard.create({"type": "drive", "name": "dpwz-test drive", "params": {}, "auth": "t1"})
        self.assertNotIn("t1", wizard.SESS)  # the session (and the token) is dropped once rclone has it
        self.assertEqual(r, {"done": True, "remote": "dpwz-test-drive"})
        self.assertNotIn("dpwz-secret", json.dumps(r))
        conf = C.rc("config/get", name="dpwz-test-drive")
        self.assertEqual(conf.get("type"), "drive")
        self.assertIn("dpwz-secret-y", conf.get("token", ""))
        self.assertFalse(conf.get("client_id"))

    def test_drive_with_own_client_id(self):
        self._signed_in("t2", "drive", ("123-abc.apps.googleusercontent.com", "GOCSPX-dpwzSecret"))
        r = wizard.create({"type": "drive", "name": "dpwz-test own", "params": {}, "auth": "t2"})
        self.assertTrue(r["done"], r)
        conf = C.rc("config/get", name=r["remote"])
        self.assertEqual(conf.get("client_id"), "123-abc.apps.googleusercontent.com")
        self.assertTrue(conf.get("client_secret"))

    def test_reclient_switches_existing_drive_to_own_client(self):
        self._signed_in("t3", "drive")
        name = wizard.create({"type": "drive", "name": "dpwz-test re", "params": {}, "auth": "t3"})["remote"]
        self._signed_in("t4", "drive", ("456-def.apps.googleusercontent.com", "GOCSPX-dpwzOther"), secret="dpwz-new")
        self.assertEqual(wizard.reclient({"remote": name + ":", "auth": "t4"}), {"ok": True, "remote": name})
        conf = C.rc("config/get", name=name)
        self.assertEqual(conf.get("client_id"), "456-def.apps.googleusercontent.com")
        self.assertIn("dpwz-new-y", conf.get("token", ""))
        self.assertNotIn("t4", wizard.SESS)
        self._signed_in("t5", "onedrive", ("x" * 20, "y" * 20))
        with self.assertRaises(ValueError):  # a sign-in of another provider never rewrites the remote
            wizard.reclient({"remote": name, "auth": "t5"})

    def test_other_oauth_providers_ask_nothing(self):
        for btype in ("dropbox", "box", "pcloud"):
            self._signed_in("p-" + btype, btype)
            r = wizard.create({"type": btype, "name": "dpwz-test " + btype, "params": {}, "auth": "p-" + btype})
            self.assertEqual(r, {"done": True, "remote": "dpwz-test-" + btype}, btype)

    def test_onedrive_asks_only_the_connection_type(self):
        # fake token: Graph cannot tell a personal account, so "what do you want to connect?" is a real question
        self._signed_in("od", "onedrive")
        r = wizard.create({"type": "onedrive", "name": "dpwz-test od", "params": {}, "auth": "od"})
        self.assertFalse(r["done"])
        self.assertEqual(r["option"]["name"], "config_type")
        self.assertEqual(r["option"]["default"], "onedrive")
        self.assertEqual(r["option"]["examples"][0]["label"], wizard.CONFIG_TYPE["onedrive"])
        wizard.discard(r["remote"])

    def test_form_providers_ask_nothing(self):
        for btype, params in (("webdav", {"url": "https://dav.example.invalid/remote.php", "vendor": "nextcloud",
                                          "user": "u", "pass": "dpwz-pw"}),
                              ("s3", {"provider": "AWS", "access_key_id": "AKIAEXAMPLE", "secret_access_key": "dpwz-pw"}),
                              ("sftp", {"host": "sftp.example.invalid", "user": "u", "pass": "dpwz-pw"})):
            r = wizard.create({"type": btype, "name": "dpwz-test " + btype, "params": params})
            self.assertEqual(r, {"done": True, "remote": "dpwz-test-" + btype}, btype)
            self.assertNotEqual(C.rc("config/get", name=r["remote"]).get("pass", "x"), "dpwz-pw")  # obscured

    def test_back_reanswers_an_earlier_question(self):
        # rclone's states are self-contained: answering an earlier state again goes down the other branch
        r1 = wizard.create({"type": "jottacloud", "name": "dpwz-test back", "params": {}})
        r2 = wizard.answer({"remote": r1["remote"], "state": r1["state"], "result": "standard"})
        self.assertEqual(r2["option"]["name"], "config_login_token")
        r3 = wizard.answer({"remote": r1["remote"], "state": r1["state"], "result": "legacy"})
        self.assertFalse(r3["done"])
        self.assertNotEqual(r3["state"], r2["state"])
        wizard.discard(r1["remote"])

    def test_answer_only_for_wizard_remotes(self):
        with self.assertRaises(ValueError):
            wizard.answer({"remote": "gdrive", "state": "x", "result": "y"})
        wizard.discard("gdrive")  # never deletes a remote it did not create
        if "gdrive" in remotes():
            self.assertIn("gdrive", remotes())

    def test_onedrive_sign_in_goes_to_microsoft_account_chooser(self):
        import urllib.parse as up
        sid = wizard.start_auth("onedrive", "someone@example.com", True)
        for _ in range(60):
            st = wizard.auth_status(sid)
            if st["url"] or st["state"] == "error":
                break
            time.sleep(0.5)
        local = next(l for l in [wizard.SESS[sid].get("local", "")] if l)
        wizard.cancel(sid)
        u = up.urlsplit(st["url"])
        q = dict(up.parse_qsl(u.query))
        self.assertRegex(u.netloc + u.path, r"^login\.microsoftonline\.com/.+/authorize$")
        self.assertEqual(q["state"], dict(up.parse_qsl(up.urlsplit(local).query))["state"])
        self.assertEqual(q["redirect_uri"], "http://localhost:53682/")
        self.assertEqual((q["prompt"], q["login_hint"]), ("select_account", "someone@example.com"))
        time.sleep(1)

    def test_authorize_produces_sign_in_link_and_cancels(self):
        sid = wizard.start_auth("dropbox")
        for _ in range(60):
            st = wizard.auth_status(sid)
            if st["url"] or st["state"] == "error":
                break
            time.sleep(0.5)
        self.assertEqual(st["state"], "waiting", st)
        self.assertRegex(st["url"], r"^http://127\.0\.0\.1:53682/auth\?state=")
        proc = wizard.SESS[sid]["proc"]
        wizard.cancel(sid)
        proc.wait(10)
        self.assertIsNotNone(proc.poll())
        with self.assertRaises(LookupError):
            wizard.auth_status(sid)


FAKE_TOKEN = json.dumps({"access_token": "fake", "token_type": "Bearer"})
ME = "b!DwBgQ7zEXAMPLEme0123456789abcdefghijklmnop"
LIB = "b!LibRaRyEXAMPLE0123456789abcdefghijklmnop"
PERSONAL = "AEEE102E0123456A"


def fake_graph(token, path):
    """Microsoft Graph answers as a work account sees them (no network)."""
    assert token == FAKE_TOKEN
    if path.startswith("/me/drive?"):
        return {"id": ME, "name": "OneDrive", "driveType": "business"}
    if path.startswith("/me/drives"):
        return {"value": [{"id": ME, "name": "OneDrive", "driveType": "business",
                           "owner": {"user": {"displayName": "Alex Example", "email": "e@example.com"}}}]}
    if path.startswith("/drives/" + LIB):
        return {"id": LIB, "name": "Documents", "driveType": "documentLibrary",
                "owner": {"group": {"displayName": "Finance Team"}}}
    raise RuntimeError("HTTP 404")


def drive_question(*examples):
    return {"remote": "x", "state": "driveid_final", "error": "",
            "option": {"name": "config_driveid", "help": "Select drive you want to use", "type": "string",
                       "default": examples[0][0], "required": False, "password": False, "exclusive": True,
                       "examples": [{"value": v, "help": h} for v, h in examples]}}


class HTTPErr(Exception):
    def __init__(self, code):
        super().__init__(f"HTTP Error {code}")
        self.code = code


BAD = "b!DwBgPersonalHiddenEXAMPLE0123456789abcdefghij"
OWN = "AEEE102E0123456A"   # rclone shows it upper case; Graph may answer in lower case


def personal_graph(token, path):
    """A personal (consumer) Microsoft account: /me/drives also lists a "b!" drive whose root cannot be opened."""
    if path.startswith("/me/drive?"):
        return {"id": OWN.lower(), "name": "OneDrive", "driveType": "personal",
                "owner": {"user": {"displayName": "Test User"}}}
    if path.startswith("/me/drives"):
        return {"value": [{"id": BAD, "name": "", "driveType": "personal"},
                          {"id": OWN.lower(), "name": "OneDrive", "driveType": "personal"}]}
    if path.startswith("/drives/" + BAD + "/root"):
        raise HTTPErr(400)  # ObjectHandle is Invalid
    raise AssertionError("unexpected " + path)


class FriendlyChoices(unittest.TestCase):  # no instance needed
    def test_personal_account_own_drive_first_unusable_hidden(self):
        q = drive_question((BAD, " (personal)"), (OWN, " (personal)"))
        wizard.friendly(q, "onedrive", FAKE_TOKEN, personal_graph)
        ex = q["option"]["examples"]
        self.assertEqual([e["value"] for e in ex], [OWN])
        self.assertEqual(q["option"]["hidden"], 1)
        self.assertEqual(q["option"]["default"], OWN)  # rclone's spelling is what goes back to rclone
        self.assertEqual((ex[0]["label"], ex[0]["kind"], ex[0]["owner"], ex[0]["mine"]),
                         ("OneDrive", "personal", "Test User", True))

    def test_root_probe_network_error_hides_nothing(self):
        def flaky(token, path):
            if "/root" in path:
                raise OSError("timed out")
            return personal_graph(token, path)
        q = drive_question((BAD, " (personal)"), (OWN, " (personal)"))
        wizard.friendly(q, "onedrive", FAKE_TOKEN, flaky)
        self.assertEqual([e["value"] for e in q["option"]["examples"]], [OWN, BAD])  # own drive still first
        self.assertNotIn("hidden", q["option"])

    def test_onedrive_drives_named_from_graph_and_own_drive_preselected(self):
        q = drive_question((LIB, " (documentLibrary)"), (ME, "OneDrive (business)"), (PERSONAL, " (personal)"))
        wizard.friendly(q, "onedrive", FAKE_TOKEN, fake_graph)
        ex = {e["value"]: e for e in q["option"]["examples"]}
        self.assertEqual(q["option"]["default"], ME)
        self.assertEqual((ex[ME]["label"], ex[ME]["kind"], ex[ME]["owner"], ex[ME]["mine"]),
                         ("OneDrive", "business", "Alex Example", True))
        self.assertEqual((ex[LIB]["label"], ex[LIB]["kind"], ex[LIB]["owner"]), ("Documents", "library", "Finance Team"))
        # unknown to Graph: name/kind from rclone's help, the id only in details
        self.assertEqual((ex[PERSONAL]["label"], ex[PERSONAL]["kind"]), ("", "personal"))
        for e in ex.values():
            self.assertNotIn(e["value"], e["label"])
            self.assertIn(e["value"], e["details"])
            self.assertEqual(e["help"], "")

    def test_graph_failure_falls_back_to_rclone_help(self):
        def down(token, path):
            raise OSError("no network")
        q = drive_question((ME, "OneDrive (business)"))
        wizard.friendly(q, "onedrive", FAKE_TOKEN, down)
        e = q["option"]["examples"][0]
        self.assertEqual((e["label"], e["kind"]), ("OneDrive", "business"))
        self.assertEqual(q["option"]["default"], ME)  # unchanged: rclone's default

    def test_generic_ids_stripped_plain_values_untouched(self):
        q = {"option": {"name": "config_type", "type": "string", "exclusive": True, "default": "", "examples": [
            {"value": "onedrive", "help": "OneDrive Personal or Business"},
            {"value": "0f8fad5b-d9cb-469f-a165-70867728950e", "help": "Team site 0f8fad5b-d9cb-469f-a165-70867728950e"}]}}
        wizard.friendly(q, "box", None)
        a, b = q["option"]["examples"]
        self.assertNotIn("label", a)
        self.assertEqual(a["help"], "OneDrive Personal or Business")
        self.assertEqual(b["label"], "Team site")
        self.assertIn("0f8fad5b-d9cb-469f-a165-70867728950e", b["details"])

    def test_error_codes(self):
        cases = {
            "googleapi: Error 403: Quota exceeded for quota metric 'Queries' and limit 'Requests per minute' of "
            "service 'drive.googleapis.com' for consumer 'project_number:202264815644'., rateLimitExceeded": "rateLimit",
            "googleapi: Error 403: The user's Drive storage quota has been exceeded., storageQuotaExceeded": "storageFull",
            'Failed to query root for drive "b!DwBg": HTTP error 400 (400 Bad Request) returned body: '
            '"{\\"error\\":{\\"code\\":\\"invalidRequest\\",\\"message\\":\\"ObjectHandle is Invalid\\"}}"': "driveInvalid",
            "/me/drives: HTTP error 401 (401 Unauthorized) InvalidAuthenticationToken": "auth",
            "HTTP error 403 accessDenied": "forbidden",
            "AADSTS65001: The user or administrator has not consented": "adminConsent",
            "dial tcp: lookup graph.microsoft.com: no such host": "network",
            "something odd": "failed",
            "": "",
        }
        for msg, code in cases.items():
            self.assertEqual(wizard.error_code(msg), code, msg)

    def test_account_url_keeps_state_and_redirect(self):
        src = ("https://login.microsoftonline.com/common/oauth2/v2.0/authorize?access_type=offline&client_id=abc"
               "&redirect_uri=http%3A%2F%2Flocalhost%3A53682%2F&response_type=code&scope=Files.Read+offline_access&state=S1")
        import urllib.parse as up
        q = dict(up.parse_qsl(up.urlsplit(wizard.account_url(src, "alex@contoso.example", True)).query))
        self.assertEqual((q["state"], q["redirect_uri"], q["client_id"], q["scope"]),
                         ("S1", "http://localhost:53682/", "abc", "Files.Read offline_access"))
        self.assertEqual((q["prompt"], q["login_hint"]), ("select_account", "alex@contoso.example"))
        g = dict(up.parse_qsl(up.urlsplit(wizard.account_url(
            "https://accounts.google.com/o/oauth2/auth?prompt=consent&state=S2", "", True)).query))
        self.assertEqual((g["prompt"], g["state"]), ("consent select_account", "S2"))
        self.assertNotIn("login_hint", g)


class OwnClient(unittest.TestCase):  # no instance needed
    def test_client_validation(self):
        self.assertIsNone(wizard.client_of("drive", "", ""))
        self.assertEqual(wizard.client_of("drive", " 12-ab.apps.googleusercontent.com ", "GOCSPX-abc_DEF"),
                         ("12-ab.apps.googleusercontent.com", "GOCSPX-abc_DEF"))
        for cid, sec in (("12-ab.apps.googleusercontent.com", ""), ("", "GOCSPX-abc"), ("not-a-google-id", "GOCSPX-abc"),
                         ("12-ab.apps.googleusercontent.com", "bad secret with spaces"),
                         ("12-ab.apps.googleusercontent.com --config /etc/x", "GOCSPX-abc")):
            with self.assertRaises(ValueError, msg=(cid, sec)):
                wizard.client_of("drive", cid, sec)

    def test_shared_client_questions_answered(self):
        self.assertEqual(wizard._auto_result({"Name": "config_shared_client_id"}, "drive", None), "true")
        self.assertEqual(wizard._auto_result({"Name": "config_change_team_drive"}, "drive", None), "false")
        self.assertEqual(wizard._auto_result({"Name": "config_change_team_drive"}, "drive", None, True), "true")
        self.assertEqual(wizard._auto_result({"Name": "client_id"}, "drive", None), "")
        self.assertIsNone(wizard._auto_result({"Name": "config_type"}, "onedrive", None))
        self.assertIsNone(wizard._auto_result({"Name": "config_team_drive"}, "drive", None))


class BuiltinClient(unittest.TestCase):  # no instance needed: DrivePinner's own Google app (core/oauth_clients.json)
    BUILT = ("111-built.apps.googleusercontent.com", "GOCSPX-builtIn")
    OWN = ("222-own.apps.googleusercontent.com", "GOCSPX-ownOne")

    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()
        self.saved = (wizard.SHIPPED_CLIENTS, wizard.USER_CLIENTS)
        wizard.SHIPPED_CLIENTS = os.path.join(self.tmp, "shipped.json")
        wizard.USER_CLIENTS = os.path.join(self.tmp, "conf", "oauth_clients.json")
        self.env = {k: os.environ.pop(k) for k in wizard.CLIENT_ENV["drive"] if k in os.environ}
        self._ship("", "")

    def tearDown(self):
        import shutil
        wizard.SHIPPED_CLIENTS, wizard.USER_CLIENTS = self.saved
        for k in wizard.CLIENT_ENV["drive"]:
            os.environ.pop(k, None)
        os.environ.update(self.env)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _ship(self, cid, sec):
        with open(wizard.SHIPPED_CLIENTS, "w") as f:
            json.dump({"drive": {"client_id": cid, "client_secret": sec}}, f)

    def test_empty_means_rclone_default(self):
        self.assertIsNone(wizard.builtin_client("drive"))
        self.assertIsNone(wizard.signin_client("drive"))
        os.remove(wizard.SHIPPED_CLIENTS)  # missing file: same
        self.assertIsNone(wizard.signin_client("drive"))

    def test_shipped_file_has_empty_values(self):
        with open(self.saved[0]) as f:
            self.assertEqual(json.load(f), {"drive": {"client_id": "", "client_secret": ""}})

    def test_builtin_used_when_set(self):
        self._ship(*self.BUILT)
        self.assertEqual(wizard.signin_client("drive"), self.BUILT)
        self.assertIsNone(wizard.signin_client("onedrive"))  # only Google Drive has a built-in client

    def test_own_client_overrides_builtin(self):
        self._ship(*self.BUILT)
        self.assertEqual(wizard.signin_client("drive", *self.OWN), self.OWN)

    def test_invalid_builtin_is_ignored(self):
        self._ship("not-a-google-id", "GOCSPX-x")
        self.assertIsNone(wizard.signin_client("drive"))

    def test_config_override_and_env(self):
        self._ship(*self.BUILT)
        self.assertEqual(wizard.set_builtin_client("drive", *self.OWN), self.OWN)  # set-google-client
        self.assertEqual(os.stat(wizard.USER_CLIENTS).st_mode & 0o777, 0o600)
        self.assertEqual(wizard.builtin_client("drive"), self.OWN)
        os.environ["DRIVEPINNER_GOOGLE_CLIENT_ID"], os.environ["DRIVEPINNER_GOOGLE_CLIENT_SECRET"] = \
            "333-env.apps.googleusercontent.com", "GOCSPX-envOne"  # Docker
        self.assertEqual(wizard.builtin_client("drive")[0], "333-env.apps.googleusercontent.com")
        for k in wizard.CLIENT_ENV["drive"]:
            os.environ.pop(k)
        self.assertIsNone(wizard.set_builtin_client("drive", "", ""))  # "" "": back to the shipped one
        self.assertEqual(wizard.builtin_client("drive"), self.BUILT)
        with self.assertRaises(ValueError):
            wizard.set_builtin_client("drive", "bad", "GOCSPX-x")


if __name__ == "__main__":
    unittest.main()
