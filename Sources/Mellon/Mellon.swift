import AppKit
import SwiftUI

final class Session: ObservableObject {
    @Published var title = ""
    @Published var status = "Ready"
    @Published var notice = ""
    @Published var segments: [String] = []
    @Published var active = false
    @Published var saving = false
    @Published var folder: URL?
    @Published var compact = false
    @Published var showHistory = false
    @Published var titleFocusRequest = 0
    @Published private(set) var history: [Recording] = []
    @Published private(set) var historyError: String?
    private var historyGeneration = 0

    func reloadHistory() {
        historyGeneration += 1
        let generation = historyGeneration
        let root = root
        DispatchQueue.global(qos: .userInitiated).async {
            let result = Result { try Recording.scan(root) }
            DispatchQueue.main.async {
                guard self.historyGeneration == generation else { return }
                switch result {
                case .success(let entries):
                    self.history = entries
                    self.historyError = nil
                case .failure:
                    self.historyError = "Could not read the recordings folder."
                }
            }
        }
    }

    func handle(_ url: URL) {
        guard url.scheme?.lowercased() == "mellon" else { return }
        switch url.host?.lowercased() {
        case "new":
            showHistory = false
            compact = true
            if !active { titleFocusRequest += 1 }
        case "stop":
            showHistory = false
            stop()
        case "open", "live":
            showHistory = false
            compact = true
        default:
            return
        }
        NSApp.activate(ignoringOtherApps: true)
        NSApp.windows.first(where: { $0.canBecomeMain })?.makeKeyAndOrderFront(nil)
    }
    private var child: Process?
    private var ready = false
    private var diagnostic = ""
    var afterSave: (() -> Void)?
    let root: URL
    private let resources: URL?

    static func defaultHome() -> URL {
        if let path = ProcessInfo.processInfo.environment["MELLON_HOME"], !path.isEmpty {
            return URL(fileURLWithPath: path, isDirectory: true).standardizedFileURL
        }
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent("Library/Application Support", isDirectory: true)
        return base.appendingPathComponent("Mellon", isDirectory: true)
    }

    init(root: URL = Session.defaultHome(), resources: URL? = Bundle.main.resourceURL) {
        self.root = root
        self.resources = resources
    }

    func start() {
        let name = title.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !active, !name.isEmpty else { return }
        guard !name.contains("/"), name.utf8.count <= 200 else {
            notice = "Enter a short title without slashes."
            return
        }
        let fm = FileManager.default
        do {
            try fm.createDirectory(at: root, withIntermediateDirectories: true)
        } catch {
            notice = "Could not create Mellon's data folder: " + error.localizedDescription
            return
        }
        let python = root.appendingPathComponent(".venv/bin/python")
        guard fm.isExecutableFile(atPath: python.path) else {
            notice = "Mellon's backend isn't installed. Run Install Backend.command from the release download (or scripts/setup.sh from the repository), then try again."
            return
        }
        guard let engine = resources?.appendingPathComponent("lecture.py"),
              fm.isReadableFile(atPath: engine.path) else {
            notice = "Mellon's recording engine is missing. Reinstall Mellon from the release download."
            return
        }
        let task = Process()
        let pipe = Pipe()
        task.executableURL = python
        task.arguments = ["-u", engine.path, "--", name]
        task.currentDirectoryURL = root
        task.standardOutput = pipe
        task.standardError = pipe
        do { try task.run() } catch { notice = error.localizedDescription; return }
        child = task
        active = true
        saving = false
        ready = false
        segments = []
        folder = nil
        diagnostic = ""
        notice = ""
        status = "Preparing audio…"
        DispatchQueue.global(qos: .userInitiated).async {
            let input = pipe.fileHandleForReading
            var buffer = Data()
            while true {
                let chunk = input.availableData
                if chunk.isEmpty { break }
                buffer.append(chunk)
                while let end = buffer.firstIndex(of: 10) {
                    let line = String(decoding: buffer[..<end], as: UTF8.self)
                    buffer.removeSubrange(...end)
                    DispatchQueue.main.async { self.receive(line) }
                }
            }
            let tail = String(decoding: buffer, as: UTF8.self)
            task.waitUntilExit()
            DispatchQueue.main.async {
                if !tail.isEmpty { self.receive(tail) }
                self.active = false
                self.saving = false
                self.child = nil
                self.reloadHistory()
                self.status = task.terminationStatus == 0 ? "Files saved" : "Recording interrupted"
                if task.terminationStatus != 0, self.notice.isEmpty, !self.diagnostic.isEmpty {
                    self.notice = self.diagnostic
                }
                let done = self.afterSave
                self.afterSave = nil
                done?()
            }
        }
    }

