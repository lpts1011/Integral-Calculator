// Uses the page as a person would, in this Mac's own WebKit, the engine of Safari:
//
//     python3 serve.py --port 8796 &
//     swiftc -o /tmp/safari_check tools/safari_check.swift
//     /tmp/safari_check http://127.0.0.1:8796/ [picture.png]
//
// Its window cannot be seen. What it saves is forgotten at the end.
import Cocoa
import WebKit

@MainActor
final class Check {
  let web: WKWebView
  let window: NSWindow
  var failures = 0

  init() {
    let configuration = WKWebViewConfiguration()
    configuration.websiteDataStore = .nonPersistent()
    let frame = NSRect(x: 0, y: 0, width: 1440, height: 900)
    web = WKWebView(frame: frame, configuration: configuration)
    window = NSWindow(contentRect: frame, styleMask: [.borderless], backing: .buffered, defer: false)
    // A hidden window gets no animation frames, so this one is on the screen, but
    // invisible and behind all others.
    web.setValue(false, forKey: "windowOcclusionDetectionEnabled")
    window.alphaValue = 0.01
    window.ignoresMouseEvents = true
    window.contentView = web
    window.level = NSWindow.Level(rawValue: NSWindow.Level.normal.rawValue - 1)
    window.orderFrontRegardless()
    window.makeFirstResponder(web)
  }

  func pause(_ seconds: Double) async { try? await Task.sleep(nanoseconds: UInt64(seconds * 1e9)) }

  func read(_ script: String) async -> String {
    do {
      let value = try await web.callAsyncJavaScript(
        "return JSON.stringify(\(script))", arguments: [:], in: nil, contentWorld: .page)
      return value as? String ?? "nothing"
    } catch { return "error: \(error)" }
  }

  func expect(_ name: String, _ script: String, _ wanted: String, within seconds: Double = 5) async {
    var found = ""
    let end = Date().addingTimeInterval(seconds)
    repeat {
      found = await read(script)
      if found == wanted { print("  ok      \(name)"); return }
      await pause(0.1)
    } while Date() < end
    failures += 1
    print("  FAILED  \(name)\n          wanted \(wanted)\n          found  \(found)")
  }

  func press(_ characters: String, code: UInt16 = 0) async {
    for type in [NSEvent.EventType.keyDown, .keyUp] {
      let shift = characters.rangeOfCharacter(from: CharacterSet(charactersIn: "|^()+_*")) != nil
      let event = NSEvent.keyEvent(
        with: type, location: .zero, modifierFlags: shift ? .shift : [],
        timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
        context: nil, characters: characters, charactersIgnoringModifiers: characters,
        isARepeat: false, keyCode: code)!
      if type == .keyDown { web.keyDown(with: event) } else { web.keyUp(with: event) }
    }
    await pause(0.03)
  }

  // Key codes of an American keyboard.
  static let codes: [Character: UInt16] = [
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12,
    "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "^": 22,
    "5": 23, "=": 24, "+": 24, "9": 25, "(": 25, "7": 26, "-": 27, "8": 28, "0": 29, ")": 29, "o": 31,
    "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "|": 42, ",": 43, "/": 44, "n": 45, "m": 46,
    ".": 47, " ": 49,
  ]

  func type(_ text: String) async {
    for character in text { await press(String(character), code: Self.codes[character] ?? 0) }
  }

  func enter() async { await press("\r", code: 36) }
  func tab() async { await press("\t", code: 48) }

  func integral(_ parts: [String]) async {
    await type("int")
    await pause(0.1)
    for part in parts {
      await type(part)
      await tab()
    }
  }

  func mouse(_ type: NSEvent.EventType, _ x: Double, _ y: Double) async {
    let event = NSEvent.mouseEvent(
      with: type, location: NSPoint(x: x, y: 900 - y), modifierFlags: [],
      timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
      context: nil, eventNumber: 0, clickCount: 1, pressure: type == .leftMouseUp ? 0 : 1)!
    switch type {
    case .leftMouseDown: web.mouseDown(with: event)
    case .leftMouseDragged: web.mouseDragged(with: event)
    case .leftMouseUp: web.mouseUp(with: event)
    default: web.mouseMoved(with: event)
    }
    await pause(0.03)
  }

  func point(_ script: String) async -> (Double, Double) {
    let text = await read(script)
    let pair = (try? JSONDecoder().decode([Double].self, from: Data(text.utf8))) ?? [0, 0]
    return (pair[0], pair[1])
  }

  func onGraph(_ x: Double, _ y: Double) async -> (Double, Double) {
    await point("""
      (() => { const box = graph.canvas.getBoundingClientRect(), at = graph.toScreen(\(x), \(y));
        return [box.left + at.x, box.top + at.y]; })()
      """)
  }

