#!/usr/bin/env python3
"""Report the exact occupied/free ranges when prelink cannot place native code.

No layout change and no validation bypass. Used to decide whether the old
__TEXT_BOOT_EXEC range is free for native code or must be retained.
"""
from pathlib import Path
import sys
from kc_image import Image

root = Path(sys.argv[1])   # the UniXNU checkout (out/ lives here)
profile = root / 'out/sheng/ipados-27.0.1-24A446/sheng_ipados27/tree'
native_path = profile / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837.unstripped.noctf'
cache_path = next((root / 'out/ipsw').glob('*/kernelcache.decompressed'))
cache = Image(cache_path.read_bytes())
native = Image(native_path.read_bytes())
print('COLLECTION')
for s in cache.segments:
    print(s['name'], hex(s['va']), hex(s['size']), 'file', hex(s.get('filesize', 0)))
print('NATIVE')
for s in native.segments:
    print(s['name'], hex(s['va']), hex(s['size']), 'file', hex(s.get('filesize', 0)))
print('ROOT KEXT OCCUPANCY')
for name, (_, offset) in cache.entries.items():
    if name == 'com.apple.kernel':
        continue
    for s in Image(cache.data, offset).segments:
        if s['size'] and s['name'] != '__LINKEDIT':
            print(name, s['name'], hex(s['va']), hex(s['size']))
