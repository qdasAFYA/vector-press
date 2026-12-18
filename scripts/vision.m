// Offline Apple Vision OCR, pixel coordinates in an upright input bitmap.
#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
#import <ImageIO/ImageIO.h>
#import <CoreText/CoreText.h>
int main(int argc,const char **argv) {
 @autoreleasepool {
  if(argc!=2) return 2;
  NSURL *url=[NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
  CGImageSourceRef src=CGImageSourceCreateWithURL((__bridge CFURLRef)url,NULL);
  if(!src) return 3;
  CGImageRef img=CGImageSourceCreateImageAtIndex(src,0,NULL);
  CFRelease(src);
  if(!img) return 4;
  double w=CGImageGetWidth(img),h=CGImageGetHeight(img);
  VNRecognizeTextRequest *req=[VNRecognizeTextRequest new];
  req.recognitionLevel=VNRequestTextRecognitionLevelAccurate;
  req.usesLanguageCorrection=NO;
  req.recognitionLanguages=@[@"zh-Hans",@"en-US"];
  req.minimumTextHeight=0.002;
  NSError *err=nil;
  VNImageRequestHandler *handler=[[VNImageRequestHandler alloc] initWithCGImage:img options:@{}];
  if (![handler performRequests:@[req] error:&err]) {
    fprintf(stderr,"%s\n",err.description.UTF8String);return 5;
  }
  NSMutableArray *rows=[NSMutableArray new];
  for(VNRecognizedTextObservation *o in req.results){
    VNRecognizedText *t=[o topCandidates:1].firstObject;
    if(!t || t.string.length==0)continue;
    CGRect b=o.boundingBox;
    NSString *face=[t.string canBeConvertedToEncoding:NSASCIIStringEncoding]?@"Arial":@"PingFang SC";
    CTFontRef f=CTFontCreateWithName((__bridge CFStringRef)face,100,NULL);
    NSAttributedString *a=[[NSAttributedString alloc] initWithString:t.string attributes:@{(__bridge NSString*)kCTFontAttributeName:(__bridge id)f}];
    CTLineRef line=CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)a);
    CGRect glyph=CTLineGetBoundsWithOptions(line,kCTLineBoundsUseGlyphPathBounds);
    if(CGRectIsEmpty(glyph))glyph=CGRectMake(0,0,MAX(40,60*t.string.length),80);
    [rows addObject:@{@"value":t.string,@"confidence":@(t.confidence),@"font":face,
       @"box":@[@(round(b.origin.x*w)),@(round((1-CGRectGetMaxY(b))*h)),@(round(b.size.width*w)),@(round(b.size.height*h))],
       @"slope":@((o.topRight.y-o.topLeft.y)*h/MAX(1,b.size.width*w)),
       @"metrics":@[@(glyph.origin.x),@(glyph.origin.y),@(glyph.size.width),@(glyph.size.height)]}];
    CFRelease(line);CFRelease(f);
  }
  CGImageRelease(img);
  NSData *data=[NSJSONSerialization dataWithJSONObject:rows options:0 error:&err];
  if(!data)return 6;
  fwrite(data.bytes,1,data.length,stdout);
 }
 return 0;
}
