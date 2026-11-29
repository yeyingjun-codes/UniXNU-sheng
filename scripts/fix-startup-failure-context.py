"""Align only the board startup-failure-log hunk with upstream boot-progress.

The upstream core patch inserts temporary watchdog checkpoints. The board patch
expects the alternative no-BootProgress form. Align context while preserving all
logging and policy behavior; upstream files are untouched.
"""
from pathlib import Path

p = Path('patches/xnu-12377/sheng-startup-failure-log.patch')
s = p.read_text()
start = s.index('@@ -10118,6 +10118,8 @@')
end = s.index('diff --git a/osfmk/kern/debug.c', start)
block = '''@@ -9113,12 +9117,16 @@ load_init_program(proc_t p)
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
+	extern void boot_log_startup_result(const char *, int) __attribute__((weak_import));
+	if (&boot_log_startup_result) boot_log_startup_result("Data mount returned", data_error);
+	boot_progress_stage("Data mount returned");
 	if (data_error) panic("offline scratch Data mount failed: %d", data_error);
 #endif
 #if CONFIG_MEMORYSTATUS
'''
s = s[:start] + block + s[end:]
p.write_text(s)
print('Aligned only the overlapping Data-mount context; board logging preserved.')
