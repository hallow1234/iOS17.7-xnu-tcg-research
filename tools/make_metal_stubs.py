#!/usr/bin/env python3
"""Generate MINIMAL Apple framework stubs for OFFLINE compile-capability testing.

Written into the same shim tree as make_darwin_libc_shim.py. These declare only
the Objective-C types/selectors the REAL, UNMODIFIED guest sources reference.
Every symbol stays undefined and is left to the guest dyld.

BOUNDARY: ABI approximations, NOT an iOS SDK, NOT a runtime. Compile success
does NOT mean loadable or runnable. No project source is modified.
"""
from pathlib import Path

F = {}

F['Foundation/Foundation.h'] = r'''/* Minimal Foundation declarations for compile probing ONLY. */
#ifndef QM_DSHIM_FOUNDATION_H
#define QM_DSHIM_FOUNDATION_H
#include <stddef.h>
#include <stdint.h>

typedef signed char BOOL;
#define YES ((BOOL)1)
#define NO  ((BOOL)0)
typedef unsigned char Boolean;
typedef unsigned long NSUInteger;
typedef long NSInteger;
typedef long CFIndex;
typedef unsigned long CFTypeID;
typedef uint32_t CFStringEncoding;
typedef double NSTimeInterval;

typedef struct objc_class *Class;
typedef struct objc_object { Class isa; } *id;
typedef struct objc_selector *SEL;
#ifndef nil
#define nil nullptr
#endif
#ifndef Nil
#define Nil nullptr
#endif

typedef const void *CFTypeRef;
typedef const struct __CFString *CFStringRef;
typedef const struct __CFAllocator *CFAllocatorRef;
typedef const struct __CFDictionary *CFDictionaryRef;
typedef struct __CFDictionary *CFMutableDictionaryRef;
typedef const struct __CFBoolean *CFBooleanRef;
typedef const struct __CFArray *CFArrayRef;
typedef const struct __CFNumber *CFNumberRef;
typedef const struct __CFData *CFDataRef;
typedef double CFAbsoluteTime;

#define kCFStringEncodingUTF8 ((CFStringEncoding)0x08000100u)
extern const CFAllocatorRef kCFAllocatorDefault;
extern CFBooleanRef kCFBooleanFalse;
extern CFBooleanRef kCFBooleanTrue;
extern CFStringRef kCFPreferencesCurrentApplication;

#ifdef __cplusplus
extern "C" {
#endif
CFTypeID CFGetTypeID(CFTypeRef);
CFTypeID CFStringGetTypeID(void);
Boolean CFStringGetCString(CFStringRef, char *, CFIndex, CFStringEncoding);
void CFRelease(CFTypeRef);
void CFRetain(CFTypeRef);
void CFPreferencesSetAppValue(CFStringRef, CFTypeRef, CFStringRef);
id objc_msgSend(id, SEL, ...);
id objc_msgSendSuper2(void *, SEL, ...);
SEL sel_registerName(const char *);
Class objc_getClass(const char *);
Class object_getClass(id);
int objc_sync_enter(id);
int objc_sync_exit(id);
#ifdef __cplusplus
}
#endif

#define CFSTR(s) ((CFStringRef)__builtin___CFStringMakeConstantString("" s ""))

@class NSString;
@class NSException;
@class NSArray;
@class NSDictionary;
@class NSNumber;
@class NSData;
@class NSError;
@class NSMethodSignature;
@class NSInvocation;
@class Protocol;

__attribute__((objc_root_class))
@interface NSObject
+ (instancetype)alloc;
- (instancetype)init;
+ (Class)class;
- (Class)class;
- (NSString *)name;
- (BOOL)conformsToProtocol:(Protocol *)protocol;
- (BOOL)respondsToSelector:(SEL)selector;
- (BOOL)isKindOfClass:(Class)cls;
- (NSString *)description;
- (NSUInteger)hash;
- (BOOL)isEqual:(id)object;
@end

@interface NSString : NSObject
@property (nonatomic, readonly) const char *UTF8String;
@property (nonatomic, readonly) NSUInteger length;
+ (instancetype)stringWithUTF8String:(const char *)s;
@end

@interface NSException : NSObject
@property (nonatomic, readonly) NSString *reason;
+ (void)raise:(NSString *)name format:(NSString *)format, ...;
@end

@interface NSMethodSignature : NSObject
+ (NSMethodSignature *)signatureWithObjCTypes:(const char *)types;
@property (nonatomic, readonly) NSUInteger methodReturnLength;
@property (nonatomic, readonly) const char *methodReturnType;
@property (nonatomic, readonly) NSUInteger numberOfArguments;
@property (nonatomic, readonly) NSUInteger frameLength;
- (const char *)getArgumentTypeAtIndex:(NSUInteger)idx;
@end

@interface NSInvocation : NSObject
@property (nonatomic, readonly) NSMethodSignature *methodSignature;
@property (nonatomic) SEL selector;
- (void)setReturnValue:(void *)retLoc;
- (void)getReturnValue:(void *)retLoc;
- (void)setArgument:(void *)argLoc atIndex:(NSInteger)idx;
- (void)getArgument:(void *)argLoc atIndex:(NSInteger)idx;
- (void)invoke;
- (void)invokeWithTarget:(id)target;
@end
#endif
'''

