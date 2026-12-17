#!/bin/bash
set +e
RUN=$1
if [ -z "$RUN" ]; then echo "usage: $0 RUN_DIR" >&2; exit 2; fi
REP=$BUILD_ROOT/ref/metal2vulkan/target/release/command-replay
BLOBS=$BUILD_ROOT/ref/guPu/blobs
python3 $PROJECT/tools/_extract_m2bridge_stream.py "$RUN" || exit 3
mkdir -p "$RUN/replay"
"$REP" dump --stream "$RUN/guest-present.m2vr" > "$RUN/replay/dump.txt" 2> "$RUN/replay/dump.err"
echo "dump_rc=$?"
D="$RUN/replay/play"
rm -rf "$D"; mkdir -p "$D"
"$REP" play --stream "$RUN/guest-present.m2vr" --out "$D" --device-type cpu \
  --shader-cache "$D/cache" --blobs "$BLOBS" --check-presents 0 \
  > "$D/stdout.txt" 2> "$D/stderr.txt"
echo "play_rc=$?"
grep -oE "translations=[0-9]+|translations_loaded=[0-9]+|draws=[0-9]+|pipelines_created=[0-9]+|texture_clears=[0-9]+" "$D/report.txt" 2>/dev/null | head -20
grep -iE "error|fail|unsupported|refused|unknown" "$D/stderr.txt" 2>/dev/null | head -30
python3 - "$D" <<'PY'
import os, sys
p = os.path.join(sys.argv[1], 'presents', 'frame-0.bytes')
if not os.path.exists(p):
    print('NO FRAME FILE')
else:
    b = open(p, 'rb').read()
    nz = sum(1 for x in b if x)
    print('frame bytes', len(b), 'nonzero', nz, 'ratio', round(nz/max(1,len(b)), 5))
    print('first64', b[:64].hex())
PY