  func drag(_ from: (Double, Double), _ to: (Double, Double)) async {
    await mouse(.leftMouseDown, from.0, from.1)
    for step in 1...8 {
      let t = Double(step) / 8
      await mouse(.leftMouseDragged, from.0 + (to.0 - from.0) * t, from.1 + (to.1 - from.1) * t)
    }
    await mouse(.leftMouseUp, to.0, to.1)
  }

  func click(_ at: (Double, Double)) async {
    await mouse(.leftMouseDown, at.0, at.1)
    await mouse(.leftMouseUp, at.0, at.1)
  }

  func open(_ address: String) async {
    web.load(URLRequest(url: URL(string: address)!))
    await pause(0.5)
    await expect("Python starts", "document.body?.dataset.engine", "\"ready\"", within: 20)
    await pause(0.2)
  }

  func picture(_ path: String) async {
    guard let image = try? await web.takeSnapshot(configuration: nil),
      let data = image.tiffRepresentation,
      let png = NSBitmapImageRep(data: data)?.representation(using: .png, properties: [:])
    else { return }
    try? png.write(to: URL(fileURLWithPath: path))
  }

  func run(_ address: String, _ path: String?) async {
    let exact = { (line: Int) in
      "solver.state(sheet.lines[\(line)].id)?.result?.model.exact.latex"
    }
    await open(address)
    await type("a=2")
    await enter()
    await type("y=a sin(x)")
    await enter()
    await type("x^2+y^2=a^2")
    await enter()
    await integral(["0", "a", "x^2"])
    await expect(
      "typing", "sheet.lines.map((line) => line.latex)",
      #"["a=2","y=a\\sin\\left(x\\right)","x^2+y^2=a^2","\\int_0^{a}x^2\\,dx"]"#)
    await expect("three curves and an area", "graph.curves.map(({area}) => area ?? 0)", "[0,0,[0,2]]")
    await expect("the exact answer", exact(3), #""\\frac{8}{3}""#, within: 20)
    await expect("steps", "document.querySelectorAll('#steps .step').length > 2", "true")
    await drag(await onGraph(2, -3), await onGraph(3, -3))
    await expect("a limit is dragged", "sheet.lines[0].latex", "\"a=3\"")
    await expect("and solved again", exact(3), "\"9\"", within: 20)
    let thumb = await point("""
      (() => { const box = document.querySelector('input[type=range]').getBoundingClientRect();
        return [box.left + 6 + (box.width - 12) * 13 / 20, box.top + box.height / 2]; })()
      """)
    await drag(thumb, (thumb.0 - 20, thumb.1))
    await expect("a slider is dragged", "Number(sheet.lines[0].latex.slice(2)) < 2.5", "true")
    await click(await point("""
      (() => { const box = document.getElementById('undo').getBoundingClientRect();
        return [box.left + 20, box.top + 15]; })()
      """))
    await expect("Undo", "sheet.lines[0].latex", "\"a=2\"")
    await expect("the circle follows", "graph.curves[1].equation(2, 0)", "0")
    await click(await onGraph(2 * cos(2.4), 2 * sin(2.4)))
    await expect(
      "special points", "graph.marks.some(({text}) => text === '(0, 2)')", "true")
    if let path { await picture(path) }
    let frames = await read("""
      await (async () => { const times = []; let last = await new Promise(requestAnimationFrame);
        for (let i = 0; i < 60; i += 1) { graph.view.x += .01; graph.redraw();
          const now = await new Promise(requestAnimationFrame); times.push(now - last); last = now; }
        graph.onView();
        return Math.round(times.sort((a, b) => a - b)[54]); })()
      """)
    print("  note    nine frames in ten within \(frames) ms; drawing takes \(await read("graph.cost")) ms")
    let before = await read("[sheet, graph.view]")
    await open(address)
    await expect("all is back after opening again", "[sheet, graph.view]", before)
    await expect("and solved", exact(3), #""\\frac{8}{3}""#, within: 20)
    await expect("the caret is in a line", "document.activeElement.localName", "\"math-field\"")
    await enter()
    await type("|x-1|+sin^2(x)+log_2(x)")
    await expect(
      "bars, powers and bases", "sheet.line(sheet.selected).latex",
      #""\\left|x-1\\right|+\\sin^2\\left(x\\right)+\\log_2\\left(x\\right)""#)
    print("  note    offline copy: \(await read("""
      await Promise.race([caches.keys(), new Promise((done) => setTimeout(done, 1000, 'no answer'))])
      """)), \(await read("[isSecureContext, 'serviceWorker' in navigator]"))")
  }
}

setbuf(stdout, nil)
DispatchQueue.global().asyncAfter(deadline: .now() + 60) {
  print("Stopped after a minute.")
  exit(1)
}
NSApplication.shared.setActivationPolicy(.accessory)
Task { @MainActor in
  let check = Check()
  let arguments = CommandLine.arguments
  await check.run(arguments[1], arguments.count > 2 ? arguments[2] : nil)
  print(check.failures == 0 ? "All right in WebKit." : "\(check.failures) failed.")
  exit(check.failures == 0 ? 0 : 1)
}
NSApplication.shared.run()
