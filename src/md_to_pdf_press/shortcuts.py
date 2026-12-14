#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
install_shortcuts.py — Portable Multi-PC Desktop, SendTo & Right-Click Context Menu Installer
==============================================================================================
Generates the custom multi-size .ico emblem and installs:
  1. Desktop Shortcut: "MD to PDF Studio (0 Tokens).lnk"
  2. Explorer Send-To Menu: "Markdown to PDF (0 Tokens).lnk"
  3. Direct Explorer Right-Click Menu (HKCU — no Admin required) for .md files & folders
100% $HOME-portable across Home PC (omen) and Work PC (user).
"""

from __future__ import annotations

import os
from pathlib import Path
import sys
try:
    import winreg
except ImportError:
    winreg = None

from PIL import Image, ImageDraw, ImageFont
import win32com.client


SKILL_ROOT = Path.home() / ".gemini" / "config" / "skills" / "md-to-pdf-zero"
if not SKILL_ROOT.exists():
    SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_ROOT / "assets"
GUI_SCRIPT = SKILL_ROOT / "scripts" / "md2pdf_gui.py"
ENGINE_SCRIPT = SKILL_ROOT / "scripts" / "md2pdf_engine.py"


def build_app_icon(ico_path: Path) -> Path:
    """Draw a crisp 256x256 dark-carbon & brass press sheet icon and export multi-size .ico."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Outer dark slate squircle plate
    d.rounded_rectangle((14, 14, 242, 242), radius=42, fill=(16, 21, 29, 255), outline=(224, 159, 31, 255), width=6)

    # Inner document sheet silhouette (top-right brass dog-ear)
    d.rounded_rectangle((46, 38, 210, 218), radius=16, fill=(24, 32, 44, 255), outline=(56, 70, 92, 255), width=3)

    # Brass top header band ("MD")
    d.rounded_rectangle((46, 38, 210, 108), radius=14, fill=(224, 159, 31, 255))
    d.rectangle((46, 90, 210, 108), fill=(224, 159, 31, 255))

    # Load bold system font
    font_win = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    font_bold = font_win / "segoeuib.ttf"
    if not font_bold.exists():
        font_bold = font_win / "arialbd.ttf"

    f_top = ImageFont.truetype(str(font_bold), 46) if font_bold.exists() else ImageFont.load_default()
    f_bot = ImageFont.truetype(str(font_bold), 48) if font_bold.exists() else ImageFont.load_default()

    # Center "MD" in top brass band
    bb1 = d.textbbox((0, 0), "MD", font=f_top)
    d.text(((size - (bb1[2] - bb1[0])) / 2, 46), "MD", fill=(14, 18, 24, 255), font=f_top)

    # Downward brass arrow notch
    d.polygon([(114, 114), (142, 114), (142, 128), (154, 128), (128, 148), (102, 128), (114, 128)], fill=(224, 159, 31, 255))

    # Center "PDF" in lower dark slate zone
    bb2 = d.textbbox((0, 0), "PDF", font=f_bot)
    d.text(((size - (bb2[2] - bb2[0])) / 2, 148), "PDF", fill=(241, 245, 249, 255), font=f_bot)

    img.save(
        str(ico_path),
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    return ico_path


def find_pythonw() -> tuple[Path, Path]:
    """Return (pythonw.exe, python.exe) inside $HOME/.gemini/skills-venv."""
    venv_scripts = Path.home() / ".gemini" / "skills-venv" / "Scripts"
    pyw = venv_scripts / "pythonw.exe"
    py = venv_scripts / "python.exe"
    if not py.exists():
        py = Path(sys.executable).resolve()
    if not pyw.exists():
        cand = py.with_name("pythonw.exe")
        pyw = cand if cand.exists() else py
    return pyw, py


def get_desktop_dir(shell) -> Path:
    try:
        p = Path(shell.SpecialFolders("Desktop"))
        if p.exists():
            return p
    except Exception:
        pass
    return Path.home() / "Desktop"


def create_shortcut(shell, lnk_path: Path, target_exe: Path, arguments: str, icon_path: Path, desc: str) -> None:
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    sc = shell.CreateShortCut(str(lnk_path))
    sc.TargetPath = str(target_exe)
    sc.Arguments = arguments
    sc.WorkingDirectory = str(Path.home())
    sc.IconLocation = f"{icon_path},0"
    sc.Description = desc
    sc.Save()


def register_hkcu_context_menus(pyw_exe: Path, icon_path: Path) -> None:
    """Register current-user right-click context menu entries for .md files and folders (no Admin needed)."""
    entries = [
        # Right-click on any .md file -> Instant 1-click PDF conversion
        (
            r"Software\Classes\SystemFileAssociations\.md\shell\Md2PdfZeroQuick",
            "⚡ Convert Markdown to PDF (0 Tokens)",
            f'"{pyw_exe}" "{GUI_SCRIPT}" --quick "%1"',
        ),
        # Right-click on any .md file -> Open in MD to PDF Studio GUI
        (
            r"Software\Classes\SystemFileAssociations\.md\shell\Md2PdfZeroStudio",
            "📄 Open in MD → PDF Press Studio",
            f'"{pyw_exe}" "{GUI_SCRIPT}" "%1"',
        ),
        # Right-click on any Folder -> Open Folder in MD to PDF Studio GUI
        (
            r"Software\Classes\Directory\shell\Md2PdfZeroFolder",
            "📚 Convert Folder Markdown → PDF Studio (0 Tokens)",
            f'"{pyw_exe}" "{GUI_SCRIPT}" "%1"',
        ),
    ]

    for reg_key_path, label, cmd_str in entries:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_key_path) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, label)
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, str(icon_path))
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_key_path + r"\command") as ck:
            winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, cmd_str)


def main() -> int:
    ico_path = build_app_icon(ASSETS_DIR / "md2pdf.ico")
    pyw_exe, _ = find_pythonw()
    shell = win32com.client.Dispatch("WScript.Shell")

    desktop = get_desktop_dir(shell)
    desktop_lnk = desktop / "MD to PDF Studio (0 Tokens).lnk"
    create_shortcut(
        shell=shell,
        lnk_path=desktop_lnk,
        target_exe=pyw_exe,
        arguments=f'"{GUI_SCRIPT}"',
        icon_path=ico_path,
        desc="Offline Zero-Token Markdown to PDF Press Studio (Arabic RTL + Mermaid + GFM)",
    )

    sendto_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "SendTo"
    sendto_lnk = sendto_dir / "Markdown to PDF (0 Tokens).lnk"
    create_shortcut(
        shell=shell,
        lnk_path=sendto_lnk,
        target_exe=pyw_exe,
        arguments=f'"{GUI_SCRIPT}" --quick',
        icon_path=ico_path,
        desc="Instant 1-Click Markdown to PDF Converter (0 Tokens)",
    )

    register_hkcu_context_menus(pyw_exe, ico_path)

    print(f"Icon created      : {ico_path}")
    print(f"Desktop shortcut  : {desktop_lnk}")
    print(f"SendTo shortcut   : {sendto_lnk}")
    print("Explorer HKCU menu: Registered (.md files + Folders)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
