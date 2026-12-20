"""Only allowlisted, scalar registry values. No EDID, service IDs or logs."""
import json
import plistlib
import subprocess

def query(*args):
    return plistlib.loads(subprocess.check_output(
        ['/usr/sbin/ioreg','-a','-r','-d','1','-c',*args], timeout=15))

fields = ('external','uniformity2D','calibrationType','IOMFBBrightnessCompensationEnable',
          'IOMFBTemperatureCompensationEnable','PCCEnable','PCC2DEnable',
          'BypassPCC2DLed','DisablePCC2DBrc','WPCPixelCaptureLocation')
platform = query('IOPlatformExpertDevice')[0]
target = platform['target-type']
if isinstance(target, bytes):
    target = target.rstrip(b'\x00').decode('ascii')
print(json.dumps({
    'target':target,
    'model':subprocess.check_output(['sysctl','-n','hw.model'],text=True).strip(),
    'chip':subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
    'macOS':subprocess.check_output(['sw_vers','-productVersion'],text=True).strip(),
    'build':subprocess.check_output(['sw_vers','-buildVersion'],text=True).strip(),
    'framebuffers':[{k:n[k] if type(n.get(k)) in (bool,int) else None for k in fields}
                    for n in query('IOMobileFramebuffer')]
},indent=2))
