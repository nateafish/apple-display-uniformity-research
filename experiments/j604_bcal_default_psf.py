"""Inspect J604 UserCal and panel-matched PSF records. Registry reads only."""

import csv
import json
import struct

import numpy as np
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs

from bcal_camera import TILES, residual, weights
from factory_bcal import COLS, ROWS, check, inflate, local_record, payload, registry, split_adcl
from lac_read import validate


def verify(dcp, sites):
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    for address, expected in sites.items():
        _, _, mnemonic, operands = next(
            decoder.disasm_lite(dcp[address:address + 4], address)
        )
        check(f"{mnemonic} {operands}".strip() == expected, hex(address))


def usercal(dcp):
    verify(dcp, {
        0x1F4EF4: "pacibsp",
        0x1F5024: "blraa x10, x16",
        0x1E4F68: "bl #0x1e6118",
        0x296F38: "b #0x275af8",
        0x275ECC: "bl #0x2a3348",
        0x275D20: "bl #0x1a2724",
        0x276078: "bl #0x2a3348",
        0x323868: "str x8, [x10, #0x368]",
        0x323870: "str w9, [x8, #0x374]",
        0x2C8318: "mov w10, #0x3624",
        0x2CB28C: "bl #0x2cb678",
        0x2CB320: "blraa x8, x16",
        0x2CB6BC: "ldrb w8, [x0, #0x1d0]",
        0x2CB6D4: "b #0x2cb6ec",
    })
    parameter_branch = 0x1E4E58 + struct.unpack_from("<i", dcp, 0x1E5F80 + 4 * 21)[0]
    check(parameter_branch == 0x1E4ED8, "UserCal parameter dispatch")
    for address in (0x8700C8, 0x8A2660):
        check(struct.unpack_from("<II", dcp, address) == (0x1E4DC4, 0x80117076), "A500 vtable")
    check(
        struct.unpack_from("<II", dcp, 0x8A2648) == (0x296F2C, 0x8011C1D2),
        "UserCal target",
    )

    def property_table(start, entries):
        rows = {}
        for i in range(entries):
            index, kind, request = struct.unpack_from("<HH4xQ", dcp, start + 24 * i)
            pointer, = struct.unpack_from("<I", dcp, 0x870510 + 8 * index)
            name = dcp[pointer:dcp.index(0, pointer)].decode("ascii")
            rows[name] = bool(request) if kind == 0 else request
        check(len(rows) == entries, "duplicate override")
        return rows

    return [property_table(0x96D920, 9), property_table(0x96D9F8, 12)]


def readback_flags():
    product, = registry("-p", "IODeviceTree", "-r", "-n", "product", "-d", "1")
    panel = product["coverglass-serial-number"].decode("ascii")
    fb, = [
        item for item in registry("-r", "-c", "IOMobileFramebuffer", "-d", "1")
        if panel and panel in item.get("Panel_ID", "") and item.get("IOMFBSupports2DBL") is True
    ]
    return {
        key: fb[key] if isinstance(fb.get(key), (bool, int)) else None
        for key in (
            "ADCLLoadAll", "PCCEnable", "PCCCabalEnable", "NormalModeActive",
            "ModeBlm", "calibration_inprogress", "IOMFBLaunchFDRUserCal",
        )
    }


