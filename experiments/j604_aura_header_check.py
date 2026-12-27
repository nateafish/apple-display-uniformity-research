"""Offline compatibility check for Aura f4270ab6. Optional local registry metadata only.

Reads a local upstream checkout. Requires its pinned construct==2.10.70.
Only the five data declarations from the hash-checked schema are evaluated.
"""
import argparse
import ast
import hashlib
from io import BytesIO
from pathlib import Path
import struct
import plistlib
import subprocess

import construct as c
import j604_afkv2 as v2

EPIC_SHA256 = 'e8382ad46b6fe3bc5cedc53275fd03ed727e247dbb5dafe7c5f9b61f871baa5e'


def declarations(source):
    if hashlib.sha256(source).hexdigest() != EPIC_SHA256:
        raise ValueError('unexpected Aura epic.py')
    names = ['EPICType', 'EPICCategory', 'EPICSubtype', 'EPICHeader', 'EPICSubHeader']
    scope = {name: getattr(c, name) for name in
             ('Struct', 'Enum', 'Const', 'Default', 'Hex', 'Int8ul', 'Int16ul', 'Int32ul', 'Int64ul')}
    scope['__builtins__'] = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', None) in names:
            scope[node.targets[0].id] = eval(compile(ast.Expression(node.value), 'epic.py', 'eval'), scope)
    return scope['EPICHeader'], scope['EPICSubHeader']


def check(root):
    proxy = root / 'proxyclient'
    trace = (proxy / 'hv/trace_dcp.py').read_text()
    rb = (proxy / 'aura/fw/afk/rbep.py').read_text()
    pkt = (root / 'src/s2r_dcp_pkt.c').read_text()
    assert '0x22: DCPExpertService,' in trace
    classes = {n.name: n for n in ast.parse(trace).body if isinstance(n, ast.ClassDef)}
    expert = classes['DCPExpertService']
    assert [n.id for n in expert.bases] == ['EPICEp']
    assert len(expert.body) == 1 and ast.unparse(expert.body[0]) == "NAME = 'dcpexpert'"
    ipc, = [n for n in classes['EPICEp'].body if getattr(n, 'name', '') == 'handle_ipc']
    calls = [ast.unparse(n.func) for n in ast.walk(ipc) if isinstance(n, ast.Call)]
    assert [x for x in calls if x.endswith('.parse_stream')] == [
        'EPICHeader.parse_stream', 'EPICSubHeader.parse_stream']
    assert 'yield hdr[8:] + payload' in rb
    assert '#define S2R_DCP_EP 0x37' in ' '.join(pkt.split())
    assert 'if ((m1 & 0xff) != S2R_DCP_EP) return;' in ' '.join(pkt.split())
    s2r = (root / 'src/sptm_virt_s2r.c').read_text()
    assert 'r->val = val;' in s2r
    assert 'sptm_virt_s2r_note(ctx, addr, *val, write, width);' in s2r
    assert 's2r_dcp_watch(addr, val, width);' in s2r
    hdr, sub = declarations((proxy / 'aura/fw/afk/epic.py').read_bytes())
    assert hdr.sizeof() == sub.sizeof() == 24

    # Independent positive control. No ring framing, exactly as seen by handle_ipc.
    classic = struct.pack('<IIBHBIQ', 1, 3, 2, 7, 0, 0, 0)
    classic += struct.pack('<IBBHQHHI', 0, 4, 0x30, 0xc0, 0, 1, 0, 0)
    stream = BytesIO(classic)
    assert hdr.parse_stream(stream).type == 'COMMAND'
    assert sub.parse_stream(stream).category == 'COMMAND'
    assert stream.tell() == len(classic) == 48

    # rbep.read() retains channel and type, both zero for AFKv2. Offset
    # eight in this input is sequence, not the bare frame's token.
    for seq, problem in [(7, 'version'), (2, 'unk')]:
        for size in (0, 8, 32):
            frame = struct.pack('<BBHIQBBHI', seq, 0, 1, 16 + size, 0, 0xc0,
                                int(size != 0), 0, 0) + bytes(size)
            reader_data = bytes(8) + frame
            try:
                hdr.parse_stream(BytesIO(reader_data))
            except c.ConstError as exc:
                assert exc.path.endswith(' -> ' + problem)
            else:
                raise AssertionError('expected EPIC constant mismatch')
            decoded = v2.decode(reader_data, 'aura')
            assert decoded['sequence'] == seq and decoded['payload_bytes'] == size
            print('AFKv2 bytes', len(frame), 'rejected by EPIC at', problem, 'v2 parsed')
    print('Classic EPIC control parsed, endpoint mapping and recorder scope checked')


def local_registry():
    # Verify the published service topology independently of the Aura model.
    # DCPEndpoint3 and interface-id 3 do not themselves disclose a wire number.
    for n, leaf in ((1, 'system'), (3, 'dcpexpert-service'), (4, 'disp0-service'),
                    (24, 'AppleDCPLinkServiceSoC')):
        name = f'DCPEndpoint{n}'
        root, = plistlib.loads(subprocess.check_output(
            ['/usr/sbin/ioreg', '-a', '-l', '-r', '-n', name, '-d', '4']))
        assert root['IORegistryEntryName'] == name
        node = root
        path = [leaf] if n == 24 else ['AFK' + name, 'AFKEPInterfaceServiceKextV2', leaf]
        for target in path:
            node, = [x for x in node['IORegistryEntryChildren'] if x['IORegistryEntryName'] == target]
        print(name, leaf)
        if n == 3:
            assert node['role'] == 'DCP' and node['IOObjectClass'] == 'AFKEPInterfaceKextV2'
            state = node['DebugState']
            print('internal Expert interface', node['interface-id'],
                  {k: state[k] for k in ('isOpen', 'session-count', 'enqueued-commands', 'handled-responses')})


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('aura', type=Path, help='local Aura f4270ab6 source directory')
    parser.add_argument('--local-registry', action='store_true', help='also check local macOS service names')
    v2.arguments(parser)
    args = parser.parse_args()
    check(args.aura)
    if args.local_registry:
        local_registry()
    if args.afkv2 or args.tx_file or args.framing:
        v2.display(args, parser)
