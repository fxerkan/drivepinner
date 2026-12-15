import Cocoa
import FinderSync

// Finder context menu + "offline" badge for every DrivePinner drive mount (and ~/DrivePinner).
// The extension is sandboxed and cannot run DrivePinner itself: it drops a request file into
// ~/.config/drivepinner/queue (first line the operation, then one absolute path per line),
// which launchd hands to `DrivePinner queue` (core/cli.py).
@objc(FinderSync)
class FinderSync: FIFinderSync {
    struct Drive {
        let id, name, provider: String
        let mount: URL
        let resolved: String      // mount path with symlinks resolved
        let onlineOnly: Bool
    }

    // sandboxed: NSHomeDirectory() is the container, so ask the password database for the real home
    let home = URL(fileURLWithPath: String(cString: getpwuid(getuid())!.pointee.pw_dir))
    lazy var conf = home.appendingPathComponent(".config/drivepinner")
    lazy var drivesFile = conf.appendingPathComponent("drives.json")
    lazy var pinsFile = conf.appendingPathComponent("pins.txt")
    lazy var excludesFile = conf.appendingPathComponent("excludes.txt")
    lazy var settingsFile = conf.appendingPathComponent("settings.json")
    lazy var queueDir = conf.appendingPathComponent("queue")
    lazy var allDir = home.appendingPathComponent("DrivePinner")

    var pinCache: (mtime: [Date], pins: [String]) = ([], [])
    var driveCache: (mtime: Date, drives: [Drive]) = (.distantPast, [])
    var langCache: (mtime: Date, tr: Bool)? = nil
    var iconCache: [String: NSImage] = [:]
    var timer: Timer?

    static let providers: [String: (name: String, color: NSColor)] = [
        "drive": ("Google Drive", NSColor(red: 0.10, green: 0.45, blue: 0.91, alpha: 1)),
        "onedrive": ("OneDrive", NSColor(red: 0.01, green: 0.39, blue: 0.72, alpha: 1)),
        "dropbox": ("Dropbox", NSColor(red: 0.0, green: 0.38, blue: 1.0, alpha: 1)),
        "box": ("Box", NSColor(red: 0.0, green: 0.38, blue: 0.84, alpha: 1)),
        "s3": ("S3", NSColor(red: 0.89, green: 0.33, blue: 0.27, alpha: 1)),
        "pcloud": ("pCloud", NSColor(red: 0.09, green: 0.75, blue: 0.82, alpha: 1)),
        "iclouddrive": ("iCloud Drive", NSColor(red: 0.10, green: 0.51, blue: 0.98, alpha: 1)),
        "webdav": ("WebDAV", NSColor(red: 0.37, green: 0.39, blue: 0.41, alpha: 1)),
        "sftp": ("SFTP", NSColor(red: 0.37, green: 0.39, blue: 0.41, alpha: 1)),
        "crypt": ("Encrypted", NSColor(red: 0.48, green: 0.25, blue: 0.89, alpha: 1)),
    ]

    static let strings: [String: (en: String, tr: String)] = [
        "pin": ("Make available offline", "Offline kullanılabilir yap"),
        "unpin": ("Make online-only", "Yalnız çevrimiçi yap"),
        "open": ("Open in %@", "%@'da aç"),
        "link": ("Copy link", "Bağlantıyı kopyala"),
        "refresh": ("Refresh folder", "Klasörü yenile"),
        "badge": ("Available offline", "Offline kullanılabilir"),
    ]

    override init() {
        super.init()
        let c = FIFinderSyncController.default()
        c.setBadgeImage(BadgeArt.offlineBadge(), label: L("badge"), forBadgeIdentifier: "offline")
        registerProviderBadges()
        updateDirectories()
        // drives can be added/removed while Finder runs: follow drives.json
        timer = Timer.scheduledTimer(withTimeInterval: 10, repeats: true) { [weak self] _ in self?.updateDirectories() }
    }

    // ------------------------------------------------------------ i18n
    func isTurkish() -> Bool {
        let mtime = mtimeOf(settingsFile)
        if let c = langCache, c.mtime == mtime { return c.tr }
        let s = (try? Data(contentsOf: settingsFile)).flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
        let l = (s?["language"] as? String) ?? "auto"
        let tr = l == "auto" ? (Locale.preferredLanguages.first ?? "en").hasPrefix("tr") : l == "tr"
        langCache = (mtime, tr)
        return tr
    }

    func L(_ key: String, _ a: CVarArg...) -> String {
        guard let s = Self.strings[key] else { return key }
        let f = isTurkish() ? s.tr : s.en
        return a.isEmpty ? f : String(format: f, arguments: a)
    }

    // ------------------------------------------------------------ drives
    func mtimeOf(_ u: URL) -> Date {
        (try? FileManager.default.attributesOfItem(atPath: u.path)[.modificationDate] as? Date) ?? .distantPast
    }

