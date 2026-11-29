#!/bin/bash
# Run `root.exe -l -b -q <macro...>` from the larsoft cvmfs ROOT 6.28.12 (e26:p3915:prof) on an EL9 EAF node, in a CLEAN environment (nothing of the analysis environment leaks in).
# EL9 lacks libffi.so.6, libssl.so.10 and libcrypto.so.10 that this older ROOT build links; the first is satisfied by a symlink to libffi.so.8 (not used by TMVA), the other two by empty stub libraries
# (never called by TMVA::Reader). The shims live in $SHIMS (default /tmp/sp_root_shims) and are created on first use. Used only for the legacy-scorer reproducibility audit (scripts/legacy_bdt_scorer_audit.py).
SHIMS=${SP_ROOT_SHIMS:-/tmp/sp_root_shims}; mkdir -p "$SHIMS"
[ -e "$SHIMS/libffi.so.6" ] || ln -sf /usr/lib64/libffi.so.8 "$SHIMS/libffi.so.6"
for n in libssl.so.10 libcrypto.so.10; do [ -e "$SHIMS/$n" ] || { echo 'int stub_dummy;' | gcc -shared -fPIC -x c - -o "$SHIMS/$n" -Wl,-soname,$n; }; done
exec env -i HOME="$HOME" PATH=/usr/bin:/bin LD_LIBRARY_PATH="$SHIMS" SHIMS="$SHIMS" bash -c '
  source /cvmfs/larsoft.opensciencegrid.org/products/setup >/dev/null 2>&1
  setup root v6_28_12 -q e26:p3915:prof >/dev/null 2>&1 || { echo "ROOT setup failed" >&2; exit 97; }
  export LD_LIBRARY_PATH="$SHIMS:$LD_LIBRARY_PATH"
  exec root.exe -l -b -q "$@"' _ "$@"
