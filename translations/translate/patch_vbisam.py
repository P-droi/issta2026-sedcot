"""Patch vbisam 2.0 sources for modern 64-bit toolchains.

The upstream release mixes ``off_t`` and ``vbisam_off_t`` in a few public
function definitions. On modern systems this causes conflicting declarations
during compilation. TinyCOBOL only needs the library to build, so we normalize
those signatures before compiling vbisam inside the Docker image.
"""

from pathlib import Path
import sys


PATCHES = {
    "isrelrec (const int ihandle, const off_t trownumber)":
        "isrelrec (const int ihandle, const vbisam_off_t trownumber)",
    "issetunique (const int ihandle, const off_t tuniqueid)":
        "issetunique (const int ihandle, const vbisam_off_t tuniqueid)",
    "isuniqueid (const int ihandle, off_t *ptuniqueid)":
        "isuniqueid (const int ihandle, vbisam_off_t *ptuniqueid)",
    "isdelrec (const int ihandle, off_t trownumber)":
        "isdelrec (const int ihandle, vbisam_off_t trownumber)",
    "isrewrec (const int ihandle, const off_t trownumber, char *pcrow)":
        "isrewrec (const int ihandle, const vbisam_off_t trownumber, char *pcrow)",
    "off_t           tuniqueid;":
        "vbisam_off_t    tuniqueid;",
    "off_t\ttuniqueid;":
        "vbisam_off_t\ttuniqueid;",
    "off_t tuniqueid;":
        "vbisam_off_t tuniqueid;",
}

FILES = (
    "libvbisam/ishelper.c",
    "libvbisam/isdelete.c",
    "libvbisam/isrewrite.c",
    "libvbisam/isrecover.c",
)


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_vbisam.py <vbisam-source-root>")

    root = Path(sys.argv[1]).resolve()
    missing = []

    for rel_path in FILES:
        path = root / rel_path
        text = path.read_text(encoding="utf-8")
        original = text

        for old, new in PATCHES.items():
            text = text.replace(old, new)

        if text == original:
            missing.append(rel_path)
            continue

        path.write_text(text, encoding="utf-8")

    if missing:
        raise RuntimeError(f"vbisam patch did not modify expected files: {missing}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
