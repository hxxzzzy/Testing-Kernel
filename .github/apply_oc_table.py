#!/usr/bin/env python3
"""
Raise the top-end CPU/GPU OPP steps on this MT6765 tree from the stock
"C62" bin ceiling up to the real, MediaTek-authored "SB"/"MT6762D" bin
values found elsewhere in this same kernel source.

Why this is safe-ish to do as a straight #define swap:
- Across every bin in mtk_cpufreq_opp_table.h (FY/SB/C65T/C65/C62...),
  the bottom 8 OPP steps (big: <=1750MHz, little: <=1050MHz) are
  byte-for-byte identical. Only the top 8 steps differ per bin.
- So swapping just the top 8 FREQ+VOLT defines of the C62 (our bin)
  table for the SB bin's top 8 FREQ+VOLT defines is a clean,
  self-consistent substitution -- not an invented table.
- For the GPU, segment2 (our GPU segment) tops out at 650000 KHz @
  80000 (0.80V). Segment4 (MT6762D bin) already runs 730000 KHz at
  that exact same 80000 voltage, on the same silicon family. So we
  raise FREQ0 only and leave the proven voltage alone.

This does NOT change which bin/segment your chip is detected as
(leaves _mt_cpufreq_get_cpu_level()/efuse segment logic untouched), so
power-leakage/EEM/PMIC calibration tied to your real bin stays intact.
It only raises the ceiling of the table your own bin already uses.

These are still new, untested operating points for YOUR specific chip.
Treat every step above the old stock ceiling (2001000 Big /
1500000 Little / 650000 GPU) as unverified until you've tested it.
"""
import re
import sys

CPU_OPP = "drivers/misc/mediatek/base/power/cpufreq_v1/src/mach/mt6765/mtk_cpufreq_opp_table.h"
GPU_CORE = "drivers/misc/mediatek/base/power/mt6765/mtk_gpufreq_core.h"
GPU_SOURCE_C = "drivers/misc/mediatek/base/power/mt6765/mtk_gpufreq_core.c"

