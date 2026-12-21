import AppKit
import SwiftUI
import AVFoundation
import Carbon

enum Phase:Equatable {
    case setup, loading, ready, starting, recording, finishing
}

@MainActor final class Controller:ObservableObject {
    @Published var phase:Phase = .setup
    @Published var message=""
    @Published var text=""
    @Published var preview=""
    @Published var progress:Double=0
    @Published var elapsed:Double=0
    @Published var thumbnail:CGImage?
    @Published var hotKeyAvailable=true
    @Published var shortcut=Shortcut(rawValue: UserDefaults.standard.string(forKey:"shortcut") ?? "") ?? .standard {
        didSet {
            UserDefaults.standard.set(shortcut.rawValue,forKey:"shortcut")
            registerShortcut()
        }
    }
    @Published var mode=DeliveryMode.preferred {
        didSet {UserDefaults.standard.set(mode.rawValue,forKey:"delivery")}
    }
    @Published var cameraID=UserDefaults.standard.string(forKey:"videoDevice") ?? "" {
        didSet {UserDefaults.standard.set(cameraID,forKey:"videoDevice")}
    }
    @Published var devices:[AVCaptureDevice]=[]
    @Published var denied=false
    private var delivery:Delivery?
    var registerShortcut:()->Void={}
    func refreshDevices() {
        let permission=AVCaptureDevice.authorizationStatus(for:.video)
        denied = permission == .denied || permission == .restricted
        guard permission == .authorized else {return}
        devices=AVCaptureDevice.DiscoverySession(deviceTypes:[.builtInWideAngleCamera,.external,.continuityCamera],
            mediaType:.video,position:.unspecified).devices
    }
    func showReview() {hud(false);show()}
    @Published var trusted=AXIsProcessTrusted()
    @Published var downloading=false
    @Published var repairing=false
    private let inference=DispatchQueue(label:"MouthKey.model",qos:.userInitiated)
    private var reader:Reader?
    private var capture:Camera?
    private var invokedByKey=false
    private var generation=0
    private var installTask:Task<Void,Never>?
    var show:()->Void={}
    var hud: (Bool)->Void={_ in}
    var recordingChanged:(Bool)->Void={_ in}
    var busy:Bool { [.recording,.starting,.finishing].contains(phase) }
    func load(download:Bool) {
        if phase != .setup {return}
        phase = .loading
        progress=0
        downloading=download
        message=download ? "Downloading the visual model…" : "Checking the visual model…"
        installTask=Task { [weak self] in
            do {
                if download {
                    try await ModelFiles.install { [weak self] v in
                        DispatchQueue.main.async { [weak self] in self?.progress=v }
                    }
                }
                try Task.checkCancellation()
                let model=try await Task.detached {try Reader()}.value
                try Task.checkCancellation()
                DispatchQueue.main.async { [weak self] in
                    self?.refreshDevices()
                    self?.reader=model
                    self?.phase = .ready
                    self?.message="Ready. Try a short, clearly mouthed phrase."
                }
            } catch {
                let description=Task.isCancelled ? "Download cancelled." : error.localizedDescription
                DispatchQueue.main.async { [weak self] in
                    self?.message=description
                    self?.repairing=ModelFiles.installed
                    self?.phase = .setup
                }
            }
        }
    }
    func cancelDownload() {installTask?.cancel()}
    func toggle(fromKey:Bool=false) {
        switch phase {
        case .setup, .loading: show()
        case .finishing: break
        case .starting: cancel()
        case .recording:
            phase = .finishing
            message="Finishing…"
            capture?.finish()
        case .ready:
            if fromKey && IsSecureEventInputEnabled() {
                message="Leave the secure field before dictating."
                showReview()
                return
            }
            generation+=1
            elapsed=0
            let token=generation
            invokedByKey=fromKey
            trusted=AXIsProcessTrusted()
            delivery=Delivery.begin(fromKey ? mode : .review)
            phase = .starting
            preview=""
            message="Starting camera…"
            recordingChanged(true)
            hud(fromKey)
            AVCaptureDevice.requestAccess(for:.video) { [weak self] allowed in
                DispatchQueue.main.async { [weak self] in
                    guard let self,token==self.generation else {return}
                    self.refreshDevices()
                    guard allowed else {
                        self.end("Allow Camera access for MouthKey in System Settings, then try again.",failed:true)
                        return
                    }
                    self.startCamera(token)
                }
            }
        }
    }
    #if UI_TEST
    private var testMode=false
    func simulate(_ engine:Reader, delivery testDelivery:Delivery) -> Camera {
        testMode=true
        generation+=1
        reader=engine
        invokedByKey=true
        delivery=testDelivery
        phase = .starting
        startCamera(generation)
        return capture!
    }
    #endif
    func cancel() {
        guard busy else {return}
        capture?.finish(cancel:true)
        end("Cancelled. No text sent.")
    }
    private func startCamera(_ token:Int) {
        let camera=Camera(deviceID:cameraID)
        capture=camera
        camera.thumb={ [weak self] image in
            guard let self,token==self.generation else {return}
            self.thumbnail=image
        }
        camera.status={ [weak self] n,note in
            guard let self,self.generation==token,self.phase != .finishing else {return}
            self.elapsed=Double(n)/25
            self.message=note
            if n>0 {self.phase = .recording}
        }
        camera.draft={ [weak self] frames in
            guard let self,let model=self.reader,self.generation==token else {return}
            self.inference.async { [weak self] in
                let s=try? model.predict(frames)
                DispatchQueue.main.async { [weak self] in
                    guard self?.generation==token else {return}
                    self?.capture?.draftDone()
                    if let self,self.generation==token,self.phase == .recording,
                       let s,!s.isEmpty {self.preview=s}
                }
            }
        }
        camera.finished={ [weak self] result in
            guard let self,self.generation==token,let model=self.reader else {return}
            self.phase = .finishing
            self.message="Finishing…"
            self.inference.async { [weak self] in
                let output=Result { try model.predict(result.get()) }
                DispatchQueue.main.async { [weak self] in
                    guard let self,self.generation==token else {return}
                    switch output {
                    case .success(let s):
                        if s.isEmpty {self.end("No words detected. Try a longer phrase.",failed:true);return}
                        self.text=s
                        let action=self.delivery?.deliver(s,secure:IsSecureEventInputEnabled()) ?? .review
                        self.end(action.message)
                        if self.invokedByKey && action != .copied && action != .inserted {
                            self.showReview()
                        }
                    case .failure(let error): self.end(error.localizedDescription,failed:true)
                    }
                }
            }
        }
        #if UI_TEST
        if testMode {return}
        #endif
        camera.start()
    }
    private func end(_ note:String,failed:Bool=false) {
        generation+=1
        let token=generation
        capture=nil
        thumbnail=nil
        delivery=nil
        message=note
        phase = .ready
        recordingChanged(false)
        if invokedByKey {
            preview=failed || note.hasPrefix("Cancelled") ? "" : text
            DispatchQueue.main.asyncAfter(deadline:.now()+3.5) { [weak self] in
                guard let self,self.generation==token else {return}
                self.hud(false)
                self.preview=""
            }
            if failed {showReview()}
        } else { hud(false) }
    }
    @discardableResult func copy() -> Bool {
        guard !text.isEmpty else {return false}
        NSPasteboard.general.clearContents()
        let ok=NSPasteboard.general.setString(text,forType:.string)
        message=ok ? "Copied to clipboard." : "Copy failed."
        return ok
    }
    func settings(_ pane:String) {
        if let url=URL(string:"x-apple.systempreferences:com.apple.preference.security?Privacy_"+pane) {
            NSWorkspace.shared.open(url)
        }
    }
}

