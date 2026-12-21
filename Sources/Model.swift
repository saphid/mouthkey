import Foundation
import CryptoKit

struct Failure: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}
enum ModelFiles {
    static let folder = FileManager.default.urls(for: .applicationSupportDirectory,
                            in: .userDomainMask)[0].appendingPathComponent("MouthKey/AutoAVSR")
    static let revision = "9359b251b8d9b8e2d63bada99013bb92eee3b087"
    static let card = URL(string: "https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx")!
    static let files = [
        ("tokens.json","97f0f20cfebadaf51f7cdb9e7a26835fa0fbd6a956701434e899a4f9934d979c"),
        ("lipread_ctc.int8.onnx","da02d72ee472eb3d7d50f7dd309bfe81973acb4cac8bb770dd86aa97872f195b")
    ]
    static var installed: Bool {
        files.allSatisfy { FileManager.default.fileExists(atPath: folder.appendingPathComponent($0.0).path) }
    }
    static func matches(_ file: URL, _ digest: String) -> Bool {
        guard let bytes = try? Data(contentsOf: file, options: .mappedIfSafe) else { return false }
        return SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined() == digest
    }
    private static func fetch(_ session:URLSession,_ url:URL,_ watcher:ProgressDelegate)
        async throws -> (URL,URLResponse) {
        for attempt in 0...2 {
            try Task.checkCancellation()
            do {
                let pair=try await session.download(from:url,delegate:watcher)
                if let code=(pair.1 as? HTTPURLResponse)?.statusCode,
                   (500...599).contains(code),attempt<2 {
                    try? FileManager.default.removeItem(at:pair.0)
                } else {return pair}
            } catch let error as URLError {
                let retryable:[URLError.Code]=[.timedOut,.networkConnectionLost,.cannotConnectToHost,.notConnectedToInternet]
                if !retryable.contains(error.code) || attempt==2 {throw error}
            }
            try await Task.sleep(nanoseconds:UInt64(attempt+1)*1_000_000_000)
        }
        throw Failure("The model server did not respond.")
    }
    static func install(at root: URL = folder, progress: @escaping (Double)->Void) async throws {
        let fm = FileManager.default
        try fm.createDirectory(at:root, withIntermediateDirectories:true)
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 60
        config.timeoutIntervalForResource = 1800
        let session = URLSession(configuration:config)
        defer { session.invalidateAndCancel() }
        for (name,digest) in files {
            let dest = root.appendingPathComponent(name)
            try Task.checkCancellation()
            if matches(dest,digest) { continue }
            let values=try root.resourceValues(forKeys:[.volumeAvailableCapacityForImportantUsageKey])
            if let space=values.volumeAvailableCapacityForImportantUsage,space<240_000_000 {
                throw Failure("Free at least 240 MB, then try the download again.")
            }
            let url = card.appendingPathComponent("resolve/\(revision)/\(name)")
            let watcher = ProgressDelegate { fraction in
                if name.hasSuffix("onnx") { progress(fraction) }
            }
            let (tmp,res) = try await fetch(session,url,watcher)
            defer { try? fm.removeItem(at:tmp) }
            try Task.checkCancellation()
            guard (res as? HTTPURLResponse)?.statusCode == 200,
                  res.url?.scheme == "https", matches(tmp,digest) else {
                throw Failure("Download did not match the published model. Check your connection and retry.")
            }
            if fm.fileExists(atPath:dest.path) {
                _ = try fm.replaceItemAt(dest,withItemAt:tmp)
            } else { try fm.moveItem(at:tmp,to:dest) }
        }
    }
}
final class ProgressDelegate: NSObject, URLSessionDownloadDelegate, @unchecked Sendable {
    let update: (Double)->Void
    init(_ block:@escaping(Double)->Void){ update = block }
    func urlSession(_ session:URLSession,downloadTask:URLSessionDownloadTask,
                    didFinishDownloadingTo location:URL) {}
    func urlSession(_ session:URLSession,downloadTask:URLSessionDownloadTask,
                    didWriteData bytesWritten:Int64,totalBytesWritten:Int64,
                    totalBytesExpectedToWrite:Int64) {
        guard totalBytesWritten<=204_000_000 else {downloadTask.cancel();return}
        update(min(1,Double(totalBytesWritten)/203357712))
    }
}

func decode(_ ids:[Int32], pieces:[String]) -> String {
    var last:Int32 = -1
    var text = ""
    for id in ids {
        if id != last, id > 1, id < pieces.count-1 { text += pieces[Int(id)] }
        last = id
    }
    let words = text.replacingOccurrences(of:"▁",with:" ").lowercased().split(separator:" ")
    let sentence = words.map { word in
        word == "i" || word.hasPrefix("i'") ? "I"+String(word.dropFirst()) : String(word)
    }.joined(separator:" ")
    return sentence.prefix(1).uppercased() + sentence.dropFirst()
}

// The handle and vocabulary are immutable. ONNX sessions support concurrent Run calls.
final class Reader: @unchecked Sendable {
    let handle: UnsafeMutableRawPointer
    let pieces: [String]
    init(_ root:URL = ModelFiles.folder) throws {
        for (name,digest) in ModelFiles.files {
            guard ModelFiles.matches(root.appendingPathComponent(name),digest)
            else { throw Failure("The saved model is missing or damaged. Download it again.") }
        }
        pieces = try JSONDecoder().decode([String].self,
                    from:Data(contentsOf:root.appendingPathComponent("tokens.json")))
        guard pieces.count==5049 else { throw Failure("Invalid vocabulary.") }
        var err = [CChar](repeating:0,count:512)
        guard let model = mk_open(root.appendingPathComponent("lipread_ctc.int8.onnx").path,&err)
        else { throw Failure(String(cString:err)) }
        handle=model
    }
    deinit { mk_close(handle) }
    func predict(_ frames: [Float]) throws -> String {
        let n=frames.count/(88*88)
        guard (1...500).contains(n), frames.count==n*88*88 else { throw Failure("Invalid clip length.") }
        var ids=[Int32](repeating:0,count:n)
        var err=[CChar](repeating:0,count:512)
        guard mk_run(handle,frames,Int32(n),&ids,&err) != 0 else { throw Failure(String(cString:err)) }
        return decode(ids,pieces:pieces)
    }
}
