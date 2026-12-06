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
5. Add titles with **9. Premium Text Bundle (54)** - pick a category and preset, type the text, choose a size, then press **Add Premium Text Layer**.
6. Add the **4K Crisp Master Look** layer (leave it OFF while editing).
7. Edit normally at Half/Quarter resolution for speed.
8. Before final render: turn the QUALITY_GRADE layer **ON**.
9. Export from AE, then drag the file onto `crisp_export.bat` (Windows) or `crisp_export.sh` (Mac) for final sharpening + high-bitrate encode.

## 4. Premium Text Bundle (54 Presets)

Section **9. Premium Text Bundle (54)** creates one animated text layer at the
playhead, centred in the composition, using only native text animators and
effects (Glow, Drop Shadow, Gaussian Blur, Linear Wipe, Fill). Pick a category,
pick a preset, type your text, set the size, then press
**Add Premium Text Layer**.

| Category | Presets |
|----------|---------|
| Kinetic & Typography | Kinetic Pop, Word Slam, Rapid Fire, Tracking Expand, Stagger Reveal, Elastic Drop |
| Cinematic & Title | Trailer Title, Movie Credit, Elegant Fade, Gold Reveal, Letter Spacing Title, Slow Zoom Title |
| Social & Viral | Viral Pop, Neon Pulse, Shake Impact, Color Cycle, Highlight Bar, Sticker Pop |
| Glitch & Cyber | Glitch Slice, RGB Split, Scanline Type, Terminal Type, Hologram Flicker, Cyber Glow |
| Minimal & Lower Third | Minimal Fade, Thin Uppercase, Lower Third, Quote Italic, Date Stamp, Caption Bar |
| Fire & Burn | Burn Ember, Inferno Title, Laser Burn, Scorch Shadow |
| Neon, Glow & Shade | Glow Shade, Neon Tube, Dual Shadow, Soft Halo |
| Chrome, Foil & Gradient | Chrome Polish, Holographic Foil, Gold Foil, Gradient Shimmer |
| Captions & Karaoke | Karaoke Color, Karaoke Box, Beast Caption, Subtitle Pop |
| Flip, Stretch & Wave | Flipboard, Stretch In, Bounce In, Liquid Wave |
| Retro & Echo | VHS Track, CRT Scan, Echo Trail, Super 8 Flicker |

Notes:

- Styling uses `Arial-BoldMT` (and `Times-Italic` for Quote Italic); every layer
  stays fully editable after creation.
- Animation is keyframed on native text animators, so it retimes normally in the
  timeline.
- **Trailer Title** builds its depth from six stacked copies; delete the
  `_DEPTH*` layers to flatten it, or keep them for a 3D-extrude look.
- If an AE build is missing one of the native effects, that single step is
  skipped instead of failing the whole preset.
- **Fire & Burn** uses Turbulent Displace with an animated Evolution plus a
  coloured Glow; **Chrome / Foil** use Bevel Alpha and a Fill effect (Foil
  cycles hue with an expression); **Captions & Karaoke** animate a word-range
  selector; **Liquid Wave** uses Wave Warp.
- These presets live in After Effects only. The FFmpeg render path still has
  the eight `drawtext` templates in `backend/core/text_templates.py`.

## 5. Files Included

| File | Purpose |
|------|--------|
| `GHXZ_Lightweight_Toolkit.jsx` | Dockable panel: beats, shake, flashes, master look, studio tools, cutout rig, 50 CC + Enhance, expression sliders and the 30-preset Premium Text Bundle |
| `GHXZ_Expressions_CheatSheet.txt` | Ready-to-paste native expressions |
| `../ffmpeg/crisp_export.bat` | Windows post-render sharpen + encode |
| `../ffmpeg/crisp_export.sh` | macOS / Linux post-render script |

All tools are 100% native. Zero third-party plugins.
