import Cocoa
import Carbon
import ApplicationServices

// Register only the two requested key combinations. No global keystroke monitor.
final class HotKeys {
    private var toggle: EventHotKeyRef?
    private var cancel: EventHotKeyRef?
    private var handler: EventHandlerRef?
    private let dispatch: (UInt32)->Void
    init(_ action:@escaping(UInt32)->Void) {
        dispatch=action
        var type=EventTypeSpec(eventClass:OSType(kEventClassKeyboard),eventKind:UInt32(kEventHotKeyPressed))
        let callback: EventHandlerUPP = { _, event, context in
            guard let event,let context else {return OSStatus(eventNotHandledErr)}
            var id=EventHotKeyID()
            let result=GetEventParameter(event,EventParamName(kEventParamDirectObject),
                    EventParamType(typeEventHotKeyID),nil,MemoryLayout<EventHotKeyID>.size,nil,&id)
            guard result==noErr,id.signature==0x4D4F5554 else {return OSStatus(eventNotHandledErr)}
            Unmanaged<HotKeys>.fromOpaque(context).takeUnretainedValue().dispatch(id.id)
            return noErr
        }
        InstallEventHandler(GetApplicationEventTarget(),callback,1,&type,
                            Unmanaged.passUnretained(self).toOpaque(),&handler)
    }
    func enable() -> Bool {
        if toggle != nil {return true}
        guard handler != nil else {return false}
        return RegisterEventHotKey(UInt32(kVK_Space),UInt32(optionKey|shiftKey),
            EventHotKeyID(signature:0x4D4F5554,id:1),GetApplicationEventTarget(),0,&toggle)==noErr
    }
    func escape(_ enabled:Bool) {
        if enabled && cancel==nil {
            RegisterEventHotKey(UInt32(kVK_Escape),0,EventHotKeyID(signature:0x4D4F5554,id:2),
                                GetApplicationEventTarget(),0,&cancel)
        } else if !enabled, let c=cancel {
            UnregisterEventHotKey(c)
            cancel=nil
        }
    }
    deinit {
        if let k=toggle {UnregisterEventHotKey(k)}
        if let k=cancel {UnregisterEventHotKey(k)}
        if let handler {RemoveEventHandler(handler)}
    }
}

struct Destination {
    let pid:pid_t
    let field:AXUIElement
    static func current() -> Destination? {
        guard AXIsProcessTrusted(),let app=NSWorkspace.shared.frontmostApplication,
              app.processIdentifier != ProcessInfo.processInfo.processIdentifier else {return nil}
        let pid=app.processIdentifier
        let ax=AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(ax,0.3)
        var focused:CFTypeRef?
        guard AXUIElementCopyAttributeValue(ax,kAXFocusedUIElementAttribute as CFString,&focused) == .success,
              let focused, CFGetTypeID(focused)==AXUIElementGetTypeID() else {return nil}
        let field=focused as! AXUIElement
        var role:CFTypeRef?
        AXUIElementCopyAttributeValue(field,kAXSubroleAttribute as CFString,&role)
        guard role as? String != kAXSecureTextFieldSubrole as String else {return nil}
        return Destination(pid:pid,field:field)
    }

    func insert(_ text:String) -> Bool {
        guard !text.isEmpty,let now=Self.current(),now.pid==pid,CFEqual(now.field,field)
            else {return false}
        // Refuse to replace an existing selection or send a keyboard event to another app.
        var raw: CFTypeRef?
        guard AXUIElementCopyAttributeValue(field,kAXSelectedTextRangeAttribute as CFString,&raw) == .success,
              let raw,CFGetTypeID(raw)==AXValueGetTypeID() else {return false}
        var range=CFRange()
        guard AXValueGetValue(raw as! AXValue,.cfRange,&range),range.length==0 else {return false}
        return AXUIElementSetAttributeValue(field,kAXSelectedTextAttribute as CFString,
                                              text as CFString) == .success
    }
}
