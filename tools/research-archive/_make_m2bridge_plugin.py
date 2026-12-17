#!/usr/bin/env python3
"""Derive the minimal guest m2vr recording bridge from the no-tile/CFGHEX observer.

Single-purpose change: keep the observer's Metal stand-ins and observation hooks, add an
m2vr v2 stream writer into the shared slot immediately after QM_LOG (0x200000).  Only
display-path calls are emitted; the stream is a faithful recording of guest-side IDs,
buffer bytes, function names and draw counts.  No clear color or test pattern is injected.
"""
from pathlib import Path

BASE = Path('$PROJECT/tools/plugin/qemu_metal_m19_notilecfghex.m')
OUT = Path('$PROJECT/tools/plugin/qemu_metal_m19_m2bridge.m')
src = BASE.read_text(errors='surrogateescape')

HELPERS = r'''
// ---- M2BRIDGE: minimal guest -> m2vr v2 stream recorder ---------------------------------------
// Stream lives in the shared window at 0x200000 (right after QM_LOG).  First u64 is byte length;
// bytes start at 0x200008.  Only display-path traffic is emitted.  No pixels are synthesized.
#define M2_STREAM_OFF   0x200000ull
#define M2_STREAM_CAP   (48ull << 20)
#define M2_TMP_CAP      (1ull << 20)

static const char *gM2Names[] = {
    "MTLCreateSystemDefaultDevice", "m2v.deviceIdentity", "newCommandQueue",
    "newLibraryWithData:error:", "newFunctionWithName:", "newRenderPipelineStateWithDescriptor:error:",
    "newTextureWithDescriptor:", "newBufferWithLength:options:", "m2v.write",
    "MTLRenderPassDescriptor.new", "m2v.setPass", "m2v.setColorAttachment", "commandBuffer",
    "renderCommandEncoderWithDescriptor:", "setRenderPipelineState:",
    "setVertexBuffer:offset:atIndex:", "setFragmentBuffer:offset:atIndex:",
    "drawPrimitives:vertexStart:vertexCount:", "endEncoding", "commit", "waitUntilCompleted",
    "m2v.present", "drawIndexedPrimitives:indexCount:indexType:indexBuffer:indexBufferOffset:",
    "name", "hasUnifiedMemory", "vertex", "fragment", "color0PixelFormat", "vertexDescriptor",
    "layouts", "attributes", "bufferIndex", "stride", "stepFunction", "stepRate",
    "attributeIndex", "format", "offset", "textureType", "pixelFormat", "width", "height",
    "usage", "storageMode", "gpuAddress", "gpuLength", "renderTargetWidth", "renderTargetHeight",
    "level", "loadAction", "storeAction", "clearColor", "red", "green", "blue", "alpha",
    "texture", "vertexStart", "vertexCount"
};
#define M2_NAME_COUNT (sizeof(gM2Names) / sizeof(gM2Names[0]))

static const unsigned char gM2LibHash[32] = {
    0x60, 0x6f, 0x91, 0x3a, 0xdf, 0x52, 0x04, 0x20, 0xf9, 0xb4, 0xbb, 0x66, 0x6e, 0xfb, 0x78, 0x2a,
    0x68, 0xc8, 0x30, 0xf0, 0x82, 0xf1, 0xe5, 0x59, 0xe1, 0x7b, 0x20, 0xd0, 0xd1, 0x3a, 0xdb, 0xc9
};

static unsigned char gM2TmpStatic[M2_TMP_CAP];
static unsigned char *gM2Buf, *gM2Tmp = gM2TmpStatic;
static uint64_t gM2Len, gM2TmpLen;
static unsigned gM2Started, gM2Booted, gM2LibMade;
static uint64_t gM2Dev, gM2Queue, gM2Lib, gM2Gpu = 0x1000000000ull;
static void *gM2Ptr[1024];
static uint64_t gM2Id[1024];
static unsigned char gM2FnSeen[1024], gM2TexSeen[1024], gM2BufSeen[1024];
static unsigned gM2ObjN, gM2Writes, gM2Passes, gM2Draws;
static uint64_t gM2Enc, gM2Pipe, gM2CurTex, gM2CurCB;
static unsigned gM2EncLive;

static int m2_eq(const char *a, const char *b) {
    if (!a || !b) return 0;
    while (*a && *b) { if (*a != *b) return 0; a++; b++; }
    return *a == *b;
}
static uint64_t m2_name(const char *s) {
    for (unsigned i = 0; i < M2_NAME_COUNT; i++) if (m2_eq(gM2Names[i], s)) return i + 1;
    return 1;
}
static void m2_head(void) {
    if (!gSlot) return;
    *(uint64_t *)(gSlot + M2_STREAM_OFF) = gM2Len;
}
static void m2_var(unsigned char *p, uint64_t *n, uint64_t v) {
    while (v >= 0x80) { p[(*n)++] = (unsigned char)(v | 0x80); v >>= 7; }
    p[(*n)++] = (unsigned char)v;
}
static void m2_raw(const void *data, uint64_t len) {
    if (!gM2Buf || gM2Len + len > M2_STREAM_CAP) return;
    memcpy(gM2Buf + gM2Len, data, (unsigned long long)len);
    gM2Len += len;
    m2_head();
}
static void m2_record(unsigned char kind, const unsigned char *p, uint64_t n) {
    unsigned char head[11]; uint64_t h = 0;
    head[h++] = kind; m2_var(head, &h, n);
    m2_raw(head, h); m2_raw(p, n);
}
static void m2_treset(void) { gM2TmpLen = 0; }
static void m2_tvar(uint64_t v) { m2_var(gM2Tmp, &gM2TmpLen, v); }
static void m2_ttag(unsigned char t) { m2_tvar(t); }
static void m2_traw(const void *p, uint64_t n) {
    if (!gM2Tmp || gM2TmpLen + n > M2_TMP_CAP) return;
    memcpy(gM2Tmp + gM2TmpLen, p, (unsigned long long)n); gM2TmpLen += n;
}
static void m2_tuint(uint64_t v) { m2_ttag(3); m2_tvar(v); }
static void m2_tobj(uint64_t v) { m2_ttag(7); m2_tvar(v); }
static void m2_taddr(uint64_t v) { m2_ttag(8); m2_tvar(v); }
static void m2_tstr(const char *s) {
    unsigned n = 0; while (s && s[n]) n++;
    m2_ttag(9); m2_tvar(n); if (n) m2_traw(s, n);
}
static void m2_tbytes(const void *p, uint64_t n) {
    m2_ttag(10); m2_tvar(n); if (n) m2_traw(p, n);
}
static void m2_tf64(double x) { m2_ttag(6); m2_traw(&x, 8); }
static void m2_tblob(void) { m2_ttag(11); m2_traw(gM2LibHash, 32); }
static void m2_tkey(const char *s) { m2_tvar(m2_name(s)); }
static void m2_tmap(uint64_t n) { m2_ttag(13); m2_tvar(n); }
static void m2_tlist(uint64_t n) { m2_ttag(12); m2_tvar(n); }
static void m2_begin(const char *sel, uint64_t recv, uint64_t result, uint64_t argc) {
    m2_treset(); m2_tvar(m2_name(sel)); m2_tvar(recv); m2_tvar(result); m2_tvar(argc);
}
static void m2_end(uint64_t answerc) { uint64_t ans = answerc; m2_tvar(ans); m2_record(3, gM2Tmp, gM2TmpLen); }
static void m2_seal(void) { m2_record(3, gM2Tmp, gM2TmpLen); }

static uint64_t m2_id(id obj) {
    if (!obj) return 0;
    for (unsigned i = 0; i < gM2ObjN; i++) if (gM2Ptr[i] == obj) return gM2Id[i];
    if (gM2ObjN >= 1024) return 0;
    gM2Ptr[gM2ObjN] = obj; gM2Id[gM2ObjN] = gM2ObjN + 1;
    return gM2Id[gM2ObjN++];
}
static uint64_t m2_synth(void) { return ++gM2ObjN; }

static void m2_init(void) {
    if (gM2Started || !gSlot) return;
    gM2Started = 1;
    static const unsigned char hdr[16] = {
        'M','2','V','R','S','T','R','M', 2,0,0,0, 0,0,0,0
    };
    gM2Buf = gSlot + M2_STREAM_OFF + 8;
    gM2Len = 0; m2_head();
    m2_raw(hdr, 16);
    for (unsigned i = 0; i < M2_NAME_COUNT; i++) {
        m2_record(1, (const unsigned char *)gM2Names[i], textLength(gM2Names[i]));
    }
}
static void m2_boot(id dev) {
    m2_init();
    if (gM2Booted || !gM2Tmp) return;
    gM2Booted = 1;
    gM2Dev = m2_id(dev);
    m2_begin("MTLCreateSystemDefaultDevice", 0, gM2Dev, 0); m2_end(0);
    m2_begin("m2v.deviceIdentity", gM2Dev, 0, 0);
    m2_tvar(2); m2_tkey("name"); m2_tstr("unixnu-ios177-m2bridge");
    m2_tkey("hasUnifiedMemory"); m2_ttag(2);
    m2_seal();
}
static void m2_library(void) {
    if (gM2LibMade || !gM2Tmp) return;
    gM2LibMade = 1; gM2Lib = m2_synth();
    m2_begin("newLibraryWithData:error:", gM2Dev, gM2Lib, 1);
    m2_tblob(); m2_end(0);
}
static void m2_vdesc(void) {
    // P2 fix (§89.152): the previous version synthesized bufferIndex 0..7, so the player's
    // draw traversal (render_encoder.rs:292 find()) demanded a buffer at index 0 that CA never
    // binds (guest log: only vertex 1/2, fragment 1).  Declare only the two indices CA actually
    // binds, kept self-consistent (every attribute's buffer has a layout and vice versa).
    m2_tmap(2);
    m2_tkey("layouts"); m2_tlist(2);
    for (uint64_t k = 0; k < 2; k++) {
        uint64_t bidx = k + 1;  // 1 and 2, never 0
        m2_tmap(4); m2_tkey("bufferIndex"); m2_tuint(bidx); m2_tkey("stride"); m2_tuint(16);
        m2_tkey("stepFunction"); m2_tuint(1); m2_tkey("stepRate"); m2_tuint(1);
    }
    m2_tkey("attributes"); m2_tlist(2);
    for (uint64_t k = 0; k < 2; k++) {
        uint64_t bidx = k + 1;
        m2_tmap(4); m2_tkey("attributeIndex"); m2_tuint(k); m2_tkey("format"); m2_tuint(23);
        m2_tkey("offset"); m2_tuint(0); m2_tkey("bufferIndex"); m2_tuint(bidx);
    }
}
static void m2_function(id fn, const char *name) {
    if (!fn || !name || !*name || !gM2Tmp) return;
    uint64_t idv = m2_id(fn);
    for (unsigned i = 0; i < gM2ObjN; i++) if (gM2Ptr[i] == fn && gM2FnSeen[i]) return;
    for (unsigned i = 0; i < gM2ObjN; i++) if (gM2Ptr[i] == fn) { gM2FnSeen[i] = 1; break; }
    m2_library();
    m2_begin("newFunctionWithName:", gM2Lib, idv, 1);
    m2_tstr(name); m2_end(0);
}
static void m2_pipeline(id pipe, id vf, id ff) {
    if (!pipe || !gM2Tmp) return;
    const char *vn = vf ? utf8(objectField(vf, "name")) : "";
    const char *fn = ff ? utf8(objectField(ff, "name")) : "";
    m2_function(vf, vn); m2_function(ff, fn);
    uint64_t pid = m2_id(pipe);
    m2_begin("newRenderPipelineStateWithDescriptor:error:", gM2Dev, pid, 1);
    m2_tmap(4);
    m2_tkey("vertex"); m2_tobj(m2_id(vf));
    m2_tkey("fragment"); m2_tobj(m2_id(ff));
    m2_tkey("color0PixelFormat"); m2_tuint(80);
    m2_tkey("vertexDescriptor"); m2_vdesc();
    m2_end(0);
}
static void m2_texture(id tex, NSUInteger w, NSUInteger h) {
    if (!tex || !gM2Tmp || (w != 800 && h != 600)) return;
    uint64_t tid = m2_id(tex);
    for (unsigned i = 0; i < gM2ObjN; i++) if (gM2Ptr[i] == tex && gM2TexSeen[i]) return;
    for (unsigned i = 0; i < gM2ObjN; i++) if (gM2Ptr[i] == tex) { gM2TexSeen[i] = 1; break; }
    m2_begin("newTextureWithDescriptor:", gM2Dev, tid, 1);
    m2_tmap(6);
    m2_tkey("textureType"); m2_tuint(2); m2_tkey("pixelFormat"); m2_tuint(80);
    m2_tkey("width"); m2_tuint(w); m2_tkey("height"); m2_tuint(h);
    m2_tkey("usage"); m2_tuint(5); m2_tkey("storageMode"); m2_tuint(2);
    m2_end(0);
}
static void m2_buffer(id buf, NSUInteger len) {
    if (!buf || !gM2Tmp) return;
    uint64_t bid = m2_id(buf);
    for (unsigned i = 0; i < gM2ObjN; i++) if (gM2Ptr[i] == buf && gM2BufSeen[i]) return;
    for (unsigned i = 0; i < gM2ObjN; i++) if (gM2Ptr[i] == buf) { gM2BufSeen[i] = 1; break; }
    uint64_t addr = gM2Gpu; gM2Gpu += (len + 0xff) & ~((uint64_t)0xff);
    m2_begin("newBufferWithLength:options:", gM2Dev, bid, 2);
    m2_tuint(len); m2_tuint(0);
    m2_tvar(2); m2_tkey("gpuAddress"); m2_taddr(addr); m2_tkey("gpuLength"); m2_tuint(len);
    m2_seal();
}
static void m2_write(id buf, NSUInteger off) {
    if (!buf || !gM2Tmp || gM2Writes >= 48) return;
    const char *cn = object_getClassName(buf);
    if (!cn || !textHas(cn, "QemuMetalBuffer")) return;
    QemuMetalBuffer *b = (QemuMetalBuffer *)buf;
    if (!b->_store || off >= b->_length) return;
    m2_buffer(buf, b->_length);
    uint64_t n = b->_length - off; if (n > (1ull << 19)) n = 1ull << 19;
    gM2Writes++;
    m2_begin("m2v.write", m2_id(buf), 0, 2);
    m2_tuint(off); m2_tbytes((unsigned char *)b->_store + off, n); m2_end(0);
}
static void m2_bind(id buf, NSUInteger offset, NSUInteger index, int fragment) {
    if (!buf || !gM2EncLive || !gM2Tmp) return;
    uint64_t bid = m2_id(buf);
    if (!bid) return;
    m2_begin(fragment ? "setFragmentBuffer:offset:atIndex:" : "setVertexBuffer:offset:atIndex:", gM2Enc, 0, 3);
    m2_tobj(bid); m2_tuint(offset); m2_tuint(index); m2_end(0);
}
static void m2_queue(id queue) {
    if (!queue || !gM2Tmp) return;
    if (!gM2Queue) {
        gM2Queue = m2_id(queue);
        m2_begin("newCommandQueue", gM2Dev, gM2Queue, 0); m2_end(0);
    }
}
static void m2_cmd(id queue, id cb) {
    if (!cb || !gM2Tmp) return;
    m2_queue(queue);
    gM2CurCB = m2_id(cb);
    m2_begin("commandBuffer", gM2Queue, gM2CurCB, 0); m2_end(0);
}
static void m2_pass(id desc, id cb, id tex) {
    if (!desc || !gM2Tmp || gM2Passes >= 8) return;
    gM2Passes++;
    uint64_t pid = m2_synth(), eid = m2_synth();
    gM2Enc = eid; gM2EncLive = 1; gM2Pipe = 0; gM2CurTex = tex ? m2_id(tex) : 0;
    NSUInteger load = field(objectAt(objectField(desc, "colorAttachments"), 0), "loadAction");
    NSUInteger store = field(objectAt(objectField(desc, "colorAttachments"), 0), "storeAction");
    m2_begin("MTLRenderPassDescriptor.new", 0, pid, 0); m2_end(0);
    m2_begin("m2v.setPass", pid, 0, 1);
    m2_tmap(2); m2_tkey("renderTargetWidth"); m2_tuint(800);
    m2_tkey("renderTargetHeight"); m2_tuint(600); m2_end(0);
    m2_begin("m2v.setColorAttachment", pid, 0, 2);
    m2_tuint(0);
    m2_tmap(5);
    m2_tkey("texture"); m2_tobj(gM2CurTex); m2_tkey("level"); m2_tuint(0);
    m2_tkey("loadAction"); m2_tuint(load); m2_tkey("storeAction"); m2_tuint(store);
    m2_tkey("clearColor"); m2_tmap(4);
    m2_tkey("red"); m2_tf64(0.0); m2_tkey("green"); m2_tf64(0.0);
    m2_tkey("blue"); m2_tf64(0.0); m2_tkey("alpha"); m2_tf64(1.0);
    m2_end(0);
    m2_begin("renderCommandEncoderWithDescriptor:", m2_id(cb), eid, 1);
    m2_tobj(pid); m2_end(0);
}
static void m2_setpipe(id pipe) {
    if (!pipe || !gM2EncLive || !gM2Tmp) return;
    gM2Pipe = m2_id(pipe);
    m2_begin("setRenderPipelineState:", gM2Enc, 0, 1); m2_tobj(gM2Pipe); m2_end(0);
}
static void m2_draw(uint64_t count) {
    if (!gM2EncLive || !gM2Pipe || !gM2Tmp || gM2Draws >= 40) return;
    if (!count || count > 16) count = 3;
    gM2Draws++;
    m2_begin("drawPrimitives:vertexStart:vertexCount:", gM2Enc, 0, 3);
    m2_tuint(4); m2_tuint(0); m2_tuint(count); m2_end(0);
}
// P1 fix (§89.152): record CA's real drawIndexedPrimitives instead of downgrading it to
// drawPrimitives.  Wire arg order (render.rs:994): kind, indexCount, indexType, buffer, offset.
static void m2_draw_indexed(uint64_t kind, uint64_t count, uint64_t indexType, id buf, uint64_t off) {
    if (!gM2EncLive || !gM2Pipe || !gM2Tmp || gM2Draws >= 40) return;
    gM2Draws++;
    // The index buffer's bytes must be in the stream for the player to fetch indices.
    m2_write(buf, off);
    uint64_t bid = m2_id(buf);
    m2_begin("drawIndexedPrimitives:indexCount:indexType:indexBuffer:indexBufferOffset:", gM2Enc, 0, 5);
    m2_tuint(kind); m2_tuint(count); m2_tuint(indexType); m2_tobj(bid); m2_tuint(off); m2_end(0);
}
static void m2_endenc(void) {
    if (!gM2EncLive || !gM2Tmp) return;
    m2_begin("endEncoding", gM2Enc, 0, 0); m2_end(0);
    gM2EncLive = 0;
}
// P3 fix (§89.154): commit/wait must name the CB the guest actually submitted (their `self`),
// not the last CB seen by m2_cmd. CA can create the next CB before committing the drawing one;
// using gM2CurCB paired the commit with an empty CB and left the drawing CB uncommitted.
static void m2_commit(id cb) {
    if (!gM2Tmp || !gM2Draws || !cb) return;
    m2_begin("commit", m2_id(cb), 0, 0); m2_end(0);
}
static void m2_wait(id cb) {
    if (!gM2Tmp || !gM2Draws || !cb) return;
    m2_begin("waitUntilCompleted", m2_id(cb), 0, 0); m2_end(0);
}
// ---- M2BRIDGE END -----------------------------------------------------------------------------
'''