    private func receive(_ line: String) {
        if line.hasPrefix("Output:") {
            folder = URL(fileURLWithPath: String(line.dropFirst(7)).trimmingCharacters(in: .whitespaces))
        } else if line.hasPrefix("Recording started.") {
            ready = true
            if saving { child?.interrupt() } else { status = "Listening" }
        } else if line.contains(" | Pending transcription:"), !saving {
            status = line
            if line.hasPrefix("Audio detected"), notice.hasPrefix("Warning: No audio") { notice = "" }
        } else if line.hasPrefix("["), line.contains(" - ") {
            segments.append(line)
        } else if line.hasPrefix("Warning:") || line.contains("Transcription error:") {
            notice = line
        }
        if !line.isEmpty { diagnostic = line }
    }

    func stop() {
        guard active, !saving else { return }
        saving = true
        status = "Saving remaining audio…"
        if ready { child?.interrupt() }
    }
}

final class Delegate: NSObject, NSApplicationDelegate {
    let session = Session()
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard session.active else { return .terminateNow }
        session.afterSave = { sender.reply(toApplicationShouldTerminate: true) }
        session.stop()
        return .terminateLater
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

struct Recording: Identifiable {
    let directory: URL
    let title: String
    let date: Date
    let transcript: URL?
    let audio: URL?
    let hasText: Bool
    var id: URL { directory }

    static func scan(_ root: URL) throws -> [Recording] {
        let fm = FileManager.default
        let directory = root.appendingPathComponent("recordings", isDirectory: true)
        guard fm.fileExists(atPath: directory.path) else { return [] }
        let folders = try fm.contentsOfDirectory(at: directory,
            includingPropertiesForKeys: [.isDirectoryKey, .isSymbolicLinkKey, .creationDateKey],
            options: [.skipsHiddenFiles])
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd_HH-mm-ss"
        return folders.compactMap { folder -> Recording? in
            guard let metadata = try? folder.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey, .creationDateKey]),
                  metadata.isDirectory == true, metadata.isSymbolicLink != true else { return nil }
            let name = folder.lastPathComponent
            let dated = name.count > 20 && name.dropFirst(19).first == "_"
            let date = (dated ? formatter.date(from: String(name.prefix(19))) : nil)
                ?? metadata.creationDate ?? .distantPast
            func artifact(_ filename: String) -> URL? {
                let url = folder.appendingPathComponent(filename)
                guard let m = try? url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey]),
                      m.isRegularFile == true, m.isSymbolicLink != true else { return nil }
                return url
            }
            let transcript = artifact("transcript.txt")
            let audio = artifact("audio.wav")
            guard transcript != nil || audio != nil else { return nil }
            // Read only a short prefix to distinguish a title-only file from a transcript.
            var hasText = false
            if let transcript, let file = try? FileHandle(forReadingFrom: transcript) {
                defer { try? file.close() }
                if let bytes = try? file.read(upToCount: 8192) {
                    hasText = String(decoding: bytes, as: UTF8.self).split(separator: "\n").contains {
                        !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !$0.hasPrefix("Lecture:")
                    }
                }
            }
            return Recording(directory: folder, title: dated ? String(name.dropFirst(20)) : name,
                             date: date, transcript: transcript, audio: audio, hasText: hasText)
        }.sorted { $0.date == $1.date
            ? $0.directory.lastPathComponent > $1.directory.lastPathComponent : $0.date > $1.date }
    }
}

struct HistoryView: View {
    @ObservedObject var model: Session
    @State private var query = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("History").font(.custom("Arial Bold", size: 23))
                Spacer()
                Button { model.reloadHistory() } label: { Label("Refresh", systemImage: "arrow.clockwise") }
            }
            TextField("Search by title", text: $query).textFieldStyle(.roundedBorder)
            if let err = model.historyError { Text(err) }
            let items = model.history.filter {
                $0.directory != model.folder || !model.active
            }.filter { query.isEmpty || $0.title.localizedCaseInsensitiveContains(query) }
            if items.isEmpty {
                Text(query.isEmpty ? "No recordings yet." : "No matching titles.")
                Spacer()
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 12) {
                        ForEach(items) { item in
                            VStack(alignment: .leading, spacing: 7) {
                                Text(item.title).font(.custom("Arial Bold", size: 16)).textSelection(.enabled)
                                Text(item.date.formatted(date: .abbreviated, time: .shortened)
                                    + (item.hasText ? "" : " · No transcribed text"))
                                    .font(.custom("Arial", size: 13)).foregroundStyle(.secondary)
                                HStack {
                                    if let text = item.transcript {
                                        Button("Open transcript") { NSWorkspace.shared.open(text) }
                                    }
                                    if let audio = item.audio {
                                        Button("Open audio") { NSWorkspace.shared.open(audio) }
                                    }
                                    Button("Finder") { NSWorkspace.shared.open(item.directory) }
                                }
                            }.padding(12).frame(maxWidth: .infinity, alignment: .leading)
                                .background(.white, in: RoundedRectangle(cornerRadius: 9))
                        }
                    }
                }
            }
        }.onAppear { model.reloadHistory() }
    }
}