F['objc/runtime.h'] = r'''/* Minimal objc runtime declarations for compile probing ONLY. */
#ifndef QM_DSHIM_OBJC_RUNTIME_H
#define QM_DSHIM_OBJC_RUNTIME_H
#include <stddef.h>
#include <stdint.h>
typedef struct objc_class *Class;
typedef struct objc_object *id;
typedef struct objc_selector *SEL;
typedef struct objc_method *Method;
/* Protocol is an Objective-C class in the real iOS SDK (@class Protocol),
   NOT a C struct typedef. Keep both headers consistent. */
@class Protocol;
typedef id (*IMP)(id, SEL, ...);
typedef unsigned int objc_assoc_policy_t;
struct objc_method_description { SEL name; char *types; };
typedef struct objc_method_description objc_method_description;
#ifdef __cplusplus
extern "C" {
#endif
Class object_getClass(id);
Class objc_getClass(const char *);
const char *class_getName(Class);
Class class_getSuperclass(Class);
Method class_getInstanceMethod(Class, SEL);
Method class_getClassMethod(Class, SEL);
IMP class_getMethodImplementation(Class, SEL);
BOOL_QM_PLACEHOLDER
const char *method_getTypeEncoding(Method);
SEL method_getName(Method);
IMP method_getImplementation(Method);
IMP method_setImplementation(Method, IMP);
const char *sel_getName(SEL);
SEL sel_registerName(const char *);
BOOL class_addMethod(Class, SEL, IMP, const char *);
BOOL class_conformsToProtocol(Class, Protocol *);
Protocol *objc_getProtocol(const char *);
struct objc_method_description protocol_getMethodDescription(Protocol *, SEL, BOOL, BOOL);
id objc_msgSend(id, SEL, ...);
id objc_msgSendSuper2(void *, SEL, ...);
int objc_sync_enter(id);
int objc_sync_exit(id);
void objc_setAssociatedObject(id, const void *, id, objc_assoc_policy_t);
id objc_getAssociatedObject(id, const void *);
Class objc_allocateClassPair(Class, const char *, size_t);
void objc_registerClassPair(Class);
#ifdef __cplusplus
}
#endif
#endif
'''

# BOOL comes from Foundation; make runtime.h self-contained for the (rare) case
# it is included alone, but prefer Foundation's definition.
F['objc/runtime.h'] = F['objc/runtime.h'].replace(
    'BOOL_QM_PLACEHOLDER',
    '#ifndef QM_DSHIM_OBJC_BOOL_DEFINED\n'
    '#define QM_DSHIM_OBJC_BOOL_DEFINED\n'
    '#ifndef QM_DSHIM_FOUNDATION_H\n'
    'typedef signed char BOOL;\n'
    '#define YES ((BOOL)1)\n'
    '#define NO  ((BOOL)0)\n'
    '#endif\n'
    '#endif')

