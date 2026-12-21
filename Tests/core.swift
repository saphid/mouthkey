import Foundation
func testBasics() throws {
    let tokens=["<blank>","<unk>","▁I","▁LIKE","▁YOU","<eos>"]
    precondition(decode([2,2,3,0,3,4,5],pieces:tokens)=="I like like you")
    precondition(decode([0,1,5],pieces:tokens).isEmpty)
    var clip=Clip()
    let pixels=[Float](repeating:0,count:7744)
    for n in 0..<30 {try clip.add(pixels,at:Double(n)/30)}
    precondition(clip.count==25)
    do {
        try clip.add(pixels,at:2)
        preconditionFailure("Sampling accepted a lost face.")
    } catch is Failure {}
    for n in 30..<610 {try clip.add(pixels,at:Double(n)/30)}
    precondition(clip.count==450)
    print("Resampling, dropouts, take limit and CTC passed")
}