struct WindowHook: NSViewRepresentable {
    let compact: Bool
    func makeNSView(context: Context) -> NSView { NSView() }
    func updateNSView(_ view: NSView, context: Context) {
        let compact = compact
        DispatchQueue.main.async {
            guard let window = view.window else { return }
            let target: NSWindow.Level = compact ? .floating : .normal
            guard window.level != target else { return }
            window.level = target
            window.setContentSize(compact ? NSSize(width: 460, height: 360) : NSSize(width: 940, height: 640))
        }
    }
}

struct Panel: View {
    @ObservedObject var model: Session
    @FocusState private var titleFocused: Bool

    var canStart: Bool {
        !model.active && !model.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    var body: some View {
        VStack(alignment: .leading, spacing: model.compact ? 10 : 18) {
            HStack {
                Image(nsImage: NSImage(named: "MellonLogo") ?? NSApp.applicationIconImage)
                    .resizable().scaledToFit().frame(width: model.compact ? 26 : 40, height: model.compact ? 26 : 40)
                    .accessibilityHidden(true)
                Text("Mellon").font(.custom("Arial Bold", size: model.compact ? 19 : 29))
                Spacer()
                Button(model.showHistory ? "Live" : "History") { model.showHistory.toggle() }
                Button(model.compact ? "Expand" : "Compact") { model.compact.toggle() }
                    .help(model.compact ? "Return to the full window" : "Keep a small window above other apps")
            }
            if model.showHistory {
                if model.active {
                    HStack {
                        Text(model.status).lineLimit(1)
                        Spacer()
                        Button("Stop & Save") { model.stop() }.disabled(model.saving)
                    }
                }
                HistoryView(model: model)
            } else {
                HStack(alignment: .bottom, spacing: 10) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Lecture title")
                        TextField("e.g. Edge Computing", text: $model.title)
                            .textFieldStyle(.roundedBorder).disabled(model.active)
                            .focused($titleFocused)
                            .onSubmit { if canStart { model.start() } }
                    }
                    Button(model.active ? "Stop & Save" : (model.compact ? "Start" : "Start Recording")) {
                        if model.active { model.stop() } else { model.start() }
                    }
                    .buttonStyle(.borderedProminent).tint(Color(red: 0.60, green: 0.82, blue: 1))
                    .foregroundStyle(.black).disabled(model.saving || (!model.active && !canStart))
                }
                HStack {
                    Label(model.status, systemImage: model.active ? "waveform.circle" : "circle")
                        .lineLimit(2)
                    Spacer(minLength: 4)
                    if let folder = model.folder, !model.active {
                        Button(model.compact ? "Finder" : "Show in Finder") { NSWorkspace.shared.open(folder) }
                    }
                }.padding(model.compact ? 7 : 12)
                    .background(Color.blue.opacity(0.09), in: RoundedRectangle(cornerRadius: 10))
                if !model.notice.isEmpty { Text(model.notice).lineLimit(3).textSelection(.enabled) }
                Text("Transcript").font(.custom("Arial Bold", size: model.compact ? 16 : 24))
                ScrollViewReader { reader in
                    ScrollView {
                        LazyVStack(alignment: .leading, spacing: 8) {
                            if model.segments.isEmpty {
                                Text(model.active ? "Waiting for the first block of text…" : "Your transcript will appear here.")
                            }
                            ForEach(model.segments.indices, id: \.self) { i in
                                Text(model.segments[i]).textSelection(.enabled).id(i)
                            }
                        }.frame(maxWidth: .infinity, alignment: .leading).padding(model.compact ? 10 : 16)
                    }.background(.white, in: RoundedRectangle(cornerRadius: 10))
                    .onChange(of: model.segments.count) { _, count in
                        if count > 0 { reader.scrollTo(count - 1, anchor: .bottom) }
                    }
                }
            }
        }
        .font(.custom("Arial", size: model.compact ? 13 : 16)).foregroundStyle(.black)
        .padding(model.compact ? 13 : 24)
        .frame(minWidth: model.compact ? 390 : 580, minHeight: model.compact ? 295 : 420)
        .background(Color(red: 0.95, green: 0.98, blue: 1))
        .background(WindowHook(compact: model.compact))
        .preferredColorScheme(.light)
        .onChange(of: model.titleFocusRequest) { _, _ in
            DispatchQueue.main.async { titleFocused = true }
        }
    }
}

@main
struct MellonApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) var delegate
    var body: some Scene {
        Window("Mellon", id: "mellon") {
            Panel(model: delegate.session)
                .onOpenURL { url in delegate.session.handle(url) }
        }.defaultSize(width: 940, height: 640)
    }
}
