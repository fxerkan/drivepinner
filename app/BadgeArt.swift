import Cocoa

// Finder badge artwork, shared by the Finder Sync extension and tests/render_badges.swift.
//
// Finder draws badges very small (about 12-16 px in list view, larger in icon view), so every badge is
// a solid shape with a high-contrast white glyph and a thin white rim (readable on blue folder icons and
// on dark backgrounds), baked into bitmaps at 16/32/64/128 px: Finder runs in another process and picks
// the representation closest to the size it draws.
//
//   provider badge: rounded square in the provider's colour with a white provider glyph (drive folders)
//   offline badge:  green circle with a white tick (pinned items)
//
// The two shapes differ on purpose so "which drive" and "is it local" never look alike.
enum BadgeArt {
    static let pixelSizes: [Int] = [16, 32, 64, 128]

    static let colors: [String: NSColor] = [
        "drive": rgb(0x1A73E8),
        "onedrive": rgb(0x0364B8),
        "dropbox": rgb(0x0061FE),
        "box": rgb(0x0061D5),
        "s3": rgb(0xD13212),
        "pcloud": rgb(0x14A3B5),
        "iclouddrive": rgb(0x1A82FB),
        "webdav": rgb(0x5F6368),
        "sftp": rgb(0x2B2F36),
        "crypt": rgb(0x7B3FE4),
    ]
    static let fallbackColor = rgb(0x5F6B7A)
    static let offlineColor = rgb(0x1E9E4A)

    static func rgb(_ v: Int) -> NSColor {
        NSColor(srgbRed: CGFloat((v >> 16) & 0xff) / 255, green: CGFloat((v >> 8) & 0xff) / 255,
                blue: CGFloat(v & 0xff) / 255, alpha: 1)
    }

