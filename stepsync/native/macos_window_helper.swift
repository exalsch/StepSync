import Foundation
import CoreGraphics
import ScreenCaptureKit
import ImageIO
import UniformTypeIdentifiers

struct EncodedWindow: Codable {
    let id: Int
    let owner_name: String
    let title: String
    let bundle_identifier: String
    let left: Int
    let top: Int
    let width: Int
    let height: Int
}

enum HelperError: LocalizedError {
    case invalidArguments(String)
    case windowNotFound(Int)
    case imageDestinationUnavailable
    case imageFinalizeFailed

    var errorDescription: String? {
        switch self {
        case .invalidArguments(let message):
            return message
        case .windowNotFound(let windowID):
            return "The selected window \(windowID) is no longer available."
        case .imageDestinationUnavailable:
            return "Could not create the output image destination."
        case .imageFinalizeFailed:
            return "Could not finalize the captured PNG image."
        }
    }
}

@main
struct StepSyncMacOSWindowHelper {
    static func main() async {
        do {
            let arguments = Array(CommandLine.arguments.dropFirst())
            guard let command = arguments.first else {
                throw HelperError.invalidArguments("Missing helper command.")
            }

            switch command {
            case "list-windows":
                try await listWindows()
            case "preflight-permission":
                try printPermissionResult(CGPreflightScreenCaptureAccess())
            case "request-permission":
                try printPermissionResult(CGRequestScreenCaptureAccess())
            case "capture-window":
                guard arguments.count == 3, let windowID = UInt32(arguments[1]) else {
                    throw HelperError.invalidArguments("Usage: capture-window <window-id> <output-path>")
                }
                try await captureWindow(windowID: windowID, outputPath: arguments[2])
            default:
                throw HelperError.invalidArguments("Unknown helper command: \(command)")
            }
        } catch {
            fputs("\(error.localizedDescription)\n", stderr)
            Foundation.exit(1)
        }
    }

    static func listWindows() async throws {
        let options: CGWindowListOption = [.optionOnScreenOnly, .excludeDesktopElements]
        let items = CGWindowListCopyWindowInfo(options, kCGNullWindowID) as? [[String: Any]] ?? []
        let windows = items.compactMap { item -> EncodedWindow? in
            let layer = item[kCGWindowLayer as String] as? Int ?? 0
            guard layer == 0 else {
                return nil
            }

            let ownerName = item[kCGWindowOwnerName as String] as? String ?? ""
            let title = item[kCGWindowName as String] as? String ?? ""
            let windowID = item[kCGWindowNumber as String] as? Int ?? 0
            let bounds = item[kCGWindowBounds as String] as? [String: Any] ?? [:]
            let left = Int(bounds["X"] as? Double ?? 0)
            let top = Int(bounds["Y"] as? Double ?? 0)
            let width = Int(bounds["Width"] as? Double ?? 0)
            let height = Int(bounds["Height"] as? Double ?? 0)

            guard !ownerName.isEmpty else {
                return nil
            }
            guard width >= 80, height >= 80 else {
                return nil
            }

            return EncodedWindow(
                id: windowID,
                owner_name: ownerName,
                title: title,
                bundle_identifier: "",
                left: left,
                top: top,
                width: width,
                height: height
            )
        }

        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let data = try encoder.encode(windows)
        if let output = String(data: data, encoding: .utf8) {
            print(output)
        }
    }

    static func captureWindow(windowID: UInt32, outputPath: String) async throws {
        let content = try await loadShareableContent()
        guard let window = content.windows.first(where: { $0.windowID == windowID }) else {
            throw HelperError.windowNotFound(Int(windowID))
        }

        let filter = SCContentFilter(desktopIndependentWindow: window)
        let configuration = SCStreamConfiguration()
        configuration.width = max(Int(window.frame.width), 1)
        configuration.height = max(Int(window.frame.height), 1)

        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: configuration)
        let url = URL(fileURLWithPath: outputPath) as CFURL
        guard let destination = CGImageDestinationCreateWithURL(url, UTType.png.identifier as CFString, 1, nil) else {
            throw HelperError.imageDestinationUnavailable
        }

        CGImageDestinationAddImage(destination, image, nil)
        guard CGImageDestinationFinalize(destination) else {
            throw HelperError.imageFinalizeFailed
        }
    }

    static func loadShareableContent() async throws -> SCShareableContent {
        if #available(macOS 14.0, *) {
            return try await SCShareableContent.current
        }
        return try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
    }

    static func printPermissionResult(_ granted: Bool) throws {
        let data = try JSONSerialization.data(withJSONObject: ["granted": granted], options: [.prettyPrinted, .sortedKeys])
        if let output = String(data: data, encoding: .utf8) {
            print(output)
        }
    }
}
