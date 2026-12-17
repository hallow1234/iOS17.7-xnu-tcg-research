# Tools

Two tiers. Everything here is original research tooling, Python 3 standard
library only unless noted.

## Reusable (`./`)

Run on any Linux/WSL with Python 3.10+ and the listed inputs. No project-internal
modules required.

| File | What it does | Inputs |
|---|---|---|
| `_dsc_read.py` | Resolve an unslid address in a split `dyld_shared_cache` to bytes | a DSC directory |
| `_dsc_disasm.py` | Disassemble a window, resolving `bl`/`b` targets to `image+0xoff` | a DSC directory |
| `_name_frames.py` | Name a frame by disassembling its prologue + string xrefs | a DSC directory (used by `_dsc_where.py`) |
| `_dsc_where.py` | Turn `image+0xoff` into a named function | a DSC directory |
| `make_metal_stubs.py` | Generate minimal Apple framework stub headers for offline compile checks | none (writes a shim tree) |
| `qemu-metal-host-wire.py` | Protocol-only Linux host for the QemuMetal wire (op 1..26). **Does not render** | a shared-memory wire file |

The `_dsc_*` tools were built because this iOS build's shared cache has no
function-start table and no local symbols; naming a crash frame requires reading
the code itself. `qemu-metal-host-wire.py` deliberately implements only the
request/reply envelope so the guest can advance to the next obstacle — it is
**not** a frame deliverable.

## Research archive (`./research-archive/`)

Kept to document the method, **not guaranteed to run outside the original
research environment**. These import internal modules (e.g. `probe_live2.py`)
or depend on build artifacts that are intentionally not in this repo.

| File | Why it is here |
|---|---|
| `_probe_ca_gate.py` | 2,584-line one-shot verdict probe that pinned where CoreAnimation stops between render-server start and IOMFB `sel=3`. Read it as a record of the questions asked. |
| `run_nogdb_clean.py` | Observer-effect A/B harness (with vs. without gdbstub Z0 breakpoints). |
| `_make_m2bridge_plugin.py` | Derives the guest Metal→m2vr recording bridge from the observer plugin. |
| `_play_m2bridge.sh` | Replays an m2vr stream through `command-replay` (needs a metal2vulkan build). |
| `ios-sysroot.py` | Generates a declaration-only Darwin sysroot for offline arm64 cross-compile tests. |
| `make_darwin_libc_shim.py` | Generates minimal C headers so libc++ can be parsed without an iOS SDK. |

No binary, IPSW, dyld cache, kernel image or third-party source is included.
See `docs/THIRD-PARTY-REPRODUCIBLE.md`.
