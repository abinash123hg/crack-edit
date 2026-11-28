# GHXZ Lightweight Toolkit – Installation

## 1. Install the ScriptUI Panel

### Windows
1. Copy `GHXZ_Lightweight_Toolkit.jsx` into:
   ```
   C:\Program Files\Adobe\Adobe After Effects <version>\Support Files\Scripts\ScriptUI Panels\
   ```
2. Restart After Effects.
3. Go to **Window → GHXZ_Lightweight_Toolkit.jsx**

### macOS
1. Copy `GHXZ_Lightweight_Toolkit.jsx` into:
   ```
   /Applications/Adobe After Effects <version>/Scripts/ScriptUI Panels/
   ```
2. Restart After Effects.
3. Go to **Window → GHXZ_Lightweight_Toolkit.jsx**

## 2. Enable Script Permissions

In After Effects:

**Edit → Preferences → Scripting & Expressions** (Windows)  
**After Effects → Preferences → Scripting & Expressions** (Mac)

Check:
- ☑ **Allow Scripts to Write Files and Access Network**

## 3. Recommended Workflow

1. Import footage + music into a composition.
2. Select the audio layer → click **Detect Beats → Markers**.
3. Select your video layers → click **Apply Shake & Zoom Expressions**.
4. (Optional) Select the control null or any marked layer → **Generate Impact Flashes**.
5. Add the **4K Crisp Master Look** layer (leave it OFF while editing).
6. Edit normally at Half/Quarter resolution for speed.
7. Before final render: turn the QUALITY_GRADE layer **ON**.
8. Export from AE, then drag the file onto `crisp_export.bat` (Windows) or `crisp_export.sh` (Mac) for final sharpening + high-bitrate encode.

## 4. Files Included

| File | Purpose |
|------|--------|
| `GHXZ_Lightweight_Toolkit.jsx` | Dockable panel with 4 tools |
| `GHXZ_Expressions_CheatSheet.txt` | Ready-to-paste native expressions |
| `../ffmpeg/crisp_export.bat` | Windows post-render sharpen + encode |
| `../ffmpeg/crisp_export.sh` | macOS / Linux post-render script |

All tools are 100% native. Zero third-party plugins.