MTL_PROTOCOLS = [
    'MTLDevice', 'MTLTexture', 'MTLBuffer', 'MTLResource',
    'MTLCommandQueue', 'MTLCommandBuffer', 'MTLRRenderCommandEncoder_PLACEHOLDER',
    'MTLBlitCommandEncoder', 'MTLComputeCommandEncoder', 'MTLCommandEncoder',
    'MTLLibrary', 'MTLFunction', 'MTLRenderPipelineState',
    'MTLComputePipelineState', 'MTLSamplerState', 'MTLDepthStencilState',
    'MTLHeap', 'MTLFence', 'MTLEvent', 'MTLSharedEvent',
]
MTL_PROTOCOLS = [p.replace('MTLRRenderCommandEncoder_PLACEHOLDER',
                           'MTLRenderCommandEncoder') for p in MTL_PROTOCOLS]

metal_lines = [
    '/* Minimal Metal protocol declarations for compile probing ONLY.',
    '   Real Metal.framework headers are NOT in the tree. These declare the',
    '   protocol OBJECTS only (no methods), so @protocol(MTLxxx) type-checks.',
    '   Every _OBJC_PROTOCOL_$_MTLxxx symbol stays undefined for guest dyld. */',
    '#ifndef QM_DSHIM_METAL_H',
    '#define QM_DSHIM_METAL_H',
    '#import <Foundation/Foundation.h>',
    '#include <stdint.h>',
    '#include <stddef.h>',
    '',
    'typedef unsigned long MTLPixelFormat;',
    'typedef unsigned long MTLTextureType;',
    'typedef unsigned long MTLStorageMode;',
    'typedef unsigned long MTLCPUCacheMode;',
    'typedef unsigned long MTLResourceOptions;',
    'typedef unsigned long MTLPrimitiveType;',
    'typedef unsigned long MTLBlendFactor;',
    'typedef unsigned long MTLCompareFunction;',
    'typedef unsigned long MTLLoadAction;',
    'typedef unsigned long MTLStoreAction;',
    'typedef unsigned long MTLFeatureSet;',
    'typedef unsigned long MTLLanguageVersion;',
    'typedef unsigned long MTLCommandBufferStatus;',
    'typedef unsigned long MTLSize;',
    'struct MTLOrigin { NSUInteger x, y, z; };',
    'struct MTLSize_ { NSUInteger width, height, depth; };',
    'struct MTLRegion { struct MTLOrigin origin; struct MTLSize_ size; };',
    '',
]
for p in MTL_PROTOCOLS:
    metal_lines += ['@protocol %s' % p, '@end', '']
metal_lines += ['#endif']
F['Metal/Metal.h'] = '\n'.join(metal_lines) + '\n'

F['IOSurface/IOSurfaceRef.h'] = r'''/* Minimal IOSurface declarations for compile probing ONLY. */
#ifndef QM_DSHIM_IOSURFACE_REF_H
#define QM_DSHIM_IOSURFACE_REF_H
#include <stdint.h>
#include <stddef.h>
typedef struct __IOSurface *IOSurfaceRef;
typedef uint32_t IOSurfaceID;
#ifdef __cplusplus
extern "C" {
#endif
IOSurfaceRef IOSurfaceCreate(CFDictionaryRef properties);
IOSurfaceRef IOSurfaceLookup(IOSurfaceID);
IOSurfaceID IOSurfaceGetID(IOSurfaceRef);
void *IOSurfaceGetBaseAddress(IOSurfaceRef);
size_t IOSurfaceGetAllocSize(IOSurfaceRef);
size_t IOSurfaceGetWidth(IOSurfaceRef);
size_t IOSurfaceGetHeight(IOSurfaceRef);
uint32_t IOSurfaceGetPixelFormat(IOSurfaceRef);
int IOSurfaceLock(IOSurfaceRef, uint32_t options, uint32_t *seed);
int IOSurfaceUnlock(IOSurfaceRef, uint32_t options, uint32_t *seed);
#ifdef __cplusplus
}
#endif
#endif
'''

