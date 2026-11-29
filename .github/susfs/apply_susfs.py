#!/usr/bin/env python3
"""
Patch SUSFS (root/file hiding) into this kernel tree, wired for ReSukiSU's
NATIVE "SUSFS Inline Hook" support -- NOT the old-style third-party
KernelSU-driver patch.

Why this is different from a generic susfs4ksu guide:
- ReSukiSU's own driver (kernel/Kconfig) already ships SUSFS support
  baked in (CONFIG_KSU_SUSFS + the ksud_integration/sucompat/setuid_hook
  code paths), including the whole config UI already visible in the
  BakaSU manager app. We do NOT need to patch KernelSU/ driver files at
  all -- only the plain kernel tree needs the supporting fields/hooks
  that ReSukiSU's inline hook calls into (task_struct->susfs_task_state,
  the hidden-inode checks in dcache/readdir/namei/etc).
- CONFIG_KSU_SUSFS lives in the SAME Kconfig "choice" block as
  CONFIG_KSU_MANUAL_HOOK ("KernelSU Hooking Method") -- they are
  mutually exclusive. Enabling SUSFS means switching the hook method
  entirely, not adding a flag alongside manual hook. This script only
  does the kernel-tree patch; build.yml's defconfig step is the one
  that actually flips CONFIG_KSU_MANUAL_HOOK -> CONFIG_KSU_SUSFS.
  (Verified: CONFIG_KSU_SUSFS is used throughout sucompat.c,
  setuid_hook.c, supercall/dispatch.c etc in ReSukiSU -- it's a full
  hooking-method replacement, not just a susfs-only flag, so root
  should keep working after the switch. Still worth confirming after
  flashing: su access, app hiding, and the BakaSU manager's SUSFS tab.)

Where the patch came from:
- Base: infectedmushi/susfs4ksu, kernel-4.9 branch (a non-GKI fork of
  simonpunk's original susfs4ksu patches), applied against THIS kernel
  tree and then test-applied/validated.
- susfs_kernel_changes.patch here is NOT the raw upstream patch -- it's
  a consolidated `git diff` taken after applying the upstream patch AND
  manually fixing the one file that didn't match our tree's layout
  (fs/readdir.c: this kernel's filldir()/filldir64() don't have the
  verify_dirent_name() call the upstream patch anchored on, so the
  SUS_PATH early-return check was inserted right after the reclen
  calculation instead). Every other file in the patch applied cleanly
  against our exact source (only line-number offsets, no content
  conflicts) -- including avc.c/task_mmu.c/fdinfo.c/stat.c, which don't
  even need touching in this patch version, despite generic susfs
  porting guides warning they commonly do.
"""
import shutil
import subprocess
import sys
from pathlib import Path

KERNEL_ROOT = Path(".")
SUSFS_RES_DIR = Path(__file__).parent  # this script lives next to its resource files

FILES_TO_COPY = {
    "susfs.c": "fs/susfs.c",
    "susfs.h": "include/linux/susfs.h",
    "susfs_def.h": "include/linux/susfs_def.h",
}

PATCH_FILE = SUSFS_RES_DIR / "susfs_kernel_changes.patch"

for src_name, dest_rel in FILES_TO_COPY.items():
    src = SUSFS_RES_DIR / src_name
    dest = KERNEL_ROOT / dest_rel
    shutil.copy(src, dest)
    print(f"Copied {src_name} -> {dest_rel}")

result = subprocess.run(
    ["patch", "-p1", "--forward", "-i", str(PATCH_FILE)],
    cwd=KERNEL_ROOT,
)
if result.returncode != 0:
    print(
        "ERROR: susfs kernel patch did not apply cleanly. "
        "This patch was validated against this exact kernel tree -- "
        "if it fails now, the tree has diverged since. Check for .rej "
        "files and resolve manually, or re-generate the patch.",
        file=sys.stderr,
    )
    sys.exit(1)

print("SUSFS kernel-side patch applied cleanly (fs/ + include/linux/sched.h + "
      "include/linux/mount.h + kernel/kallsyms.c + kernel/sys.c).")
print("Reminder: defconfig must set CONFIG_KSU_SUSFS=y instead of "
      "CONFIG_KSU_MANUAL_HOOK=y (same Kconfig choice, mutually exclusive) -- "
      "handled by the 'Enable KernelSU options in defconfig' build.yml step.")
