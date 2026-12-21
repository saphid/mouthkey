import Foundation
@main struct TestMain {
    static func main() async throws {
        try testBasics()
        let args=CommandLine.arguments
        let root=URL(fileURLWithPath:args[1])
        if args.contains("--download") {try await ModelFiles.install(at:root){ _ in }}
        let model=try Reader(root)
        print("Loaded",model.pieces.count)
        if args.count>2 && args[2] != "--download" {
            let (text,n)=try await replay(URL(fileURLWithPath:args[2]), reader:model,
                start:args.count>3 ? Double(args[3])! : 0,duration:args.count>4 ? Double(args[4])! : 18)
            print("Frames",n,"Transcript",text)
        }
    }
}
