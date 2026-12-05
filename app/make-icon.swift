// Renders DrivePinner's app icon from assets/logo.svg into an .iconset folder (then: iconutil -c icns).
// The logo's squircle is placed on Apple's icon grid (824/1024 with a soft shadow) so it matches other Dock icons.
// usage: swift make-icon.swift <logo.svg> <out.iconset>
import AppKit

let svg = CommandLine.arguments[1], out = CommandLine.arguments[2]
guard let logo = NSImage(contentsOfFile: svg) else { fatalError("cannot read \(svg)") }
try? FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)

func render(_ px: Int) -> Data {
    let s = CGFloat(px)
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8,
                               samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                               bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    NSGraphicsContext.current?.imageInterpolation = .high
    // svg viewBox 512, squircle spans 24...488 -> map it to 100...924 of 1024
    let scale = s * 824.0 / 1024.0 / 464.0          // px per svg unit
    let origin = s * 100.0 / 1024.0 - 24.0 * scale
    if px >= 64 {
        let sh = NSShadow()
        sh.shadowColor = NSColor.black.withAlphaComponent(0.3)
        sh.shadowBlurRadius = s * 0.02
        sh.shadowOffset = NSSize(width: 0, height: -s * 0.008)
        sh.set()
    }
    logo.draw(in: NSRect(x: origin, y: origin, width: 512 * scale, height: 512 * scale))
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}

for base in [16, 32, 128, 256, 512] {
    try! render(base).write(to: URL(fileURLWithPath: "\(out)/icon_\(base)x\(base).png"))
    try! render(base * 2).write(to: URL(fileURLWithPath: "\(out)/icon_\(base)x\(base)@2x.png"))
}
