#!/usr/bin/env python3
"""
Integrate BakaSU/ReSukiSU's manual call-site hooks, correctly for SUSFS
Inline Hook mode (CONFIG_KSU_SUSFS), not the old CONFIG_KSU_MANUAL_HOOK mode.

Background -- why this exists and what changed:
- ReSukiSU's build ships kernel/tools/inline_hook_check.mk, which runs
  during `make drivers/kernelsu` and HARD-FAILS the build if specific
  call-site markers aren't exactly right in 7 files. It checks two things:
    1. check_ksu_hook: certain NEW-style calls (ksu_handle_execveat,
       ksu_handle_faccessat, ksu_handle_sys_read, ksu_handle_stat,
       ksu_handle_vfs_fstat, ksu_handle_sys_reboot,
       ksu_handle_input_handle_event, ksu_handle_setresuid) MUST be
       present (as plain source text, regardless of #ifdef) in their
       respective files, or it errors "you should integrate ... in your
       kernel".
    2. check_ksu_hook_incompatible: OLD-style bool-flag markers
       (ksu_vfs_read_hook, ksu_input_hook, ksu_execveat_hook,
       ksu_init_rc_hook) must NOT be present, or it errors "incompatible
       hook". These are leftover from a pre-static_key API this kernel
       tree's upstream (hxxzzzy/Testing-Kernel) ships baked in, in
       fs/exec.c, fs/read_write.c, and drivers/input/input.c.
- This confirms (checked ReSukiSU's own driver source,
  kernel/runtime/ksud_integration.c): under CONFIG_KSU_SUSFS, the gating
  for input/read hooks is internal to the driver (static_key_true
  ksu_is_input_hook_enabled / ksu_is_init_rc_hook_enabled, checked INSIDE
  ksu_handle_input_handle_event()/ksu_handle_sys_read() themselves) --
  NOT at the call site. So call sites must be UNCONDITIONAL (no
  `extern bool ksu_input_hook` + `if (unlikely(...))` wrapper at all --
  that pattern is exactly what's now flagged incompatible), and must NOT
  be wrapped in #ifdef CONFIG_KSU_MANUAL_HOOK either (that config isn't
  set anymore -- it would compile out silently, passing the text-grep
  check while the hook never actually runs at runtime).
- fs/open.c already has a correct, already-unconditional
  ksu_handle_faccessat call baked into this kernel tree (just wrapped in
  #ifdef CONFIG_KSU, which is always on) -- left untouched entirely.
- ksu_handle_vfs_fstat (SUSFS-only, spoofs stat() size for init.rc) isn't
  in the public ReSukiSU docs at all; found by reading
  kernel/runtime/ksud_integration.c directly -- signature
  `void ksu_handle_vfs_fstat(int fd, loff_t *kstat_size_ptr)`, inserted
  right after `vfs_fstat(fd, &stat)` in SYSCALL_DEFINE2(newfstat, ...).

This replaces the old build.yml step that was removed earlier (that
removal fixed an fs/stat.c collision with the SUSFS kernel patch, but
broke these 7 required hook checks -- this script supersedes it).
"""
import re
import sys


def rd(p):
    with open(p) as f:
        return f.read()


def wr(p, s):
    with open(p, "w") as f:
        f.write(s)


def fail(msg):
    print("HOOK PATCH FAILED: " + msg)
    sys.exit(1)


def balance(s):
    return (len(re.findall(r'^[ \t]*#[ \t]*if', s, re.M))
            - len(re.findall(r'^[ \t]*#[ \t]*endif', s, re.M)))


# --- Phase 1: strip the 3 pre-existing OLD-style (bool-flag) hooks that
# this kernel tree ships baked in, and that inline_hook_check.mk now
# rejects as incompatible under CONFIG_KSU_SUSFS.
OLD = re.compile(
    r'^[ \t]*#[ \t]*(?:ifdef[ \t]+CONFIG_KSU\b|if[ \t]+defined\(CONFIG_KSU\))[^\n]*\n'
    r'.*?^[ \t]*#[ \t]*endif[^\n]*\n', re.S | re.M)

OLD_HOOK_FILES = ["drivers/input/input.c", "fs/read_write.c", "fs/exec.c"]

for p in OLD_HOOK_FILES:
    s = rd(p)
    b0 = balance(s)
    s2, n = OLD.subn("", s)
    if n == 0:
        fail(f"{p}: expected an old CONFIG_KSU hook block to remove, found none")
    if balance(s2) != b0:
        fail("unbalanced #if/#endif after cleaning " + p + " - clean it by hand")
    wr(p, s2)
    print("cleaned %s: removed %d old block(s)" % (p, n))
    left = [l.strip() for l in s2.split("\n")
            if "ksu_vfs_read_hook" in l or "ksu_input_hook" in l or "ksu_execveat_hook" in l]
    if left:
        fail("old incompatible hook markers still in " + p + ": " + " | ".join(left))


def add_decl(s, limit, decl):
    if decl is None or decl in s:
        return s
    ms = [m for m in re.finditer(r'^#include[^\n]*\n', s, re.M) if m.start() < limit]
    if not ms:
        fail("no #include found for declarations")
    pos = ms[-1].end()
    return s[:pos] + decl + s[pos:]


def patch(path, func, anchor, code, decl=None, after=False):
    s = rd(path)
    if s.count(func) != 1:
        fail("%s: function not found exactly once: %s" % (path, func))
    i = s.index(func)
    j = s.find(anchor, i)
    if j < 0:
        fail("%s: anchor not found after %s: %r" % (path, func, anchor))
    if after:
        j += len(anchor)
    s = s[:j] + code + s[j:]
    s = add_decl(s, i, decl)
    wr(path, s)
    print("patched %s" % path)


