#!/usr/bin/env python3
"""
net/Kconfig has an unconditional `source "net/wireguard/Kconfig"` line, but
the net/wireguard/ directory doesn't actually exist anywhere in this tree
(not added by this fork, not dropped in by ReSukiSU's setup.sh). Nothing in
any defconfig here references CONFIG_WIREGUARD, so this was never actually
usable -- it just breaks Kconfig parsing itself ("can't open file") the
moment `make <defconfig>` tries to walk the menu tree, regardless of what
that defconfig actually enables.

This is unrelated to the SUSFS/OC/perf-tweak changes -- it's a pre-existing
gap in the source tree. Fix: comment out the dangling source line. If real
WireGuard-in-kernel support is ever wanted, that's a separate task (actually
vendoring in a net/wireguard/ tree, e.g. from zx2c4/wireguard-linux-compat),
not something this script attempts.
"""
import re
import sys

KCONFIG = "net/Kconfig"

with open(KCONFIG, "r") as f:
    text = f.read()

pattern = r'^source "net/wireguard/Kconfig"\n'
new_text, n = re.subn(pattern, '# source "net/wireguard/Kconfig"  # disabled: directory does not exist in this tree\n', text, count=1, flags=re.M)
if n != 1:
    print(f"ERROR: expected exactly 1 match for the wireguard source line, found {n}", file=sys.stderr)
    sys.exit(1)

with open(KCONFIG, "w") as f:
    f.write(new_text)

print(f"Disabled dangling 'source \"net/wireguard/Kconfig\"' line in {KCONFIG}")
