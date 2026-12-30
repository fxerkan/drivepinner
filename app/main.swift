import Cocoa
import UserNotifications

// DrivePinner.app main binary.
//  - no args (opened from Finder/Launchpad) or `menubar` (launchd): menu bar icon that shows the state of all
//    drives, posts DrivePinner notifications and opens the web UI on click.
//    If the menu bar instance already runs, a second launch just opens the web UI.
//  - run by launchd with a role: exec python on the core bundled in Contents/Resources/core, so macOS privacy
//    prompts and "Allow in the background" show "DrivePinner" instead of python3:
//      DrivePinner service   -> core/service.py   (rclone RC + mounts, offline fallback)
//      DrivePinner web       -> core/web.py       (web UI on 127.0.0.1:5590)
//      DrivePinner <args...> -> core/cli.py <args> (queue, daily, pin, ...)
let home = NSHomeDirectory()
let env = ProcessInfo.processInfo.environment
// same isolation knobs as core/common.py (tests run a separate instance)
let rootDir = env["DRIVEPINNER_ROOT"] ?? ""
let confDir = rootDir.isEmpty ? home + "/.config/drivepinner" : rootDir + "/config"
let logDir = rootDir.isEmpty ? home + "/Library/Logs/DrivePinner" : rootDir + "/logs"
let portBase = Int(env["DRIVEPINNER_PORT_BASE"] ?? "") ?? 0
let panelURL = URL(string: "http://127.0.0.1:\(portBase > 0 ? portBase + 90 : 5590)/")!
let bundleID = "com.fxerkan.drivepinner"
var args = Array(CommandLine.arguments.dropFirst())
// LaunchServices may pass a -psn_… argument when the app is opened from Finder
args.removeAll { $0.hasPrefix("-psn_") }

func openPanel(_ fragment: String = "") {
    NSWorkspace.shared.open(URL(string: panelURL.absoluteString + fragment)!)
}

func readJSON(_ path: String) -> Any? {
    FileManager.default.contents(atPath: path).flatMap { try? JSONSerialization.jsonObject(with: $0) }
}

func expandHome(_ p: String) -> String {
    p == "~" ? home : p.hasPrefix("~/") ? home + p.dropFirst(1) : p
}

// ---------------------------------------------------------------- i18n
let strings: [String: (en: String, tr: String)] = [
    "loading": ("Getting status…", "Durum alınıyor…"),
    "starting": ("Starting…", "Başlatılıyor…"),
    "noService": ("DrivePinner service is not responding", "DrivePinner servisi yanıt vermiyor"),
    "noDrives": ("No drives configured", "Tanımlı sürücü yok"),
    "rcDown": ("rclone is not responding", "rclone yanıt vermiyor"),
    "issues": ("%d issue(s) — click Issues for details", "%d sorun — ayrıntı için Sorunlar'a bakın"),
    "notMounted": ("Not connected: %@", "Bağlı değil: %@"),
    "offline": ("Offline: %@ — downloaded files available", "Çevrimdışı: %@ — indirilen dosyalar kullanılabilir"),
    "preparing": ("%d offline item(s) preparing", "%d offline öğe hazırlanıyor"),
    "uploading": ("%d file(s) uploading", "%d dosya yükleniyor"),
    "downloading": ("%d file(s) downloading", "%d dosya iniyor"),
    "notes": ("%@ · %d minor issue(s), handled automatically", "%@ · %d küçük sorun, otomatik ilgileniliyor"),
    "upToDate": ("Everything is up to date", "Her şey güncel"),
    "openApp": ("Open DrivePinner", "DrivePinner'ı aç"),
    "drives": ("Drive folders", "Sürücü klasörleri"),
    "allDrives": ("All drives", "Tüm sürücüler"),
    "issuesMenu": ("Issues", "Sorunlar"),
    "quit": ("Quit", "Çık"),
    "stopService": ("Stop service", "Servisi durdur"),
    "startService": ("Start service", "Servisi başlat"),
    "mode.online": ("online", "çevrimiçi"),
    "mode.offline": ("offline", "çevrimdışı"),
    "mode.error": ("error", "hata"),
    "mode.connecting": ("connecting", "bağlanıyor"),
    "mode.disabled": ("disabled", "kapalı"),
]