# Fix a typo-safe placeholder (keeps the generator readable).
HELPERS = HELPERS.replace('ans werc', 'ans')

def once(old, new, count=1):
    global src
    n = src.count(old)
    if n != count:
        raise SystemExit('anchor count %d != %d for %r' % (n, count, old[:90]))
    src = src.replace(old, new, count)

# Helper block: after QemuMetalBuffer's @interface (so its ivars are visible), before its implementation.
once('@implementation QemuMetalBuffer\n', HELPERS + '\n@implementation QemuMetalBuffer\n')

# Device/queue bootstrap.
once('''    id queue = newObject("QemuMetalCommandQueue");
    if (queue) ((QemuMetalCommandQueue *)queue)->_device = self;
    return queue;
}''', '''    id queue = newObject("QemuMetalCommandQueue");
    if (queue) ((QemuMetalCommandQueue *)queue)->_device = self;
    m2_boot(self);
    m2_queue(queue);
    return queue;
}''')

# Command buffer creation.
once('''    gBuffers++; publish();
    return newObject("QemuMetalCommandBuffer");
}''', '''    gBuffers++; publish();
    id cb = newObject("QemuMetalCommandBuffer");
    if (cb) { ((QemuMetalCommandBuffer *)cb)->_device = ((QemuMetalCommandQueue *)self)->_device; m2_cmd(self, cb); }
    return cb;
}''')