    func expand(_ p: String) -> URL {
        let path = p == "~" ? home.path : p.hasPrefix("~/") ? home.path + p.dropFirst(1) : p
        return URL(fileURLWithPath: path).standardizedFileURL
    }

    func drives() -> [Drive] {
        let mtime = mtimeOf(drivesFile)
        if mtime != driveCache.mtime {
            let list = (try? Data(contentsOf: drivesFile))
                .flatMap { try? JSONSerialization.jsonObject(with: $0) as? [[String: Any]] } ?? []
            let ds: [Drive] = list.compactMap { d in
                guard let id = d["id"] as? String, let m = d["mount"] as? String, (d["enabled"] as? Bool) ?? true
                else { return nil }
                let mount = expand(m)
                let prov = (d["provider"] as? String) ?? ""
                return Drive(id: id, name: (d["name"] as? String) ?? id, provider: prov, mount: mount,
                             resolved: mount.resolvingSymlinksInPath().path, onlineOnly: (d["onlineOnly"] as? Bool) ?? false)
            }
            driveCache = (mtime, ds)
        }
        return driveCache.drives
    }

    func updateDirectories() {
        let urls = Set(drives().map { $0.mount } + [allDir])
        let c = FIFinderSyncController.default()
        if c.directoryURLs != urls {
            NSLog("drivepinner-ext: watching %@", urls.map { $0.path }.sorted().joined(separator: ", "))
            c.directoryURLs = urls
        }
    }

    /// URL -> (drive, path relative to its mount); longest mount prefix wins, symlinks (e.g. ~/DrivePinner/*) resolved
    func locate(_ url: URL) -> (Drive, String)? {
        let std = url.standardizedFileURL.path
        let candidates = [std, url.standardizedFileURL.resolvingSymlinksInPath().path]
        var best: (Drive, String, Int)? = nil
        for d in drives() {
            for m in Set([d.mount.path, d.resolved]) {
                for p in candidates {
                    let rel: String
                    if p == m { rel = "" } else if p.hasPrefix(m + "/") { rel = String(p.dropFirst(m.count + 1)) } else { continue }
                    if best == nil || m.count > best!.2 { best = (d, rel, m.count) }
                }
            }
        }
        return best.map { ($0.0, $0.1) }
    }

    // badge requests arrive once per visible item: re-read the lists only when they changed.
    // Online-only exceptions inside offline folders (excludes.txt) come back prefixed with "!".
    func pins() -> [String] {
        let mtime = [mtimeOf(pinsFile), mtimeOf(excludesFile)]
        if mtime != pinCache.mtime {
            func read(_ u: URL) -> [String] {
                ((try? String(contentsOf: u, encoding: .utf8)) ?? "")
                    .split(separator: "\n").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
            }
            pinCache = (mtime, read(pinsFile) + read(excludesFile).map { "!" + $0 })
        }
        return pinCache.pins
    }

    /// the deepest rule wins, like core/common.py offline(): inside a pin and not inside a deeper exception
    func isPinned(_ url: URL, _ pins: [String]) -> Bool {
        guard let (d, rel) = locate(url) else { return false }
        let prefix = d.id + ":"
        var best = (len: -1, pinned: false)
        for raw in pins {
            let ex = raw.hasPrefix("!"), p = ex ? String(raw.dropFirst()) : raw
            guard p.hasPrefix(prefix) else { continue }
            let pr = String(p.dropFirst(prefix.count)).trimmingCharacters(in: CharacterSet(charactersIn: "/"))
            guard pr.isEmpty || rel == pr || rel.hasPrefix(pr + "/") else { continue }
            if pr.count > best.len || (pr.count == best.len && !ex) { best = (pr.count, !ex) }
        }
        return best.pinned
    }

    // ------------------------------------------------------------ Finder hooks
    override func beginObservingDirectory(at url: URL) {
        NSLog("drivepinner-ext: observing %@", url.path)
    }

    // Badge precedence (Finder shows one badge per item):
    //   1. a drive's own folder (its mount point, or its entry in ~/DrivePinner) gets the provider badge,
    //      even when the whole drive is pinned: it answers "which drive is this" (FUSE-T mounts are NFS
    //      volumes and macOS has no custom volume icons for them); the items inside show the pin state
    //   2. any pinned item inside a drive gets the green "offline" badge
    //   3. everything else: no badge
    override func requestBadgeIdentifier(for url: URL) {
        if let (d, rel) = locate(url), rel.isEmpty {
            FIFinderSyncController.default().setBadgeIdentifier(Self.badgeId(d.provider), for: url)
            return
        }
        FIFinderSyncController.default().setBadgeIdentifier(isPinned(url, pins()) ? "offline" : "", for: url)
    }

    static func badgeId(_ provider: String) -> String {
        "pv-" + (BadgeArt.colors[provider] != nil ? provider : "cloud")
    }

