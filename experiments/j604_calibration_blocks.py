"""Classify record destinations from the installed display framework, without loading it."""
import json
import re
import subprocess

from j604_calibrator_records import read, require

FRAMEWORK = "/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/Versions/A/IOMobileFramebuffer"


def functions():
    listing = subprocess.check_output(["/usr/bin/dyld_info", "-disassemble", FRAMEWORK], text=True)
    bodies, starts = {}, {}
    symbol = None
    for line in listing.splitlines():
        if line.startswith("_") and line.endswith(":"):
            symbol = line[:-1]
            bodies[symbol] = []
        elif symbol and re.match(r"^0x[0-9A-F]+ +\S", line):
            if not bodies[symbol]:
                starts[symbol] = int(line.split()[0], 16)
            bodies[symbol].append(" ".join(line.split()[1:]))
    return bodies, starts


def verify(funcs, starts):
    def parser(name):
        key, = [k for k in funcs if k.startswith("__ZN22DisplayDataBlockParser")
                and not k.endswith(".cold.1") and (name + "E") in k]
        return key

    user = funcs["_UserCalibration_SetCalibrationData"]
    require(any(s.endswith("; _set_block_callback_func") for s in user), "callback not found")
    require(user[0x94//4:0xa4//4] == ["bl _parser_setcallbacks", "mov x0, x24",
                                    "mov w1, #0x1", "bl _parser_set_parse_all"]
            and "bl _parser_process_adcl_data" in user, "review user record parser")
    callback = funcs["_set_block_callback_func"]
    require("ldr x6, [x0, #0xf58]" in funcs["_IOMobileFramebufferSetBlock"] and
            callback[5] == "mov x19, x0" and callback[9] == "ldr x8, [x0, #0xf58]" and
            callback[15:17] == ["mov x1, x19", "blraaz x8"], "review callback identity")

    entry = parser("process_adcl_data")
    require("b " + entry in funcs["_parser_process_adcl_data"], "review ADCL entry")
    dispatch = funcs[parser("process_block")]
    finish = funcs[parser("set_data")]
    require("bl " + parser("process_block") in funcs[entry] and
            "bl " + parser("set_data") in funcs[entry], "review dispatch/finalization")
    for name in ("process_bcal", "process_ubcl", "process_upcl", "process_aftg", "process_prc"):
        require("b " + parser(name) in dispatch, name)
    target = parser("process_bcal")
    calls = [k for k, body in funcs.items() for s in body if s in ("b " + target, "bl " + target)]
    require(calls == [parser("process_block")], "review new direct BCAL call")
    for name in ("set_prc_tab_config", "set_prc_luts"):
        require("bl " + parser(name) in finish, name)
    # Test the tag comparison and its actual branch destination, independently of names.
    require(dispatch[0x294//4:0x2a0//4] == ["mov w8, #0x414c", "movk w8, #0x4243, lsl #16",
                                            "cmp w9, w8"], "BCAL comparison")
    require(dispatch[0x2a0//4].startswith("b.eq ") and
            dispatch[0x7e8//4] == "b " + target, "BCAL case")
    dest = int(dispatch[0x2a0//4].split()[-1], 16)
    require(dest == starts[parser("process_block")] + 0x7c4 and
            dispatch[0x7c4//4] == "mov x1, x19" and
            dispatch[0x7e0//4] == f"tbz x16, #0x3e, {dest + 0x24:#x}", "BCAL branch target")
    rows = {}
    for name, expected in (("process_bcal", 47), ("process_upcl", 99), ("process_aftg", 100),
                           ("set_prc_tab_config", 5), ("set_prc_luts", 3), ("process_ubcl", 152)):
        body = funcs[parser(name)]
        index, = [i for i, s in enumerate(body) if s.startswith("blraaz ")]
        values = {}
        for insn in body[index-5:index]:
            m = re.fullmatch(r"mov w([02]), #(0x[0-9a-f]+)", insn)
            if m:
                values[m[1]] = int(m[2], 16)
        require(values["0"] == expected, name)
        rows[name] = dict(block=values["0"], argument_bytes=values["2"])
    toolbox = funcs["_IOMobileFramebufferCalibrationToolboxCommand"]
    require(toolbox[0x8ec//4] == "bl _UserCalibration_SetCalibrationData" and
            toolbox[0x8f0//4].startswith("cbnz w0,") and
            toolbox[0x8fc//4] == "bl _UserCalibration_WriteEAN", "review storage path")
    return rows


if __name__ == "__main__":
    require(read("/usr/bin/sw_vers", "-buildVersion").strip() == "26D5036l", "review build")
    print(json.dumps(verify(*functions()), indent=2))