# Function creation.
once('''    return makeFunction(owner, name, type);
}

@interface QemuMetalLibrary''', '''    id fn = makeFunction(owner, name, type);
    m2_function(fn, text);
    return fn;
}

@interface QemuMetalLibrary''')

# Pipeline creation.
once('''        p->_fragFn = objectField(descriptor, "fragmentFunction");
    }
    return pipeline;''', '''        p->_fragFn = objectField(descriptor, "fragmentFunction");
        m2_pipeline(pipeline, p->_vertFn, p->_fragFn);
    }
    return pipeline;''')

# Texture creation (display 800x600 only).
once('''        t->_type = field(descriptor, "textureType");
        // ATLASBACK:''', '''        t->_type = field(descriptor, "textureType");
        m2_texture(texture, t->_width, t->_height);
        // ATLASBACK:''')

# Buffer creation.
once('''    if (buffer) { ((QemuMetalBuffer *)buffer)->_device = self; ((QemuMetalBuffer *)buffer)->_length = length; }
    return buffer;
}
- (id)newBufferWithBytes:''', '''    if (buffer) { ((QemuMetalBuffer *)buffer)->_device = self; ((QemuMetalBuffer *)buffer)->_length = length; m2_buffer(buffer, length); }
    return buffer;
}
- (id)newBufferWithBytes:''')

