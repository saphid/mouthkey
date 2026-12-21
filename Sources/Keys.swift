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
    func enable(_ shortcut: Shortcut) -> Bool {
        if let token=toggle {
            UnregisterEventHotKey(token)
            toggle=nil
        }
        guard handler != nil else {return false}
        return RegisterEventHotKey(UInt32(kVK_Space),shortcut.modifiers,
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

enum Shortcut: String, CaseIterable {
    case standard="⌥ ⇧ Space", alternate="⌃ ⌥ Space", command="⌃ ⇧ Space"
    var modifiers: UInt32 {
        switch self {
        case .standard: return UInt32(optionKey|shiftKey)
        case .alternate: return UInt32(controlKey|optionKey)
        case .command: return UInt32(controlKey|shiftKey)
        }
    }
    var voiceLabel:String {
        switch self {
        case .standard: return "Option Shift Space"
        case .alternate: return "Control Option Space"
        case .command: return "Control Shift Space"
        }
    }
}

enum DeliveryMode:String,CaseIterable {
    case review="Review", copy="Copy", insert="Insert"
    static var preferred:DeliveryMode {
        if let saved=UserDefaults.standard.string(forKey:"delivery"),let mode=DeliveryMode(rawValue:saved) {
            return mode
        }
        return UserDefaults.standard.bool(forKey:"insert") ? .insert : .copy
    }
}

struct Selection:Equatable {
    let position:Int
    let length:Int
    let characters:Int?
    var canInsert:Bool { position >= 0 && length==0 }
}

@MainActor struct Destination {
    let field:AXUIElement
    let pid:pid_t
    let selection:Selection

    private static func attribute(_ element:AXUIElement,_ key:String) -> CFTypeRef? {
        var raw:CFTypeRef?
        guard AXUIElementCopyAttributeValue(element,key as CFString,&raw) == .success else {return nil}
        return raw
    }

    static func current() -> Destination? {
        guard AXIsProcessTrusted(), !IsSecureEventInputEnabled(),
              let app=NSWorkspace.shared.frontmostApplication,
              app.processIdentifier != ProcessInfo.processInfo.processIdentifier else {return nil}
        let pid=app.processIdentifier
        let ax=AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(ax,0.3)
        guard let raw=attribute(ax,kAXFocusedUIElementAttribute),CFGetTypeID(raw)==AXUIElementGetTypeID()
            else {return nil}
        let field=raw as! AXUIElement
        AXUIElementSetMessagingTimeout(field,0.3)
        guard attribute(field,kAXSubroleAttribute) as? String != kAXSecureTextFieldSubrole,
              let role=attribute(field,kAXRoleAttribute) as? String,
              [kAXTextFieldRole,kAXTextAreaRole,kAXComboBoxRole].contains(role),
              let value=attribute(field,kAXSelectedTextRangeAttribute),
              CFGetTypeID(value)==AXValueGetTypeID() else {return nil}
        var range=CFRange()
        guard AXValueGetValue(value as! AXValue,.cfRange,&range) else {return nil}
        return Destination(field:field,pid:pid,selection:Selection(position:range.location,
            length:range.length,characters:attribute(field,kAXNumberOfCharactersAttribute) as? Int))
    }

    func insert(_ text:String) -> Bool {
        guard !text.isEmpty,selection.canInsert,let now=Self.current(),now.pid==pid,
              CFEqual(now.field,field),selection==now.selection,
              NSWorkspace.shared.frontmostApplication?.processIdentifier==pid else {return false}
        return AXUIElementSetAttributeValue(field,kAXSelectedTextAttribute as CFString,
                                              text as CFString) == .success
    }
}

enum DeliveryResult:Equatable {
    case review, inserted, copied, clipboardChanged, failed, secure
    var message:String {
        switch self {
        case .review:return "Review the text, then copy it."
        case .inserted:return "Inserted at the original cursor."
        case .copied:return "Copied. Press ⌘V to paste."
        case .clipboardChanged:return "Your clipboard changed. Review the text here before copying."
        case .failed:return "Couldn’t copy. The text is still here."
        case .secure:return "Secure input is active. Review here after leaving the password field."
        }
    }
}

@MainActor struct Delivery {
    let mode:DeliveryMode
    let clipboard:NSPasteboard
    let version:Int
    let insert:(String)->Bool

    init(mode:DeliveryMode,clipboard:NSPasteboard = .general,
         insert:@escaping(String)->Bool) {
        self.mode=mode
        self.clipboard=clipboard
        self.version=clipboard.changeCount
        self.insert=insert
    }
    static func begin(_ mode:DeliveryMode) -> Delivery {
        let target = mode == .insert ? Destination.current() : nil
        return Delivery(mode:mode) { target?.insert($0) ?? false }
    }
    func deliver(_ text:String, secure:Bool) -> DeliveryResult {
        guard mode != .review,!text.isEmpty else {return .review}
        guard !secure else {return .secure}
        if mode == .insert && insert(text) {return .inserted}
        guard clipboard.changeCount==version else {return .clipboardChanged}
        clipboard.clearContents()
        return clipboard.setString(text,forType:.string) ? .copied : .failed
    }
}
