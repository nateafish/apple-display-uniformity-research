"""Replay J604's native DCP segment descriptors in Aura's host-only FDT test.

Run with Python 3.12+ on the specified Mac, passing an Aura Git checkout
and the aurora22 include/linux/soc/apple directory.
Only private temporary host tests are compiled. No guest, real mapping,
device tree installation, controller commands or persistent hardware changes.
"""
from hashlib import sha256
import io
from pathlib import Path
import plistlib
import re
import runpy
import struct
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

REV = 'f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2'
TEST = 'tests/python/test_m4_dcp_handoff.py'
CASE = 'test_m4_dcp_handoff_follows_the_firmware_and_the_panel'


def node(name):
    out = subprocess.check_output(['ioreg', '-p', 'IODeviceTree', '-n', name, '-rd1', '-l', '-a'])
    record, = plistlib.loads(out)
    assert record['IORegistryEntryName'] == name
    return record


def sysctl(key):
    return subprocess.check_output(['sysctl', '-n', key], text=True).strip()


def once(text, old, new):
    assert text.count(old) == 1
    return text.replace(old, new)


def driver_checks(headers):
    """aurora22 de3d42b7, unmodified predicates with property reads via libfdt."""
    specs = [
        ('display.h', 'dfaa3f16400ee36bf608eba4cabc6e9c707a675058eb702f8750b5ced05656a2',
         ['apple_dcp_image_v27_2', 'apple_t8132_dcp_any_v27_2', 'apple_t8132_dcp_v27_2']),
        ('t8132.h', 'bfb8bbec59724baa8986ee950ac490af0d1f04ff66f56af51690baf7676fb753',
         ['apple_t8132_dcp_fw_26_6_2', 'apple_t8132_dcp_m4_ready']),
    ]
    code = r"""
struct device_node { int pos; };
static bool of_device_is_compatible(const struct device_node *np, const char *s)
{ return fdt_node_check_compatible(dt, np->pos, s) == 0; }
static bool of_property_present(const struct device_node *np, const char *s)
{ return fdt_getprop(dt, np->pos, s, NULL) != NULL; }
static int of_property_count_u32_elems(const struct device_node *np, const char *s)
{
    int len;
    if (!fdt_getprop(dt, np->pos, s, &len) || len % 4) return -1;
    return len / 4;
}
static int of_property_read_u32_array(const struct device_node *np, const char *s,
                                      u32 *dest, int count)
{
    int len;
    const fdt32_t *p = fdt_getprop(dt, np->pos, s, &len);
    if (!p || len < count * 4) return -1;
    for (int i = 0; i < count; i++) dest[i] = fdt32_ld(p+i);
    return 0;
}
#define of_property_read_u32(np, key, out) of_property_read_u32_array(np, key, out, 1)
"""
    for name, digest, functions in specs:
        data = (Path(headers)/name).read_bytes()
        assert sha256(data).hexdigest() == digest, name
        text = data.decode()
        for fn in functions:
            start = text.index('static inline bool '+fn+'(')
            code += text[start:text.index('\n}', start)+2]+'\n'
    return code + r"""
static void check_linux(int cells, bool accept27, bool accept26)
{
    struct device_node node = {fdt_path_offset(dt, "dcp")};
    assert(node.pos >= 0);
    assert(of_device_is_compatible(&node, "apple,t8132-dcp"));
    assert(of_property_count_u32_elems(&node, "apple,firmware-version") == cells);
    assert(of_property_count_u32_elems(&node, "apple,firmware-compat") == cells);
    assert(apple_t8132_dcp_v27_2(&node) == accept27);
    assert(apple_t8132_dcp_m4_ready(&node) == accept26);
}
"""


def local_case(root, source, headers):
    assert sysctl('hw.model') == 'Mac16,1' and sysctl('kern.osversion') == '26D5036l'
    assert sysctl('kern.version').endswith('xnu-13432.80.42~45/RELEASE_ARM64_T8132')
    chosen = node('chosen')
    for prop in ('firmware-version', 'system-firmware-version'):
        assert chosen[prop].rstrip(b'\0') == b'mBoot-20457.80.49.0.1'
    firmware = (root/'src/firmware.c').read_text()
    row, = [s for s in firmware.splitlines() if '"mBoot-20457.80.49.0.1"' in s]
    assert '[V27_4B1]' in row and '{27, 3, 98, 1}, 4,' in row
    disp = node('disp0')
    assert 'external' not in disp and struct.unpack('<II', disp['clock-ids']) == (364, 431)
    nub = node('iop-dcp-nub')
    uuid = nub['uuid'].rstrip(b'\0').decode('ascii')
    assert re.fullmatch('[0-9a-fA-F-]{36}', uuid)
    segs = list(struct.iter_unpack('<QQQII', nub['segment-ranges']))
    assert len(segs) == 7 and sysctl('hw.memsize') == str(16 << 30)
    assert [s[4] for s in segs] == [1, 0, 10, 2, 2, 2, 2]
    # Only extend the test fixture. Production C and existing checks stay unchanged.
    source = once(source, 'V27_0, V27_2 };', 'V27_0, V27_2, V27_3B, V27_4B1 };')
    source = once(source, 'u32 num[3];', 'u32 num[4];')
    anchor = 'static const struct fw_version_info fw_versions[] = {'
    source = once(source, anchor, anchor+'\n'+row)
    main_decl = 'int main(int argc, char **argv)'
    source = once(source, main_decl, driver_checks(headers)+main_decl)
    anchor = '    handed_over(&pro, V27_2, true);'
    rows = ',\n'.join('        SEG(' + ', '.join(hex(i)+'UL' for i in seg) + ')' for seg in segs)
    extra = '''
    check_linux(3, true, false);
    handed_over(&j604, V26_6_2, true);
    check_linux(3, false, true);
    struct board local = {"j604-current", "%s", 16UL << 30, 0, true, 7, {
%s}};
    handed_over(&local, V27_4B1, true);
    check_linux(4, false, false);
    local.name = "j604-control";
    local.native = false;
    handed_over(&local, V27_4B1, false);
    check_linux(4, false, false);
''' % (uuid, rows)
    return once(source, anchor, anchor+extra)


def main(repo, headers):
    archive = subprocess.check_output(['git', '-C', repo, 'archive', REV, TEST,
                                       'src/kboot.c', 'src/kboot.h', 'src/adt.h',
                                       'src/firmware.c', 'src/libfdt'])
    with TemporaryDirectory(prefix='j604-aura-display-') as td:
        root = Path(td)
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(root, filter='data')
        test = root/TEST
        base = root/'base'
        base.mkdir()
        runpy.run_path(str(test))[CASE](base)
        print('Upstream M4 handoff baseline passed')
        test.write_text(local_case(root, test.read_text(), headers))
        current = root/'current'
        current.mkdir()
        runpy.run_path(str(test))[CASE](current)
        for name in ('j604-current', 'j604-control'):
            assert (current/f'{name}-27.4 beta.dtb').stat().st_size > 0
        print('J604 26D5036l, 7 segments, 2 clock IDs, 4 version components')
        print('Host FDT with simulated mappings: complete and ready')
        print('aurora22 internal predicates (v27, retained): 27.2 yes/no, 26.6.2 no/yes, 27.4 beta no/no')
        print('Control without PIODMA alias: no handoff or ready marker')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit('Run with assertions enabled and paths to Aura and aurora22 include/linux/soc/apple')
    main(*sys.argv[1:])
