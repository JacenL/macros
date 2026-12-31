"""Render the app icon and the installer (DMG) background from the app's
own logo (macros/app/web/common.js), using an offscreen web view.

    .venv/bin/python packaging/make_art.py

Writes packaging/icon.png (1024 px), packaging/dmg_background.png (+ @2x) and
build/Macros.icns.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time

from AppKit import NSApplication, NSBackingStoreBuffered, NSBitmapImageRep, NSWindow
from Foundation import NSURL, NSDate, NSMakeRect, NSRunLoop
from WebKit import WKSnapshotConfiguration, WKWebView, WKWebViewConfiguration

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, "build")


def logo_svg() -> str:
    src = open(os.path.join(ROOT, "macros", "app", "web", "common.js")).read()
    m = re.search(r"SW\.LOGO = `(.*?)`;", src, re.S)
    return m.group(1)


ICON_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;background:transparent;width:512px;height:512px;overflow:hidden}
.plate{position:absolute;left:50px;top:50px;width:412px;height:412px;border-radius:92px;background:#f2b632;
  box-shadow:0 8px 14px rgba(0,0,0,.28)}
.logo svg{position:absolute;left:106px;top:108px;width:300px;height:300px}
</style></head><body><div class="plate"></div><div class="logo">LOGO</div></body></html>"""

DMG_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;width:600px;height:400px;overflow:hidden;background:#fff;color:#241a10;font-family:-apple-system,BlinkMacSystemFont,sans-serif}
.top{height:84px;background:#f2b632;display:flex;align-items:center;padding-left:34px;font:700 25px/1 Futura,"Avenir Next",sans-serif}
.arrow{position:absolute;left:252px;top:172px;width:96px;height:36px}
.note{position:absolute;bottom:22px;left:34px;right:34px;font-size:12px;line-height:1.45;color:#6d6358}
</style></head><body>
<div class="top">Drag Macros into Applications</div>
<svg class="arrow" viewBox="0 0 96 36"><path d="M0 13h62V0l34 18-34 18V23H0z" fill="#cf321b"/></svg>
<div class="note">If macOS won't open it the first time: System Settings, Privacy &amp; Security, then Open Anyway at the bottom.</div>
</body></html>"""


def render(html: str, w: int, h: int, out: str, scale_px: int):
    """Render ``html`` at w x h points; save a PNG ``scale_px`` pixels wide."""
    win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(-4000, -4000, w, h), 0,
                                                                         NSBackingStoreBuffered, False)
    web = WKWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, w, h), WKWebViewConfiguration.alloc().init())
    web.setValue_forKey_(False, "drawsBackground")
    win.contentView().addSubview_(web)
    win.orderFrontRegardless()
    web.loadHTMLString_baseURL_(html, NSURL.fileURLWithPath_(HERE))
    end = time.time() + 2.5
    while time.time() < end:
        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.05))
    done = {}
    cfg = WKSnapshotConfiguration.alloc().init()
    cfg.setSnapshotWidth_(scale_px / (win.backingScaleFactor() or 2.0))

    def got(image, error):
        done["img"], done["err"] = image, error
    web.takeSnapshotWithConfiguration_completionHandler_(cfg, got)
    end = time.time() + 10
    while "img" not in done and time.time() < end:
        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.05))
    if done.get("img") is None:
        sys.exit(f"snapshot failed: {done.get('err')}")
    rep = NSBitmapImageRep.imageRepWithData_(done["img"].TIFFRepresentation())
    rep.representationUsingType_properties_(4, {}).writeToFile_atomically_(out, True)
    win.orderOut_(None)
    print("wrote", out, rep.pixelsWide(), "x", rep.pixelsHigh())


def icns(png: str, out: str):
    iconset = os.path.join(BUILD, "Macros.iconset")
    shutil.rmtree(iconset, ignore_errors=True)
    os.makedirs(iconset)
    for size in (16, 32, 128, 256, 512):
        for mult in (1, 2):
            px = size * mult
            name = f"icon_{size}x{size}{'@2x' if mult == 2 else ''}.png"
            subprocess.run(["sips", "-z", str(px), str(px), png, "--out", os.path.join(iconset, name)],
                           check=True, capture_output=True)
    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", out], check=True)
    print("wrote", out)


def main():
    os.makedirs(BUILD, exist_ok=True)
    NSApplication.sharedApplication().setActivationPolicy_(2)      # no Dock icon while rendering
    logo = logo_svg()
    icon = os.path.join(HERE, "icon.png")
    render(ICON_HTML.replace("LOGO", logo), 512, 512, icon, 1024)
    render(DMG_HTML.replace("LOGO", logo), 600, 400, os.path.join(HERE, "dmg_background.png"), 600)
    render(DMG_HTML.replace("LOGO", logo), 600, 400, os.path.join(HERE, "dmg_background@2x.png"), 1200)
    icns(icon, os.path.join(BUILD, "Macros.icns"))


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)          # done: skip tearing down the web views (never wait on them)
