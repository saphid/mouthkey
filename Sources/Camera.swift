import AVFoundation
import Foundation

// A fresh session owns one take. All frame state is confined to its capture queue.
final class Camera: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    private let queue=DispatchQueue(label:"MouthKey.camera",qos:.userInitiated)
    private let session=AVCaptureSession()
    private let cropper=Cropper()
    private var clip=Clip()
    private var last:Double?
    private var stopped=false
    private var waiting=false
    private var nextDraft=29
    var status: ((Int,String)->Void)?
    var thumb: ((CGImage)->Void)?
    var draft: (([Float])->Void)?
    var finished: ((Result<[Float],Error>)->Void)?
    func start() {
        queue.async { [self] in
            guard !stopped else { return }
            do {
                guard let device=AVCaptureDevice.default(for:.video) else {
                    throw Failure("No camera found. Connect a camera and retry.")
                }
                let input=try AVCaptureDeviceInput(device:device)
                let out=AVCaptureVideoDataOutput()
                out.alwaysDiscardsLateVideoFrames=true
                out.videoSettings=[kCVPixelBufferPixelFormatTypeKey as String:
                                    kCVPixelFormatType_420YpCbCr8BiPlanarFullRange]
                out.setSampleBufferDelegate(self,queue:queue)
                guard session.canAddInput(input) else {throw Failure("Cannot use this camera.")}
                session.addInput(input)
                if session.canSetSessionPreset(.vga640x480) {session.sessionPreset = .vga640x480}
                guard session.canAddOutput(out) else {throw Failure("No compatible video output.")}
                session.addOutput(out)
                session.startRunning()
                guard session.isRunning else {throw Failure("Camera unavailable. Close other camera apps and retry.")}
                queue.asyncAfter(deadline:.now()+8) { [weak self] in
                    guard let self,!self.stopped,self.clip.count==0 else {return}
                    self.close(.failure(Failure("No face found. Center your face in good light.")))
                }
                queue.asyncAfter(deadline:.now()+26) { [weak self] in
                    guard let self,!self.stopped else {return}
                    self.close(.failure(Failure("Camera timed out. Please retry.")))
                }
            } catch { close(.failure(error)) }
        }
    }
    func finish(cancel:Bool=false) {
        queue.async { [self] in
            if cancel { close(.failure(Failure("Cancelled."))) }
            else if clip.count<12 { close(.failure(Failure("Too short. Mouth a full phrase and try again."))) }
            else { close(.success(clip.frames)) }
        }
    }
    func draftDone() { queue.async {self.waiting=false} }
    private func close(_ result:Result<[Float],Error>) {
        guard !stopped else {return}
        stopped=true
        if session.isRunning {session.stopRunning()}
        session.outputs.compactMap{$0 as? AVCaptureVideoDataOutput}.forEach {
            $0.setSampleBufferDelegate(nil,queue:nil)
        }
        clip=Clip()
        DispatchQueue.main.async { [self] in finished?(result) }
    }
    func captureOutput(_ output:AVCaptureOutput,didOutput sample:CMSampleBuffer,
                       from connection:AVCaptureConnection) {
        guard !stopped,let image=CMSampleBufferGetImageBuffer(sample) else {return}
        let t=CMSampleBufferGetPresentationTimeStamp(sample).seconds
        guard t.isFinite else {return}
        if let last, t-last<0.026 {return}
        last=t
        do {
            let crop=try cropper.extract(image)
            try clip.add(crop,at:t)
            let n=clip.count
            if n>=Clip.limit {finish();return}
            if n>=nextDraft && !waiting {
                waiting=true
                nextDraft=n+28
                let snapshot=clip.frames
                DispatchQueue.main.async { [weak self] in self?.draft?(snapshot) }
            }
            if n%4==0 || n==1 {
                let gray=Data(crop.map { UInt8(clamping:Int(($0*0.165+0.421)*255)) })
                if let provider=CGDataProvider(data:gray as CFData),
                   let image=CGImage(width:88,height:88,bitsPerComponent:8,bitsPerPixel:8,
                    bytesPerRow:88,space:CGColorSpaceCreateDeviceGray(),bitmapInfo:[],
                    provider:provider,decode:nil,shouldInterpolate:true,intent:.defaultIntent) {
                    DispatchQueue.main.async { [weak self] in self?.thumb?(image) }
                }
            }
            if n%3==0 || n==1 {
                DispatchQueue.main.async { [weak self] in self?.status?(n,"Reading lips") }
            }
        } catch let e as FrameError {
            if e == .multiple || (clip.lastTime.map{t-$0>0.5} ?? false) {
                queue.async { self.close(.failure(Failure(e.rawValue+" Take discarded."))) }
            } else {
                let n=clip.count
                DispatchQueue.main.async { [weak self] in self?.status?(n,e.rawValue) }
            }
        } catch { queue.async { self.close(.failure(error)) } }
    }
}
