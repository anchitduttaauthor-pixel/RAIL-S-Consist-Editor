<div align="center">

<h1>RAIL-S Consist Editor</h1>

<img src="screenshots/01_rails_icon.png" alt="RAIL-S Consist Editor Logo" width="120" />

<p><strong>A lightweight, portable Windows utility for creating, editing, validating, and saving Open Rails / MSTS (<code>.con</code>) consist files.</strong></p>

<p>
  <a href="https://github.com/anchitduttaauthor-pixel/RAIL-S-Consist-Editor/releases/download/v2.0/RAIL-S_Consist_Editor_v2.0.zip">
    <img src="https://img.shields.io/badge/Download-Windows_(.zip)-2563eb?style=for-the-badge&logo=windows" alt="Download for Windows" />
  </a>
  <a href="#supported-os-versions">
    <img src="https://img.shields.io/badge/Platform-Windows_10_%2F_11-334155?style=for-the-badge" alt="Platform" />
  </a>
  <a href="#copyright--terms">
    <img src="https://img.shields.io/badge/License-Freeware-059669?style=for-the-badge" alt="License" />
  </a>
</p>

</div>

---

## Screenshots

| Light Mode 
| :---: |
| ![Light Mode](screenshots/02_rails_light_mode.png) 
| ![Screenshot 5](screenshots/05_screenshot.png)

| Dark Mode 
| :---: |
| ![Dark Mode](screenshots/03_rails_dark_mode.png) |
| ![Screenshot 4](screenshots/04_screenshot.png) | 

---

## Overview

**RAIL-S Consist Editor** pairs a live, syntax-highlighted `.con` text editor with a searchable **TRAINSET** library. It lets you assemble locomotive and wagon consists quickly, automatically validates and fixes common syntax issues, and saves cleanly in **UTF-16 LE with BOM** encoding.

---

## Key Features

- **Portable Standalone App:** Runs directly as a single executable (`RAIL-S Consist Editor.exe`)—no installer required.
- **Live `.con` Editor:** Syntax-highlighted editor (`12pt Consolas`) with line numbers, auto-detected Windows Light/Dark Mode, and a manual theme toggle.
- **Searchable TRAINSET Library:** Browse separate **Engines (`.eng`)** and **Wagons (`.wag`)** tabs with Multiplier and Flip (reverse direction) controls. Solo locomotives and wagon-only consists are supported.
- **Multi-Installation Support:** Save and switch between multiple `TRAINSET` and `CONSISTS` folders directly from the **Change** dropdown menu.
- **Built-In Review & Auto-Fix Engine:**
  - Sequential `UiD` renumbering (`1` to `N`)
  - Automatic `NextWagonUID` calculation
  - Automatic `MaxVelocity` (m/s) calculation from `TRAINSET` files
  - Header restoration and missing EOF parenthesis auto-closing
  - Red line-number highlighting for unfixable syntax errors
- **Dedicated Undo/Redo:** Reliable snapshot-based Undo/Redo via toolbar buttons or `Ctrl+Z` / `Ctrl+Y`.
- **Safe File Handling:** Creates an automatic `<name>.con.bak` backup before overwriting existing files, saves in **UTF-16 LE with BOM**, and warns before discarding unsaved changes.
- **Background Scanning & Silent Updates:** Scans `TRAINSET` files in a background thread with a progress bar so the UI stays responsive, and silently checks GitHub Releases for newer versions on startup.
- **Windows "Open with..." Support:** Open `.con` files directly from File Explorer.

---

## Supported OS Versions:

Windows 10 & 11 (64-bit)

---

## Getting Started

1. Click the **[Download for Windows](https://github.com/anchitduttaauthor-pixel/RAIL-S-Consist-Editor/releases/download/v2.0/RAIL-S_Consist_Editor_v2.0.zip)** button above to download the latest version.
2. Extract **`RAIL-S Consist Editor.exe`** (and `README.txt`) into any folder on your PC (for example, `C:\RAIL-S\` or `D:\RAIL-S\`).
3. Double-click **`RAIL-S Consist Editor.exe`** to launch.
4. On the first launch, accept the Terms of Service and select your Open Rails / MSTS **`TRAINSET`** and **`CONSISTS`** folders (saved automatically in `config.json` next to the `.exe`).
5. *(Optional)* Right-click the `.exe` and select **Send to → Desktop (create shortcut)** for quick access.

> **Windows SmartScreen Note:** Because this is a free, independent utility packaged without a paid code-signing certificate, Windows Defender SmartScreen may display a *"Windows protected your PC"* popup on first launch. Click **More info** → **Run anyway**.

---

<div style="padding: 12px 16px; border-left: 4px solid #8957e5; background-color: rgba(137, 87, 229, 0.1); border-radius: 6px; margin-bottom: 16px;">
  <div style="display: flex; align-items: center; font-weight: 600; color: #8957e5; margin-bottom: 6px;">
    <svg style="fill: currentColor; margin-right: 8px;" viewBox="0 0 16 16" width="16" height="16"><path d="M0 1.75C0 .784.784 0 1.75 0h12.5C15.216 0 16 .784 16 1.75v9.5A1.75 1.75 0 0 1 14.25 13H8.06l-2.573 2.573A1.458 1.458 0 0 1 3 14.543V13H1.75A1.75 1.75 0 0 1 0 11.25Zm1.75-.25a.25.25 0 0 0-.25.25v9.5c0 .138.112.25.25.25h2a.75.75 0 0 1 .75.75v2.19l2.72-2.72a.749.749 0 0 1 .53-.22h6.5a.25.25 0 0 0 .25-.25v-9.5a.25.25 0 0 0-.25-.25Zm7 2.25v2.5a.75.75 0 0 1-1.5 0v-2.5a.75.75 0 0 1 1.5 0ZM9 9a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"></path></svg>
    Important
  </div>
  <strong>Important Note about <code>config.json</code>:</strong> Your saved <code>TRAINSET</code> and <code>CONSISTS</code> folder paths are stored automatically in a <code>config.json</code> file next to <code>RAIL-S Consist Editor.exe</code>. If you move the <code>.exe</code> to a different folder—or update to a newer version—<strong>move <code>config.json</code> along with it</strong> to keep all your saved installations (otherwise you'll just need to re-select them on the next launch).
</div>

---

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+S` | Save Consist (`.con`) |
| `Ctrl+O` | Open Consist (`.con`) |
| `Ctrl+F` | Jump to Search Unit box |
| `Ctrl+Z` | Undo last action |
| `Ctrl+Y` | Redo last undone action |

---

## Support & Feedback

For bug reports, feature requests, or questions, please email:  
**[anchitduttaauthor@gmail.com](mailto:anchitduttaauthor@gmail.com)**

---

## Copyright & Terms

Copyright © 2026–2027 **Anchit Dutta**. All Rights Reserved.  
This software is provided *"as is"* for personal, non-commercial use only. Do not modify, reverse-engineer, or redistribute without written permission from the author. The author is not responsible for any accidental changes to your Open Rails or MSTS files.

