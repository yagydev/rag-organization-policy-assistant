// On-device text recognition (macOS Vision). Nothing leaves this computer.
// Usage: ocr FILE [PDF page numbers...]  -> JSON [{"page_number": 1, "text": "..."}]
import AppKit
import PDFKit
import Vision

func recognize(_ image: CGImage) throws -> String {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}

let arguments = Array(CommandLine.arguments.dropFirst())
let url = URL(fileURLWithPath: arguments[0])
var pages: [[String: Any]] = []
do {
    if url.pathExtension.lowercased() == "pdf" {
        guard let document = PDFDocument(url: url) else { exit(1) }
        for number in arguments.dropFirst().compactMap({ Int($0) }) {
            guard let page = document.page(at: number - 1) else { continue }
            let box = page.bounds(for: .mediaBox)
            let size = NSSize(width: box.width * 2, height: box.height * 2)
            var rect = NSRect(origin: .zero, size: size)
            guard let image = page.thumbnail(of: size, for: .mediaBox)
                .cgImage(forProposedRect: &rect, context: nil, hints: nil) else { continue }
            pages.append(["page_number": number, "text": try recognize(image)])
        }
    } else {
        var rect = NSRect.zero
        guard let image = NSImage(contentsOf: url)?.cgImage(forProposedRect: &rect, context: nil, hints: nil)
        else { exit(1) }
        pages.append(["page_number": 1, "text": try recognize(image)])
    }
    print(String(data: try JSONSerialization.data(withJSONObject: pages), encoding: .utf8)!)
} catch {
    exit(1)
}