def insert_before(path, func, text):
    s = rd(path)
    if s.count(func) != 1:
        return False
    i = s.index(func)
    wr(path, s[:i] + text + s[i:])
    return True


# --- Phase 2: insert NEW-style hooks, all UNCONDITIONAL (no #ifdef at
# all -- not CONFIG_KSU_MANUAL_HOOK, not a bool-flag gate at the call
# site). CONFIG_KSU is always on, so no guard is needed; any gating
# SUSFS mode wants happens inside the driver itself.

# fs/exec.c -- execveat (replaces the old ksu_execveat_hook block)
patch("fs/exec.c",
      "static int do_execveat_common(int fd, struct filename *filename,",
      "\tif (IS_ERR(filename))\n\t\treturn PTR_ERR(filename);\n",
      "\tksu_handle_execveat(&fd, &filename, &argv, &envp, &flags);\n\n",
      "extern int ksu_handle_execveat(int *fd, struct filename **filename_ptr,\n"
      "\t\t\t\tvoid *argv, void *envp, int *flags);\n"
      "extern int ksu_handle_post_execveat(int *fd, struct filename **filename_ptr,\n"
      "\t\t\t\tvoid *argv, void *envp, int *flags, int *retval);\n")
patch("fs/exec.c",
      "static int do_execveat_common(int fd, struct filename *filename,",
      "out_ret:\n",
      "\tksu_handle_post_execveat(&fd, &filename, &argv, &envp, &flags, &retval);\n",
      after=True)

# fs/stat.c -- stat/fstat family (same 4 existing insertions, now
# unconditional) PLUS the new SUSFS-only ksu_handle_vfs_fstat
patch("fs/stat.c",
      "SYSCALL_DEFINE4(newfstatat, int, dfd, const char __user *, filename,",
      "\terror = vfs_fstatat(dfd, filename, &stat, flag);",
      "\tksu_handle_stat(&dfd, &filename, &flag);\n",
      "extern int ksu_handle_stat(int *dfd, const char __user **filename_user, int *flags);\n"
      "extern void ksu_handle_newfstat_ret(unsigned int *fd, struct stat __user **statbuf_ptr);\n"
      "extern void ksu_handle_vfs_fstat(int fd, loff_t *kstat_size_ptr);\n")
patch("fs/stat.c",
      "SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)",
      "\tint error = vfs_fstat(fd, &stat);\n",
      "\tksu_handle_vfs_fstat(fd, &stat.size);\n",
      after=True)
patch("fs/stat.c",
      "SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)",
      "\treturn error;",
      "\tksu_handle_newfstat_ret(&fd, &statbuf);\n\n")

FSTAT64 = "SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)"
if not insert_before("fs/stat.c", FSTAT64,
        "extern void ksu_handle_fstat64_ret(unsigned long *fd, struct stat64 __user **statbuf_ptr);\n"):
    fail("fs/stat.c: fstat64 function not found exactly once")
patch("fs/stat.c", FSTAT64, "\treturn error;",
      "\tksu_handle_fstat64_ret(&fd, &statbuf);\n\n")

FSTATAT64 = "SYSCALL_DEFINE4(fstatat64, int, dfd, const char __user *, filename,"
s_ = rd("fs/stat.c")
if s_.count(FSTATAT64) == 1:
    patch("fs/stat.c", FSTATAT64,
          "\terror = vfs_fstatat(dfd, filename, &stat, flag);",
          "\tksu_handle_stat(&dfd, &filename, &flag);\n")
else:
    print("note: fstatat64 not found, skipped (only needed for 32-bit su)")

# kernel/reboot.c -- same existing insertion, now unconditional
patch("kernel/reboot.c",
      "SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,",
      "\t/* We only trust the superuser with rebooting the system. */",
      "\tksu_handle_sys_reboot(magic1, magic2, cmd, &arg);\n\n",
      "extern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg);\n")

# kernel/sys.c -- NEW: setresuid (required by inline_hook_check.mk,
# wasn't inserted by anything before)
patch("kernel/sys.c",
      "SYSCALL_DEFINE3(setresuid, uid_t, ruid, uid_t, euid, uid_t, suid)",
      "\tkruid = make_kuid(ns, ruid);",
      "\t(void)ksu_handle_setresuid(ruid, euid, suid);\n",
      "extern int ksu_handle_setresuid(uid_t ruid, uid_t euid, uid_t suid);\n")

# fs/read_write.c -- NEW: sys_read, UNCONDITIONAL (replaces the old
# ksu_vfs_read_hook bool-gated block; SUSFS gates internally, not here)
patch("fs/read_write.c",
      "SYSCALL_DEFINE3(read, unsigned int, fd, char __user *, buf, size_t, count)",
      "\tssize_t ret = -EBADF;\n",
      "\tksu_handle_sys_read(fd, &buf, &count);\n",
      "extern int ksu_handle_sys_read(unsigned int fd, char __user **buf_ptr, size_t *count_ptr);\n")

# drivers/input/input.c -- NEW: input_handle_event, UNCONDITIONAL
# (replaces the old ksu_input_hook bool-gated block)
patch("drivers/input/input.c",
      "void input_event(struct input_dev *dev,",
      "\tunsigned long flags;\n",
      "\tksu_handle_input_handle_event(&type, &code, &value);\n",
      "extern int ksu_handle_input_handle_event(unsigned int *type, unsigned int *code, int *value);\n")

print("ALL SUSFS-MODE HOOKS APPLIED (unconditional call sites, old bool-flag hooks removed)")
