import Cocoa

// Renders the Finder badges (app/BadgeArt.swift) at 16 and 64 px on light and dark backgrounds,
// next to a folder icon, so their legibility can be checked without installing the extension.
//   swiftc -parse-as-library app/BadgeArt.swift tests/render_badges.swift -o /tmp/render_badges && /tmp/render_badges <outdir>
let names = ["drive", "onedrive", "dropbox", "box", "s3", "pcloud", "iclouddrive", "webdav", "sftp", "crypt", "rclone"]
let badges: [(String, NSImage)] = names.map { ($0, BadgeArt.providerBadge($0)) } + [("offline", BadgeArt.offlineBadge())]
let folder = NSWorkspace.shared.icon(for: .folder)

func sheet(badgePx: Int, dark: Bool) -> NSBitmapImageRep {
    let cell = max(48, badgePx * 3), pad = 8
    let w = badges.count * cell + pad * 2, h = cell + pad * 2
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    rep.size = NSSize(width: w, height: h)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    (dark ? NSColor(white: 0.12, alpha: 1) : NSColor.white).setFill()
    NSRect(x: 0, y: 0, width: w, height: h).fill()
    for (i, (_, img)) in badges.enumerated() {
        let x = pad + i * cell
        // folder icon at the size Finder uses for a badge of this size, badge at its bottom-left corner
        let f = CGFloat(badgePx) * 2
        let fr = NSRect(x: CGFloat(x) + (CGFloat(cell) - f) / 2, y: CGFloat(pad) + (CGFloat(cell) - f) / 2, width: f, height: f)
        folder.draw(in: fr)
        img.draw(in: NSRect(x: fr.minX, y: fr.minY, width: CGFloat(badgePx), height: CGFloat(badgePx)))
    }
    NSGraphicsContext.restoreGraphicsState()
    return rep
}

@main struct RenderBadges { static func main() {
let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "/tmp"
for px in [16, 64] {
    for dark in [false, true] {
        let path = "\(out)/badges-\(px)-\(dark ? "dark" : "light").png"
        try! sheet(badgePx: px, dark: dark).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path))
        print(path)
    }
}
// the representations themselves, one PNG strip per pixel size (exactly what Finder receives)
for px in BadgeArt.pixelSizes {
    let w = badges.count * (px + 4)
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    for (i, (_, img)) in badges.enumerated() {
        let r = img.representations.first { $0.pixelsWide == px }!
        r.draw(in: NSRect(x: i * (px + 4), y: 0, width: px, height: px))
    }
    NSGraphicsContext.restoreGraphicsState()
    let path = "\(out)/badges-reps-\(px).png"
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path))
    print(path, "reps:", badges[0].1.representations.map { $0.pixelsWide })
}
} }
