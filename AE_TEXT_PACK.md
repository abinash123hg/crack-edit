# AE LIKE TEXT PACK (MD JONAYET) — added to CRACK EDIT

Ported from the Alight Motion XML (16 text layers) into Pillow text-engine presets.

| Style id | From pack layer | Default animation |
|---|---|---|
| ridge_red_3d | YOU TOOK / I DO (ridges red, 3D extrude, white edge glow) | scatter_in |
| stark_thunder | STARK (bendwarp + slow push-in, gold shadow) | bend_snap |
| ridge_amber | -WHO YOU ARE- (white→amber ridges, wipe) | wipe_reveal |
| ridge_ice | - MOON AT ME - (white→cyan ridges, wipe) | wipe_reveal |
| edge_blue_glow | I AM GONNA LOOSE IT / YOU KNOW ME ? (blue edge glow) | reveal_lr |
| red_punch | FROM / ME ! / EVERYTHING (squash-stretch scale keys) | stretch_slam |

Use in a plan: `"text_style": "ridge_red_3d"` (optionally `"text_animation": "bend_snap"`).
Any animation works with any style.

Limits: the pack's custom fonts (Sakana, Game Of Squids, Altone, Godofthunder, batmfa, mvboli)
are not bundled, so the engine's bold default font is used. 3D extrude and ridges noise are
approximated with gradients + glow (2D plates, not true 3D).