    /// multi-resolution image whose representations are drawn natively at each pixel size
    static func multiRes(_ draw: @escaping (NSRect, Int) -> Void) -> NSImage {
        let img = NSImage(size: NSSize(width: 16, height: 16))
        for px in pixelSizes {
            guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8,
                                             samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                             colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)
            else { continue }
            NSGraphicsContext.saveGraphicsState()
            if let ctx = NSGraphicsContext(bitmapImageRep: rep) {
                NSGraphicsContext.current = ctx
                ctx.imageInterpolation = .high
                ctx.shouldAntialias = true
                // rep.size still equals its pixel size here, so drawing happens in pixel units
                draw(NSRect(x: 0, y: 0, width: px, height: px), px)
                ctx.flushGraphics()
            }
            NSGraphicsContext.restoreGraphicsState()
            rep.size = NSSize(width: 16, height: 16)  // 16 pt: 1x, 2x, 4x, 8x
            img.addRepresentation(rep)
        }
        img.isTemplate = false
        return img
    }

    /// rim width in pixels: at least 1 px so the badge separates from any background
    static func rim(_ px: Int) -> CGFloat { max(1, CGFloat(px) / 16) }

    static func providerBadge(_ provider: String) -> NSImage {
        let color = colors[provider] ?? fallbackColor
        return multiRes { r, px in
            let w = rim(px)
            let outer = NSBezierPath(roundedRect: r, xRadius: r.width * 0.26, yRadius: r.height * 0.26)
            NSColor.white.setFill(); outer.fill()
            let inner = r.insetBy(dx: w, dy: w)
            NSBezierPath(roundedRect: inner, xRadius: inner.width * 0.22, yRadius: inner.height * 0.22).fill(color)
            // glyph area: generous at small sizes (Finder list view), a bit of air at large ones
            let inset = px <= 16 ? inner.width * 0.12 : inner.width * 0.17
            glyph(provider, in: inner.insetBy(dx: inset, dy: inset), px: px)
        }
    }

    static func offlineBadge() -> NSImage {
        multiRes { r, px in
            let w = rim(px)
            NSColor.white.setFill(); NSBezierPath(ovalIn: r).fill()
            NSBezierPath(ovalIn: r.insetBy(dx: w, dy: w)).fill(offlineColor)
            let s = r.width
            let tick = NSBezierPath()
            tick.move(to: NSPoint(x: s * 0.28, y: s * 0.51))
            tick.line(to: NSPoint(x: s * 0.44, y: s * 0.34))
            tick.line(to: NSPoint(x: s * 0.73, y: s * 0.66))
            tick.lineWidth = max(1.6, s * 0.13)
            tick.lineCapStyle = .round; tick.lineJoinStyle = .round
            NSColor.white.setStroke(); tick.stroke()
        }
    }

    // ------------------------------------------------------------ glyphs (white, drawn into `box`)
    static func glyph(_ provider: String, in box: NSRect, px: Int) {
        NSColor.white.setFill()
        switch provider {
        case "drive": path(driveTriangle(), in: box).fill()
        case "onedrive": path(oneDriveCloud(), in: box).fill()
        case "dropbox": path(dropboxBox(), in: box).fill()
        case "crypt": _ = symbol("lock.fill", in: box) || fillCloud(box)
        case "sftp": _ = symbol("terminal.fill", in: box) || fillCloud(box)
        case "webdav": _ = symbol("globe", in: box) || fillCloud(box)
        case "s3": _ = symbol("cylinder.fill", in: box) || fillCloud(box)
        case "box": _ = symbol("shippingbox.fill", in: box) || fillCloud(box)
        default: _ = fillCloud(box)  // pcloud, iclouddrive, rclone and any other remote: a plain cloud
        }
    }

    @discardableResult
    static func fillCloud(_ box: NSRect) -> Bool { path(genericCloud(), in: box).fill(); return true }

    /// SF Symbol drawn as a white silhouette (symbols render as templates otherwise)
    static func symbol(_ name: String, in box: NSRect) -> Bool {
        let cfg = NSImage.SymbolConfiguration(pointSize: box.height, weight: .bold)
            .applying(.init(paletteColors: [.white]))
        guard let s = NSImage(systemSymbolName: name, accessibilityDescription: nil)?.withSymbolConfiguration(cfg)
        else { return false }
        let k = min(box.width / s.size.width, box.height / s.size.height)
        let sz = NSSize(width: s.size.width * k, height: s.size.height * k)
        s.draw(in: NSRect(x: box.midX - sz.width / 2, y: box.midY - sz.height / 2, width: sz.width, height: sz.height))
        return true
    }

    /// glyph paths are written in a 24x24 box with y pointing down (like the SVGs in core/web/providers)
    static func path(_ p: NSBezierPath, in box: NSRect) -> NSBezierPath {
        let b = p.bounds
        let k = min(box.width / b.width, box.height / b.height)
        let t = NSAffineTransform()
        t.translateX(by: box.midX, yBy: box.midY)
        t.scaleX(by: k, yBy: -k)  // flip y
        t.translateX(by: -b.midX, yBy: -b.midY)
        let out = p.copy() as! NSBezierPath
        out.transform(using: t as AffineTransform)
        return out
    }

    static func poly(_ pts: [(CGFloat, CGFloat)], into p: NSBezierPath) {
        p.move(to: NSPoint(x: pts[0].0, y: pts[0].1))
        pts.dropFirst().forEach { p.line(to: NSPoint(x: $0.0, y: $0.1)) }
        p.close()
    }

    /// Google Drive: the triangle with its triangular hole (even-odd)
    static func driveTriangle() -> NSBezierPath {
        let p = NSBezierPath()
        poly([(7.7, 3), (16.3, 3), (23.5, 15.5), (19.7, 22), (4.3, 22), (0.5, 15.5)], into: p)
        poly([(12, 9.9), (15.2, 15.5), (8.8, 15.5)], into: p)
        p.windingRule = .evenOdd
        return p
    }

    /// Dropbox: the open box of four rhombi
    static func dropboxBox() -> NSBezierPath {
        let p = NSBezierPath()
        for (cx, cy) in [(6.0, 6.4), (18.0, 6.4), (6.0, 14.2), (18.0, 14.2)] as [(CGFloat, CGFloat)] {
            poly([(cx, cy - 3.9), (cx + 6, cy), (cx, cy + 3.9), (cx - 6, cy)], into: p)
        }
        poly([(12, 15.5), (18, 19.4), (12, 23.3), (6, 19.4)], into: p)
        return p
    }

    /// OneDrive: wide cloud with a big right lobe
    static func oneDriveCloud() -> NSBezierPath {
        let p = NSBezierPath()
        p.appendOval(in: NSRect(x: 7.5, y: 3.5, width: 11, height: 11))     // big lobe
        p.appendOval(in: NSRect(x: 1, y: 8.5, width: 8.5, height: 8.5))     // left lobe
        p.appendOval(in: NSRect(x: 15, y: 9, width: 8, height: 8))          // right end
        p.appendRoundedRect(NSRect(x: 4, y: 11.5, width: 15.5, height: 5.5), xRadius: 2.5, yRadius: 2.5)
        p.windingRule = .nonZero
        return p
    }

    /// generic cloud (pCloud, iCloud Drive, other remotes)
    static func genericCloud() -> NSBezierPath {
        let p = NSBezierPath()
        p.appendOval(in: NSRect(x: 6, y: 3, width: 11, height: 11))
        p.appendOval(in: NSRect(x: 1.5, y: 8, width: 8.5, height: 8.5))
        p.appendOval(in: NSRect(x: 13.5, y: 7, width: 9, height: 9))
        p.appendRoundedRect(NSRect(x: 5, y: 10.5, width: 14, height: 6), xRadius: 3, yRadius: 3)
        p.windingRule = .nonZero
        return p
    }
}

private extension NSBezierPath {
    func fill(_ c: NSColor) { c.setFill(); fill() }
}