var langCache: (mtime: Date, tr: Bool)? = nil
func isTurkish() -> Bool {
    let path = confDir + "/settings.json"
    let mtime = (try? FileManager.default.attributesOfItem(atPath: path)[.modificationDate] as? Date) ?? .distantPast
    if let c = langCache, c.mtime == mtime { return c.tr }
    let l = ((readJSON(path) as? [String: Any])?["language"] as? String) ?? "auto"
    let tr = l == "auto" ? (Locale.preferredLanguages.first ?? "en").hasPrefix("tr") : l == "tr"
    langCache = (mtime, tr)
    return tr
}

func L(_ key: String, _ a: CVarArg...) -> String {
    guard let s = strings[key] else { return key }
    let f = isTurkish() ? s.tr : s.en
    return a.isEmpty ? f : String(format: f, arguments: a)
}

// ---------------------------------------------------------------- menu bar app
final class Bar: NSObject, NSApplicationDelegate, UNUserNotificationCenterDelegate {
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    let notifyFile = logDir + "/notify.jsonl"
    var notifyOffset: UInt64 = 0
    var summary = ""
    var lastState = ""
    var misses = 0  // status requests without an answer in a row

    func applicationDidFinishLaunching(_ n: Notification) {
        if let b = item.button {
            b.target = self
            b.action = #selector(clicked)
            b.sendAction(on: [.leftMouseUp, .rightMouseUp])
            b.contentTintColor = nil  // colour lives in the image (see MenuIcon)
        }
        setState("sync", L("loading"))
        let c = UNUserNotificationCenter.current()
        c.delegate = self
        c.requestAuthorization(options: [.alert, .sound, .badge]) { _, _ in }
        // only notifications written after start: older lines were already shown (or are stale)
        notifyOffset = (try? FileManager.default.attributesOfItem(atPath: notifyFile)[.size] as? UInt64) ?? 0
        Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in self?.tick() }
        tick()
    }

    // second launch from Finder/Dock while running
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        openPanel(); return false
    }

    @objc func clicked() {
        if NSApp.currentEvent?.type == .rightMouseUp { return showMenu() }
        openPanel()
    }

    // drives.json entries with their live mode from state.json
    func driveList() -> [(name: String, mount: String, mode: String)] {
        let ds = (readJSON(confDir + "/drives.json") as? [[String: Any]]) ?? []
        let st = (readJSON(confDir + "/state.json") as? [String: Any]) ?? [:]
        return ds.compactMap { d in
            guard let id = d["id"] as? String, let mount = d["mount"] as? String else { return nil }
            let enabled = (d["enabled"] as? Bool) ?? true
            let s = st[id] as? [String: Any]
            let mode = enabled ? ((s?["mode"] as? String) ?? "connecting") : "disabled"
            return ((d["name"] as? String) ?? id, expandHome((s?["mount"] as? String) ?? mount), mode)
        }
    }

    func showMenu() {
        let m = NSMenu()
        m.addItem(withTitle: summary, action: nil, keyEquivalent: "").isEnabled = false
        m.addItem(.separator())
        let add = { (menu: NSMenu, t: String, a: Selector) -> NSMenuItem in
            let i = menu.addItem(withTitle: t, action: a, keyEquivalent: ""); i.target = self; return i
        }
        _ = add(m, L("openApp"), #selector(menuPanel))
        let sub = NSMenu()
        for d in driveList() {
            add(sub, "\(d.name) — \(L("mode." + d.mode))", #selector(menuFolder(_:))).representedObject = d.mount
        }
        let all = home + "/DrivePinner"
        if FileManager.default.fileExists(atPath: all) {
            if !sub.items.isEmpty { sub.addItem(.separator()) }
            add(sub, L("allDrives"), #selector(menuFolder(_:))).representedObject = all
        }
        if sub.items.isEmpty { sub.addItem(withTitle: L("noDrives"), action: nil, keyEquivalent: "").isEnabled = false }
        m.addItem(withTitle: L("drives"), action: nil, keyEquivalent: "").submenu = sub
        _ = add(m, L("issuesMenu"), #selector(menuIssues))
        m.addItem(.separator())
        let stopped = ((try? String(contentsOfFile: confDir + "/service.state", encoding: .utf8)) ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines) == "stopped"
        _ = add(m, L(stopped ? "startService" : "stopService"), #selector(menuService(_:))).representedObject = stopped ? "start" : "stop"
        m.addItem(.separator())
        _ = add(m, L("quit"), #selector(menuQuit))
        item.menu = m
        item.button?.performClick(nil)
        item.menu = nil  // keep left click = open panel
    }
    @objc func menuPanel() { openPanel() }
    @objc func menuIssues() { openPanel("#issues") }
    @objc func menuFolder(_ s: NSMenuItem) {
        if let p = s.representedObject as? String { NSWorkspace.shared.open(URL(fileURLWithPath: p)) }
    }
    // the CLI (core/svccontrol.py) does the work, so the menu, `drivepinner stop|start` and the web UI agree
    @objc func menuService(_ s: NSMenuItem) {
        guard let cmd = s.representedObject as? String, let exe = Bundle.main.executablePath else { return }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: exe)
        p.arguments = [cmd]
        try? p.run()
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in self?.tick() }
    }
    @objc func menuQuit() { NSApp.terminate(nil) }

    func setState(_ s: String, _ tip: String) {
        summary = tip
        item.button?.toolTip = "DrivePinner — " + tip
        guard s != lastState, let b = item.button else { return }
        lastState = s
        b.image = MenuIcon.image(for: s, description: "DrivePinner: " + tip)
    }

    // status from the web UI server; per-drive mode from state.json; notifications from the shared jsonl file
    func tick() {
        readNotifications()
        var req = URLRequest(url: panelURL.appendingPathComponent("api/status"), timeoutInterval: 4)
        req.cachePolicy = .reloadIgnoringLocalCacheData
        URLSession.shared.dataTask(with: req) { [weak self] data, _, err in
            let j = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            DispatchQueue.main.async { self?.apply(j, err) }
        }.resume()
    }

    func count(_ v: Any?) -> Int { (v as? [Any])?.count ?? (v as? Int) ?? 0 }

    func apply(_ j: [String: Any]?, _ err: Error?) {
        guard let j = j, j["loading"] == nil else {
            // one slow answer is not an outage: keep the icon until the third miss (~10 s)
            misses += 1
            return misses < 3 ? () : setState("down", err == nil ? L("starting") : L("noService"))
        }
        misses = 0
        let drives = driveList().filter { $0.mode != "disabled" }
        // the server decides what needs the user ("alert"); the rest is retried or already resolved
        let all = (j["errors"] as? [[String: Any]]) ?? []
        let errors = all.filter { ($0["alert"] as? Bool) == true }
        let minor = all.filter { ($0["level"] as? String) == "warning" && ($0["alert"] as? Bool) != true
            && (($0["ignored"] as? String) ?? "").isEmpty }.count
        if (j["rcOk"] as? Bool) == false { return setState("down", L("rcDown")) }
        let failed = drives.filter { $0.mode == "error" }.map { $0.name }
        if !failed.isEmpty { return setState("err", L("notMounted", failed.joined(separator: ", "))) }
        if !errors.isEmpty { return setState("err", L("issues", errors.count)) }
        let offline = drives.filter { $0.mode == "offline" }.map { $0.name }
        if !offline.isEmpty { return setState("offline", L("offline", offline.joined(separator: ", "))) }
        let pins = (j["pins"] as? [[String: Any]]) ?? []
        let active = pins.filter { ($0["active"] as? Bool) == true }.count
        let queued = count(j["queuedPins"])
        let uploads = count(j["uploads"])
        let downloads = count(j["transferCount"])
        let connecting = drives.contains { $0.mode == "connecting" }
        if active + queued + uploads + downloads > 0 || connecting {
            var p: [String] = []
            if active + queued > 0 { p.append(L("preparing", active + queued)) }
            if uploads > 0 { p.append(L("uploading", uploads)) }
            if downloads > 0 { p.append(L("downloading", downloads)) }
            return setState("sync", p.isEmpty ? L("loading") : p.joined(separator: " · "))
        }
        if drives.isEmpty { return setState("ok", L("noDrives")) }
        setState("ok", minor > 0 ? L("notes", L("upToDate"), minor) : L("upToDate"))
    }

    func readNotifications() {
        guard let h = FileHandle(forReadingAtPath: notifyFile) else { return }
        defer { try? h.close() }
        let end = h.seekToEndOfFile()
        if end < notifyOffset { notifyOffset = 0 }  // file was rotated
        guard end > notifyOffset else { return }
        h.seek(toFileOffset: notifyOffset)
        let data = h.readData(ofLength: Int(end - notifyOffset))
        notifyOffset = end
        for line in String(decoding: data, as: UTF8.self).split(separator: "\n") {
            guard let o = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: String] else { continue }
            post(kind: o["kind"] ?? "info", title: o["title"] ?? "", body: o["body"] ?? "")
        }
    }

    func post(kind: String, title: String, body: String) {
        let c = UNMutableNotificationContent()
        let isErr = kind == "error"
        c.title = isErr ? "⚠️ " + title : title
        c.body = body
        c.threadIdentifier = isErr ? "errors" : "info"
        c.userInfo = ["fragment": isErr ? "#issues" : "#offline"]
        if isErr {
            c.sound = .default
            if let a = badgeAttachment() { c.attachments = [a] }
        }
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil))
    }

    // red warning image shown at the right of error notifications, so they stand out from "offline ready" ones
    func badgeAttachment() -> UNNotificationAttachment? {
        let cfg = NSImage.SymbolConfiguration(pointSize: 64, weight: .bold).applying(.init(paletteColors: [.white, .systemRed]))
        guard let sym = NSImage(systemSymbolName: "exclamationmark.triangle.fill", accessibilityDescription: nil)?
            .withSymbolConfiguration(cfg) else { return nil }
        let size = NSSize(width: 128, height: 128)
        let img = NSImage(size: size, flipped: false) { r in
            NSColor.systemRed.withAlphaComponent(0.15).setFill()
            NSBezierPath(roundedRect: r, xRadius: 24, yRadius: 24).fill()
            sym.draw(in: r.insetBy(dx: 20, dy: 22))
            return true
        }
        guard let tiff = img.tiffRepresentation, let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:])
        else { return nil }
        let url = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("drivepinner-err-\(UUID().uuidString).png")
        guard (try? png.write(to: url)) != nil else { return nil }
        return try? UNNotificationAttachment(identifier: "err", url: url)
    }

    func userNotificationCenter(_ c: UNUserNotificationCenter, willPresent n: UNNotification,
                                withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) {
        done([.banner, .list, .sound])
    }

    func userNotificationCenter(_ c: UNUserNotificationCenter, didReceive r: UNNotificationResponse,
                                withCompletionHandler done: @escaping () -> Void) {
        openPanel(r.notification.request.content.userInfo["fragment"] as? String ?? "")
        done()
    }
}

