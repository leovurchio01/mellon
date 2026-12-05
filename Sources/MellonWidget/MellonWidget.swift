import SwiftUI
import WidgetKit

private struct MellonEntry: TimelineEntry {
    let date: Date
}

private struct MellonProvider: TimelineProvider {
    func placeholder(in context: Context) -> MellonEntry {
        MellonEntry(date: .now)
    }

    func getSnapshot(in context: Context, completion: @escaping (MellonEntry) -> Void) {
        completion(MellonEntry(date: .now))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<MellonEntry>) -> Void) {
        completion(Timeline(entries: [MellonEntry(date: .now)], policy: .never))
    }
}

private enum MellonRoute {
    static let open = URL(string: "mellon://open")!
    static let live = URL(string: "mellon://live")!
    static let new = URL(string: "mellon://new")!
    static let stop = URL(string: "mellon://stop")!
}

private struct MellonWidgetView: View {
    @Environment(\.widgetFamily) private var family

    private let blue = Color(red: 0.06, green: 0.28, blue: 0.65)
    private let ink = Color(red: 0.04, green: 0.12, blue: 0.26)
    private let ice = Color(red: 0.92, green: 0.96, blue: 1)
    private var small: Bool { family == .systemSmall }

    var body: some View {
        VStack(alignment: .leading, spacing: small ? 10 : 11) {
            HStack(spacing: 8) {
                Image(systemName: "waveform")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundStyle(.white)
                    .frame(width: 30, height: 30)
                    .background(blue, in: RoundedRectangle(cornerRadius: 8))
                    .accessibilityHidden(true)
                Text("Mellon")
                    .font(.system(size: small ? 16 : 19, weight: .bold))
                    .lineLimit(1)
            }
            if small {
                Text("New lecture")
                    .font(.system(size: 14, weight: .semibold))
                Text("Open Mellon to name your lecture and start.")
                    .font(.caption)
                    .foregroundStyle(ink.opacity(0.75))
                Spacer(minLength: 0)
            } else {
                if family == .systemLarge {
                    Text("Record a lecture")
                        .font(.title2.bold())
                    Text("Give your lecture a title and follow its transcript live in the Mellon window.")
                        .font(.subheadline)
                        .foregroundStyle(ink.opacity(0.76))
                    Spacer(minLength: 3)
                }

                HStack(spacing: 7) {
                    action("New", icon: "plus", url: MellonRoute.new,
                           accessibilityTitle: "New recording: enter the title in Mellon")
                    action("Live", icon: "text.bubble", url: MellonRoute.live,
                           accessibilityTitle: "Open live transcription in Mellon")
                    action("Stop", icon: "stop.fill", url: MellonRoute.stop,
                           accessibilityTitle: "Stop and save the current recording")
                }
                if family != .systemLarge {
                    Text("Enter the title and see the live transcript in Mellon.")
                        .font(.caption)
                        .foregroundStyle(ink.opacity(0.75))
                        .lineLimit(2)
                }
                Spacer(minLength: 0)
            }
        }
        .foregroundStyle(ink)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .containerBackground(ice, for: .widget)
        .widgetURL(small ? MellonRoute.new : MellonRoute.open)
    }

    private func action(_ title: String, icon: String, url: URL, accessibilityTitle: String) -> some View {
        Link(destination: url) {
            Label(title, systemImage: icon)
                .font(.system(size: 12, weight: .semibold))
                .lineLimit(1)
                .minimumScaleFactor(0.76)
                .padding(.horizontal, 4)
                .frame(maxWidth: .infinity, minHeight: 34)
                .background(.white, in: RoundedRectangle(cornerRadius: 9))
        }
        .foregroundStyle(blue)
        .accessibilityLabel(accessibilityTitle)
    }
}

struct MellonWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "Mellon", provider: MellonProvider()) { _ in
            MellonWidgetView()
        }
        .configurationDisplayName("Mellon")
        .description("Start a lecture, open its live transcript, or stop and save a recording.")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge])
    }
}

@main
struct MellonWidgetBundle: WidgetBundle {
    var body: some Widget { MellonWidget() }
}