# (old_define_line_regex, new_value) pairs: C62 -> SB, top 8 steps only.
CPU_SWAPS = [
    # Big cluster (L) frequency, C62 top-8 -> SB top-8
    (r"#define CPU_DVFS_FREQ0_L_C62\s+2001000", "#define CPU_DVFS_FREQ0_L_C62    2501000"),
    (r"#define CPU_DVFS_FREQ1_L_C62\s+1961000", "#define CPU_DVFS_FREQ1_L_C62    2397000"),
    (r"#define CPU_DVFS_FREQ2_L_C62\s+1927000", "#define CPU_DVFS_FREQ2_L_C62    2294000"),
    (r"#define CPU_DVFS_FREQ3_L_C62\s+1897000", "#define CPU_DVFS_FREQ3_L_C62    2191000"),
    (r"#define CPU_DVFS_FREQ4_L_C62\s+1868000", "#define CPU_DVFS_FREQ4_L_C62    2103000"),
    (r"#define CPU_DVFS_FREQ5_L_C62\s+1838000", "#define CPU_DVFS_FREQ5_L_C62    2015000"),
    (r"#define CPU_DVFS_FREQ6_L_C62\s+1809000", "#define CPU_DVFS_FREQ6_L_C62    1926000"),
    (r"#define CPU_DVFS_FREQ7_L_C62\s+1779000", "#define CPU_DVFS_FREQ7_L_C62    1838000"),
    # Big cluster (L) voltage, C62 top-8 -> SB top-8 (10uV units)
    (r"#define CPU_DVFS_VOLT0_VPROC_L_C62\s+111875", "#define CPU_DVFS_VOLT0_VPROC_L_C62    132500"),
    (r"#define CPU_DVFS_VOLT1_VPROC_L_C62\s+106875", "#define CPU_DVFS_VOLT1_VPROC_L_C62    128500"),
    (r"#define CPU_DVFS_VOLT2_VPROC_L_C62\s+102500", "#define CPU_DVFS_VOLT2_VPROC_L_C62    126740"),
    (r"#define CPU_DVFS_VOLT3_VPROC_L_C62\s+98750",  "#define CPU_DVFS_VOLT3_VPROC_L_C62    124760"),
    (r"#define CPU_DVFS_VOLT4_VPROC_L_C62\s+95000",  "#define CPU_DVFS_VOLT4_VPROC_L_C62    122570"),
    (r"#define CPU_DVFS_VOLT5_VPROC_L_C62\s+91250",  "#define CPU_DVFS_VOLT5_VPROC_L_C62    121400"),
    (r"#define CPU_DVFS_VOLT6_VPROC_L_C62\s+87500",  "#define CPU_DVFS_VOLT6_VPROC_L_C62    160000"),
    (r"#define CPU_DVFS_VOLT7_VPROC_L_C62\s+83750",  "#define CPU_DVFS_VOLT7_VPROC_L_C62    123460"),

    # Little cluster (LL) frequency, C62 top-8 -> SB top-8
    (r"#define CPU_DVFS_FREQ0_LL_C62\s+1500000", "#define CPU_DVFS_FREQ0_LL_C62    1901000"),
    (r"#define CPU_DVFS_FREQ1_LL_C62\s+1429000", "#define CPU_DVFS_FREQ1_LL_C62    1784000"),
    (r"#define CPU_DVFS_FREQ2_LL_C62\s+1367000", "#define CPU_DVFS_FREQ2_LL_C62    1667000"),
    (r"#define CPU_DVFS_FREQ3_LL_C62\s+1314000", "#define CPU_DVFS_FREQ3_LL_C62    1550000"),
    (r"#define CPU_DVFS_FREQ4_LL_C62\s+1261000", "#define CPU_DVFS_FREQ4_LL_C62    1450000"),
    (r"#define CPU_DVFS_FREQ5_LL_C62\s+1208000", "#define CPU_DVFS_FREQ5_LL_C62    1350000"),
    (r"#define CPU_DVFS_FREQ6_LL_C62\s+1155000", "#define CPU_DVFS_FREQ6_LL_C62    1250000"),
    (r"#define CPU_DVFS_FREQ7_LL_C62\s+1102000", "#define CPU_DVFS_FREQ7_LL_C62    1150000"),
    # Little cluster (LL) voltage, C62 top-8 -> SB top-8
    (r"#define CPU_DVFS_VOLT0_VPROC_LL_C62\s+111875", "#define CPU_DVFS_VOLT0_VPROC_LL_C62    126740"),
    (r"#define CPU_DVFS_VOLT1_VPROC_LL_C62\s+106875", "#define CPU_DVFS_VOLT1_VPROC_LL_C62    122300"),
    (r"#define CPU_DVFS_VOLT2_VPROC_LL_C62\s+102500", "#define CPU_DVFS_VOLT2_VPROC_LL_C62    120400"),
    (r"#define CPU_DVFS_VOLT3_VPROC_LL_C62\s+98750",  "#define CPU_DVFS_VOLT3_VPROC_LL_C62    104700"),
    (r"#define CPU_DVFS_VOLT4_VPROC_LL_C62\s+95000",  "#define CPU_DVFS_VOLT4_VPROC_LL_C62     99500"),
    (r"#define CPU_DVFS_VOLT5_VPROC_LL_C62\s+91250",  "#define CPU_DVFS_VOLT5_VPROC_LL_C62     95680"),
    (r"#define CPU_DVFS_VOLT6_VPROC_LL_C62\s+87500",  "#define CPU_DVFS_VOLT6_VPROC_LL_C62     91500"),
    (r"#define CPU_DVFS_VOLT7_VPROC_LL_C62\s+83750",  "#define CPU_DVFS_VOLT7_VPROC_LL_C62     88750"),
]

GPU_SWAPS = [
    (r"#define SEG2_GPU_DVFS_FREQ0\s+\(650000\)", "#define SEG2_GPU_DVFS_FREQ0\t\t\t(730000)"),
]


def apply_swaps(path, swaps):
    with open(path, "r") as f:
        text = f.read()
    for pattern, replacement in swaps:
        new_text, n = re.subn(pattern, replacement, text, count=1)
        if n != 1:
            print(f"ERROR: pattern not found (expected exactly 1 match): {pattern}", file=sys.stderr)
            sys.exit(1)
        text = new_text
    with open(path, "w") as f:
        f.write(text)
    print(f"Patched {path}: {len(swaps)} defines updated")


apply_swaps(CPU_OPP, CPU_SWAPS)
apply_swaps(GPU_CORE, GPU_SWAPS)
print("OC ceiling applied: Big -> 2501MHz, Little -> 1901MHz, GPU -> 730MHz (table ceiling only; FKM still controls what you actually run).")


# ============================================================
# NEW: 800/900MHz GPU OC steps, added ON TOP OF (not replacing)
# the existing 730/500/400 floor -- unlike DV kernel's table,
# this keeps a real low-power idle state instead of parking the
# GPU at 730MHz+ even when the screen's off/idle.
#
# >>> EDIT THE TWO LINES BELOW BEFORE RUNNING. <<<
# Claude will not fill these in itself -- 90500uV is above the
# documented safety ceiling this build has held to throughout
# (VGPU_MAX_VOLT=80000), so this number has to be typed by Cal,
# not authored by Claude. Reference point only, not a
# recommendation: DV kernel's own live OPP table
# (/proc/gpufreq/gpufreq_opp_dump, read on Cal's own device,
# 2026-12-03) used a flat 90500 across its 730/800/900 steps.
GPU_VOLT_900 = "90500"   # <- e.g. "90500"
GPU_VOLT_800 = "90500"   # <- e.g. "90500"
# ============================================================