func runMenuBar(openNow: Bool) -> Never {
    let me = ProcessInfo.processInfo.processIdentifier
    let others = NSRunningApplication.runningApplications(withBundleIdentifier: bundleID)
        // the service/web/queue roles also run from this bundle (exec'd python): only another menu bar app counts
        .filter { $0.processIdentifier != me && $0.activationPolicy == .accessory }
    if !others.isEmpty {  // menu bar icon already running: this launch only opens the page
        openPanel(); exit(0)
    }
    if openNow { openPanel() }
    let app = NSApplication.shared
    let bar = Bar()
    app.delegate = bar
    app.setActivationPolicy(.accessory)
    app.run()
    exit(0)
}

guard let role = args.first else { runMenuBar(openNow: true) }
if role == "menubar" { runMenuBar(openNow: false) }

let core = (Bundle.main.resourcePath ?? "") + "/core"
let python = FileManager.default.isExecutableFile(atPath: "/opt/homebrew/bin/python3") ? "/opt/homebrew/bin/python3" : "/usr/bin/python3"
let argv: [String]
switch role {
case "service": argv = [python, core + "/service.py"] + args.dropFirst()
case "web":     argv = [python, core + "/web.py"] + args.dropFirst()
default:        argv = [python, core + "/cli.py"] + args
}
// the bundle is signed: python must not write __pycache__ into Contents/Resources/core
setenv("PYTHONDONTWRITEBYTECODE", "1", 1)
// exec (not spawn): python keeps this app as its responsible process for TCC
let cargs = argv.map { strdup($0) } + [nil]
execv(argv[0], cargs)
FileHandle.standardError.write("DrivePinner: exec \(argv[0]) failed: \(String(cString: strerror(errno)))\n".data(using: .utf8)!)
exit(1)
