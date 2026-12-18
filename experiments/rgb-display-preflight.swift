// Read public built-in display geometry and EDR state. Does not show windows,
// access display pixels, output device IDs, or change settings.
// Run: xcrun swift experiments/rgb-display-preflight.swift
import AppKit
import CoreGraphics
for screen in NSScreen.screens {
  guard let number = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else { continue }
  let id = CGDirectDisplayID(truncating: number)
  if CGDisplayIsBuiltin(id) == 0 { continue }
  print("built_in true current", screen.maximumExtendedDynamicRangeColorComponentValue,
        "potential", screen.maximumPotentialExtendedDynamicRangeColorComponentValue,
        "reference", screen.maximumReferenceExtendedDynamicRangeColorComponentValue)
  if let mode = CGDisplayCopyDisplayMode(id) {
    print("mode_px",mode.pixelWidth,mode.pixelHeight)
  }
  let safe = screen.safeAreaInsets
  print("scale",screen.backingScaleFactor,"bounds_pt",Int(screen.frame.width),Int(screen.frame.height),
        "visible_top_inset_pt",Int(safe.top),
        "left_top_auxiliary_pt",Int(screen.auxiliaryTopLeftArea?.width ?? 0),
        "right_top_auxiliary_pt",Int(screen.auxiliaryTopRightArea?.width ?? 0))
}
