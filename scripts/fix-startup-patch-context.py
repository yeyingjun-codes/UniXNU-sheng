"""Align overlapping startup checkpoints without dropping board policy code."""
from pathlib import Path

p = Path('../UniXNU/patches/xnu-12377/zzz-boot-progress.patch')
s = p.read_text()
start = s.index('@@ -9113,12 +9117,23 @@ load_init_program(proc_t p)')
end = s.index('@@ -9647,6 +9662,7 @@ process_signature', start)
block = '''@@ -9113,12 +9113,17 @@ load_init_program(proc_t p)
 	    VM_MAP_KERNEL_FLAGS_ANYWHERE());
 	user_addr_t init_envp = USER_ADDR_NULL;
 #if defined(XNU_OWNER_CACHE_MOUNT) && XNU_OWNER_CACHE_MOUNT
+	boot_progress_stage("SystemOS mount enter");
 	int cache_error = native_owner_cache_prepare(p, (user_addr_t)scratch_addr, &init_envp);
+	boot_progress_stage("SystemOS mount returned");
 	if (cache_error) panic("offline owner SystemOS mount failed: %d", cache_error);
 #endif
 #if defined(XNU_OWNER_DATA_MOUNT) && XNU_OWNER_DATA_MOUNT
+	boot_progress_stage("Data mount enter");
 	int data_error = native_owner_data_prepare(p, (user_addr_t)scratch_addr);
+	boot_progress_stage("Data mount returned");
 	if (data_error) panic("offline scratch Data mount failed: %d", data_error);
 #endif
 #if CONFIG_MEMORYSTATUS
'''
s = s[:start] + block + s[end:]
p.write_text(s)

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
print('Aligned only the overlapping mount/policy hunks; all board logic remains.')
