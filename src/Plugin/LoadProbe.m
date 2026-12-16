#import <Foundation/Foundation.h>

__attribute__((constructor))
static void ReederVocabLoadProbeInitialize(void) {
    @autoreleasepool {
        NSLog(@"[ReederVocabLoadProbe] initialized; version=0.1.0");
    }
}