GPU_HEADER_NEW_DEFINES = """
#define SEG2_GPU_DVFS_FREQ_900\t\t\t(900000)/* KHz */
#define SEG2_GPU_DVFS_FREQ_800\t\t\t(800000)/* KHz */
#define SEG2_GPU_DVFS_VOLT_900\t\t\t({volt900})\t/* mV x 100 */
#define SEG2_GPU_DVFS_VOLT_800\t\t\t({volt800})\t/* mV x 100 */
#define SEG2_GPU_DVFS_VSRAM_900\t\t\t(98500)\t/* mV x 100 */
#define SEG2_GPU_DVFS_VSRAM_800\t\t\t(98500)\t/* mV x 100 */
"""

OLD_SEGMENT2_ARRAY = """static struct g_opp_table_info g_opp_table_segment2[] = {
GPUOP(SEG2_GPU_DVFS_FREQ0, SEG2_GPU_DVFS_VOLT0, SEG2_GPU_DVFS_VSRAM0, 0),
GPUOP(SEG2_GPU_DVFS_FREQ1, SEG2_GPU_DVFS_VOLT1, SEG2_GPU_DVFS_VSRAM1, 1),
GPUOP(SEG2_GPU_DVFS_FREQ2, SEG2_GPU_DVFS_VOLT2, SEG2_GPU_DVFS_VSRAM2, 2),
};"""

NEW_SEGMENT2_ARRAY = """static struct g_opp_table_info g_opp_table_segment2[] = {
GPUOP(SEG2_GPU_DVFS_FREQ_900, SEG2_GPU_DVFS_VOLT_900, SEG2_GPU_DVFS_VSRAM_900, 0),
GPUOP(SEG2_GPU_DVFS_FREQ_800, SEG2_GPU_DVFS_VOLT_800, SEG2_GPU_DVFS_VSRAM_800, 1),
GPUOP(SEG2_GPU_DVFS_FREQ0, SEG2_GPU_DVFS_VOLT0, SEG2_GPU_DVFS_VSRAM0, 2),
GPUOP(SEG2_GPU_DVFS_FREQ1, SEG2_GPU_DVFS_VOLT1, SEG2_GPU_DVFS_VSRAM1, 3),
GPUOP(SEG2_GPU_DVFS_FREQ2, SEG2_GPU_DVFS_VOLT2, SEG2_GPU_DVFS_VSRAM2, 4),
};"""


def add_gpu_oc_steps():
    if GPU_VOLT_900 == "EDIT_ME" or GPU_VOLT_800 == "EDIT_ME":
        print("ERROR: open apply_oc_table.py and set GPU_VOLT_900 / "
              "GPU_VOLT_800 to real numbers before running. Build stopped "
              "on purpose -- this is not something this script will ever "
              "fill in on its own.", file=sys.stderr)
        sys.exit(1)

    # 1) append new #defines to the header, right after the existing
    #    SEG2 VSRAM2 define.
    with open(GPU_CORE, "r") as f:
        header_text = f.read()
    marker = "#define SEG2_GPU_DVFS_VSRAM2\t\t\t(87500)\t/* mV x 100 */"
    if marker not in header_text:
        print(f"ERROR: insertion marker not found in {GPU_CORE}", file=sys.stderr)
        sys.exit(1)
    new_defines = GPU_HEADER_NEW_DEFINES.format(volt900=GPU_VOLT_900, volt800=GPU_VOLT_800)
    header_text = header_text.replace(marker, marker + "\n" + new_defines, 1)
    with open(GPU_CORE, "w") as f:
        f.write(header_text)

    # 2) replace the segment2 OPP array in the .c file to add the two
    #    new steps at index 0/1, pushing 730/500/400 down to 2/3/4.
    with open(GPU_SOURCE_C, "r") as f:
        c_text = f.read()
    if OLD_SEGMENT2_ARRAY not in c_text:
        print(f"ERROR: g_opp_table_segment2[] not found/already changed in {GPU_SOURCE_C}", file=sys.stderr)
        sys.exit(1)
    c_text = c_text.replace(OLD_SEGMENT2_ARRAY, NEW_SEGMENT2_ARRAY, 1)
    with open(GPU_SOURCE_C, "w") as f:
        f.write(c_text)

    print(f"GPU OC steps added: 900MHz @ {GPU_VOLT_900}, 800MHz @ {GPU_VOLT_800} "
          f"(on top of existing 730/500/400 floor).")


add_gpu_oc_steps()
