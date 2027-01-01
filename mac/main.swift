// A window for the transcript library. Starts the library when opened and stops it when closed.
import Cocoa
import WebKit

let env = ProcessInfo.processInfo.environment
let address = "http://localhost:\(env["PORT"] ?? "8765")"

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    var window: NSWindow!
    var web: WKWebView!
    let server = Process()
    var output = ""
    var ready = false
    var saved: [WKDownload: URL] = [:]

    func applicationDidFinishLaunching(_ n: Notification) {
        buildMenu()
        let config = WKWebViewConfiguration()
        config.preferences.isElementFullscreenEnabled = true
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 860),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Transcript Library"
        window.minSize = NSSize(width: 480, height: 400)
        window.contentView = web
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.center()
        window.setFrameAutosaveName("Main")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        web.loadHTMLString("<meta name='color-scheme' content='light dark'><body style='font:16px -apple-system;display:grid;place-items:center;height:90vh'>Opening your library…", baseURL: nil)
        if let folder = libraryFolder() { start(folder) } else { NSApp.terminate(nil) }
    }

    /// Where the library lives: set when the app is built, or chosen again if the folder was moved.
    func libraryFolder() -> URL? {
        let saved = UserDefaults.standard.string(forKey: "LibraryFolder")
        let built = Bundle.main.object(forInfoDictionaryKey: "LibraryFolder") as? String
        func valid(_ path: String) -> Bool { FileManager.default.fileExists(atPath: path + "/Start Library.command") }
        if let path = [saved, built].compactMap({ $0 }).first(where: valid) { return URL(fileURLWithPath: path) }
        while true {
            let panel = NSOpenPanel()
            panel.message = "The library folder has moved. Choose the folder that has “Start Library.command” in it."
            panel.canChooseFiles = false
            panel.canChooseDirectories = true
            guard panel.runModal() == .OK, let url = panel.url else { return nil }
            if valid(url.path) {
                UserDefaults.standard.set(url.path, forKey: "LibraryFolder")
                return url
            }
        }
    }

    func start(_ folder: URL) {
        let pipe = Pipe()
        server.executableURL = URL(fileURLWithPath: "/bin/zsh")
        server.arguments = [folder.path + "/Start Library.command", "--no-browser"]
        server.currentDirectoryURL = folder
        server.environment = env.merging(["PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"]) { $1 }
        server.standardOutput = pipe
        server.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil }
            DispatchQueue.main.async { self.received(data) }
        }
        do { try server.run() } catch { fail(error.localizedDescription) }
    }

    /// The library prints its address once it is ready. Output ending before that means it could not start.
    func received(_ data: Data) {
        output = String((output + String(decoding: data, as: UTF8.self)).suffix(4000))
        if !ready && output.contains(address) {
            ready = true
            web.load(URLRequest(url: URL(string: address)!))
        } else if !ready && data.isEmpty {
            fail(output.trimmingCharacters(in: .whitespacesAndNewlines))
        }
    }

    func fail(_ reason: String) {
        let alert = NSAlert()
        alert.messageText = "The library could not open"
        alert.informativeText = (reason.isEmpty ? "It stopped without saying why." : reason) + "\n\nYour saved transcripts have not been changed."
        alert.runModal()
        NSApp.terminate(nil)
    }

    // MARK: Closing

    func windowShouldClose(_ w: NSWindow) -> Bool {
        NSApp.terminate(nil)
        return false
    }

    func applicationShouldTerminate(_ app: NSApplication) -> NSApplication.TerminateReply {
        guard server.isRunning else { return .terminateNow }
        var request = URLRequest(url: URL(string: address + "/api/job")!)
        request.timeoutInterval = 3
        URLSession.shared.dataTask(with: request) { data, _, _ in
            let job = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            let busy = job?["running"] as? Bool ?? false
            RunLoop.main.perform(inModes: [.common, .modalPanel]) {
                if busy {
                    let alert = NSAlert()
                    alert.messageText = "An import is still running"
                    alert.informativeText = "Videos already saved are kept. Import the same link again later to get the rest."
                    alert.addButton(withTitle: "Keep Importing")
                    alert.addButton(withTitle: "Quit Anyway")
                    if alert.runModal() == .alertFirstButtonReturn { return app.reply(toApplicationShouldTerminate: false) }
                }
                self.server.terminate()
                app.reply(toApplicationShouldTerminate: true)
            }
            CFRunLoopWakeUp(CFRunLoopGetMain())
        }.resume()
        return .terminateLater
    }

    // MARK: Links, downloads and questions from the page

    func webView(_ w: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if action.shouldPerformDownload { return decisionHandler(.download) }
        if let url = action.request.url, action.targetFrame?.isMainFrame == true,
           ["http", "https"].contains(url.scheme ?? ""), !url.absoluteString.hasPrefix(address) {
            NSWorkspace.shared.open(url)
            return decisionHandler(.cancel)
        }
        decisionHandler(.allow)
    }

    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url, ["http", "https"].contains(url.scheme ?? "") { NSWorkspace.shared.open(url) }
        return nil
    }

    func webView(_ w: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }

    /// Straight into Downloads, numbered if the name is taken, then shown in Finder.
    func download(_ d: WKDownload, decideDestinationUsing r: URLResponse, suggestedFilename name: String, completionHandler: @escaping (URL?) -> Void) {
        let folder = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0]
        let base = (name as NSString).deletingPathExtension, ext = (name as NSString).pathExtension
        var url = folder.appendingPathComponent(name), n = 2
        while FileManager.default.fileExists(atPath: url.path) {
            url = folder.appendingPathComponent("\(base) \(n).\(ext)")
            n += 1
        }
        saved[d] = url
        completionHandler(url)
    }

    func downloadDidFinish(_ d: WKDownload) {
        if let url = saved.removeValue(forKey: d) { NSWorkspace.shared.activateFileViewerSelecting([url]) }
    }

    func download(_ d: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        saved[d] = nil
        let alert = NSAlert()
        alert.messageText = "The file could not be saved"
        alert.informativeText = error.localizedDescription
        alert.beginSheetModal(for: window)
    }

    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = m
        alert.beginSheetModal(for: window) { _ in completionHandler() }
    }

    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = m
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        alert.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { w.reload() }

    // MARK: Menu (also what makes Command-C, Command-V and the rest work)

    @objc func reload() { if ready { web.load(URLRequest(url: URL(string: address)!)) } }

    func buildMenu() {
        let bar = NSMenu()
        func menu(_ title: String, _ items: [(String, Selector, String)?]) {
            let m = NSMenu(title: title)
            for item in items {
                if let (name, action, key) = item { m.addItem(withTitle: name, action: action, keyEquivalent: key) }
                else { m.addItem(.separator()) }
            }
            let holder = NSMenuItem()
            holder.submenu = m
            bar.addItem(holder)
        }
        menu("Transcript Library", [
            ("About Transcript Library", #selector(NSApplication.orderFrontStandardAboutPanel(_:)), ""), nil,
            ("Hide Transcript Library", #selector(NSApplication.hide(_:)), "h"), nil,
            ("Quit Transcript Library", #selector(NSApplication.terminate(_:)), "q")])
        menu("Edit", [
            ("Undo", Selector(("undo:")), "z"), ("Redo", Selector(("redo:")), "Z"), nil,
            ("Cut", #selector(NSText.cut(_:)), "x"), ("Copy", #selector(NSText.copy(_:)), "c"),
            ("Paste", #selector(NSText.paste(_:)), "v"), ("Select All", #selector(NSText.selectAll(_:)), "a")])
        menu("View", [("Reload", #selector(reload), "r")])
        menu("Window", [
            ("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
            ("Close", #selector(NSWindow.performClose(_:)), "w")])
        NSApp.mainMenu = bar
    }
}

let delegate = App()
NSApplication.shared.setActivationPolicy(.regular)
NSApplication.shared.delegate = delegate
NSApplication.shared.run()
