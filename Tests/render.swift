import SwiftUI
import Cocoa

@MainActor func renderTests() throws {
    _=NSApplication.shared
    NSApp.setActivationPolicy(.prohibited)
    let controller=Controller()
    for phase in [Phase.setup,.ready,.recording] {
        controller.phase=phase
        controller.message=phase == .ready ? "Ready. Try a short, clearly mouthed phrase." :
           phase == .recording ? "Reading lips" : ""
        let root=WindowContent(c:controller).background(Color(nsColor:.windowBackgroundColor))
        let view=NSHostingView(rootView:root)
        let size=view.fittingSize
        precondition(size.width>400 && size.height>200)
        view.setFrameSize(size)
        view.layoutSubtreeIfNeeded()
        let image=view.bitmapImageRepForCachingDisplay(in:view.bounds)!
        view.cacheDisplay(in:view.bounds,to:image)
        try image.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:".build/\(phase).png"))
        print(phase,size)
    }
}

import AVFoundation

@MainActor func waitFor(_ description:String, _ check:()->Bool) throws {
    let end=Date().addingTimeInterval(15)
    while !check() && Date()<end {
        RunLoop.main.run(until:Date().addingTimeInterval(0.02))
    }
    guard check() else { throw Failure("Timed out waiting for "+description) }
}

@MainActor func integrationTests(_ args:[String]) throws {
    let model=try Reader(URL(fileURLWithPath:args[1]))
    let app=Controller()
    let clip=NSPasteboard.withUniqueName()
    defer {clip.releaseGlobally()}
    func board(_ mode:DeliveryMode)->Delivery {
        Delivery(mode:mode,clipboard:clip) {_ in false}
    }
    let samples=AVURLAsset(url:URL(fileURLWithPath:args[2]))
    guard let track=samples.tracks(withMediaType:.video).first else {throw Failure("Missing sample video")}
    func run(_ camera:Camera, format:OSType) throws {
        let stream=try AVAssetReader(asset:samples)
        let out=AVAssetReaderTrackOutput(track:track,outputSettings:[
            kCVPixelBufferPixelFormatTypeKey as String:format])
        stream.add(out)
        guard stream.startReading() else {throw Failure("Could not read sample")}
        var count=0
        while let buffer=out.copyNextSampleBuffer(),let image=CMSampleBufferGetImageBuffer(buffer) {
            camera.simulate(image,at:CMSampleBufferGetPresentationTimeStamp(buffer).seconds)
            RunLoop.main.run(until:Date().addingTimeInterval(0.002))
            count+=1
        }
        try waitFor("live draft"){app.phase == .recording && !app.preview.isEmpty && app.thumbnail != nil}
        print("Live draft and crop from \(count) frames, pixel format \(format).")
    }

    let editor=NSTextView(frame:NSRect(x:0,y:0,width:400,height:60))
    editor.string="Draft "
    editor.setSelectedRange(NSRange(location:6,length:0))
    let safe=Delivery(mode:.insert,clipboard:clip) { text in
        editor.insertText(text,replacementRange:editor.selectedRange())
        return true
    }
    clip.setString("protected",forType:.string)
    let before=clip.changeCount
    let camera=app.simulate(model,delivery:safe)
    try run(camera,format:kCVPixelFormatType_420YpCbCr8BiPlanarFullRange)
    app.toggle(fromKey:true)
    try waitFor("direct insertion"){!app.busy}
    precondition(!app.text.isEmpty && editor.string=="Draft "+app.text)
    precondition(clip.changeCount==before)
    print("Test editor:",editor.string)
    let first=app.text
    let fallback=app.simulate(model,delivery:board(.insert))
    try run(fallback,format:kCVPixelFormatType_32BGRA)
    app.toggle(fromKey:true)
    try waitFor("fallback"){!app.busy}
    precondition(!app.text.isEmpty && clip.string(forType:.string)==app.text)
    let preserve=board(.copy)
    clip.clearContents()
    clip.setString("newer clipboard",forType:.string)
    precondition(preserve.deliver(first,secure:false) == .clipboardChanged)
    precondition(safe.deliver(first,secure:true) == .secure)
    precondition(board(.review).deliver(first,secure:false) == .review)
    precondition(!Selection(position:1,length:3,characters:20).canInsert)
    precondition(Selection(position:1,length:0,characters:20) != Selection(position:3,length:0,characters:20))
    let third=app.simulate(model,delivery:board(.copy))
    try run(third,format:kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange)
    app.toggle(fromKey:true)
    app.cancel()
    RunLoop.main.run(until:Date().addingTimeInterval(1))
    precondition(!app.busy && app.message.hasPrefix("Cancelled") && app.thumbnail==nil)
    precondition(clip.string(forType:.string)=="newer clipboard")
    print("Review, secure input, cancellation, clipboard change and fallback passed.")
}
