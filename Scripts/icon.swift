import AppKit
let folder=URL(fileURLWithPath:CommandLine.arguments[1])
for points in [16,32,128,256,512] {
    for factor in [1,2] {
        let n=points*factor
        let image=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:n,pixelsHigh:n,bitsPerSample:8,samplesPerPixel:4,
           hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        let gc=NSGraphicsContext(bitmapImageRep:image)!
        NSGraphicsContext.current=gc
        let scale=Double(n)/1024
        gc.cgContext.scaleBy(x:scale,y:scale)
        let tile=NSBezierPath(roundedRect:NSRect(x:72,y:72,width:880,height:880),xRadius:206,yRadius:206)
        NSGradient(starting:NSColor(srgbRed:0.05,green:0.22,blue:0.30,alpha:1),
                   ending:NSColor(srgbRed:0.04,green:0.65,blue:0.62,alpha:1))!.draw(in:tile,angle:65)
        let path=NSBezierPath()
        path.move(to:NSPoint(x:186,y:526))
        path.curve(to:NSPoint(x:512,y:662),controlPoint1:NSPoint(x:365,y:597),controlPoint2:NSPoint(x:365,y:770))
        path.curve(to:NSPoint(x:838,y:526),controlPoint1:NSPoint(x:659,y:770),controlPoint2:NSPoint(x:659,y:597))
        path.curve(to:NSPoint(x:186,y:526),controlPoint1:NSPoint(x:690,y:203),controlPoint2:NSPoint(x:334,y:203))
        NSColor.white.setFill()
        path.fill()
        NSColor(srgbRed:0.02,green:0.35,blue:0.39,alpha:1).setFill()
        let line=NSBezierPath()
        line.move(to:NSPoint(x:282,y:527))
        line.curve(to:NSPoint(x:742,y:527),controlPoint1:NSPoint(x:446,y:575),controlPoint2:NSPoint(x:578,y:575))
        line.curve(to:NSPoint(x:282,y:527),controlPoint1:NSPoint(x:585,y:445),controlPoint2:NSPoint(x:439,y:445))
        line.fill()
        gc.flushGraphics()
        let name="icon_\(points)x\(points)"+(factor==1 ? "" : "@2x")+".png"
        try image.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(name))
    }
}
