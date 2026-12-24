#!/bin/bash
# Builds web/fricas/dist from the official archives. Needs Node.js, Python 3, a C compiler
# and about 3 GB in WORK; takes some ten minutes.
#
#   build.sh WORK
#
# WORK must be a path without spaces and hold the three archives named in ../SOURCE.md:
#   wasm-binaries-arm64.tar.xz (Emscripten 4.0.12), ecl-26.5.5.tgz, fricas-1.3.12-full.tar.bz2
set -Eeo pipefail
trap 'echo "build.sh stopped at line $LINENO; see the logs in WORK" >&2' ERR
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(cd "$1" && pwd)"
JOBS="$(getconf _NPROCESSORS_ONLN)"
TARGET=wasm32-unknown-emscripten
cd "$WORK"
export WORK

# 1. Emscripten.
[ -d emsdk ] || { mkdir emsdk; tar xf wasm-binaries-arm64.tar.xz -C emsdk; }
cat > emscripten.config <<CONFIG
import os
BINARYEN_ROOT = '$WORK/emsdk/install'
LLVM_ROOT = os.path.join(BINARYEN_ROOT, 'bin')
NODE_JS = '$(command -v node)'
CONFIG
export EM_CONFIG="$WORK/emscripten.config" EMSDK_PATH="$WORK/emsdk"
export PATH="$WORK/emsdk/install/emscripten:$PATH"

# 2. ECL for this computer, which compiles everything else.
if [ ! -x host/bin/ecl ]; then
  mkdir -p ecl-host && tar xf ecl-26.5.5.tgz -C ecl-host --strip-components 1
  (cd ecl-host
   ./configure --prefix="$WORK/host" --disable-shared CFLAGS="-O2 -std=gnu17"
   make -j"$JOBS" && make install) > ecl-host.log 2>&1 < /dev/null
fi

# 3. ECL for the browser. Its configuration turns optimization off for the sake of a linker
# pass that finds pointers in registers; this site collects only between calculations.
EXCEPTIONS="-fwasm-exceptions -sSUPPORT_LONGJMP=wasm"
if [ ! -f wasm-ecl/libecl.a ]; then
  mkdir -p ecl-wasm && tar xf ecl-26.5.5.tgz -C ecl-wasm --strip-components 1
  (cd ecl-wasm
   sed -i.orig 's/ -DECL_C_COMPATIBLE_VARIADIC_DISPATCH -O0/ -DECL_C_COMPATIBLE_VARIADIC_DISPATCH/' src/configure
   export ECL_TO_RUN="$WORK/host/bin/ecl" HOST_CC=/usr/bin/cc CC_FOR_BUILD=/usr/bin/cc
   export CFLAGS="-O2 $EXCEPTIONS" CXXFLAGS="-O2 $EXCEPTIONS" LDFLAGS="-O2 $EXCEPTIONS"
   emconfigure ./configure --host=$TARGET --build="$(uname -m)-apple-darwin" \
     --with-cross-config="$PWD/src/util/$TARGET.cross_config" --prefix="$WORK/wasm-ecl" \
     --disable-shared --with-tcp=no --with-cmp=no
   emmake make -j"$JOBS" && emmake make install) > ecl-wasm.log 2>&1 < /dev/null
fi

# 4. FriCAS's own build tools for this computer: the images that hold its macros.
SOURCES="$WORK/fricas-1.3.12"
[ -d "$SOURCES" ] || tar xf fricas-1.3.12-full.tar.bz2
if ! ls fricas-host/build/*/bin/interpsys > /dev/null 2>&1; then
  mkdir -p fricas-host
  (cd fricas-host
   "$SOURCES/configure" --with-lisp="$WORK/host/bin/ecl" --without-x --disable-aldor
   # Not the algebra for this computer, which takes much longer.
   make stamp-rootdirs pre-gen && make -j"$JOBS" -C src copy-helpfiles all-interpsys
  ) > fricas-host.log 2>&1 < /dev/null
fi
BIN="$(echo fricas-host/build/*/bin)"
DATA="$(echo "$WORK"/fricas-host/target/*)"

