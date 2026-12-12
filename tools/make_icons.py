#!/usr/bin/env python3
"""配布ファイル(zip / dmg)の中のアプリから、トップページ用のアイコンを取り出す。

使い方(ローカルのMacで実行): python3 tools/make_icons.py
static/img/icons/<slug>.png に書き出す。アプリ(.app)を含まない配布物は飛ばす。
"""
import plistlib
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from apps import APPS  # noqa: E402

DOWNLOADS = ROOT / "static" / "downloads"
OUT = ROOT / "static" / "img" / "icons"
SIZE = "128"


def icon_name(plist_bytes):
    """Info.plist からアイコンのファイル名を得る。"""
    name = plistlib.loads(plist_bytes).get("CFBundleIconFile")
    if name and not name.endswith(".icns"):
        name += ".icns"
    return name


def from_zip(path):
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for n in sorted(names, key=len):
            if n.endswith(".app/Contents/Info.plist") and "__MACOSX" not in n:
                icon = icon_name(z.read(n))
                target = n[: -len("Info.plist")] + f"Resources/{icon}"
                if icon and target in names:
                    return z.read(target)
    return None


def from_dmg(path):
    with tempfile.TemporaryDirectory() as mnt:
        subprocess.run(
            ["hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen",
             "-mountpoint", mnt, str(path)],
            check=True, stdin=subprocess.DEVNULL, capture_output=True)
        try:
            for app in sorted(Path(mnt).glob("*.app")):
                icon = icon_name((app / "Contents/Info.plist").read_bytes())
                target = app / "Contents/Resources" / (icon or "")
                if icon and target.is_file():
                    return target.read_bytes()
        finally:
            subprocess.run(["hdiutil", "detach", mnt], check=True, capture_output=True)
    return None


def write_png(icns, out):
    """icns を 128px の PNG にする。

    sips は古いアイコンに含まれる JPEG 2000 を読めないため、先に iconutil で分解する。
    """
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "icon.icns"
        iconset = Path(tmp) / "icon.iconset"
        src.write_bytes(icns)
        subprocess.run(["iconutil", "-c", "iconset", str(src), "-o", str(iconset)],
                       check=True, capture_output=True)
        exact = iconset / "icon_128x128.png"
        # 128px がなければ、いちばん大きい画像を縮小する
        best = exact if exact.exists() else max(iconset.glob("*.png"), key=lambda f: f.stat().st_size)
        subprocess.run(["sips", "-s", "format", "png", "-z", SIZE, SIZE, str(best), "--out", str(out)],
                       check=True, capture_output=True)
    out.chmod(0o644)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for app in APPS:
        filename = app.get("filename")
        if not filename:
            continue
        path = DOWNLOADS / filename
        data = None
        if path.suffix == ".zip":
            data = from_zip(path)
        elif path.suffix == ".dmg":
            data = from_dmg(path)
        if data is None:
            print(f"--  {app['slug']}: アイコンなし")
            continue
        out = OUT / f"{app['slug']}.png"
        write_png(data, out)
        print(f"OK  {app['slug']}: {out.stat().st_size} bytes")


if __name__ == "__main__":
    main()
