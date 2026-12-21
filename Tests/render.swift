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
