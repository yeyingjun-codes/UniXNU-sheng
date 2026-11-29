"""Remove only the mount/policy hunk superseded by sheng-startup-failure-log.

The board patch owns the merged SystemOS/Data checkpoints. All other boot-progress
instrumentation remains unchanged. This is a context conflict resolution, not a
validation bypass.
"""
from pathlib import Path

p = Path('../UniXNU/patches/xnu-12377/zzz-boot-progress.patch')
s = p.read_text()
start = s.index('@@ -9113,12 +9117,23 @@ load_init_program(proc_t p)')
end = s.index('@@ -9647,6 +9662,7 @@ process_signature', start)
p.write_text(s[:start] + s[end:])
print('Removed only the superseded mount/policy hunk; board checkpoints remain.')
