// Draws the app icon: swift icon.swift <folder.iconset>
import Cocoa
let out = CommandLine.arguments[1]
try! FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)
for (points, scale) in [(16, 1), (16, 2), (32, 1), (32, 2), (128, 1), (128, 2), (256, 1), (256, 2), (512, 1), (512, 2)] {
    let px = points * scale
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let s = CGFloat(px) / 1024
    func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat) -> NSBezierPath {
        NSBezierPath(roundedRect: NSRect(x: x * s, y: y * s, width: w * s, height: h * s), xRadius: r * s, yRadius: r * s)
    }
    NSGradient(starting: NSColor(red: 0.16, green: 0.47, blue: 0.45, alpha: 1),
               ending: NSColor(red: 0.07, green: 0.27, blue: 0.30, alpha: 1))!.draw(in: box(100, 100, 824, 824, 185), angle: -90)
    NSColor.white.setFill()
    let play = NSBezierPath()
    play.move(to: NSPoint(x: 400 * s, y: 790 * s))
    play.line(to: NSPoint(x: 400 * s, y: 510 * s))
    play.line(to: NSPoint(x: 650 * s, y: 650 * s))
    play.close()
    play.lineJoinStyle = .round
    play.lineWidth = 36 * s
    NSColor.white.setStroke()
    play.fill(); play.stroke()
    box(260, 370, 504, 52, 26).fill()
    NSColor(white: 1, alpha: 0.65).setFill()
    box(260, 260, 340, 52, 26).fill()
    NSGraphicsContext.current!.flushGraphics()
    try! rep.representation(using: .png, properties: [:])!
        .write(to: URL(fileURLWithPath: "\(out)/icon_\(points)x\(points)\(scale == 2 ? "@2x" : "").png"))
}
