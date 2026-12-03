#!/usr/bin/env bash
# 无 root 环境下为 Playwright 自带的 ARM64 headless Chromium 补齐本地解压的 Debian 库。
# 直接 exec 真实浏览器（保证 /proc/self/exe 与 icudtl.dat/resources.pak 同目录），
# 通过 LD_LIBRARY_PATH 追加本地库目录与系统多arch库目录。
set -euo pipefail
export LD_LIBRARY_PATH="/tmp/ui-smoke/libs-arm64/usr/lib/aarch64-linux-gnu:/tmp/ui-smoke/libs-arm64/lib/aarch64-linux-gnu:/usr/lib/aarch64-linux-gnu:/lib/aarch64-linux-gnu${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
BIN=/home/node/.cache/ms-playwright/chromium_headless_shell-1187/chrome-linux/headless_shell
exec "$BIN" "$@"