F['mach/mach.h'] = r'''/* Minimal Mach declarations. mach_task_self() is a MACRO over the global
   mach_task_self_ in real iOS headers; declaring it as a function emits a
   symbol that does not exist in the guest dyld cache. */
#ifndef QM_DSHIM_MACH_H
#define QM_DSHIM_MACH_H
#include <stdint.h>
typedef unsigned int mach_port_t;
typedef int kern_return_t;
typedef mach_port_t task_port_t;
typedef uint64_t mach_vm_address_t;
typedef uint64_t mach_vm_size_t;
#define KERN_SUCCESS 0
#define MACH_PORT_NULL ((mach_port_t)0)
#ifdef __cplusplus
extern "C" {
#endif
extern mach_port_t mach_task_self_;
kern_return_t mach_vm_allocate(mach_port_t, mach_vm_address_t *, mach_vm_size_t, int);
kern_return_t mach_vm_deallocate(mach_port_t, mach_vm_address_t, mach_vm_size_t);
#ifdef __cplusplus
}
#endif
#define mach_task_self() mach_task_self_
#endif
'''

F['dlfcn.h'] = r'''#ifndef QM_DSHIM_DLFCN_H
#define QM_DSHIM_DLFCN_H
#define RTLD_NOW 0x2
#define RTLD_LAZY 0x1
#define RTLD_LOCAL 0x4
#define RTLD_GLOBAL 0x8
#ifdef __cplusplus
extern "C" {
#endif
void *dlopen(const char *, int);
void *dlsym(void *, const char *);
int dlclose(void *);
char *dlerror(void);
#ifdef __cplusplus
}
#endif
#endif
'''

F['unistd.h'] = r'''#ifndef QM_DSHIM_UNISTD_H
#define QM_DSHIM_UNISTD_H
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>
#include <sys/_types/_mbstate_t.h>
#define STDIN_FILENO 0
#define STDOUT_FILENO 1
#define STDERR_FILENO 2
#define F_OK 0
#define R_OK 4
#define W_OK 2
#define X_OK 1
#ifdef __cplusplus
extern "C" {
#endif
int close(int);
ssize_t read(int, void *, size_t);
ssize_t write(int, const void *, size_t);
off_t lseek(int, off_t, int);
int access(const char *, int);
int unlink(const char *);
int rmdir(const char *);
unsigned int sleep(unsigned int);
int usleep(unsigned int);
int getpid(void);
int getppid(void);
long sysconf(int);
char *getcwd(char *, size_t);
int chdir(const char *);
int dup(int);
int dup2(int, int);
int pipe(int *);
int fsync(int);
int ftruncate(int, off_t);
int isatty(int);
char *getlogin(void);
const char *getprogname(void);
int setenv(const char *, const char *, int);
int unsetenv(const char *);
#ifdef __cplusplus
}
#endif
#endif
'''

F['prefix.h'] = r'''/* Force-included minimal libc declarations. */
#ifndef QM_DSHIM_PREFIX_H
#define QM_DSHIM_PREFIX_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int strcmp(const char *, const char *);
int strncmp(const char *, const char *, size_t);
size_t strlcpy(char *, const char *, size_t);
int setenv(const char *, const char *, int);
const char *getprogname(void);
int getpid(void);
unsigned int sleep(unsigned int);
void *memset(void *, int, size_t);
#ifdef __cplusplus
}
#endif
#endif
'''


def main():
    outs = [Path('$HOME_LINUX/ios-darwin-shim'),
            Path('$PROJECT/tools/ios-darwin-shim')]
    for out in outs:
        for rel, body in F.items():
            p = out / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        print('WROTE', out, 'headers=', len(F),
              'metal_protocols=', len(MTL_PROTOCOLS))


if __name__ == '__main__':
    main()