struct Brand:View {
    var body:some View {
        HStack(spacing:11) {
            Image(systemName:"mouth.fill").font(.system(size:23))
                .foregroundStyle(.white).frame(width:44,height:44)
                .background(LinearGradient(colors:[Color.teal,Color(red:0.02,green:0.39,blue:0.43)],
                    startPoint:.topLeading,endPoint:.bottomTrailing),in:RoundedRectangle(cornerRadius:13))
            VStack(alignment:.leading,spacing:2) {
                Text("MouthKey").font(.system(size:21,weight:.semibold,design:.rounded))
                Text("English  ·  Camera only  ·  On device").foregroundStyle(.secondary).font(.system(size:12))
            }
            Spacer()
        }
    }
}

struct WindowContent:View {
    @ObservedObject var c:Controller
    var instructions:String {
        switch c.mode {
        case .review:return "After each shortcut take, review and edit the text here. Your clipboard stays untouched."
        case .copy:return "Press the shortcut to start, then again to copy. Use ⌘V in any field that accepts paste."
        case .insert:return "Insert at your original cursor in supported fields. If the target changes or insertion fails, use ⌘V after copying."
        }
    }
    var body:some View {
        VStack(alignment:.leading,spacing:18) {
            Brand()
            if c.phase == .setup || c.phase == .loading {
                VStack(alignment:.leading,spacing:12) {
                    Text("Type without speaking aloud").font(.title3.weight(.semibold))
                    Text("Face the camera and mouth a short phrase. Read the draft as it changes, then copy the result or insert it at your cursor.")
                    Text("Camera frames stay in memory during a take. MouthKey never asks for your microphone. Check the words before sending anything.")
                        .foregroundStyle(.secondary)
                    Divider()
                    Text("The 203 MB English model comes from Hugging Face. Its terms limit use to noncommercial research.")
                    Link("Read the model terms",destination:ModelFiles.card)
                    if c.phase == .loading {
                        if c.downloading {
                            ProgressView(value:c.progress)
                            HStack {
                                Text(c.message).foregroundStyle(.secondary)
                                Spacer()
                                Button("Cancel"){c.cancelDownload()}
                            }
                        } else { HStack {ProgressView().controlSize(.small);Text(c.message)} }
                    } else {
                        if !c.message.isEmpty {Text(c.message).foregroundStyle(.red).textSelection(.enabled)}
                        Button(c.repairing ? "Repair model download" : "Accept terms and download model"){c.load(download:true)}
                            .controlSize(.large).buttonStyle(.borderedProminent)
                    }
                }.frame(maxWidth:.infinity,alignment:.leading)
            } else {
                HStack {
                    Label(c.busy ? c.message : "Shortcut",systemImage:c.busy ? "video.fill" : "keyboard")
                        .foregroundStyle(c.busy ? Color.teal:Color.secondary)
                    Spacer()
                    if c.busy {
                        Text(String(format:"%.1f / 18 s",c.elapsed)).monospacedDigit()
                    } else if c.hotKeyAvailable {
                        Text(c.shortcut.rawValue).accessibilityLabel(c.shortcut.voiceLabel).font(.system(size:14,weight:.medium,design:.rounded))
                            .padding(.horizontal,9).padding(.vertical,4).background(.quaternary,in:RoundedRectangle(cornerRadius:6))
                    } else {Text("Shortcut in use. Use the button.").foregroundStyle(.orange)}
                }
                ZStack(alignment:.topLeading) {
                    RoundedRectangle(cornerRadius:12).fill(Color(nsColor:.textBackgroundColor))
                    if c.busy {
                        VStack(alignment:.leading,spacing:10) {
                            HStack(spacing:12) {
                                if let image=c.thumbnail {
                                    Image(decorative:image,scale:1).resizable().scaledToFill()
                                        .frame(width:72,height:42).clipShape(RoundedRectangle(cornerRadius:8))
                                }
                                VStack(alignment:.leading,spacing:5) {
                                    Text(c.phase == .starting ? "Wait for the camera" :
                                        (c.phase == .recording ? "Mouth a phrase now" : "Reading the full take"))
                                        .font(.system(size:13,weight:.medium))
                                    ProgressView(value:c.elapsed,total:18).tint(.teal)
                                }
                            }
                            Text(c.preview.isEmpty ? "Draft text appears here." : c.preview)
                                .lineLimit(3).truncationMode(.head).foregroundStyle(c.preview.isEmpty ? .secondary : .primary)
                        }.padding(13)
                    } else {
                        if c.text.isEmpty {Text("Your editable transcript will appear here.").foregroundStyle(.secondary).padding(13)}
                        TextEditor(text:$c.text).scrollContentBackground(.hidden).padding(.horizontal,8).padding(.vertical,12)
                    }
                }.frame(height:133).font(.system(size:16)).clipShape(RoundedRectangle(cornerRadius:12))
                HStack {
                    Button {c.toggle()} label: {
                        Label(c.phase == .starting ? "Cancel start" : (c.busy ? "Finish" : "Start reading"),
                              systemImage:c.busy ? "stop.fill" : "video.fill")
                    }.buttonStyle(.borderedProminent).controlSize(.large).disabled(c.phase == .finishing)
                    if c.busy && c.phase != .starting {Button("Cancel"){c.cancel()}}
                    Spacer()
                    if !c.busy {
                        Button("Clear"){c.text="";c.message="Ready."}.disabled(c.text.isEmpty)
                        Button("Copy"){c.copy()}.disabled(c.text.isEmpty)
                    }
                }
                if !c.busy {Text(c.message).foregroundStyle(.secondary).font(.callout).textSelection(.enabled)}
                Divider()
                VStack(alignment:.leading,spacing:7) {
                    Picker("Shortcut action",selection:$c.mode) {
                        ForEach(DeliveryMode.allCases,id:\.self) { Text($0.rawValue).tag($0) }
                    }.pickerStyle(.segmented).disabled(c.busy)
                    Text(instructions).font(.callout).foregroundStyle(.secondary)
                        .fixedSize(horizontal:false,vertical:true)
                    if c.mode == .insert && !c.trusted {
                        Button("Allow Accessibility…") {
                            let key=kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
                            c.trusted=AXIsProcessTrustedWithOptions([key:true] as CFDictionary)
                            if !c.trusted {c.settings("Accessibility")}
                        }
                    }
                    if c.denied {
                        Button("Open Camera settings"){c.settings("Camera")}
                    }
                    HStack {
                        Picker("Keys",selection:$c.shortcut) {
                            ForEach(Shortcut.allCases,id:\.self) { Text($0.rawValue).tag($0) }
                        }
                        if !c.hotKeyAvailable {Button("Retry"){c.registerShortcut()}}
                        Picker("Camera",selection:$c.cameraID) {
                            Text("System default").tag("")
                            if !c.cameraID.isEmpty && !c.devices.contains(where:{$0.uniqueID==c.cameraID}) {
                                Text("Unavailable").tag(c.cameraID)
                            }
                            ForEach(c.devices,id:\.uniqueID) { Text($0.localizedName).tag($0.uniqueID) }
                        }
                    }.controlSize(.small).disabled(c.busy)
                    if !c.busy {
                        Text("18 seconds per take. Press Escape to cancel. Check the words before sending.")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
            Divider()
            HStack {
                Link("Guide and limitations",destination:URL(string:"https://github.com/saphid/mouthkey")!)
                Spacer()
                Button("Quit"){NSApp.terminate(nil)}.buttonStyle(.plain).foregroundStyle(.secondary)
            }.font(.callout)
        }.padding(24).frame(width:460).fixedSize(horizontal:false,vertical:true)
        .onReceive(NotificationCenter.default.publisher(for:AVCaptureDevice.wasConnectedNotification)) { _ in
            c.refreshDevices()
        }
        .onReceive(NotificationCenter.default.publisher(for:AVCaptureDevice.wasDisconnectedNotification)) { _ in
            c.refreshDevices()
        }
        .onReceive(NotificationCenter.default.publisher(for:NSApplication.didBecomeActiveNotification)) { _ in
            c.trusted=AXIsProcessTrusted()
            c.refreshDevices()
        }
    }
}

struct HUD:View {
    @ObservedObject var c:Controller
    var body:some View {
        VStack(alignment:.leading,spacing:8) {
            HStack {
                Image(systemName:c.busy ? "video.fill" : "mouth.fill").foregroundStyle(.teal)
                Text(c.message).lineLimit(2).font(.headline)
                Spacer()
                if c.busy {
                    Text(String(format:"%.1fs",c.elapsed)).monospacedDigit()
                    Button("Cancel"){c.cancel()}.controlSize(.small)
                }
            }
            HStack {
                if c.busy,let image=c.thumbnail {
                    Image(decorative:image,scale:1).resizable().scaledToFill()
                        .frame(width:66,height:42).clipShape(RoundedRectangle(cornerRadius:8))
                }
                if !c.preview.isEmpty {
                    Text(c.preview).lineLimit(3).truncationMode(.head).font(.system(size:15))
                } else if c.busy {
                    Text(c.shortcut.rawValue+" to stop · Esc to cancel").foregroundStyle(.secondary)
                }
            }
            if c.busy {ProgressView(value:c.elapsed,total:18).tint(.teal)}
        }.padding(14).frame(width:424).background(.regularMaterial,in:RoundedRectangle(cornerRadius:14))
    }
}

@MainActor final class AppDelegate:NSObject, NSApplicationDelegate, NSWindowDelegate {
    let c=Controller()
    var bar:NSStatusItem!
    var window:NSWindow!
    var hud:NSPanel!
    var keys:HotKeys!
    func applicationDidFinishLaunching(_ notification:Notification) {
        let menu=NSMenu()
        let edit=NSMenu(title:"Edit")
        for (name,action,key) in [("Undo","undo:","z"),("Cut","cut:","x"),("Copy","copy:","c"),
                                  ("Paste","paste:","v"),("Select All","selectAll:","a")] {
            edit.addItem(withTitle:name,action:NSSelectorFromString(action),keyEquivalent:key)
        }
        let item=NSMenuItem()
        item.submenu=edit
        menu.addItem(item)
        NSApp.mainMenu=menu
        bar=NSStatusBar.system.statusItem(withLength:NSStatusItem.squareLength)
        bar.button?.image=NSImage(systemSymbolName:"mouth.fill",accessibilityDescription:"MouthKey")
        bar.button?.toolTip="MouthKey · Option Shift Space"
        bar.button?.target=self
        bar.button?.action=#selector(open)
        let host=NSHostingController(rootView:WindowContent(c:c))
        host.sizingOptions=[.minSize,.preferredContentSize,.maxSize]
        window=NSWindow(contentViewController:host)
        window.title="MouthKey"
        window.styleMask=[.titled,.closable,.miniaturizable]
        window.isReleasedWhenClosed=false
        window.delegate=self
        window.center()
        hud=NSPanel(contentRect:NSRect(x:0,y:0,width:424,height:130),
                    styleMask:[.borderless,.nonactivatingPanel],backing:.buffered,defer:false)
        hud.isOpaque=false
        hud.backgroundColor = .clear
        hud.level = .floating
        hud.hidesOnDeactivate=false
        hud.collectionBehavior=[.canJoinAllSpaces,.fullScreenAuxiliary]
        hud.contentView=NSHostingView(rootView:HUD(c:c))
        keys=HotKeys { [weak self] id in
            if id==1 {self?.c.toggle(fromKey:true)} else {self?.c.cancel()}
        }
        c.registerShortcut={ [weak self] in
            guard let self else {return}
            c.hotKeyAvailable=keys.enable(c.shortcut)
            bar.button?.toolTip=c.hotKeyAvailable ? "MouthKey · "+c.shortcut.voiceLabel : "MouthKey"
        }
        c.registerShortcut()
        c.show={ [weak self] in self?.open() }
        c.hud={ [weak self] visible in
            guard let self else {return}
            if visible,let screen=NSScreen.main {
                hud.setFrameOrigin(NSPoint(x:screen.visibleFrame.midX-212,y:screen.visibleFrame.minY+44))
                hud.orderFrontRegardless()
            } else {hud.orderOut(nil)}
        }
        c.recordingChanged={ [weak self] active in
            self?.keys.escape(active)
            self?.bar.button?.image=NSImage(systemSymbolName:active ? "record.circle.fill":"mouth.fill",
                                           accessibilityDescription:active ? "Recording":"MouthKey")
        }
        if ModelFiles.installed {c.load(download:false)}
        open()
    }
    func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows flag:Bool)->Bool {open();return true}
    func windowWillClose(_ notification:Notification) {if c.busy {c.cancel()}}
    @objc func open() {
        NSApp.activate(ignoringOtherApps:true)
        window.makeKeyAndOrderFront(nil)
    }
}

@main struct Main {
    @MainActor static func main() {
        #if UI_TEST
        do {
            try renderTests()
            if CommandLine.arguments.count==3 {try integrationTests(CommandLine.arguments)}
        } catch {print(error);exit(1)}
        return
        #else
        let args=CommandLine.arguments
        if args.count==6 && args[1]=="--replay",let start=Double(args[4]),let length=Double(args[5]) {
            Task.detached {
              do {
                let engine=try Reader(URL(fileURLWithPath:args[2]))
                let (text,n)=try await replay(URL(fileURLWithPath:args[3]),reader:engine,start:start,duration:length)
                print(n,text)
                exit(0)
              } catch {print(error.localizedDescription);exit(1)}
            }
            dispatchMain()
        }
        let app=NSApplication.shared
        let delegate=AppDelegate()
        app.delegate=delegate
        app.setActivationPolicy(.accessory)
        withExtendedLifetime(delegate) {app.run()}
        #endif
    }
}