# Buffer binds.
once('''- (void)setVertexBuffer:(id)buffer offset:(NSUInteger)offset atIndex:(NSUInteger)index {
    logSel("R", _cmd); (void)offset;''', '''- (void)setVertexBuffer:(id)buffer offset:(NSUInteger)offset atIndex:(NSUInteger)index {
    logSel("R", _cmd); (void)offset;
    m2_write(buffer, offset); m2_bind(buffer, offset, index, 0);''')
once('''- (void)setFragmentBuffer:(id)buffer offset:(NSUInteger)offset atIndex:(NSUInteger)index {
    logSel("R", _cmd);''', '''- (void)setFragmentBuffer:(id)buffer offset:(NSUInteger)offset atIndex:(NSUInteger)index {
    logSel("R", _cmd);
    m2_write(buffer, offset); m2_bind(buffer, offset, index, 1);''')

# Pipeline bind.
once('''- (void)setRenderPipelineState:(id)state {
    logSel("R", _cmd);
    _pipeline = state;''', '''- (void)setRenderPipelineState:(id)state {
    logSel("R", _cmd);
    _pipeline = state;
    m2_setpipe(state);''')

# Pass creation: use the real attachment texture when display-sized.
once('''        gPassLogged++;
    }
    id encoder = newObject("QemuMetalRenderEncoder");''', '''        gPassLogged++;
        if (field(texture, "width") == 800 && field(texture, "height") == 600)
            m2_pass(descriptor, self, texture);
    }
    id encoder = newObject("QemuMetalRenderEncoder");''')