def decode_psf(dcp, parts):
    verify(dcp, {
        0x2DAE58: "csinc w25, w9, w27, eq",
        0x2DAFE4: "bfxil w17, w15, #9, #0x17",
        0x2DB004: "ldr w17, [x8, x15]",
        0x2DB008: "bfxil w17, w16, #9, #0x17",
        0x2DB018: "ldrh w15, [x20, x12, lsl #1]",
        0x2DB02C: "str w19, [x24, #0x5c]",
        0x2DB058: "str w8, [x26, #0xe60]",
        0x2D9388: "and w2, w8, #0x7fffff",
        0x2D9390: "mov w2, #0x400000",
        0x2DB188: "ldrh w14, [x22, x11, lsl #1]",
        0x2DB1AC: "ldrh w11, [x20, x10, lsl #1]",
        0x2DB26C: "ldrh w7, [x25, x6, lsl #1]",
        0x2D9368: "cmp x24, #0x51",
    })
    height, width = 3 * ROWS, 3 * COLS
    count = height * width
    psfa = inflate(parts[b"PSFA"][0], [COLS, ROWS, 2, 2], count * 10 + 6)
    a, b = np.frombuffer(psfa, "<u4", 2 * count).reshape(2, height, width) >> 9
    c = np.frombuffer(psfa, "<u2", count, 8 * count).reshape(height, width)
    planes = np.stack((a, b, c), axis=-1)

    kernel_side, factor = 27, 4
    table_elements = (3 * kernel_side) ** 2
    zone_elements = 2 * kernel_side * 3 * factor
    size = 2 * (2 * table_elements + ROWS * COLS * zone_elements)
    psfm = inflate(parts[b"PSFM"][0], [27, 27, 2, 2, COLS, ROWS, factor], size)
    zones = np.frombuffer(psfm, "<u2", offset=4 * table_elements).reshape(
        ROWS, COLS, zone_elements
    )
    hole = np.zeros((ROWS, COLS), dtype=bool)
    hole[0, 25:31] = True
    check(np.array_equal(np.all(zones == 0, axis=-1), hole), "PSFM zero-zone mask")
    expanded = hole.repeat(3, axis=0).repeat(3, axis=1)
    check(np.all((planes == 0) == expanded[:, :, None]), "PSFA zero-sample masks")
    return planes, {
        "psfa_planes_shape": list(planes.shape),
        "psfa_hole_points_per_plane": int(expanded.sum()),
        "psfa_tail_flag0": bool(psfa[-6]),
        "psfa_tail_scalar_enabled": bool(psfa[-1]),
        "psfa_tail_scalar_matches_default": (int.from_bytes(psfa[-5:-1], "little") & 0x7FFFFF)
        == 0x400000,
        "psfm_shared_table_elements_each": table_elements,
        "psfm_halfwords_per_zone": zone_elements,
        "psfm_bytes_per_zone": 2 * zone_elements,
        "psfm_zero_zones_at_notch": int(hole.sum()),
    }


def compare_white_tiles(planes):
    # Equal-pitch alignment, with stored low columns interpreted as image left.
    # This compares stored coefficients only, without treating them as luminance.
    half = planes.shape[1] // 2
    wx = weights(np.arange(0, 540, 60), half, 1512)
    wy = weights(np.arange(96, 576, 60), planes.shape[0], 1964)
    left = np.einsum("iy,yxc,jx->ijc", wy, planes[:, half - 1::-1], wx)
    right = np.einsum("iy,yxc,jx->ijc", wy, planes[:, half:], wx)
    check((left > 0).all() and (right > 0).all(), "nonpositive tile")
    coefficients = 100 * np.log(left / right)

    frames = np.full((2, 8, 9), np.nan)
    with TILES.open(newline="") as stream:
        for row in csv.DictReader(stream):
            if (row["state"], row["tone"]) != ("ctrl", "white"):
                continue
            i = "AB".index(row["frame"])
            y, x = (int(row["y_start_px"]) - 96) // 60, int(row["dx_start_px"]) // 60
            check(np.isnan(frames[i, y, x]), "duplicate tile")
            frames[i, y, x] = float(row["q"])
    check(np.isfinite(frames).all(), "incomplete white-frame coverage")
    photo = frames.mean(axis=0)

    def pearson(grid, reference):
        return [
            round(float(np.corrcoef(grid[:, :, c].ravel(), reference.ravel())[0, 1]), 4)
            for c in range(3)
        ]

    return {
        "pairs": photo.size,
        "camera_geometric_left_minus_right_percent": round(
            float(100 * np.expm1(photo.mean() / 100)), 4
        ),
        "coefficient_geometric_left_minus_right_percent": (
            100 * np.expm1(coefficients.mean((0, 1)) / 100)
        ).round(4).tolist(),
        "r_frame_A": pearson(coefficients, frames[0]),
        "r_frame_B": pearson(coefficients, frames[1]),
        "r_without_row_and_distance_means": pearson(residual(coefficients), residual(photo)),
    }


def main():
    dcp = validate()[4096:]
    record, _ = local_record()
    planes, shape = decode_psf(dcp, split_adcl(payload(record)))
    print(json.dumps({
        "usercal_overrides": usercal(dcp),
        "published_state": readback_flags(),
        "optical_records": shape,
        "comparison_with_white_photo_tiles": compare_white_tiles(planes),
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
