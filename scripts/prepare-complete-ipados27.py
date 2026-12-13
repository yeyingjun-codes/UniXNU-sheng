#!/usr/bin/env python3
"""Build and verify the matching iPadOS 27 root image without creating a new signing identity.

The signed headers shipped in scripts/policies stay byte-for-byte unchanged. Only the
corresponding hash tables are recomputed from the pinned IPSW volumes, then checked with
the real C RSA verifier against every block of the original volumes. No device command is run.
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import tomllib
import uuid
from pathlib import Path

DEVICE = Path(__file__).resolve().parents[1]
CORE = (DEVICE / tomllib.loads((DEVICE / 'board.toml').read_text())['package']['unixnu']).resolve()
sys.path.insert(0, str(CORE / 'scripts'))
from unixnu import userdata
from unixnu.cli import parser as cli_parser
from unixnu.config import Context
from unixnu.ipsw import Ipsw

HEADER = struct.Struct('<8s4I2Q16s32s32s32sQ')
CHUNK = 8 * 1024 * 1024


def digest_file(path):
    result = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(CHUNK), b''):
            result.update(block)
    return result.hexdigest()


def raw_volume(source, component, name, expected_sha):
    """Materialize the exact raw bytes that will be placed in the userdata window."""
    destination = source.cache / (name + '.raw.dmg')
    if destination.is_file():
        if digest_file(destination) != expected_sha:
            raise SystemExit(f'{destination}: cached raw image differs from the signed profile')
        return destination
    image = source.disk_image(component)
    size = userdata.image_size(image)
    temporary = destination.with_suffix('.partial')
    digest = hashlib.sha256()
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with temporary.open('xb') as output:
            for block in userdata.disk_blocks(image, size):
                output.write(block)
                digest.update(block)
        if digest.hexdigest() != expected_sha:
            raise SystemExit(f'{name}: extracted raw image differs from the signed profile')
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def rebuild_signed_table(policy, raw, tree):
    """Recompute the hash table described by an existing signed header, without a private key."""
    header = (policy / 'manifest.header.bin').read_bytes()
    anchor = (policy / 'trusted-key.bin').read_bytes()
    if len(header) != 544 or len(anchor) != 395:
        raise SystemExit(f'{policy}: incomplete signed header or public anchor')
    # The 544-byte policy is a 160-byte signed header followed by a 384-byte RSA signature.
    # Hash-table metadata lives only in the first 160 bytes; do not unpack the signature.
    (magic, version, header_bytes, block_bytes, reserved, image_bytes, count,
     volume, expected_image, expected_table, expected_anchor, generation) = HEADER.unpack(header[:HEADER.size])
    if magic != b'VROOT01\0' or version != 1 or header_bytes != 160 or block_bytes != 4096 or reserved:
        raise SystemExit(f'{policy}: unsupported signed header')
    if raw.stat().st_size != image_bytes or count != (image_bytes + 4095) // 4096:
        raise SystemExit(f'{policy}: raw image geometry differs from its signature')
    if hashlib.sha256(anchor).digest() != expected_anchor:
        raise SystemExit(f'{policy}: public anchor differs from its signature')
    work = tree / 'build' / ('verified-root-' + policy.name)
    work.mkdir(parents=True, exist_ok=True)
    table = work / 'hashes.bin'
    image_hash, table_hash = hashlib.sha256(), hashlib.sha256()
    with raw.open('rb') as source, table.open('wb') as output:
        for index in range(count):
            block = source.read(min(4096, image_bytes - index * 4096))
            expected = min(4096, image_bytes - index * 4096)
            if len(block) != expected:
                raise SystemExit(f'{policy.name}: short raw volume at block {index}')
            digest = hashlib.sha256(block).digest()
            image_hash.update(block)
            table_hash.update(digest)
            output.write(digest)
        if source.read(1):
            raise SystemExit(f'{policy.name}: raw volume exceeds the signed bounds')
    if image_hash.digest() != expected_image or table_hash.digest() != expected_table:
        raise SystemExit(f'{policy.name}: IPSW bytes do not match the shipped signed hash table')
    (work / 'manifest.bin').write_bytes(header + table.read_bytes())
    (work / 'trusted-key.bin').write_bytes(anchor)
    verification = json.loads((policy / 'verification.json').read_text())
    subprocess.run([sys.executable, str(CORE / 'kits/VerifiedRoot/tools/verify_image.py'),
                    '--library', str(tree / 'build/verified-root-host/verified-root.dylib'),
                    '--manifest', str(work / 'manifest.bin'), '--trusted-key', str(work / 'trusted-key.bin'),
                    '--image', str(raw), '--volume-uuid', str(uuid.UUID(bytes=volume)),
                    '--minimum-generation', str(generation), '--output', str(work / 'verification.json')], check=True)
    verified = json.loads((work / 'verification.json').read_text())
    for key in ('image_bytes', 'blocks_verified', 'image_sha256', 'volume_uuid', 'generation', 'trusted_key_sha256'):
        if verified[key] != verification[key]:
            raise SystemExit(f'{policy.name}: {key} differs from the published signed policy')
    return work


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--os', default='27')
    args = parser.parse_args()
    cli = cli_parser()
    # unixnu's common options belong to the subparser, not the top-level parser:
    # `build ... -D DEVICE --os 27` is valid; `--device ... build` is not.
    ctx_args = cli.parse_args(['build', 'userdata', '-D', str(DEVICE), '--os', args.os])
    ctx = Context(ctx_args)
    ctx.refuse_example()
    profile = ctx.work.parent.name
    if profile != 'ipados-27.0.1-24A446':
        raise SystemExit(f'Refusing unexpected OS profile: {profile}')
    policy_root = DEVICE / 'scripts/policies' / profile
    tree = ctx.tree.resolve()
    # This host build only supplies the C verifier. Its disposable test keys are never used here.
    subprocess.run([sys.executable, str(CORE / 'kits/VerifiedRoot/tests/check.py'),
                    '--output', str(tree / 'build/verified-root-host'),
                    '--openssl-prefix', '/opt/homebrew/opt/openssl@3'], check=True)
    source = Ipsw(ctx)
    objects = []
    windows = []
    for window in ctx.board['userdata']['windows']:
        name = window['name']
        policy = policy_root / name
        expected = ctx.board['root'][name.lower() + '_image_sha256']
        expected_uuid = ctx.board['root'][name.lower() + '_volume_uuid']
        raw = raw_volume(source, window['component'], name, expected)
        work = rebuild_signed_table(policy, raw, tree)
        objects += ['--object', f'{name}.vroot={work / "hashes.bin"}']
        windows.append(dict(name=name, raw=str(raw), sha256=expected, volume_uuid=expected_uuid))
    ctx.args.object = objects
    image = userdata.build(ctx)
    report = json.loads(userdata.paths(ctx)[2].read_text())
    for window in windows:
        expected = ctx.board['root'][window['name'].lower() + '_image_sha256']
        actual = next(item for item in report['windows'] if item['name'] == window['name'])
        if actual['sha256'] != expected:
            raise SystemExit(f'{window["name"]}: userdata window differs from its signed policy')
    # make-userdata-full re-attaches the same pinned source DMGs and writes the whole
    # partition (windows + vroot objects + zeros) as one Android sparse image, checking
    # every hash against userdata-root.json. No second 15 GiB raw copy is made.
    partition_bytes = (ctx.board['userdata']['last_lba'] - ctx.board['userdata']['first_lba'] + 1) * ctx.board['userdata'].get('lba_bytes', 4096)
    full = image.with_name('userdata-full.img')
    full_args = [sys.executable, str(DEVICE / 'scripts/make-userdata-full.py')]
    for window in ctx.board['userdata']['windows']:
        full_args.append(str(source.disk_image(window['component'])))
    full_args += [str(userdata.paths(ctx)[2]), str(partition_bytes), str(full)]
    for obj in objects:
        full_args += ['--object', obj]
    subprocess.run(full_args, check=True)
    (image.parent / 'root-inputs.json').write_text(json.dumps(dict(profile=profile, windows=windows,
        seed_policy_headers='unchanged', new_signing_identity=False, device_touched=False), indent=2) + '\n')
    print(f'COMPLETE_ROOT: {image}')
    print(f'COMPLETE_USERDATA: {full}')


if __name__ == "__main__":
    main()
