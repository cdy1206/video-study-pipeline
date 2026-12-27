// 按原图像素高度分段识别，重叠区的文字只交给中心所在段。
import Foundation
import Vision
import ImageIO
let file = URL(fileURLWithPath: CommandLine.arguments[1])
guard let source = CGImageSourceCreateWithURL(file as CFURL, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {exit(2)}
let height = image.height
var rows = [[String:Any]]()
for y in stride(from:0,to:height,by:2200) {
    let top = max(0,y-128), end = min(height,y+2200+128)
    let box = CGRect(x:0,y:top,width:image.width,height:end-top)
    guard let piece = image.cropping(to:box) else {exit(3)}
    let read = VNRecognizeTextRequest()
    read.recognitionLevel = .accurate
    read.recognitionLanguages = ["zh-Hans", "en-US"]
    read.usesLanguageCorrection = false
    try VNImageRequestHandler(cgImage:piece,options:[:]).perform([read])
    for result in read.results ?? [] {
        guard let candidate = result.topCandidates(1).first else {continue}
        let rect = result.boundingBox
        let mid = top + Int((1-rect.midY)*CGFloat(end-top))
        if mid >= y && mid < y+2200 {
            rows.append(["x":Int(rect.minX*CGFloat(image.width)), "y":mid,
                         "confidence":candidate.confidence, "text":candidate.string])
        }
    }
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:rows))
