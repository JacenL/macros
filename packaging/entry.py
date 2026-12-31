"""Entry point of the packaged Macros.app (PyInstaller).

    Macros                  the app (window, overlay, hotkeys)
    Macros --bot <macro> ...  a macro's bot (started by the app as a child process)
    Macros --selftest       check the bundle: imports, templates, OCR (prints OK)
"""
import sys


def selftest() -> int:
    import importlib

    import cv2
    import numpy as np

    from macros.registry import MACROS

    importlib.import_module("macros.app.main")
    for macro in MACROS.values():
        if macro.module:
            importlib.import_module(macro.module)
    from macros.sandwich import vision
    from macros.ocr import ocr
    img = np.full((160, 900, 3), 255, np.uint8)
    cv2.putText(img, "Pull Lever", (30, 110), cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 0, 0), 6)
    words = " ".join(b.text for b in ocr(img))
    from macros import sysmon
    mb, free = sysmon.footprint_mb(), sysmon.free_memory_percent()
    ok = "lever" in words.lower() and vision._E_KEY is not None and bool(mb) and free is not None
    print(f"selftest: ocr={words!r} templates={'ok' if vision._E_KEY is not None else 'missing'} "
          f"memory={mb and round(mb)} MB mac_free={free}% -> {'OK' if ok else 'FAIL'}")
    return 0 if ok else 1


def main():
    argv = sys.argv[1:]
    if argv[:1] == ["--bot"]:
        import importlib

        from macros.registry import MACROS
        importlib.import_module(MACROS[argv[1]].module).main(argv[2:])
    elif argv[:1] == ["--selftest"]:
        sys.exit(selftest())
    else:
        from macros.app.main import run
        run(argv)


if __name__ == "__main__":
    main()
