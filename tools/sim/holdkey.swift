import Foundation
import CoreGraphics
// usage: holdkey <keycode> [holdSeconds]
let code = CGKeyCode(UInt16(CommandLine.arguments[1])!)
let hold = CommandLine.arguments.count > 2 ? Double(CommandLine.arguments[2])! : 0.15
let src = CGEventSource(stateID: .hidSystemState)
CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: true)!.post(tap: .cghidEventTap)
Thread.sleep(forTimeInterval: hold)
CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: false)!.post(tap: .cghidEventTap)