# 5. The interpreter and the algebra for the browser.
mkdir -p objects/interpreter objects/algebra lists
HOST="$WORK/fricas-host/src"
{
  for name in fricas-package fricas-config fricas-ecl fricas-lisp primitives; do
    echo "$HOST/lisp/$name.lisp"
  done
  # In the order in which FriCAS links them, util right after the runtime of Boot.
  for object in $(grep -oE '"[^"]+\.o"' "$HOST/interp/makeint.lisp" | tr -d '"' |
                  awk '/boot\//{print; next} !u{print "util.o"; u=1} {print}'); do
    name="$(basename "$object" .o)"
    for file in "$HOST/boot/$name.clisp" "$SOURCES/src/boot/$name.lisp" \
                "$HOST/interp/$name.clisp" "$SOURCES/src/interp/$name.lisp"; do
      [ -f "$file" ] && { echo "$file"; break; }
    done
  done
} | while read -r file; do
  printf '%s\t%s\n' "$file" "$WORK/objects/interpreter/$(basename "${file%.*}").o"
done > interpreter.list
cp "$HERE/webrt.lisp" webrt.lisp
cp "$HOST/interp/exposed.lsp" exposed.lsp
printf '%s\t%s\n' "$WORK/webrt.lisp" "$WORK/objects/interpreter/webrt.o" > webrt.list
cat interpreter.list webrt.list > first.list
python3 "$HERE/modules.py" "$SOURCES" first.list .
while read -r name; do
  file="$SOURCES/pre-generated/src/algebra/$name.lsp"
  [ "$name" = exposed ] && file="$WORK/exposed.lsp"
  printf '%s\t%s\n' "$file" "$WORK/objects/algebra/$name.o"
done < algebra.txt > algebra.list

cp "$HERE/cross.lisp" cross.lisp
export XC_TARGET="$WORK/wasm-ecl/target-info.lsp" FRICAS="$DATA" DAASE="$DATA" FRICAS_INITFILE=
compile() { # kind image package
  local share
  for share in $(seq 0 $((JOBS - 1))); do
    awk -v share="$share" -v jobs="$JOBS" 'NR % jobs == share' "$1.list" > "lists/$1.$share"
    if [ "$2" = lisp ]; then echo "(load \"$WORK/cross.lisp\")"
    else echo ")lisp (load \"$WORK/cross.lisp\")"; fi |
      XC_LIST="$WORK/lists/$1.$share" XC_PACKAGE="$3" "$BIN/$2" > "lists/$1.$share.log" 2>&1 &
  done
  wait
  ! grep -h FAILED lists/"$1".*.log
}
compile interpreter lisp CL-USER
compile webrt interpsys BOOT
compile algebra interpsys BOOT

# 6. One program, and the databases that FriCAS reads.
emcc -O2 $EXCEPTIONS -Iwasm-ecl -I. -c "$HERE/runtime.c" -o runtime.o
{ cut -f 2 first.list; cut -f 2 algebra.list; } > objects.rsp
emcc -O2 $EXCEPTIONS runtime.o @objects.rsp wasm-ecl/libecl.a wasm-ecl/libeclgc.a \
  wasm-ecl/libeclgmp.a -o fricas.mjs -sMODULARIZE -sEXPORT_ES6 -sENVIRONMENT=web,worker,node \
  -sSTACK_SIZE=33554432 -sINITIAL_MEMORY=134217728 -sALLOW_MEMORY_GROWTH -sMAXIMUM_MEMORY=2147483648 \
  -sEXPORTED_RUNTIME_METHODS=FS,ccall,ENV -sFORCE_FILESYSTEM -sINCOMING_MODULE_JS_API=print,printErr,preRun,instantiateWasm \
  -Wl,--wrap=ecl_cons,--wrap=ecl_alloc_object,--wrap=ecl_alloc,--wrap=ecl_alloc_atomic
python3 "$HERE/pack.py" "$DATA" fricas.mjs fricas.wasm "$HERE/../dist" "$WORK"