    /// provider badges are drawn natively (app/BadgeArt.swift) so they stay legible at Finder's 12-16 px
    func registerProviderBadges() {
        for prov in BadgeArt.colors.keys.sorted() + ["cloud"] {
            FIFinderSyncController.default().setBadgeImage(BadgeArt.providerBadge(prov),
                label: Self.providers[prov]?.name ?? "DrivePinner", forBadgeIdentifier: "pv-" + prov)
        }
    }

    func targets() -> [URL] {
        let c = FIFinderSyncController.default()
        let sel = c.selectedItemURLs() ?? []
        if !sel.isEmpty { return sel }
        return c.targetedURL().map { [$0] } ?? []
    }

    override func menu(for menuKind: FIMenuKind) -> NSMenu? {
        guard menuKind == .contextualMenuForItems || menuKind == .contextualMenuForContainer else { return nil }
        let located = targets().compactMap { locate($0) }
        guard !located.isEmpty, located.count == targets().count else { return nil }
        let drv = located[0].0
        let sameDrive = located.allSatisfy { $0.0.id == drv.id }
        let pinnable = located.allSatisfy { !$0.0.onlineOnly }
        let p = pins(), allPinned = targets().allSatisfy { isPinned($0, p) }
        let icon = sameDrive ? menuIcon(drv.provider) : menuIcon("")
        let menu = NSMenu(title: "")
        func add(_ title: String, _ action: Selector) {
            menu.addItem(withTitle: title, action: action, keyEquivalent: "").image = icon
        }
        if pinnable {
            if allPinned { add(L("unpin"), #selector(unpin(_:))) } else { add(L("pin"), #selector(pin(_:))) }
        }
        if located.count == 1 {
            add(L("open", Self.providers[drv.provider]?.name ?? drv.name), #selector(openWeb(_:)))
            add(L("link"), #selector(copyLink(_:)))
        }
        add(L("refresh"), #selector(refresh(_:)))
        return menu
    }

    @objc func pin(_ sender: AnyObject?) { enqueue("pin", badge: "offline") }
    @objc func unpin(_ sender: AnyObject?) { enqueue("unpin", badge: "") }
    @objc func openWeb(_ sender: AnyObject?) { enqueue("open", badge: nil) }
    @objc func copyLink(_ sender: AnyObject?) { enqueue("link", badge: nil) }
    @objc func refresh(_ sender: AnyObject?) { enqueue("refresh", badge: nil) }

    func enqueue(_ cmd: String, badge: String?) {
        let urls = targets()
        guard !urls.isEmpty else { return }
        try? FileManager.default.createDirectory(at: queueDir, withIntermediateDirectories: true)
        let body = ([cmd] + urls.map { $0.standardizedFileURL.path }).joined(separator: "\n") + "\n"
        let tmp = queueDir.appendingPathComponent(".\(UUID().uuidString).tmp")
        do {
            try body.write(to: tmp, atomically: false, encoding: .utf8)
            try FileManager.default.moveItem(at: tmp, to: queueDir.appendingPathComponent("\(UUID().uuidString).req"))
        } catch {
            NSLog("drivepinner-ext: could not queue \(cmd): \(error)")
            return
        }
        if let b = badge { urls.forEach { FIFinderSyncController.default().setBadgeIdentifier(b, for: $0) } }
    }

    // ------------------------------------------------------------ images (baked bitmaps: Finder runs in another process)
    static func bitmap(_ img: NSImage) -> NSImage {
        guard let tiff = img.tiffRepresentation, let bmp = NSBitmapImageRep(data: tiff) else { return img }
        let out = NSImage(size: img.size); out.addRepresentation(bmp); out.isTemplate = false
        return out
    }

    /// 16 pt rounded square in the provider's colour with a white cloud + pin (DrivePinner colours when unknown)
    func menuIcon(_ provider: String) -> NSImage {
        if let i = iconCache[provider] { return i }
        let top = Self.providers[provider]?.color ?? NSColor(red: 0.23, green: 0.51, blue: 0.96, alpha: 1)
        let bottom = Self.providers[provider]?.color.shadow(withLevel: 0.15) ?? NSColor(red: 0.36, green: 0.24, blue: 0.96, alpha: 1)
        let sym = NSImage(systemSymbolName: "mappin.and.ellipse", accessibilityDescription: nil)?
            .withSymbolConfiguration(NSImage.SymbolConfiguration(pointSize: 10, weight: .semibold).applying(.init(paletteColors: [.white])))
        let img = Self.bitmap(NSImage(size: NSSize(width: 16, height: 16), flipped: false) { r in
            let shape = NSBezierPath(roundedRect: r.insetBy(dx: 0.5, dy: 0.5), xRadius: 4, yRadius: 4)
            NSGradient(colors: [top, bottom])?.draw(in: shape, angle: -90)
            if let s = sym {
                let sz = s.size
                s.draw(in: NSRect(x: (16 - sz.width) / 2, y: (16 - sz.height) / 2, width: sz.width, height: sz.height))
            }
            return true
        })
        iconCache[provider] = img
        return img
    }
}
