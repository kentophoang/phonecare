#!/usr/bin/env python3
"""Script đóng gói bản phát hành PhoneCare cho Windows, Linux và macOS bằng PyInstaller."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile


ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build"
RELEASE_DIR = ROOT / "release"
ENTRY = ROOT / "phone_health_gui.py"


def _arch_tag() -> str:
    m = platform.machine().lower()
    if m in ("amd64", "x86_64"):
        return "x64"
    if m in ("arm64", "aarch64"):
        return "arm64"
    return m or "unknown"


def _ensure_icons() -> tuple[Path, Path]:
    png = ASSETS / "phonecare.png"
    ico = ASSETS / "phonecare.ico"
    if not png.is_file() or not ico.is_file():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_icons.py")], check=True)
    return png, ico


def _build_macos_icns(png_path: Path) -> Path:
    icns = ASSETS / "phonecare.icns"
    iconset = BUILD_DIR / "phonecare.iconset"
    if iconset.exists():
        shutil.rmtree(iconset)
    iconset.mkdir(parents=True, exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        out_1x = iconset / f"icon_{size}x{size}.png"
        subprocess.run(["sips", "-z", str(size), str(size), str(png_path), "--out", str(out_1x)], check=True, stdout=subprocess.DEVNULL)
        if size <= 256:
            dbl = size * 2
            out_2x = iconset / f"icon_{size}x{size}@2x.png"
            subprocess.run(["sips", "-z", str(dbl), str(dbl), str(png_path), "--out", str(out_2x)], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(icns)], check=True)
    return icns


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_checksums(out_dir: Path) -> Path:
    lines: list[str] = []
    for p in sorted(out_dir.iterdir()):
        if p.is_file() and p.name != "SHA256SUMS.txt":
            lines.append(f"{_sha256_file(p)}  {p.name}")
    checksum_file = out_dir / "SHA256SUMS.txt"
    checksum_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return checksum_file


def build(version: str = "") -> Path:
    png, ico = _ensure_icons()
    for d in (DIST_DIR, BUILD_DIR):
        if d.exists():
            shutil.rmtree(d)
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    ver_suffix = f"-{version}" if version else ""
    arch = _arch_tag()
    sep = ";" if os.name == "nt" else ":"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        "PhoneCare",
        "--add-data",
        f"{png}{sep}assets",
    ]

    if sys.platform == "win32":
        cmd.extend(["--onefile", "--icon", str(ico), str(ENTRY)])
        print("Running:", " ".join(cmd))
        subprocess.run(cmd, cwd=ROOT, check=True)
        built = DIST_DIR / "PhoneCare.exe"
        target = RELEASE_DIR / f"PhoneCare{ver_suffix}-windows-{arch}.exe"
        shutil.copy2(built, target)
    elif sys.platform == "darwin":
        icns = _build_macos_icns(png)
        # PyInstaller khuyến nghị --onedir (.app bundle) cho GUI trên macOS để khởi động nhanh và chuẩn Gatekeeper.
        cmd.extend(
            [
                "--onedir",
                "--osx-bundle-identifier",
                "com.phonecare.app",
                "--icon",
                str(icns),
                str(ENTRY),
            ]
        )
        print("Running:", " ".join(cmd))
        subprocess.run(cmd, cwd=ROOT, check=True)
        app_bundle = DIST_DIR / "PhoneCare.app"
        target = RELEASE_DIR / f"PhoneCare{ver_suffix}-macos-{arch}.zip"
        if target.exists():
            target.unlink()
        subprocess.run(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app_bundle), str(target)],
            check=True,
        )
    else:
        cmd.extend(["--onefile", str(ENTRY)])
        print("Running:", " ".join(cmd))
        subprocess.run(cmd, cwd=ROOT, check=True)
        built = DIST_DIR / "PhoneCare"
        built.chmod(0o755)
        target = RELEASE_DIR / f"PhoneCare{ver_suffix}-linux-{arch}.tar.gz"
        with tarfile.open(target, "w:gz") as tf:
            tf.add(built, arcname="PhoneCare")
            readme = ROOT / "README.md"
            if readme.is_file():
                tf.add(readme, arcname="README.md")

    write_checksums(RELEASE_DIR)
    print(f"\nRelease artifact ready: {target} ({target.stat().st_size / (1024 * 1024):.2f} MB)")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Build PhoneCare release binary for current OS.")
    parser.add_argument("--version", default="", help="Optional version tag to include in filename (e.g. v1.0.0).")
    args = parser.parse_args()
    build(version=args.version.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
