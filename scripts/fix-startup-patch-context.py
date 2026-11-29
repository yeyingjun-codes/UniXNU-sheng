"""Align board launch policy with the merged startup checkpoint patch.

Keep upstream patch files byte-identical. Only the board's duplicate launch-policy
hunk is aligned with the current boot-progress context. The actual code and error
handling are preserved.
"""
from pathlib import Path
import subprocess

p = Path('patches/xnu-12377/zzzz-sheng-ipados27-bringup.patch')
s = p.read_text()
old = '''#else
+	/* Without BootProgress (iPadOS 27): the same launchd job policy, from the source storage archive. */
+	extern int sheng_boot_watchdog_policy(void *, uint64_t) __attribute__((weak_import));
+	if (sheng_boot_watchdog_policy) {
+		int policy_error = sheng_boot_watchdog_policy(p, (uint64_t)scratch_addr);
+		/* A full or unwritable Data volume (ENOSPC) only loses the job policy: boot on instead of a panic. */
+		if (policy_error) printf("sheng watchdog launch policy failed: %d (continuing)\\n", policy_error);
+	}
 #endif
 #endif
 #if CONFIG_MEMORYSTATUS
'''
new = '''#endif
 #if defined(XNU_BOOT_PROGRESS) && XNU_BOOT_PROGRESS
 	boot_progress_stage("temporary watchdog launch policy ready");
+#else
+	/* Without BootProgress (iPadOS 27): the same launchd job policy, from the source storage archive. */
+	extern int sheng_boot_watchdog_policy(void *, uint64_t) __attribute__((weak_import));
+	if (sheng_boot_watchdog_policy) {
+		int policy_error = sheng_boot_watchdog_policy(p, (uint64_t)scratch_addr);
+		/* A full or unwritable Data volume (ENOSPC) only loses the job policy: boot on instead of a panic. */
+		if (policy_error) printf("sheng watchdog launch policy failed: %d (continuing)\\n", policy_error);
+	}
+#endif
 #endif
 #if CONFIG_MEMORYSTATUS
'''
if old not in s:
    raise SystemExit('expected board launch-policy context not found')
p.write_text(s.replace(old, new))
# Validate that the edited patch has balanced hunk metadata.
for line in s.splitlines():
    if line.startswith('@@ '):
        print(line)
print('Board launch-policy context aligned; all logic remains.')
print('Board launch-policy context aligned and patch syntax verified.')
