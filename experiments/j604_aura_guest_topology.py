"""J604 26D5036l. Host-side identity and guest CPU numbering checks only.
No guest startup, firmware execution, or writes to a device or boot volume.
"""
import json
from pathlib import Path
import plistlib
import runpy
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from bcal_hibernate_static import BUNDLES, boot_image, commands, inspect
from j604_aura_display_fixture import REV, once, sysctl


def native():
    assert sysctl('hw.model') == 'Mac16,1' and sysctl('kern.osversion') == '26D5036l'
    kernel = sysctl('kern.version').split('root:')[-1]
    assert kernel == 'xnu-13432.80.42~45/RELEASE_ARM64_T8132'
    image = boot_image()
    assert kernel.encode() in image
    _, regions = inspect(image)
    assert len(regions) == len(BUNDLES)-1 == 4
    # Use the kernel's own LC_BUILD_VERSION, not the outer collection's zero fields.
    builds = []
    for cmd, q, size in commands(image, 0):
        if cmd == 0x80000035:
            _, off, k = struct.unpack_from('<QQI', image, q+8)
            if image[q+k:q+size].split(b'\0')[0] == b'com.apple.kernel':
                builds.extend(struct.unpack_from('<III', image, b+8)
                              for a,b,_ in commands(image, off) if a == 0x32)
    assert builds == [(1, 0x1b0400, 0x1b0400)]
    cpus = {}
    running = []
    tree, = plistlib.loads(subprocess.check_output(
        ['ioreg', '-p', 'IODeviceTree', '-n', 'cpus', '-rd2', '-l', '-a']))
    for cpu in tree['IORegistryEntryChildren']:
        def number(key):
            return struct.unpack('<I', cpu[key])[0]
        i, cluster, reg = map(number, ('cpu-id', 'cluster-id', 'reg'))
        kind = cpu['cluster-type'].rstrip(b'\0').decode()
        assert i == cpu['logical-cpu-id'] and i not in cpus
        assert cluster == reg >> 8 and kind == ('P' if cluster else 'E')
        cpus[i] = (reg, kind)
        if cpu['state'].rstrip(b'\0') == b'running':
            running.append(i)
    assert sorted(cpus) == list(range(int(sysctl('hw.physicalcpu')))) == list(range(10))
    for level, letter in enumerate(('P', 'E')):
        assert sum(t == letter for r,t in cpus.values()) == int(sysctl(f'hw.perflevel{level}.physicalcpu'))
    assert len(running) == 1
    return cpus, running[0]


def host_test(repo, cpus):
    with TemporaryDirectory(prefix='j604-cpu-') as name:
        root = Path(name)
        tests = root/'tests/python'
        tests.mkdir(parents=True)
        (root/'src').mkdir()
        for rel in ('src/smp.c', 'tests/python/host_compiler.py',
                    'tests/python/test_smp_timeouts.py', 'tests/python/test_smp_guest_mpidr.py'):
            (root/rel).write_bytes(subprocess.check_output(['git', '-C', repo, 'show', REV+':'+rel]))
        script = tests/'test_smp_guest_mpidr.py'
        test = 'test_smp_guest_mpidr_preserves_die_bits'
        sys.path.insert(0, str(tests))
        try:
            baseline = runpy.run_path(str(script))
            assert baseline['REPO'].resolve() == root.resolve()
            baseline[test](root)
            # The native tree does not supply the running core's actual MPIDR.
            # Model the same E=0, P=1 upper affinity as upstream, with every boot index.
            setup = [f'    set_cpu({i}, {reg}, "{kind}");' for i,(reg,kind) in cpus.items()]
            setup.append('    for (int k = 0; k < 10; k++) {')
            setup.append('        boot_cpu_idx = k;')
            setup.append('        boot_cpu_mpidr = cpu_info[k].reg | ((u64)cpu_info[k].cluster << 16);')
            for i,(reg,kind) in cpus.items():
                expected = reg | ((kind == 'P') << 16)
                setup.append(f'        assert(smp_guest_mpidr({i}) == {expected});')
            setup.extend(['        for (int i = 0; i < 10; ++i)',
                          '            for (int j = 0; j < i; ++j)',
                          '                assert(smp_guest_mpidr(i) != smp_guest_mpidr(j));', '    }'])
            anchor = '    return 0;'
            script.write_text(once(script.read_text(), anchor, '\n'.join(setup+[anchor])))
            runpy.run_path(str(script))[test](root)
        finally:
            sys.path.pop(0)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit('Use assertions and supply an Aura Git checkout')
    cpus, running = native()
    host_test(sys.argv[1], cpus)
    print(json.dumps(dict(native='Mac16,1 26D5036l', kernel_build='27.4.0', display_sections=4,
                          native_running_hint=running, guest_numbering_cases=len(cpus)**2,
                          unique_per_case=len(cpus), guest_booted=False)))
