import AppKit

let folder = CommandLine.arguments[1]

func color(_ hex: Int) -> CGColor {
    CGColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: 1)
}

struct Drip { let x, halfWidth, tip: CGFloat }

let drips = [Drip(x: 262, halfWidth: 25, tip: 708), Drip(x: 764, halfWidth: 32, tip: 588)]

func blood() -> CGPath {
    let poolBottom: CGFloat = 900, neck: CGFloat = 836
    let p = CGMutablePath()
    p.move(to: CGPoint(x: 60, y: 960))
    p.addLine(to: CGPoint(x: 60, y: neck))
    var from = CGPoint(x: 60, y: neck)
    for d in drips {
        let left = d.x - d.halfWidth, right = d.x + d.halfWidth
        p.addCurve(to: CGPoint(x: left, y: neck), control1: CGPoint(x: from.x, y: poolBottom), control2: CGPoint(x: left, y: poolBottom))
        let bulb = d.halfWidth * 1.22, middle = d.tip + bulb, length = neck - middle
        p.addCurve(to: CGPoint(x: d.x - bulb, y: middle), control1: CGPoint(x: left, y: middle + length * 0.6), control2: CGPoint(x: d.x - bulb, y: middle + length * 0.3))
        p.addArc(center: CGPoint(x: d.x, y: middle), radius: bulb, startAngle: .pi, endAngle: 2 * .pi, clockwise: false)
        p.addCurve(to: CGPoint(x: right, y: neck), control1: CGPoint(x: d.x + bulb, y: middle + length * 0.3), control2: CGPoint(x: right, y: middle + length * 0.6))
        from = CGPoint(x: right, y: neck)
    }
    p.addCurve(to: CGPoint(x: 964, y: neck), control1: CGPoint(x: from.x, y: poolBottom), control2: CGPoint(x: 964, y: poolBottom))
    p.addLine(to: CGPoint(x: 964, y: 960))
    p.closeSubpath()
    return p
}

func draw(_ size: Int) -> Data {
    let c = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0,
                      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.scaleBy(x: CGFloat(size) / 1024, y: CGFloat(size) / 1024)
    func bar(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat, _ fill: CGColor) {
        c.addPath(CGPath(roundedRect: CGRect(x: x, y: y, width: w, height: h), cornerWidth: r, cornerHeight: r, transform: nil))
        c.setFillColor(fill)
        c.fillPath()
    }
    let body = CGPath(roundedRect: CGRect(x: 100, y: 100, width: 824, height: 824), cornerWidth: 186, cornerHeight: 186, transform: nil)
    c.saveGState()
    c.setShadow(offset: CGSize(width: 0, height: -10 * CGFloat(size) / 1024), blur: 24 * CGFloat(size) / 1024, color: CGColor(gray: 0, alpha: 0.35))
    c.addPath(body)
    c.setFillColor(color(0xF2B84B))
    c.fillPath()
    c.restoreGState()
    c.saveGState()
    c.addPath(body)
    c.clip()
    let shade = CGGradient(colorsSpace: nil, colors: [color(0xFFD27A), color(0xEBA62F)] as CFArray, locations: nil)!
    c.drawLinearGradient(shade, start: CGPoint(x: 512, y: 924), end: CGPoint(x: 512, y: 100), options: [])
    c.restoreGState()
    bar(338, 430, 126, 330, 34, color(0x1D1503))
    bar(560, 430, 126, 330, 34, color(0x1D1503))
    bar(216, 252, 592, 76, 38, color(0xBC7F1C))
    bar(216, 252, 350, 76, 38, color(0xB30D22))
    c.setFillColor(color(0xFFFFFF))
    c.fillEllipse(in: CGRect(x: 498, y: 222, width: 136, height: 136))
    c.saveGState()
    c.addPath(body)
    c.clip()
    c.saveGState()
    c.addPath(blood())
    c.clip()
    let red = CGGradient(colorsSpace: nil, colors: [color(0xDE1F35), color(0x9A0A1C)] as CFArray, locations: nil)!
    c.drawLinearGradient(red, start: CGPoint(x: 512, y: 924), end: CGPoint(x: 512, y: 470), options: [.drawsAfterEndLocation])
    c.restoreGState()
    for d in drips {
        let w = d.halfWidth * 0.42
        bar(d.x - d.halfWidth * 0.66, d.tip + d.halfWidth * 1.1, w, d.halfWidth * 1.7, w / 2, CGColor(gray: 1, alpha: 0.42))
    }
    c.restoreGState()
    return NSBitmapImageRep(cgImage: c.makeImage()!).representation(using: .png, properties: [:])!
}

for points in [16, 32, 128, 256, 512] {
    try draw(points).write(to: URL(fileURLWithPath: "\(folder)/icon_\(points)x\(points).png"))
    try draw(points * 2).write(to: URL(fileURLWithPath: "\(folder)/icon_\(points)x\(points)@2x.png"))
}
