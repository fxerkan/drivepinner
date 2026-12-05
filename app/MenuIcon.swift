import Cocoa

// Menu bar icons. Normal states are template images (macOS draws them black or white to match the menu bar);
// problem states carry their own colour (red / orange) that reads on light and dark menu bars alike.
// Never combine isTemplate=false with contentTintColor: the tint is ignored and the symbol draws black.
enum MenuIcon {
    static let pt: CGFloat = 18

    /// cloud + map pin glyph derived from the DrivePinner logo, as a template image
    static func glyph() -> NSImage {
        let img = NSImage(size: NSSize(width: pt, height: pt))
        for scale in [1, 2, 3] {
            let px = Int(pt) * scale
            let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8,
                                       samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                       bytesPerRow: 0, bitsPerPixel: 0)!
            rep.size = img.size
            NSGraphicsContext.saveGraphicsState()
            let ctx = NSGraphicsContext(bitmapImageRep: rep)!
            NSGraphicsContext.current = ctx
            drawGlyph(ctx)
            NSGraphicsContext.restoreGraphicsState()
            img.addRepresentation(rep)
        }
        img.isTemplate = true
        img.accessibilityDescription = "DrivePinner"
        return img
    }

    // geometry of assets/logo.svg (512 viewBox, y down): cloud = three puffs + flat base, pin = teardrop + dot
    private static func drawGlyph(_ ctx: NSGraphicsContext) {
        let k: CGFloat = 17 / 361.5   // cloud spans x 74.5...436, y 115...352 in svg units
        func pt(_ x: CGFloat, _ y: CGFloat) -> NSPoint { NSPoint(x: 0.5 + (x - 74.5) * k, y: 3.45 + (352 - y) * k) }
        func circle(_ x: CGFloat, _ y: CGFloat, _ r: CGFloat) -> NSBezierPath {
            let c = pt(x, y); return NSBezierPath(ovalIn: NSRect(x: c.x - r * k, y: c.y - r * k, width: 2 * r * k, height: 2 * r * k))
        }
        NSColor.black.setFill()
        let cloud = circle(160.5, 266.5, 86)
        cloud.append(circle(269, 221, 106))
        cloud.append(circle(362, 278, 74))
        let bl = pt(160.5, 352), tr = pt(362, 221)
        cloud.append(NSBezierPath(rect: NSRect(x: bl.x, y: bl.y, width: tr.x - bl.x, height: tr.y - bl.y)))
        cloud.fill()
        // pin, cut out of the cloud with a transparent ring
        let c = pt(300, 211), r = 62 * k, tip = pt(300, 324)
        let a = acos(r / (c.y - tip.y)) * 180 / .pi   // tangent angle from the tip
        let pin = NSBezierPath()
        pin.move(to: tip)
        pin.appendArc(withCenter: c, radius: r, startAngle: -90 + a, endAngle: 270 - a, clockwise: false)
        pin.close()
        ctx.compositingOperation = .destinationOut
        pin.lineWidth = 1.5
        pin.lineJoinStyle = .round
        pin.stroke()
        pin.fill()
        ctx.compositingOperation = .sourceOver
        pin.fill()
        ctx.compositingOperation = .destinationOut
        circle(300, 211, 25).fill()
        ctx.compositingOperation = .sourceOver
    }

    /// state: ok | sync | offline | err | down
    static func image(for state: String, description: String) -> NSImage? {
        let base = NSImage.SymbolConfiguration(pointSize: 15, weight: .regular)
        switch state {
        case "ok":
            return glyph()
        case "sync":
            let i = NSImage(systemSymbolName: "arrow.triangle.2.circlepath.icloud", accessibilityDescription: description)?
                .withSymbolConfiguration(base)
            i?.isTemplate = true
            return i
        case "err":
            return colored("exclamationmark.icloud.fill", [.white, .systemRed], base, description)
        case "offline":
            return colored("icloud.slash", [.systemOrange], base, description)
        default:  // down: service not responding
            return colored("xmark.icloud", [.systemOrange], base, description)
        }
    }

    private static func colored(_ name: String, _ colors: [NSColor], _ base: NSImage.SymbolConfiguration,
                                _ description: String) -> NSImage? {
        let cfg = base.applying(.init(paletteColors: colors))  // palette: full opacity on every layer
        let i = NSImage(systemSymbolName: name, accessibilityDescription: description)?.withSymbolConfiguration(cfg)
        i?.isTemplate = false
        return i
    }
}
