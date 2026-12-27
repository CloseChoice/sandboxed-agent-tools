#!/usr/bin/env bash
# Build the SDK 34 Linux release builder and its matching symbol inputs.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
target="$here/target"
patches="$here/componentizer"
export WASI_SDK_PATH=$(realpath "${WASI_SDK_PATH:?Set WASI_SDK_PATH to WASI SDK 34.0}")
test "$(head -n 1 "$WASI_SDK_PATH/VERSION")" = 34.0
test "$(uname -sm)" = "Linux x86_64"
mkdir -p "$target"
out=$(mktemp -d "$target/componentizer-build.XXXXXXXX")
trap 'rm -rf -- "$out"' EXIT
src="$out/src"
git clone --depth 1 --branch v0.25.0 https://github.com/bytecodealliance/componentize-py.git "$src"
test "$(git -C "$src" rev-parse HEAD)" = c0949b19d464f5d70bc1051195a3ae0e6a012df9
for patch in "$patches"/componentize-py-*.patch; do
    git -C "$src" apply "$patch"
done

# The patched component-init-transform is a Cargo path dependency.
init="$out/component-init-transform"
curl -fsSL --retry 3 https://static.crates.io/crates/component-init-transform/component-init-transform-0.2.0.crate -o "$out/init.crate"
echo "905e0d94b9dce0ad90bf44b5dedaab3f1a8275964d5012fec8e91656ad91d81e  $out/init.crate" | sha256sum -c -
mkdir "$init"
tar -xzf "$out/init.crate" -C "$init" --strip-components=1
patch -d "$init" -p1 < "$patches/component-init-segments.patch"
sed -i '/^name = "component-init-transform"$/,/^dependencies/{/^source = /d;/^checksum = /d}' "$src/Cargo.lock"
cargo build --manifest-path "$src/Cargo.toml" --locked --release --bin componentize-py \
    --target-dir "$out/cargo" --config "patch.crates-io.component-init-transform.path='$init'"

# Match the exact stripped runtime copies that componentize-py embeds.
release="$out/cargo/release"
mkdir "$out/sdk34"
install -m755 "$release/componentize-py" "$out/sdk34/"
for lib in libpython3.14 libc libc++ libc++abi libwasi-emulated-{mman,process-clocks,getpid,signal}; do
    zstd -qd "$release"/build/componentize-py-*/out/"$lib.so.zst" -o "$out/sdk34/$lib.so"
done
if [[ -e "$target/sdk34" ]]; then mv "$target/sdk34" "$out/previous"; fi
mv "$out/sdk34" "$target/sdk34"
