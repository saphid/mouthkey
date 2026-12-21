import AVFoundation
import Vision

struct Alignment {
    let x, y, a, b: Double
    func smoothed(from last:Alignment?) -> Alignment {
        guard let p=last, hypot(p.x-x,p.y-y)<35 else { return self }
        return Alignment(x:0.6*x+0.4*p.x, y:0.6*y+0.4*p.y,
                         a:0.28*a+0.72*p.a, b:0.28*b+0.72*p.b)
    }
}

enum FrameError: String,Error {
    case missing = "Face the camera in good light."
    case multiple = "Keep only one face in view."
    case small = "Move closer to the camera."
    case edge = "Center your face in the camera."
}
final class Cropper {
    private var last:Alignment?
    func extract(_ buffer:CVPixelBuffer) throws -> [Float] {
        let request=VNDetectFaceLandmarksRequest()
        try VNImageRequestHandler(cvPixelBuffer:buffer,orientation:.up,options:[:]).perform([request])
        guard let faces=request.results, !faces.isEmpty else {throw FrameError.missing}
        guard faces.count==1 else {throw FrameError.multiple}
        guard let lm=faces[0].landmarks else {throw FrameError.missing}
        let width=CVPixelBufferGetWidth(buffer),height=CVPixelBufferGetHeight(buffer)
        func center(_ region:VNFaceLandmarkRegion2D?) throws -> CGPoint {
            guard let points=region?.pointsInImage(imageSize:CGSize(width:width,height:height)),
                  !points.isEmpty else {throw FrameError.missing}
            let n=Double(points.count)
            return CGPoint(x:points.reduce(0){$0+$1.x}/n, y:Double(height)-points.reduce(0){$0+$1.y}/n)
        }
        let eyes=try [center(lm.leftEye),center(lm.rightEye)].sorted{$0.x<$1.x}
        let mouth=try center(lm.outerLips)
        let dx=eyes[1].x-eyes[0].x, dy=eyes[1].y-eyes[0].y
        guard dx>36 else {throw FrameError.small}
        // The visual encoder expects ~54 pixels between eye centres at training scale.
        let t=Alignment(x:mouth.x,y:mouth.y,a:dx/54.3,b:dy/54.3).smoothed(from:last)
        last=t
        return try sample(buffer,t)
    }
    func sample(_ buffer:CVPixelBuffer,_ t:Alignment) throws -> [Float] {
        guard CVPixelBufferLockBaseAddress(buffer,.readOnly)==kCVReturnSuccess else {throw FrameError.missing}
        defer{ CVPixelBufferUnlockBaseAddress(buffer,.readOnly) }
        let format=CVPixelBufferGetPixelFormatType(buffer)
        let rgb=format==kCVPixelFormatType_32BGRA
        let videoRange=format==kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
        guard rgb || videoRange || format==kCVPixelFormatType_420YpCbCr8BiPlanarFullRange,
              let base=rgb ? CVPixelBufferGetBaseAddress(buffer) : CVPixelBufferGetBaseAddressOfPlane(buffer,0)
            else {throw FrameError.missing}
        let src=base.assumingMemoryBound(to:UInt8.self)
        let stride=rgb ? CVPixelBufferGetBytesPerRow(buffer) : CVPixelBufferGetBytesPerRowOfPlane(buffer,0)
        let maxX=CVPixelBufferGetWidth(buffer)-2, maxY=CVPixelBufferGetHeight(buffer)-2
        let step=rgb ? 4 : 1
        func luma(_ i:Int)->Float {
            if rgb {return Float(src[i])*0.114 + Float(src[i+1])*0.587 + Float(src[i+2])*0.299}
            if videoRange {return max(0,min(255,(Float(src[i])-16)*255/219))}
            return Float(src[i])
        }
        guard t.a.isFinite,t.b.isFinite,t.x>=0,t.y>=0,t.x<=Double(maxX),t.y<=Double(maxY)
            else {throw FrameError.edge}
        var crop=[Float](repeating:0,count:88*88)
        for row in 0..<88 {
            let v=Double(row)-43.5
            for col in 0..<88 {
                let u=Double(col)-43.5
                let x=min(Double(maxX),max(0,t.x+t.a*u-t.b*v))
                let y=min(Double(maxY),max(0,t.y+t.b*u+t.a*v))
                let i=Int(y)*stride+Int(x)*step
                let fx=Float(x-Double(Int(x))), fy=Float(y-Double(Int(y)))
                let top=luma(i)*(1-fx)+luma(i+step)*fx
                let bottom=luma(i+stride)*(1-fx)+luma(i+stride+step)*fx
                crop[row*88+col]=((top*(1-fy)+bottom*fy)/255-0.421)/0.165
            }
        }
        return crop
    }
}

struct Clip {
    static let limit=450
    var frames=[Float]()
    var start:Double?
    var lastTime:Double?
    var count:Int { frames.count/(88*88) }
    mutating func add(_ crop:[Float], at seconds:Double) throws {
        guard seconds.isFinite,crop.count==7744 else {throw Failure("Invalid video frame.")}
        if let prev=lastTime, seconds<prev || seconds-prev>0.50 { throw Failure("Lost the face or camera. Please try again.") }
        if start==nil {start=seconds}
        lastTime=seconds
        let destination=min(Clip.limit,Int(((seconds-start!)*25).rounded())+1)
        if destination<=count {return}
        while count<destination {frames.append(contentsOf:crop)}
    }
}

func replay(_ path: URL, reader:Reader, start:Double=0, duration:Double=18) async throws -> (String,Int) {
    guard start.isFinite,duration.isFinite,start>=0,(0.48...18).contains(duration)
        else {throw Failure("Supply a valid start and 0.48 to 18 seconds of video.")}
    let asset=AVURLAsset(url:path)
    guard let track=try await asset.loadTracks(withMediaType:.video).first else {throw Failure("No video track.")}
    let source=try AVAssetReader(asset:asset)
    source.timeRange=CMTimeRange(start:CMTime(seconds:start,preferredTimescale:600),
                                 duration:CMTime(seconds:duration,preferredTimescale:600))
    let out=AVAssetReaderTrackOutput(track:track,outputSettings:[
        kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_420YpCbCr8BiPlanarFullRange])
    source.add(out)
    guard source.startReading() else {throw Failure("Video could not be decoded.")}
    let cropper=Cropper()
    var clip=Clip()
    while clip.count<Clip.limit, let sample=out.copyNextSampleBuffer() {
        try autoreleasepool {
            guard let frame=CMSampleBufferGetImageBuffer(sample) else {return}
            do {
                let crop=try cropper.extract(frame)
                try clip.add(crop,at:CMSampleBufferGetPresentationTimeStamp(sample).seconds)
            } catch FrameError.missing {return}
        }
    }
    if let error=source.error {throw error}
    guard clip.count>=12 else {throw Failure("No usable face track.")}
    return try (reader.predict(clip.frames),clip.count)
}