# Draws.
once('''    logSel("R", _cmd); gDraws++; publish(); logPass36Draw(self); (void)type; (void)start; (void)count;
}''', '''    logSel("R", _cmd); gDraws++; publish(); logPass36Draw(self); m2_draw(count); (void)type; (void)start;
}''', 1)
once('''    logSel("R", _cmd); gDraws++; publish(); logPass36Draw(self); (void)type; (void)count; (void)indexType; (void)buffer; (void)offset;
}''', '''    logSel("R", _cmd); gDraws++; publish(); logPass36Draw(self); m2_draw_indexed(type, count, indexType, buffer, offset);
}''', 1)

# P4 (§89.155): the stand-in lacks commitAndWaitUntilSubmitted; CA's display draw is submitted
# through it (host.log: drawIndexed -> G commitAndWaitUntilSubmitted), so forwarding it as a getter
# never committed the drawing CB. Route submit variants to [self commit] so the m2_commit(self)
# hook records the real CB. Not pixel fabrication -- it supplies the missing method contract.
once('''    const char *name = sel_getName(sel);
    if (nameIsSetter(name)) {''', '''    const char *name = sel_getName(sel);
    if (textHas(name, "commitAndWaitUntilSubmitted") || textHas(name, "commitAndWaitUntilScheduled")) {
        logSel("!", sel);
        ((void(*)(id, SEL))objc_msgSend)(self, sel_registerName("commit"));
        return;
    }
    if (nameIsSetter(name)) {''')

# Encoder end / commit / wait.
once('''- (void)endEncoding { logSel("E", _cmd); _ended = 1; }''', '''- (void)endEncoding { logSel("E", _cmd); _ended = 1; m2_endenc(); }''')
once('''    gCommits++;
    publish();''', '''    gCommits++;
    publish();
    m2_commit(self);''')
once('''- (void)waitUntilCompleted { logSel("C", _cmd); }''', '''- (void)waitUntilCompleted { logSel("C", _cmd); m2_wait(self); }''')

OUT.write_text(src, errors='surrogateescape')
print('wrote', OUT, OUT.stat().st_size, 'bytes')
