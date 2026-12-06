/*
    GHXZ Lightweight Toolkit
    Dockable ScriptUI Panel for After Effects CC 2020 – 2026+
    100% native effects + expressions. Zero plugins.
    Compatible with low-RAM / low-CPU machines.

    Save this file in:
    Windows:  C:\Program Files\Adobe\Adobe After Effects <version>\Support Files\Scripts\ScriptUI Panels\
    macOS:    /Applications/Adobe After Effects <version>/Scripts/ScriptUI Panels/

    Then restart AE → Window → GHXZ_Lightweight_Toolkit.jsx
*/

// ---- 50 CC preset data (generated from backend/core/grade.py) ----
var CC_CATEGORIES = [
        {id: "dark_moody_phonk", label: "Dark, Moody & Phonk"},
        {id: "gaming_4k", label: "Gaming, Fragmovie & High-Contrast 4K"},
        {id: "anime_amv", label: "Anime / AMV & Velocity Edits"},
        {id: "cinematic_social", label: "Cinematic Reels, Vlogs & Social Viral"},
        {id: "film_vintage", label: "Film Emulation, Vintage & Retro"}
    ];
var CC_PRESETS = [
        {id: "obsidian_phonk", label: "Obsidian Phonk", cat: "dark_moody_phonk", contrast: 1.28, saturation: 0.88, brightness: 0.0, warmth: -4.0, tint: 0.0},
        {id: "midnight_teal", label: "Midnight Teal", cat: "dark_moody_phonk", contrast: 1.15, saturation: 0.82, brightness: 0.0, warmth: -2.0, tint: 0.0},
        {id: "abyss_cobalt", label: "Abyss Cobalt", cat: "dark_moody_phonk", contrast: 1.3, saturation: 0.7, brightness: 0.0, warmth: -1.5, tint: 0.0},
        {id: "blood_moon", label: "Blood Moon", cat: "dark_moody_phonk", contrast: 1.42, saturation: 0.55, brightness: 0.0, warmth: 6.5, tint: 0.0},
        {id: "shadow_chrome", label: "Shadow Chrome", cat: "dark_moody_phonk", contrast: 1.45, saturation: 0.35, brightness: 0.0, warmth: -0.5, tint: 0.0},
        {id: "dark_emerald_noir", label: "Dark Emerald Noir", cat: "dark_moody_phonk", contrast: 1.2, saturation: 0.62, brightness: 0.0, warmth: -1.0, tint: 0.0},
        {id: "graphite_matte", label: "Graphite Matte", cat: "dark_moody_phonk", contrast: 1.08, saturation: 0.55, brightness: 0.06, warmth: 0.0, tint: 0.0},
        {id: "crimson_night", label: "Crimson Night", cat: "dark_moody_phonk", contrast: 1.35, saturation: 0.68, brightness: 0.0, warmth: 8.0, tint: 0.0},
        {id: "cold_steel_4k", label: "Cold Steel 4K", cat: "dark_moody_phonk", contrast: 1.36, saturation: 0.55, brightness: 0.0, warmth: -4.0, tint: 0.0},
        {id: "void_contrast", label: "Void Contrast", cat: "dark_moody_phonk", contrast: 1.62, saturation: 0.32, brightness: 0.0, warmth: 0.0, tint: 0.0},
        {id: "valorant_neon", label: "Valorant Neon", cat: "gaming_4k", contrast: 1.22, saturation: 1.32, brightness: 0.0, warmth: -6.0, tint: 0.0},
        {id: "4k_crystal_sharp", label: "4K Crystal Sharp", cat: "gaming_4k", contrast: 1.18, saturation: 1.05, brightness: 0.0, warmth: 0.0, tint: 0.0},
        {id: "hyper_saturation", label: "Hyper Saturation", cat: "gaming_4k", contrast: 1.3, saturation: 1.55, brightness: 0.0, warmth: 0.0, tint: 0.0},
        {id: "cyber_glitch_violet", label: "Cyber Glitch Violet", cat: "gaming_4k", contrast: 1.4, saturation: 1.15, brightness: 0.0, warmth: -1.0, tint: 0.0},
        {id: "esports_broadcast", label: "Esports Broadcast", cat: "gaming_4k", contrast: 1.12, saturation: 1.08, brightness: 0.03, warmth: 0.0, tint: 0.0},
        {id: "warzone_tactical", label: "Warzone Tactical", cat: "gaming_4k", contrast: 1.25, saturation: 0.72, brightness: 0.0, warmth: 4.0, tint: 3.0},
        {id: "apex_vibrant", label: "Apex Vibrant", cat: "gaming_4k", contrast: 1.24, saturation: 1.28, brightness: 0.0, warmth: 7.0, tint: 0.0},
        {id: "neon_overdrive", label: "Neon Overdrive", cat: "gaming_4k", contrast: 1.35, saturation: 1.45, brightness: 0.0, warmth: 2.0, tint: 0.0},
        {id: "ultra_hdr_pop", label: "Ultra HDR Pop", cat: "gaming_4k", contrast: 1.5, saturation: 1.2, brightness: 0.0, warmth: 0.0, tint: 0.0},
        {id: "clean_montage_pro", label: "Clean Montage Pro", cat: "gaming_4k", contrast: 1.15, saturation: 1.12, brightness: 0.02, warmth: 0.0, tint: 0.0},
        {id: "amv_dream_glow", label: "AMV Dream Glow", cat: "anime_amv", contrast: 1.12, saturation: 1.25, brightness: 0.0, warmth: -0.5, tint: 0.0},
        {id: "sakura_warmth", label: "Sakura Warmth", cat: "anime_amv", contrast: 1.08, saturation: 1.18, brightness: 0.0, warmth: 4.0, tint: -5.0},
        {id: "emerald_aura", label: "Emerald Aura", cat: "anime_amv", contrast: 1.25, saturation: 1.3, brightness: 0.0, warmth: 0.0, tint: 9.0},
        {id: "velvet_violet", label: "Velvet Violet", cat: "anime_amv", contrast: 1.3, saturation: 1.15, brightness: 0.0, warmth: -1.0, tint: 0.0},
        {id: "manga_ink_contrast", label: "Manga Ink Contrast", cat: "anime_amv", contrast: 1.55, saturation: 1.1, brightness: 0.0, warmth: 0.0, tint: 0.0},
        {id: "shonen_fire", label: "Shonen Fire", cat: "anime_amv", contrast: 1.4, saturation: 1.35, brightness: 0.0, warmth: 11.0, tint: 0.0},
        {id: "icy_katana", label: "Icy Katana", cat: "anime_amv", contrast: 1.3, saturation: 0.85, brightness: 0.0, warmth: -5.0, tint: 0.0},
        {id: "sunset_nostalgia_amv", label: "Sunset Nostalgia AMV", cat: "anime_amv", contrast: 1.1, saturation: 1.1, brightness: 0.04, warmth: 12.0, tint: -2.5},
        {id: "cyber_tokyo_night", label: "Cyber Tokyo Night", cat: "anime_amv", contrast: 1.42, saturation: 1.28, brightness: 0.0, warmth: 1.0, tint: 0.0},
        {id: "pastel_cloud", label: "Pastel Cloud", cat: "anime_amv", contrast: 1.02, saturation: 1.05, brightness: 0.08, warmth: 0.0, tint: 0.0},
        {id: "teal_and_orange_pro", label: "Teal & Orange Pro", cat: "cinematic_social", contrast: 1.2, saturation: 1.05, brightness: 0.0, warmth: 8.0, tint: 0.0},
        {id: "clean_luxury_reel", label: "Clean Luxury Reel", cat: "cinematic_social", contrast: 1.06, saturation: 1.0, brightness: 0.06, warmth: 1.0, tint: 0.0},
        {id: "golden_hour_glow", label: "Golden Hour Glow", cat: "cinematic_social", contrast: 1.1, saturation: 1.15, brightness: 0.03, warmth: 12.5, tint: 1.5},
        {id: "moody_travel_vlog", label: "Moody Travel Vlog", cat: "cinematic_social", contrast: 1.28, saturation: 0.86, brightness: 0.0, warmth: 3.0, tint: 0.0},
        {id: "arctic_clean", label: "Arctic Clean", cat: "cinematic_social", contrast: 1.15, saturation: 0.9, brightness: 0.05, warmth: -2.5, tint: 0.0},
        {id: "warm_coffee_aesthetic", label: "Warm Coffee Aesthetic", cat: "cinematic_social", contrast: 1.08, saturation: 0.95, brightness: 0.03, warmth: 10.0, tint: 1.5},
        {id: "sunset_drive", label: "Sunset Drive", cat: "cinematic_social", contrast: 1.3, saturation: 1.15, brightness: 0.0, warmth: 8.5, tint: 0.0},
        {id: "editorial_fashion", label: "Editorial Fashion", cat: "cinematic_social", contrast: 1.32, saturation: 0.72, brightness: 0.0, warmth: -1.0, tint: 0.0},
        {id: "tropical_aqua", label: "Tropical Aqua", cat: "cinematic_social", contrast: 1.18, saturation: 1.35, brightness: 0.0, warmth: -1.0, tint: 0.0},
        {id: "soft_portrait_skin", label: "Soft Portrait Skin", cat: "cinematic_social", contrast: 1.05, saturation: 1.02, brightness: 0.04, warmth: 3.0, tint: 0.0},
        {id: "kodak_gold_2383", label: "Kodak Gold 2383", cat: "film_vintage", contrast: 1.15, saturation: 1.08, brightness: 0.0, warmth: 8.5, tint: 2.5},
        {id: "kodak_portra_400", label: "Kodak Portra 400", cat: "film_vintage", contrast: 1.06, saturation: 0.98, brightness: 0.03, warmth: 3.0, tint: -0.5},
        {id: "cinestill_800t", label: "CineStill 800T", cat: "film_vintage", contrast: 1.18, saturation: 0.92, brightness: 0.0, warmth: 7.0, tint: 0.0},
        {id: "fuji_superia_400", label: "Fuji Superia 400", cat: "film_vintage", contrast: 1.2, saturation: 1.06, brightness: 0.0, warmth: -1.0, tint: 6.0},
        {id: "vintage_vhs_90s", label: "Vintage VHS 90s", cat: "film_vintage", contrast: 1.02, saturation: 0.82, brightness: 0.07, warmth: 8.5, tint: 1.0},
        {id: "bleach_bypass_cinema", label: "Bleach Bypass Cinema", cat: "film_vintage", contrast: 1.55, saturation: 0.3, brightness: 0.0, warmth: 0.0, tint: 0.0},
        {id: "bw_noir_silver", label: "BW Noir Silver", cat: "film_vintage", contrast: 1.5, saturation: 0.0, brightness: 0.0, warmth: 0.0, tint: 0.0},
        {id: "bw_soft_documentary", label: "BW Soft Documentary", cat: "film_vintage", contrast: 1.08, saturation: 0.0, brightness: 0.05, warmth: 0.0, tint: 0.0},
        {id: "sepia_archive", label: "Sepia Archive", cat: "film_vintage", contrast: 1.05, saturation: 0.0, brightness: 0.0, warmth: 15.0, tint: 2.5},
        {id: "retro_70s_sunfade", label: "Retro 70s Sunfade", cat: "film_vintage", contrast: 1.0, saturation: 0.78, brightness: 0.06, warmth: 8.0, tint: 0.0}
    ];

// ---- Premium Text Bundle: 54 native text animations ----
var TEXT_BUNDLE_CATEGORIES = [
    {id: "kinetic", label: "Kinetic & Typography"},
    {id: "cinematic", label: "Cinematic & Title"},
    {id: "social", label: "Social & Viral"},
    {id: "glitch", label: "Glitch & Cyber"},
    {id: "minimal", label: "Minimal & Lower Third"},
    {id: "burn", label: "Fire & Burn"},
    {id: "glow", label: "Neon, Glow & Shade"},
    {id: "metal", label: "Chrome, Foil & Gradient"},
    {id: "captions", label: "Captions & Karaoke"},
    {id: "motion", label: "Flip, Stretch & Wave"},
    {id: "retro", label: "Retro & Echo"}
];
var TEXT_BUNDLE_PRESETS = [
    {id: "kinetic_pop", label: "Kinetic Pop", cat: "kinetic", recipe: "pop", caps: true, color: [1, 1, 1], shadow: true, duration: 0.55, sizeScale: 1.0},
    {id: "word_slam", label: "Word Slam", cat: "kinetic", recipe: "slam", caps: true, color: [1, 1, 1], glow: true, duration: 0.5, sizeScale: 1.05},
    {id: "rapid_fire", label: "Rapid Fire", cat: "kinetic", recipe: "pop", caps: true, color: [0.35, 0.95, 1], shadow: true, duration: 0.32, sizeScale: 0.95},
    {id: "tracking_expand", label: "Tracking Expand", cat: "kinetic", recipe: "tracking", caps: true, color: [1, 1, 1], duration: 0.85, sizeScale: 0.9},
    {id: "stagger_reveal", label: "Stagger Reveal", cat: "kinetic", recipe: "slam", caps: true, color: [1, 1, 1], shadow: true, duration: 0.9, sizeScale: 1.15},
    {id: "elastic_drop", label: "Elastic Drop", cat: "kinetic", recipe: "pop", caps: true, color: [1, 0.82, 0.35], shadow: true, duration: 0.95, sizeScale: 1.0},

    {id: "trailer_title", label: "Trailer Title", cat: "cinematic", recipe: "extrude", caps: true, color: [1, 1, 1], glow: true, duration: 1.5, sizeScale: 1.2},
    {id: "movie_credit", label: "Movie Credit", cat: "cinematic", recipe: "fadeUp", caps: true, color: [0.95, 0.95, 0.95], duration: 1.6, sizeScale: 0.7},
    {id: "elegant_fade", label: "Elegant Fade", cat: "cinematic", recipe: "blurIn", caps: true, color: [1, 1, 1], duration: 1.4, sizeScale: 0.9},
    {id: "gold_reveal", label: "Gold Reveal", cat: "cinematic", recipe: "wipe", caps: true, color: [1, 0.82, 0.35], glow: true, duration: 1.2, sizeScale: 1.1},
    {id: "letter_spacing_title", label: "Letter Spacing Title", cat: "cinematic", recipe: "tracking", caps: true, color: [1, 1, 1], tracking: 40, duration: 1.6, sizeScale: 0.85},
    {id: "slow_zoom", label: "Slow Zoom Title", cat: "cinematic", recipe: "pop", caps: true, color: [1, 1, 1], duration: 2.0, sizeScale: 1.1},

    {id: "viral_pop", label: "Viral Pop", cat: "social", recipe: "pop", caps: true, color: [1, 1, 1], shadow: true, duration: 0.45, sizeScale: 1.0},
    {id: "neon_pulse", label: "Neon Pulse", cat: "social", recipe: "glowPulse", caps: true, color: [0.3, 0.95, 1], glow: true, stroke: true, duration: 0.9, sizeScale: 1.0},
    {id: "shake_impact", label: "Shake Impact", cat: "social", recipe: "slam", caps: true, color: [1, 1, 1], shadow: true, duration: 0.35, sizeScale: 1.05},
    {id: "color_cycle", label: "Color Cycle", cat: "social", recipe: "glowPulse", caps: true, color: [1, 0.4, 0.85], glow: true, duration: 0.8, sizeScale: 1.0},
    {id: "highlight_bar", label: "Highlight Bar", cat: "social", recipe: "wipe", caps: true, color: [1, 0.95, 0.3], duration: 0.7, sizeScale: 0.95},
    {id: "sticker_pop", label: "Sticker Pop", cat: "social", recipe: "pop", caps: true, color: [1, 0.45, 0.75], stroke: true, shadow: true, duration: 0.5, sizeScale: 1.0},

    {id: "glitch_slice", label: "Glitch Slice", cat: "glitch", recipe: "glitch", caps: true, color: [1, 1, 1], glow: true, duration: 0.6, sizeScale: 1.0},
    {id: "rgb_split", label: "RGB Split", cat: "glitch", recipe: "glitch", caps: true, color: [0.35, 0.95, 1], glow: true, duration: 0.55, sizeScale: 1.05},
    {id: "scanline_type", label: "Scanline Type", cat: "glitch", recipe: "typewriter", caps: true, color: [0.35, 0.95, 1], glow: true, duration: 0.8, sizeScale: 0.85},
    {id: "terminal_type", label: "Terminal Type", cat: "glitch", recipe: "typewriter", caps: true, color: [0.35, 1, 0.45], glow: true, duration: 0.9, sizeScale: 0.8},
    {id: "hologram_flicker", label: "Hologram Flicker", cat: "glitch", recipe: "flicker", caps: true, color: [0.6, 0.95, 1], glow: true, duration: 1.0, sizeScale: 0.95},
    {id: "cyber_glow", label: "Cyber Glow", cat: "glitch", recipe: "glowPulse", caps: true, color: [0.4, 0.9, 1], glow: true, duration: 1.1, sizeScale: 1.0},

    {id: "minimal_fade", label: "Minimal Fade", cat: "minimal", recipe: "fadeUp", caps: true, color: [1, 1, 1], duration: 1.2, sizeScale: 0.8},
    {id: "thin_uppercase", label: "Thin Uppercase", cat: "minimal", recipe: "tracking", caps: true, color: [1, 1, 1], tracking: 24, duration: 1.4, sizeScale: 0.7},
    {id: "lower_third", label: "Lower Third", cat: "minimal", recipe: "fadeUp", caps: true, color: [1, 1, 1], shadow: true, duration: 1.0, sizeScale: 0.55},
    {id: "quote_italic", label: "Quote Italic", cat: "minimal", recipe: "fadeUp", caps: false, color: [0.95, 0.95, 0.95], italic: true, duration: 1.3, sizeScale: 0.75},
    {id: "date_stamp", label: "Date Stamp", cat: "minimal", recipe: "minimalFade", caps: true, color: [1, 1, 1], duration: 0.8, sizeScale: 0.45},
    {id: "caption_bar", label: "Caption Bar", cat: "minimal", recipe: "wipe", caps: true, color: [1, 1, 1], duration: 0.6, sizeScale: 0.6},

    {id: "burn_ember", label: "Burn Ember", cat: "burn", recipe: "burn", caps: true, color: [1, 0.55, 0.15], glow: true, burnAmount: 20, duration: 1.2, sizeScale: 1.0},
    {id: "inferno_title", label: "Inferno Title", cat: "burn", recipe: "burn", caps: true, color: [1, 0.78, 0.2], glow: true, burnAmount: 30, duration: 1.6, sizeScale: 1.15},
    {id: "laser_burn", label: "Laser Burn", cat: "burn", recipe: "wipeHot", caps: true, color: [1, 0.9, 0.5], glow: true, duration: 0.9, sizeScale: 1.0},
    {id: "scorch_shadow", label: "Scorch Shadow", cat: "burn", recipe: "burn", caps: true, color: [0.92, 0.36, 0.12], glow: true, shadow: true, burnAmount: 16, duration: 1.0, sizeScale: 1.05},

    {id: "glow_shade", label: "Glow Shade", cat: "glow", recipe: "glowShade", caps: true, color: [1, 1, 1], glow: true, shadow: true, duration: 0.9, sizeScale: 1.0},
    {id: "neon_tube", label: "Neon Tube", cat: "glow", recipe: "glowShade", caps: true, color: [0.3, 0.95, 1], glow: true, stroke: true, duration: 1.0, sizeScale: 1.0},
    {id: "dual_shadow", label: "Dual Shadow", cat: "glow", recipe: "dualShadow", caps: true, color: [1, 1, 1], duration: 0.9, sizeScale: 1.05},
    {id: "soft_halo", label: "Soft Halo", cat: "glow", recipe: "glowShade", caps: true, color: [1, 0.9, 0.75], glow: true, duration: 1.2, sizeScale: 1.0},

    {id: "chrome_polish", label: "Chrome Polish", cat: "metal", recipe: "chrome", caps: true, color: [0.86, 0.9, 0.95], duration: 1.1, sizeScale: 1.1},
    {id: "holographic_foil", label: "Holographic Foil", cat: "metal", recipe: "foil", caps: true, color: [1, 1, 1], glow: true, hueShift: 200, duration: 1.4, sizeScale: 1.05},
    {id: "gold_foil", label: "Gold Foil", cat: "metal", recipe: "foil", caps: true, color: [1, 0.82, 0.35], glow: true, hueShift: 35, duration: 1.3, sizeScale: 1.1},
    {id: "gradient_shimmer", label: "Gradient Shimmer", cat: "metal", recipe: "foil", caps: true, color: [1, 0.6, 0.9], glow: true, hueShift: 300, duration: 1.2, sizeScale: 1.0},

    {id: "karaoke_color", label: "Karaoke Color", cat: "captions", recipe: "karaoke", caps: true, color: [1, 1, 1], highlight: [1, 0.55, 0.1], duration: 1.2, sizeScale: 0.7},
    {id: "karaoke_box", label: "Karaoke Box", cat: "captions", recipe: "karaoke", caps: true, color: [1, 1, 1], highlight: [1, 0.42, 0.05], stroke: true, duration: 1.2, sizeScale: 0.7},
    {id: "beast_caption", label: "Beast Caption", cat: "captions", recipe: "beastCaption", caps: true, color: [1, 1, 1], stroke: true, shadow: true, duration: 0.8, sizeScale: 0.75},
    {id: "subtitle_pop", label: "Subtitle Pop", cat: "captions", recipe: "beastCaption", caps: true, color: [1, 1, 0.85], stroke: true, duration: 0.7, sizeScale: 0.65},

    {id: "flipboard", label: "Flipboard", cat: "motion", recipe: "flip", caps: true, color: [1, 1, 1], duration: 0.9, sizeScale: 1.0},
    {id: "stretch_in", label: "Stretch In", cat: "motion", recipe: "stretch", caps: true, color: [1, 1, 1], duration: 0.7, sizeScale: 1.05},
    {id: "bounce_in", label: "Bounce In", cat: "motion", recipe: "bounce", caps: true, color: [1, 0.9, 0.4], shadow: true, duration: 0.9, sizeScale: 1.0},
    {id: "liquid_wave", label: "Liquid Wave", cat: "motion", recipe: "wave", caps: true, color: [0.5, 0.95, 1], glow: true, duration: 1.4, sizeScale: 1.0},

    {id: "vhs_track", label: "VHS Track", cat: "retro", recipe: "vhs", caps: true, color: [1, 1, 1], glow: true, duration: 0.7, sizeScale: 1.0},
    {id: "crt_scan", label: "CRT Scan", cat: "retro", recipe: "crt", caps: true, color: [0.6, 1, 0.7], glow: true, duration: 1.0, sizeScale: 1.0},
    {id: "echo_trail", label: "Echo Trail", cat: "retro", recipe: "echo", caps: true, color: [1, 0.6, 0.9], glow: true, duration: 1.1, sizeScale: 1.0},
    {id: "super8_flicker", label: "Super 8 Flicker", cat: "retro", recipe: "flicker", caps: true, color: [1, 0.85, 0.6], duration: 1.2, sizeScale: 1.0}
];

(function (thisObj) {

    function buildUI(thisObj) {
        var pal = (thisObj instanceof Panel) ? thisObj : new Window("palette", "GHXZ Lightweight Toolkit", undefined, {resizeable: true});

        if (pal !== null) {
            pal.orientation = "column";
            pal.alignChildren = ["fill", "top"];
            pal.spacing = 8;
            pal.margins = 12;

            // ---- Header ----
            var header = pal.add("statictext", undefined, "GHXZ LIGHTWEIGHT TOOLKIT");
            header.graphics.font = ScriptUI.newFont("Arial", "BOLD", 12);

            // ---- Beat Detection Group ----
            var beatGroup = pal.add("panel", undefined, "1. Auto-Detect Beats");
            beatGroup.orientation = "column";
            beatGroup.alignChildren = ["fill", "top"];
            beatGroup.margins = 10;

            var threshRow = beatGroup.add("group");
            threshRow.add("statictext", undefined, "Peak Threshold:");
            var threshSlider = threshRow.add("slider", undefined, 15, 1, 50);
            threshSlider.preferredSize.width = 120;
            var threshVal = threshRow.add("statictext", undefined, "15");
            threshVal.preferredSize.width = 24;

            threshSlider.onChanging = function () {
                threshVal.text = Math.round(threshSlider.value).toString();
            };

            var gapRow = beatGroup.add("group");
            gapRow.add("statictext", undefined, "Min Gap (frames):");
            var gapSlider = gapRow.add("slider", undefined, 6, 2, 24);
            gapSlider.preferredSize.width = 120;
            var gapVal = gapRow.add("statictext", undefined, "6");
            gapVal.preferredSize.width = 24;

            gapSlider.onChanging = function () {
                gapVal.text = Math.round(gapSlider.value).toString();
            };

            var btnBeats = beatGroup.add("button", undefined, "Detect Beats → Markers");
            btnBeats.onClick = function () {
                detectBeats(Math.round(threshSlider.value), Math.round(gapSlider.value));
            };

            // ---- Shake & Zoom Group ----
            var shakeGroup = pal.add("panel", undefined, "2. Beat Shake + Zoom Punch");
            shakeGroup.orientation = "column";
            shakeGroup.alignChildren = ["fill", "top"];
            shakeGroup.margins = 10;

            var btnShake = shakeGroup.add("button", undefined, "Apply Shake & Zoom Expressions");
            btnShake.onClick = function () {
                applyShakeAndZoom();
            };

            // ---- Flash Group ----
            var flashGroup = pal.add("panel", undefined, "3. Beat Impact Flashes");
            flashGroup.orientation = "column";
            flashGroup.alignChildren = ["fill", "top"];
            flashGroup.margins = 10;

            var btnFlash = flashGroup.add("button", undefined, "Generate Impact Flashes");
            btnFlash.onClick = function () {
                generateFlashes();
            };

            // ---- Master Look Group ----
            var lookGroup = pal.add("panel", undefined, "4. 4K Crisp Master Look");
            lookGroup.orientation = "column";
            lookGroup.alignChildren = ["fill", "top"];
            lookGroup.margins = 10;

            var btnLook = lookGroup.add("button", undefined, "Add Quality Grade Layer (OFF)");
            btnLook.onClick = function () {
                addMasterLook();
            };

            // ---- NEW STUDIO TOOLS (v2) ----
            var studioGroup = pal.add("panel", undefined, "5. Studio Tools (Red/Green)");
            studioGroup.orientation = "column";
            studioGroup.alignChildren = ["fill", "top"];
            studioGroup.margins = 10;

            var brandRow = studioGroup.add("group");
            brandRow.add("statictext", undefined, "Brand:");
            var brandEdit = brandRow.add("edittext", undefined, "EMERALD PULSE");
            brandEdit.preferredSize.width = 140;

            var btnWatermark = studioGroup.add("button", undefined, "Red & Green Studio Watermark");
            btnWatermark.onClick = function () {
                createRedGreenWatermark(brandEdit.text);
            };

            var btnCameraRig = studioGroup.add("button", undefined, "Null Camera Rig (Zoom + Bass Shake)");
            btnCameraRig.onClick = function () {
                createNullCameraRig();
            };

            var btnDeepGlow = studioGroup.add("button", undefined, "Deep Glow Stack");
            btnDeepGlow.onClick = function () {
                createDeepGlowStack();
            };

            var btnSCurve = studioGroup.add("button", undefined, "S-Curve Time Remap");
            btnSCurve.onClick = function () {
                applySCurveTimeRemap();
            };

            // ---- Cutout Rig Group (text behind subject) ----
            var cutoutGroup = pal.add("panel", undefined, "6. Cutout Rig (Text Behind Subject)");
            cutoutGroup.orientation = "column";
            cutoutGroup.alignChildren = ["fill", "top"];
            cutoutGroup.margins = 10;

            var cutTextRow = cutoutGroup.add("group");
            cutTextRow.add("statictext", undefined, "Text:");
            var cutTextEdit = cutTextRow.add("edittext", undefined, "UNSTOPPABLE");
            cutTextEdit.preferredSize.width = 150;

            var cutModeRow = cutoutGroup.add("group");
            cutModeRow.add("statictext", undefined, "Cutout:");
            var cutModeDrop = cutModeRow.add("dropdownlist", undefined, ["Chroma Key", "Luma Key", "Matte Layer"]);
            cutModeDrop.selection = 0;
            cutModeDrop.preferredSize.width = 130;

            var cutFeatherRow = cutoutGroup.add("group");
            cutFeatherRow.add("statictext", undefined, "Feather:");
            var cutFeatherSlider = cutFeatherRow.add("slider", undefined, 3, 0, 20);
            cutFeatherSlider.preferredSize.width = 110;
            var cutFeatherVal = cutFeatherRow.add("statictext", undefined, "3");
            cutFeatherVal.preferredSize.width = 24;
            cutFeatherSlider.onChanging = function () {
                cutFeatherVal.text = Math.round(cutFeatherSlider.value).toString();
            };

            var cutExpandRow = cutoutGroup.add("group");
            cutExpandRow.add("statictext", undefined, "Expand:");
            var cutExpandSlider = cutExpandRow.add("slider", undefined, 0, -8, 12);
            cutExpandSlider.preferredSize.width = 110;
            var cutExpandVal = cutExpandRow.add("statictext", undefined, "0");
            cutExpandVal.preferredSize.width = 24;
            cutExpandSlider.onChanging = function () {
                cutExpandVal.text = Math.round(cutExpandSlider.value).toString();
            };

            var btnCutout = cutoutGroup.add("button", undefined, "Build Cutout Rig + Slider Controls");
            btnCutout.onClick = function () {
                createCutoutRig(
                    cutTextEdit.text,
                    cutModeDrop.selection ? cutModeDrop.selection.text : "Chroma Key",
                    Math.round(cutFeatherSlider.value),
                    Math.round(cutExpandSlider.value)
                );
            };

            // ---- Expression Slider Group ----
            var exprGroup = pal.add("panel", undefined, "8. Expression Sliders");
            exprGroup.orientation = "column";
            exprGroup.alignChildren = ["fill", "top"];
            exprGroup.margins = 10;

            function addSliderRow(parent, label, defaultValue, minValue, maxValue, suffix) {
                var row = parent.add("group");
                row.add("statictext", undefined, label + ":");
                var slider = row.add("slider", undefined, defaultValue, minValue, maxValue);
                slider.preferredSize.width = 100;
                var valueText = row.add("statictext", undefined, defaultValue.toString() + (suffix || ""));
                valueText.preferredSize.width = 42;
                slider.onChanging = function () {
                    valueText.text = (Math.round(slider.value * 10) / 10).toString() + (suffix || "");
                };
                return slider;
            }

            var shakeAmpSlider = addSliderRow(exprGroup, "Shake Amp", 28, 0, 80, " px");
            var shakeFreqSlider = addSliderRow(exprGroup, "Shake Freq", 13, 1, 30, " Hz");
            var punchSlider = addSliderRow(exprGroup, "Zoom Punch", 18, 0, 60, " %");
            var flashSlider = addSliderRow(exprGroup, "Flash", 1.8, 0, 4, " EV");
            var driftSlider = addSliderRow(exprGroup, "Micro Drift", 4, 0, 20, " px");

            var btnExpr = exprGroup.add("button", undefined, "Create Slider Controls + Bind Selected Layers");
            btnExpr.onClick = function () {
                applyExpressionSliderRig({
                    shakeAmp: shakeAmpSlider.value,
                    shakeFreq: shakeFreqSlider.value,
                    punch: punchSlider.value,
                    flash: flashSlider.value,
                    drift: driftSlider.value
                });
            };

            // ---- 50 CC + Enhance Pack ----
            var ccGroup = pal.add("panel", undefined, "7. 50 CC + Enhance Pack");
            ccGroup.orientation = "column";
            ccGroup.alignChildren = ["fill", "top"];
            ccGroup.margins = 10;

            var ccCatRow = ccGroup.add("group");
            ccCatRow.add("statictext", undefined, "Category:");
            var ccCatDrop = ccCatRow.add("dropdownlist", undefined, ["All 50 presets"]);
            for (var ci = 0; ci < CC_CATEGORIES.length; ci++) {
                ccCatDrop.add("item", CC_CATEGORIES[ci].label);
            }
            ccCatDrop.selection = 0;
            ccCatDrop.preferredSize.width = 215;

            var ccPresetRow = ccGroup.add("group");
            ccPresetRow.add("statictext", undefined, "CC:");
            var ccPresetDrop = ccPresetRow.add("dropdownlist", undefined, ["-"]);
            ccPresetDrop.preferredSize.width = 215;
            var ccPresetIndexes = [];

            var refreshCcPresets = function () {
                var catIndex = ccCatDrop.selection ? ccCatDrop.selection.index : 0;
                var catId = catIndex > 0 ? CC_CATEGORIES[catIndex - 1].id : "";
                ccPresetDrop.removeAll();
                ccPresetIndexes = [];
                for (var i = 0; i < CC_PRESETS.length; i++) {
                    if (catId && CC_PRESETS[i].cat !== catId) continue;
                    ccPresetDrop.add("item", CC_PRESETS[i].label);
                    ccPresetIndexes.push(i);
                }
                if (ccPresetDrop.items.length) ccPresetDrop.selection = 0;
            };
            ccCatDrop.onChange = refreshCcPresets;
            refreshCcPresets();

            var ccIntensityRow = ccGroup.add("group");
            ccIntensityRow.add("statictext", undefined, "Intensity:");
            var ccIntensitySlider = ccIntensityRow.add("slider", undefined, 100, 0, 100);
            ccIntensitySlider.preferredSize.width = 100;
            var ccIntensityVal = ccIntensityRow.add("statictext", undefined, "100%");
            ccIntensityVal.preferredSize.width = 40;
            ccIntensitySlider.onChanging = function () {
                ccIntensityVal.text = Math.round(ccIntensitySlider.value) + "%";
            };

            var ccEnhanceRow = ccGroup.add("group");
            var ccSharpBox = ccEnhanceRow.add("checkbox", undefined, "4K Sharpen");
            var ccGlowBox = ccEnhanceRow.add("checkbox", undefined, "Glow/Halation");

            var ccEnhanceRow2 = ccGroup.add("group");
            var ccGrainBox = ccEnhanceRow2.add("checkbox", undefined, "Film Grain");
            var ccVignetteBox = ccEnhanceRow2.add("checkbox", undefined, "Vignette");

            var btnCc = ccGroup.add("button", undefined, "Apply CC + Enhance Adjustment Layer");
            btnCc.onClick = function () {
                var index = ccPresetDrop.selection
                    ? ccPresetIndexes[ccPresetDrop.selection.index] : 0;
                applyCcPack(
                    CC_PRESETS[index],
                    Math.round(ccIntensitySlider.value) / 100,
                    ccSharpBox.value,
                    ccGlowBox.value,
                    ccGrainBox.value,
                    ccVignetteBox.value
                );
            };

            // ---- Premium Text Bundle ----
            var textBundleGroup = pal.add("panel", undefined, "9. Premium Text Bundle (" + TEXT_BUNDLE_PRESETS.length + ")");
            textBundleGroup.orientation = "column";
            textBundleGroup.alignChildren = ["fill", "top"];
            textBundleGroup.margins = 10;

            var tbTextRow = textBundleGroup.add("group");
            tbTextRow.add("statictext", undefined, "Text:");
            var tbTextEdit = tbTextRow.add("edittext", undefined, "PREMIUM TITLE");
            tbTextEdit.preferredSize.width = 180;

            var tbCatRow = textBundleGroup.add("group");
            tbCatRow.add("statictext", undefined, "Category:");
            var tbCatDrop = tbCatRow.add("dropdownlist", undefined, ["All " + TEXT_BUNDLE_PRESETS.length + " presets"]);
            for (var tbCat = 0; tbCat < TEXT_BUNDLE_CATEGORIES.length; tbCat++) {
                tbCatDrop.add("item", TEXT_BUNDLE_CATEGORIES[tbCat].label);
            }
            tbCatDrop.selection = 0;
            tbCatDrop.preferredSize.width = 200;

            var tbPresetRow = textBundleGroup.add("group");
            tbPresetRow.add("statictext", undefined, "Preset:");
            var tbPresetDrop = tbPresetRow.add("dropdownlist", undefined, ["-"]);
            tbPresetDrop.preferredSize.width = 200;
            var tbPresetIndexes = [];

            var refreshTbPresets = function () {
                var catIndex = tbCatDrop.selection ? tbCatDrop.selection.index : 0;
                var catId = catIndex > 0 ? TEXT_BUNDLE_CATEGORIES[catIndex - 1].id : "";
                tbPresetDrop.removeAll();
                tbPresetIndexes = [];
                for (var i = 0; i < TEXT_BUNDLE_PRESETS.length; i++) {
                    if (catId && TEXT_BUNDLE_PRESETS[i].cat !== catId) continue;
                    tbPresetDrop.add("item", TEXT_BUNDLE_PRESETS[i].label);
                    tbPresetIndexes.push(i);
                }
                if (tbPresetDrop.items.length) tbPresetDrop.selection = 0;
            };
            tbCatDrop.onChange = refreshTbPresets;
            refreshTbPresets();

            var tbSizeRow = textBundleGroup.add("group");
            tbSizeRow.add("statictext", undefined, "Size:");
            var tbSizeSlider = tbSizeRow.add("slider", undefined, 90, 24, 220);
            tbSizeSlider.preferredSize.width = 100;
            var tbSizeVal = tbSizeRow.add("statictext", undefined, "90 pt");
            tbSizeVal.preferredSize.width = 44;
            tbSizeSlider.onChanging = function () {
                tbSizeVal.text = Math.round(tbSizeSlider.value) + " pt";
            };

            var btnTextBundle = textBundleGroup.add("button", undefined, "Add Premium Text Layer");
            btnTextBundle.onClick = function () {
                var index = tbPresetDrop.selection
                    ? tbPresetIndexes[tbPresetDrop.selection.index] : 0;
                applyTextPreset(
                    TEXT_BUNDLE_PRESETS[index],
                    tbTextEdit.text,
                    Math.round(tbSizeSlider.value)
                );
            };

            // ---- Footer ----
            var footer = pal.add("statictext", undefined, "Native only · Zero plugins · Low RAM");
            footer.graphics.font = ScriptUI.newFont("Arial", "REGULAR", 9);

            pal.layout.layout(true);
            pal.layout.resize();
            pal.onResizing = pal.onResize = function () {
                this.layout.resize();
            };
        }
        return pal;
    }

    // =========================================================================
    // 1. AUTO-DETECT BEATS → MARKERS
    // =========================================================================
    function detectBeats(threshold, minGapFrames) {
        app.beginUndoGroup("GHXZ Detect Beats");

        try {
            var comp = app.project.activeItem;
            if (!(comp && comp instanceof CompItem)) {
                alert("Please open a composition first.");
                return;
            }

            var sel = comp.selectedLayers;
            if (sel.length < 1) {
                alert("Select an audio layer first.");
                return;
            }

            var audioLayer = sel[0];
            if (!audioLayer.hasAudio) {
                alert("Selected layer has no audio.");
                return;
            }

            // Convert Audio to Keyframes (native)
            audioLayer.selected = true;
            app.executeCommand(app.findMenuCommandId("Convert Audio to Keyframes"));

            // Find the temporary Audio Amplitude layer
            var ampLayer = null;
            for (var i = 1; i <= comp.numLayers; i++) {
                var L = comp.layer(i);
                if (L.name.indexOf("Audio Amplitude") !== -1) {
                    ampLayer = L;
                    break;
                }
            }

            if (!ampLayer) {
                alert("Could not find Audio Amplitude layer. Try again.");
                return;
            }

            // Both Channels slider is usually Effects → Both Channels → Slider
            var bothCh = null;
            try {
                bothCh = ampLayer.effect("Both Channels")("Slider");
            } catch (e) {
                // Fallback for some AE versions
                try {
                    bothCh = ampLayer.property("Effects").property("Both Channels").property("Slider");
                } catch (e2) {
                    alert("Could not read Both Channels slider.");
                    ampLayer.remove();
                    return;
                }
            }

            // Create or use a Control Null for markers
            var markerTarget = null;
            // Prefer selected non-audio layer, else create Control Null
            for (var s = 0; s < sel.length; s++) {
                if (sel[s] !== audioLayer && sel[s].nullLayer === false) {
                    markerTarget = sel[s];
                    break;
                }
            }
            if (!markerTarget) {
                markerTarget = comp.layers.addNull();
                markerTarget.name = "GHXZ_BEAT_CONTROL";
                markerTarget.label = 9; // green
            }

            // Clear existing markers on target (optional clean start)
            while (markerTarget.marker.numKeys > 0) {
                markerTarget.marker.removeKey(1);
            }

            var numKeys = bothCh.numKeys;
            var lastMarkerFrame = -9999;
            var frameDuration = comp.frameDuration;
            var minGapTime = minGapFrames * frameDuration;
            var added = 0;

            for (var k = 1; k <= numKeys; k++) {
                var t = bothCh.keyTime(k);
                var v = bothCh.keyValue(k);

                if (v >= threshold) {
                    if ((t - lastMarkerFrame) >= minGapTime) {
                        var newMarker = new MarkerValue("BEAT");
                        markerTarget.marker.setValueAtTime(t, newMarker);
                        lastMarkerFrame = t;
                        added++;
                    }
                }
            }

            // Clean up temporary Audio Amplitude layer
            ampLayer.remove();

            alert("Done. Added " + added + " beat markers on \"" + markerTarget.name + "\".");

        } catch (err) {
            alert("Error: " + err.toString());
        }

        app.endUndoGroup();
    }

    // =========================================================================
    // 2. APPLY BEAT SHAKE + ZOOM PUNCH EXPRESSIONS
    // =========================================================================
    function applyShakeAndZoom() {
        app.beginUndoGroup("GHXZ Shake & Zoom");

        try {
            var comp = app.project.activeItem;
            if (!(comp && comp instanceof CompItem)) {
                alert("Please open a composition first.");
                return;
            }

            var sel = comp.selectedLayers;
            if (sel.length < 1) {
                alert("Select one or more video layers first.");
                return;
            }

            var shakeExpr =
                "var n = 0;\n" +
                "if (marker.numKeys > 0){\n" +
                "  n = marker.nearestKey(time).index;\n" +
                "  if (marker.key(n).time > time) n--;\n" +
                "}\n" +
                "if (n > 0){\n" +
                "  var t = time - marker.key(n).time;\n" +
                "  var amp = 28;\n" +
                "  var freq = 13;\n" +
                "  var decay = 5.5;\n" +
                "  var wiggleX = Math.sin(freq * t * 2 * Math.PI) * amp * Math.exp(-decay * t);\n" +
                "  var wiggleY = Math.cos(freq * t * 2 * Math.PI) * amp * 0.7 * Math.exp(-decay * t);\n" +
                "  value + [wiggleX, wiggleY];\n" +
                "} else {\n" +
                "  value;\n" +
                "}";

            var scaleExpr =
                "var n = 0;\n" +
                "if (marker.numKeys > 0){\n" +
                "  n = marker.nearestKey(time).index;\n" +
                "  if (marker.key(n).time > time) n--;\n" +
                "}\n" +
                "if (n > 0){\n" +
                "  var t = time - marker.key(n).time;\n" +
                "  var punch = 18;\n" +
                "  var decay = 6.5;\n" +
                "  var s = punch * Math.exp(-decay * t);\n" +
                "  value + [s, s];\n" +
                "} else {\n" +
                "  value;\n" +
                "}";

            for (var i = 0; i < sel.length; i++) {
                var layer = sel[i];

                // Add Motion Tile so edges never clip during punch/shake
                var mt = null;
                try {
                    mt = layer.effect.addProperty("ADBE Motion Tile");
                } catch (e) {
                    // already has it or effect not available
                }
                if (mt) {
                    try {
                        mt.property("Output Width").setValue(200);
                        mt.property("Output Height").setValue(200);
                        mt.property("Mirror Edges").setValue(true);
                    } catch (e2) {}
                }

                // Inject expressions
                layer.property("Position").expression = shakeExpr;
                layer.property("Scale").expression = scaleExpr;
            }

            alert("Shake + Zoom Punch applied to " + sel.length + " layer(s).\nMake sure the layers (or a parent null) have beat markers.");

        } catch (err) {
            alert("Error: " + err.toString());
        }

        app.endUndoGroup();
    }

    // =========================================================================
    // 3. GENERATE BEAT IMPACT FLASHES
    // =========================================================================
    function generateFlashes() {
        app.beginUndoGroup("GHXZ Impact Flashes");

        try {
            var comp = app.project.activeItem;
            if (!(comp && comp instanceof CompItem)) {
                alert("Please open a composition first.");
                return;
            }

            var sel = comp.selectedLayers;
            if (sel.length < 1) {
                alert("Select a layer that has beat markers.");
                return;
            }

            var sourceLayer = sel[0];
            var numMarkers = sourceLayer.marker.numKeys;
            if (numMarkers < 1) {
                alert("Selected layer has no markers. Run Auto-Detect Beats first.");
                return;
            }

            var flashDuration = 5 * comp.frameDuration; // 5 frames
            var created = 0;

            for (var m = 1; m <= numMarkers; m++) {
                var t = sourceLayer.marker.keyTime(m);

                var adj = comp.layers.addSolid([1, 1, 1], "FLASH_" + m, comp.width, comp.height, 1, flashDuration);
                adj.adjustmentLayer = true;
                adj.startTime = t;
                adj.outPoint = t + flashDuration;
                adj.label = 2; // yellow

                // Native Exposure effect
                var expFx = adj.effect.addProperty("ADBE Exposure2");
                var expProp = expFx.property("Exposure");

                expProp.setValueAtTime(t, 1.8);
                expProp.setValueAtTime(t + flashDuration, 0.0);

                // Easy Ease both keys
                try {
                    expProp.setTemporalEaseAtKey(1,
                        [new KeyframeEase(0.5, 33)],
                        [new KeyframeEase(0.5, 33)]);
                    expProp.setTemporalEaseAtKey(2,
                        [new KeyframeEase(0.5, 33)],
                        [new KeyframeEase(0.5, 33)]);
                } catch (e) {}

                created++;
            }

            alert("Created " + created + " impact flash adjustment layers.");

        } catch (err) {
            alert("Error: " + err.toString());
        }

        app.endUndoGroup();
    }

    // =========================================================================
    // 4. 4K CRISP MASTER LOOK (toggleable)
    // =========================================================================
    function addMasterLook() {
        app.beginUndoGroup("GHXZ Master Look");

        try {
            var comp = app.project.activeItem;
            if (!(comp && comp instanceof CompItem)) {
                alert("Please open a composition first.");
                return;
            }

            // Avoid duplicates
            for (var i = 1; i <= comp.numLayers; i++) {
                if (comp.layer(i).name === "QUALITY_GRADE_TOGGLE_OFF_WHILE_EDITING") {
                    alert("Master Look layer already exists.");
                    return;
                }
            }

            var adj = comp.layers.addSolid([0.5, 0.5, 0.5], "QUALITY_GRADE_TOGGLE_OFF_WHILE_EDITING", comp.width, comp.height, 1);
            adj.adjustmentLayer = true;
            adj.moveToBeginning();
            adj.enabled = false; // OFF by default for smooth playback
            adj.label = 11; // purple

            // Unsharp Mask
            var usm = adj.effect.addProperty("ADBE Unsharp Mask");
            try {
                usm.property("Amount").setValue(65);
                usm.property("Radius").setValue(1.2);
            } catch (e) {}

            // Curves – subtle S-curve (we set a few points if possible)
            try {
                var curves = adj.effect.addProperty("ADBE CurvesCustom");
            } catch (e2) {
                // Some versions use different match name
                try {
                    adj.effect.addProperty("Curves");
                } catch (e3) {}
            }

            // Optics Compensation
            try {
                var optics = adj.effect.addProperty("ADBE Optics Compensation");
                optics.property("Reverse Lens Distortion").setValue(true);
                optics.property("Field of View").setValue(15);
            } catch (e4) {}

            alert("Master Look layer added (currently OFF).\nEnable it only before final render for best playback performance.");

        } catch (err) {
            alert("Error: " + err.toString());
        }

        app.endUndoGroup();
    }

    // =========================================================================
    // 5. RED & GREEN STUDIO WATERMARK WITH BEAT PULSE
    // =========================================================================
    function createRedGreenWatermark(brandName) {
        var comp = app.project.activeItem;
        if (!comp || !(comp instanceof CompItem)) return alert("Select a composition first.");
        app.beginUndoGroup("Add Studio Watermark");

        var name = brandName || "EMERALD PULSE";
        var pos = [comp.width * 0.93, comp.height * 0.93];

        function makeLayer(title, color, offsetX, mode, top) {
            var l = comp.layers.addText(name);
            l.name = title;
            var doc = l.property("Source Text").value;
            doc.fontSize = Math.round(comp.height * 0.025);
            doc.fillColor = color;
            doc.font = "Arial-BoldMT";
            doc.tracking = 110;
            doc.justification = ParagraphJustification.RIGHT_JUSTIFY;
            l.property("Source Text").setValue(doc);
            l.position.setValue([pos[0] + offsetX, pos[1]]);
            l.blendingMode = mode;
            l.opacity.setValue(top ? 90 : 70);
            l.motionBlur = true;
            l.scale.expression = 'try{amp=thisComp.layer("Audio Amplitude").effect("Both Channels")("Slider");s=linear(amp,12,42,100,107);[s,s]}catch(e){[100,100]}';
            return l;
        }

        var r = makeLayer("WM_Red", [1, 0.08, 0.24], -3.5, BlendingMode.SCREEN, false);
        var g = makeLayer("WM_Green", [0, 1, 0.52], 3.5, BlendingMode.SCREEN, false);
        var w = makeLayer("WM_White", [1, 1, 1], 0, BlendingMode.NORMAL, true);
        r.parent = w;
        g.parent = w;
        comp.motionBlur = true;
        app.endUndoGroup();
        alert("Red & Green Studio Watermark added.");
    }

    // =========================================================================
    // 6. AE NULL CAMERA RIG (SMOOTH ZOOM + BASS SHAKE)
    // =========================================================================
    function createNullCameraRig() {
        var comp = app.project.activeItem;
        if (!comp || !(comp instanceof CompItem)) return alert("Select a composition first.");
        app.beginUndoGroup("Add Camera Rig");

        var nullLayer = comp.layers.addNull();
        nullLayer.name = "GHXZ_Camera_Rig";
        for (var i = 1; i <= comp.numLayers; i++) {
            var lyr = comp.layer(i);
            if (lyr !== nullLayer && lyr.parent === null && lyr.name.indexOf("WM_") !== 0) {
                lyr.parent = nullLayer;
            }
        }
        nullLayer.scale.expression = 's = 105 + 5 * Math.cos(time * 2.1); [s, s];';
        nullLayer.position.expression = 'try{amp=thisComp.layer("Audio Amplitude").effect("Both Channels")("Slider"); amp>26 ? wiggle(20,(amp-26)*1.6) : wiggle(1.2,4)}catch(e){wiggle(1.2,4)}';
        app.endUndoGroup();
        alert("Null Camera Rig created. All layers parented.");
    }

    // =========================================================================
    // 7. DEEP GLOW STACK (Halation style)
    // =========================================================================
    function createDeepGlowStack() {
        var comp = app.project.activeItem;
        if (!comp || !(comp instanceof CompItem)) return alert("Select a composition first.");
        app.beginUndoGroup("Deep Glow Stack");

        var adj = comp.layers.addSolid([0, 0, 0], "DEEP_GLOW_STACK", comp.width, comp.height, 1);
        adj.adjustmentLayer = true;
        adj.moveToBeginning();
        adj.label = 14;

        try {
            var glow1 = adj.effect.addProperty("ADBE Glow");
            glow1.property("Glow Threshold").setValue(60);
            glow1.property("Glow Radius").setValue(40);
            glow1.property("Glow Intensity").setValue(1.4);
        } catch (e) {}

        try {
            var glow2 = adj.effect.addProperty("ADBE Glow");
            glow2.property("Glow Threshold").setValue(75);
            glow2.property("Glow Radius").setValue(120);
            glow2.property("Glow Intensity").setValue(0.8);
        } catch (e2) {}

        app.endUndoGroup();
        alert("Deep Glow Stack added (two Glow effects). Toggle off while editing for speed.");
    }

    // =========================================================================
    // 9. 50 CC + ENHANCE PACK (one adjustment layer, native effects only)
    // =========================================================================
    function applyCcPack(preset, intensity, sharpen, glow, grain, vignette) {
        var comp = app.project.activeItem;
        if (!comp || !(comp instanceof CompItem)) {
            alert("Select a composition first.");
            return;
        }
        if (!preset) {
            alert("Pick a CC preset first.");
            return;
        }
        var k = Math.max(0, Math.min(1, intensity));
        app.beginUndoGroup("CC " + preset.label);

        try {
            var adj = comp.layers.addSolid(
                [0.5, 0.5, 0.5], "CC_" + preset.id.toUpperCase(),
                comp.width, comp.height, 1
            );
            adj.adjustmentLayer = true;
            adj.moveToBeginning();
            adj.label = 9;

            // Grade pass: Lumetri Color for contrast / temperature / tint.
            try {
                var lumetri = adj.effect.addProperty("ADBE Lumetri");
                var setLumetri = function (names, value) {
                    for (var i = 0; i < names.length; i++) {
                        try {
                            var prop = lumetri.property(names[i]);
                            if (prop) {
                                prop.setValue(value);
                                return;
                            }
                        } catch (inner) {}
                    }
                };
                setLumetri(["Contrast"], (preset.contrast - 1) * 100 * k);
                setLumetri(["Temperature"], (preset.warmth || 0) * k);
                setLumetri(["Tint"], (preset.tint || 0) * k);
            } catch (eLumetri) {}

            // Hue/Saturation carries saturation + brightness on every AE build.
            try {
                var hueSat = adj.effect.addProperty("ADBE HUE SATURATION");
                try {
                    hueSat.property("Master Saturation").setValue(
                        (preset.saturation - 1) * 100 * k
                    );
                } catch (eSat) {}
                try {
                    hueSat.property("Master Brightness").setValue(
                        (preset.brightness || 0) * 100 * k
                    );
                } catch (eBright) {}
            } catch (eHue) {}

            if (sharpen) {
                try {
                    var usm = adj.effect.addProperty("ADBE Unsharp Mask");
                    usm.property("Amount").setValue(65);
                    usm.property("Radius").setValue(1.2);
                    usm.property("Threshold").setValue(4);
                } catch (eSharp) {}
            }
            if (glow) {
                try {
                    var glowFx = adj.effect.addProperty("ADBE Glow");
                    glowFx.property("Glow Threshold").setValue(60);
                    glowFx.property("Glow Radius").setValue(40);
                    glowFx.property("Glow Intensity").setValue(1.0);
                } catch (eGlow) {}
            }
            if (grain) {
                try {
                    var noiseFx = adj.effect.addProperty("ADBE Noise");
                    noiseFx.property("Amount of Noise").setValue(6);
                } catch (eNoise) {}
            }
            if (vignette) {
                try {
                    var vig = adj.effect.addProperty("CC Vignette");
                    try {
                        vig.property("Amount").setValue(-35);
                    } catch (eVigAmount) {}
                } catch (eVig) {}
            }

            app.endUndoGroup();
            alert("CC layer added: " + preset.label + " @ " + Math.round(k * 100) + "%");
        } catch (err) {
            app.endUndoGroup();
            alert("CC pack error: " + err.toString());
        }
    }

    // =========================================================================
    // 8. S-CURVE TIME REMAP (Easy Ease style)
    // =========================================================================
    function applySCurveTimeRemap() {
        var comp = app.project.activeItem;
        if (!comp || !(comp instanceof CompItem)) return alert("Select a composition first.");

        var sel = comp.selectedLayers;
        if (sel.length < 1) return alert("Select one or more layers first.");

        app.beginUndoGroup("S-Curve Time Remap");

        for (var i = 0; i < sel.length; i++) {
            var layer = sel[i];
            try {
                layer.timeRemapEnabled = true;
                var tr = layer.property("Time Remap");
                if (tr.numKeys >= 2) {
                    // Apply Easy Ease to first and last key
                    tr.setTemporalEaseAtKey(1, [new KeyframeEase(0.5, 33)], [new KeyframeEase(0.5, 33)]);
                    tr.setTemporalEaseAtKey(tr.numKeys, [new KeyframeEase(0.5, 33)], [new KeyframeEase(0.5, 33)]);
                }
            } catch (e) {}
        }

        app.endUndoGroup();
        alert("S-Curve (Easy Ease) applied to Time Remap on selected layers.");
    }

    // =========================================================================
    // 10. PREMIUM TEXT BUNDLE ENGINE (native text animators + effects)
    // =========================================================================
    function _tbStyleText(layer, preset, size) {
        var doc = layer.property("Source Text").value;
        try { doc.fontSize = Math.round(size); } catch (eSize) {}
        try {
            doc.font = preset.italic ? "Times-Italic" : "Arial-BoldMT";
        } catch (eFont) {}
        try {
            doc.applyFill = true;
            doc.fillColor = preset.color;
        } catch (eFill) {}
        try {
            doc.applyStroke = !!preset.stroke;
            if (preset.stroke) {
                doc.strokeColor = preset.strokeColor || preset.color;
                doc.strokeWidth = 2;
            }
        } catch (eStroke) {}
        try { doc.tracking = preset.tracking || 0; } catch (eTrack) {}
        try { doc.justification = ParagraphJustification.CENTER_JUSTIFY; } catch (eJust) {}
        layer.property("Source Text").setValue(doc);
    }

    function _tbAnimator(layer, name) {
        var animators = layer.property("Text").property("Animators");
        var anim = animators.addProperty("ADBE Text Animator");
        anim.name = name;
        return anim;
    }

    function _tbAnimProp(anim, name) {
        return anim.property("Properties").property(name);
    }

    function _tbEase(prop, t0, v0, t1, v1, easeIn, easeOut) {
        prop.setValueAtTime(t0, v0);
        prop.setValueAtTime(t1, v1);
        var ki = new KeyframeEase(easeIn === undefined ? 0.5 : easeIn, 25);
        var ko = new KeyframeEase(easeOut === undefined ? 0.5 : easeOut, 25);
        try {
            prop.setTemporalEaseAtKey(1, [ki, ki], [ko, ko]);
            prop.setTemporalEaseAtKey(2, [ki, ki], [ko, ko]);
        } catch (eTwo) {
            try {
                prop.setTemporalEaseAtKey(1, [ki], [ko]);
                prop.setTemporalEaseAtKey(2, [ki], [ko]);
            } catch (eOne) {}
        }
    }

    function _tbGlow(layer, radius, intensity) {
        try {
            var glow = layer.effect.addProperty("ADBE Glow");
            try { glow.property("Glow Threshold").setValue(45); } catch (e1) {}
            try { glow.property("Glow Radius").setValue(radius || 30); } catch (e2) {}
            try { glow.property("Glow Intensity").setValue(intensity || 1.2); } catch (e3) {}
            return glow;
        } catch (e) {
            return null;
        }
    }

    function _tbShadow(layer) {
        try {
            var shadow = layer.effect.addProperty("ADBE Drop Shadow");
            try { shadow.property("Opacity").setValue(65); } catch (e1) {}
            try { shadow.property("Distance").setValue(8); } catch (e2) {}
            try { shadow.property("Softness").setValue(14); } catch (e3) {}
            try { shadow.property("Direction").setValue(135); } catch (e4) {}
        } catch (e) {}
    }

    function _tbFill(layer, color) {
        try {
            var fill = layer.effect.addProperty("ADBE Fill");
            try { fill.property("Color").setValue(color); } catch (eColor) {}
            return fill;
        } catch (e) {
            return null;
        }
    }

    function _tbBevel(layer, thickness, intensity) {
        try {
            var bevel = layer.effect.addProperty("ADBE Bevel Alpha");
            try { bevel.property("Edge Thickness").setValue(thickness || 3); } catch (e1) {}
            try { bevel.property("Light Angle").setValue(135); } catch (e2) {}
            try { bevel.property("Light Intensity").setValue(intensity || 0.5); } catch (e3) {}
        } catch (e) {}
    }

    function _tbTurbulence(layer, amount, size) {
        try {
            var turb = layer.effect.addProperty("ADBE Turbulent Displace");
            try { turb.property("Amount").setValue(amount || 18); } catch (e1) {}
            try { turb.property("Size").setValue(size || 45); } catch (e2) {}
            try { turb.property("Evolution").expression = "time * 260"; } catch (e3) {}
        } catch (e) {}
    }

    function _tbBlinds(layer, width) {
        try {
            var blinds = layer.effect.addProperty("ADBE Venetian Blinds");
            try { blinds.property("Transition Completion").setValue(0); } catch (e1) {}
            try { blinds.property("Direction").setValue(90); } catch (e2) {}
            try { blinds.property("Width").setValue(width || 2); } catch (e3) {}
            try { blinds.property("Feather").setValue(0); } catch (e4) {}
        } catch (e) {}
    }

    function _tbWave(layer, height, width) {
        try {
            var wave = layer.effect.addProperty("ADBE Wave Warp");
            try { wave.property("Wave Height").setValue(height || 16); } catch (e1) {}
            try { wave.property("Wave Width").setValue(width || 80); } catch (e2) {}
            try { wave.property("Wave Speed").setValue(1.4); } catch (e3) {}
        } catch (e) {}
    }

    function _tbRangeSelector(anim, basedOn, amount) {
        var sel = anim.property("Selectors").addProperty("ADBE Text Selector");
        sel.name = "Range";
        try { sel.property("Advanced").property("Based On").setValue(basedOn); } catch (e1) {}
        try {
            sel.property("Advanced").property("Amount").setValue(
                amount === undefined ? 100 : amount
            );
        } catch (e2) {}
        return sel;
    }

    function applyTextPreset(preset, rawText, size) {
        var comp = app.project.activeItem;
        if (!comp || !(comp instanceof CompItem)) {
            alert("Select a composition first.");
            return;
        }
        if (!preset) {
            alert("Pick a text preset first.");
            return;
        }

        var value = (rawText || "").replace(/^\s+|\s+$/g, "");
        if (!value) value = "PREMIUM TITLE";
        if (preset.caps) value = value.toUpperCase();

        app.beginUndoGroup("Text: " + preset.label);
        try {
            var t0 = comp.time > 0 ? comp.time : 0;
            var layer = comp.layers.addText(value);
            layer.name = "TXT_" + preset.id.toUpperCase();
            _tbStyleText(layer, preset, (size || 90) * (preset.sizeScale || 1));
            try { layer.position.setValue([comp.width / 2, comp.height / 2]); } catch (ePos) {}
            try { layer.inPoint = t0; } catch (eIn) {}
            layer.label = 11;

            if (preset.shadow) _tbShadow(layer);
            if (preset.glow) _tbGlow(layer, 30, 1.2);

            var span = Math.max(0.3, comp.duration - t0);
            var dur = Math.min(preset.duration || 0.6, span);
            var t1 = t0 + dur;
            var opacity = layer.property("Transform").property("Opacity");

            if (preset.recipe === "pop") {
                var popAnim = _tbAnimator(layer, "Pop");
                var popScale = _tbAnimProp(popAnim, "Scale");
                _tbEase(popScale, t0, [0, 0], t0 + dur * 0.65, [115, 115], 0.6, 0.4);
                try { popScale.setValueAtTime(t1, [100, 100]); } catch (ePop) {}
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.5, 100);
            } else if (preset.recipe === "slam") {
                var slamAnim = _tbAnimator(layer, "Slam");
                var slamPos = _tbAnimProp(slamAnim, "Position");
                var slamScale = _tbAnimProp(slamAnim, "Scale");
                _tbEase(slamPos, t0, [0, 90], t1, [0, 0], 0.7, 0.2);
                _tbEase(slamScale, t0, [150, 150], t1, [100, 100], 0.7, 0.2);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.35, 100);
            } else if (preset.recipe === "tracking") {
                var trackAnim = _tbAnimator(layer, "Tracking");
                var trackProp = _tbAnimProp(trackAnim, "Tracking Amount");
                _tbEase(trackProp, t0, -45, t1, 0, 0.3, 0.2);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.6, 100);
            } else if (preset.recipe === "fadeUp") {
                var upAnim = _tbAnimator(layer, "Fade Up");
                var upPos = _tbAnimProp(upAnim, "Position");
                _tbEase(upPos, t0, [0, 45], t1, [0, 0], 0.2, 0.2);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t1, 100);
            } else if (preset.recipe === "blurIn") {
                var blur = null;
                try {
                    blur = layer.effect.addProperty("ADBE Gaussian Blur 2");
                } catch (eBlurNew) {
                    try {
                        blur = layer.effect.addProperty("ADBE Gaussian Blur");
                    } catch (eBlurOld) {}
                }
                if (blur) {
                    try {
                        var blurProp = blur.property(blur.numProperties > 1 ? "Blurriness" : "Radius");
                        _tbEase(blurProp, t0, 40, t0 + dur * 0.8, 0, 0.2, 0.3);
                    } catch (eBlurProp) {}
                }
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.7, 100);
            } else if (preset.recipe === "typewriter") {
                var typeAnim = _tbAnimator(layer, "Type On");
                try { _tbAnimProp(typeAnim, "Opacity").setValue(0); } catch (eTypeOpacity) {}
                try {
                    var sel = typeAnim.property("Selectors").addProperty("ADBE Text Selector");
                    sel.name = "Type Range";
                    try {
                        sel.property("Advanced").property("Based On").setValue(0);
                    } catch (eBased) {}
                    try { sel.property("Start").setValueAtTime(t0, 0); } catch (eStart) {}
                    try { sel.property("Start").setValueAtTime(t1, 100); } catch (eStart2) {}
                } catch (eSel) {}
            } else if (preset.recipe === "wipe") {
                try {
                    var wipe = layer.effect.addProperty("ADBE Linear Wipe");
                    var completion = wipe.property("Transition Completion");
                    try { wipe.property("Feather").setValue(10); } catch (eFeather) {}
                    try { wipe.property("Wipe Angle").setValue(90); } catch (eAngle) {}
                    completion.setValueAtTime(t0, 100);
                    completion.setValueAtTime(t1, 0);
                } catch (eWipe) {}
                opacity.setValueAtTime(t0, 100);
            } else if (preset.recipe === "flicker") {
                var flickerTimes = [0, 0.12, 0.2, 0.34, 0.46, 0.6, 0.78, 1];
                var flickerValues = [0, 100, 25, 100, 55, 100, 80, 100];
                for (var f = 0; f < flickerTimes.length; f++) {
                    opacity.setValueAtTime(t0 + dur * flickerTimes[f], flickerValues[f]);
                }
            } else if (preset.recipe === "glitch") {
                var glitchAnim = _tbAnimator(layer, "Glitch Jitter");
                var glitchPos = _tbAnimProp(glitchAnim, "Position");
                var jitter = [
                    [0, 0], [16, -6], [-14, 8], [9, 5], [-18, -5], [12, -8], [0, 0]
                ];
                for (var g = 0; g < jitter.length; g++) {
                    glitchPos.setValueAtTime(t0 + (dur / (jitter.length - 1)) * g, jitter[g]);
                }
                var glitchTimes = [0, 0.1, 0.18, 0.3, 0.42, 0.55, 0.7, 0.85, 1];
                var glitchValues = [0, 100, 40, 100, 15, 100, 65, 100, 100];
                for (var gf = 0; gf < glitchTimes.length; gf++) {
                    opacity.setValueAtTime(t0 + dur * glitchTimes[gf], glitchValues[gf]);
                }
            } else if (preset.recipe === "glowPulse") {
                var pulseGlow = _tbGlow(layer, 45, 1.0);
                if (pulseGlow) {
                    try {
                        var intensityProp = pulseGlow.property("Glow Intensity");
                        intensityProp.setValueAtTime(t0, 0.5);
                        intensityProp.setValueAtTime(t0 + dur * 0.5, 2.2);
                        intensityProp.setValueAtTime(t1, 0.9);
                    } catch (ePulse) {}
                }
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.4, 100);
            } else if (preset.recipe === "extrude") {
                for (var d = 6; d >= 1; d--) {
                    var dup = layer.duplicate();
                    dup.name = layer.name + "_DEPTH" + d;
                    dup.moveToEnd();
                    try {
                        dup.position.setValue([
                            comp.width / 2 + d * 4,
                            comp.height / 2 + d * 4
                        ]);
                    } catch (eDupPos) {}
                    try {
                        var fill = dup.effect.addProperty("ADBE Fill");
                        fill.property("Color").setValue([
                            preset.color[0] * 0.3,
                            preset.color[1] * 0.3,
                            preset.color[2] * 0.3
                        ]);
                    } catch (eDupFill) {}
                }
                var extrudeAnim = _tbAnimator(layer, "Lift");
                _tbEase(_tbAnimProp(extrudeAnim, "Position"), t0, [0, 40], t1, [0, 0], 0.5, 0.2);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.4, 100);
            } else if (preset.recipe === "burn") {
                _tbTurbulence(layer, preset.burnAmount || 20, 45);
                var burnAnim = _tbAnimator(layer, "Heat Rise");
                _tbEase(_tbAnimProp(burnAnim, "Scale"), t0, [94, 94], t1, [100, 100], 0.4, 0.2);
                var burnGlow = _tbGlow(layer, 60, 1.7);
                if (burnGlow) {
                    try {
                        burnGlow.property("Glow Color").setValue([1, 0.45, 0.1]);
                    } catch (eBurnColor) {}
                }
                var burnTimes = [0, 0.18, 0.3, 0.5, 0.66, 0.84, 1];
                var burnValues = [0, 100, 72, 100, 86, 100, 100];
                for (var b = 0; b < burnTimes.length; b++) {
                    opacity.setValueAtTime(t0 + dur * burnTimes[b], burnValues[b]);
                }
            } else if (preset.recipe === "wipeHot") {
                try {
                    var hotWipe = layer.effect.addProperty("ADBE Linear Wipe");
                    var hotCompletion = hotWipe.property("Transition Completion");
                    try { hotWipe.property("Feather").setValue(6); } catch (eHotFeather) {}
                    try { hotWipe.property("Wipe Angle").setValue(90); } catch (eHotAngle) {}
                    hotCompletion.setValueAtTime(t0, 100);
                    hotCompletion.setValueAtTime(t1, 0);
                } catch (eHotWipe) {}
                var laserGlow = _tbGlow(layer, 55, 2.0);
                if (laserGlow) {
                    try {
                        laserGlow.property("Glow Color").setValue([1, 0.55, 0.15]);
                    } catch (eLaserColor) {}
                }
            } else if (preset.recipe === "glowShade") {
                _tbBevel(layer, 2, 0.35);
                var shadeGlow = _tbGlow(layer, 50, 1.5);
                if (shadeGlow) {
                    try {
                        shadeGlow.property("Glow Color").setValue(preset.color);
                    } catch (eShadeColor) {}
                }
                var shadeAnim = _tbAnimator(layer, "Settle");
                _tbEase(_tbAnimProp(shadeAnim, "Scale"), t0, [92, 92], t1, [100, 100], 0.3, 0.2);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.45, 100);
            } else if (preset.recipe === "dualShadow") {
                try {
                    var shadowA = layer.effect.addProperty("ADBE Drop Shadow");
                    shadowA.property("Shadow Color").setValue([1, 0.1, 0.35]);
                    shadowA.property("Distance").setValue(6);
                    shadowA.property("Direction").setValue(135);
                    shadowA.property("Softness").setValue(6);
                } catch (eShadowA) {}
                try {
                    var shadowB = layer.effect.addProperty("ADBE Drop Shadow");
                    shadowB.property("Shadow Color").setValue([0.1, 0.85, 1]);
                    shadowB.property("Distance").setValue(6);
                    shadowB.property("Direction").setValue(315);
                    shadowB.property("Softness").setValue(6);
                } catch (eShadowB) {}
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.3, 100);
            } else if (preset.recipe === "chrome") {
                _tbFill(layer, [0.86, 0.9, 0.95]);
                _tbBevel(layer, 5, 0.9);
                _tbGlow(layer, 22, 0.7);
                var chromeAnim = _tbAnimator(layer, "Angle Sweep");
                _tbEase(_tbAnimProp(chromeAnim, "Rotation"), t0, -6, t1, 0, 0.3, 0.2);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.4, 100);
            } else if (preset.recipe === "foil") {
                var foilFill = _tbFill(layer, preset.color);
                if (foilFill) {
                    var hueShift = preset.hueShift || 0;
                    try {
                        foilFill.property("Color").expression =
                            "hslToRgb(((" + hueShift + " + time * 90) % 360), 0.75, 0.62)";
                    } catch (eFoilExpr) {}
                }
                _tbBevel(layer, 3, 0.6);
                _tbGlow(layer, 30, 0.9);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.5, 100);
            } else if (preset.recipe === "karaoke") {
                var karaokeAnim = _tbAnimator(layer, "Karaoke Fill");
                try {
                    _tbAnimProp(karaokeAnim, "Fill Color").setValue(
                        preset.highlight || [1, 0.55, 0.1]
                    );
                } catch (eKaraokeFill) {}
                try {
                    var karaokeSel = _tbRangeSelector(karaokeAnim, 2, 100);
                    var karaokeEnd = karaokeSel.property("End");
                    karaokeEnd.setValueAtTime(t0, 0);
                    karaokeEnd.setValueAtTime(t1, 100);
                } catch (eKaraokeSel) {}
            } else if (preset.recipe === "beastCaption") {
                var captionAnim = _tbAnimator(layer, "Word Pop");
                var captionScale = _tbAnimProp(captionAnim, "Scale");
                _tbEase(captionScale, t0, [0, 0], t0 + dur * 0.6, [112, 112], 0.7, 0.3);
                try {
                    captionScale.setValueAtTime(t1, [100, 100]);
                } catch (eCaptionScale) {}
                try {
                    var captionSel = _tbRangeSelector(captionAnim, 2, 0);
                    var captionAmount = captionSel.property("Advanced").property("Amount");
                    captionAmount.setValueAtTime(t0, 0);
                    captionAmount.setValueAtTime(t1, 100);
                } catch (eCaptionSel) {}
            } else if (preset.recipe === "flip") {
                var flipAnim = _tbAnimator(layer, "Flip Up");
                var flipScale = _tbAnimProp(flipAnim, "Scale");
                _tbEase(flipScale, t0, [100, 0], t0 + dur * 0.6, [100, 108], 0.8, 0.3);
                try {
                    flipScale.setValueAtTime(t1, [100, 100]);
                } catch (eFlipScale) {}
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.3, 100);
            } else if (preset.recipe === "stretch") {
                var stretchAnim = _tbAnimator(layer, "Stretch");
                var stretchScale = _tbAnimProp(stretchAnim, "Scale");
                _tbEase(stretchScale, t0, [0, 100], t0 + dur * 0.6, [118, 100], 0.7, 0.3);
                try {
                    stretchScale.setValueAtTime(t1, [100, 100]);
                } catch (eStretchScale) {}
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.35, 100);
            } else if (preset.recipe === "bounce") {
                var bounceAnim = _tbAnimator(layer, "Bounce");
                var bouncePos = _tbAnimProp(bounceAnim, "Position");
                bouncePos.setValueAtTime(t0, [0, -140]);
                bouncePos.setValueAtTime(t0 + dur * 0.45, [0, 22]);
                bouncePos.setValueAtTime(t0 + dur * 0.72, [0, -9]);
                bouncePos.setValueAtTime(t1, [0, 0]);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.25, 100);
            } else if (preset.recipe === "wave") {
                _tbWave(layer, 18, 80);
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.5, 100);
            } else if (preset.recipe === "vhs") {
                var vhsAnim = _tbAnimator(layer, "Tape Wobble");
                var vhsTrack = _tbAnimProp(vhsAnim, "Tracking Amount");
                var vhsTimes = [0, 0.2, 0.32, 0.55, 0.75, 1];
                var vhsTrackValues = [0, 14, -9, 7, -4, 0];
                for (var v = 0; v < vhsTimes.length; v++) {
                    vhsTrack.setValueAtTime(t0 + dur * vhsTimes[v], vhsTrackValues[v]);
                }
                var vhsGlow = _tbGlow(layer, 26, 1.0);
                if (vhsGlow) {
                    try {
                        vhsGlow.property("Glow Color").setValue([1, 0.25, 0.35]);
                    } catch (eVhsColor) {}
                }
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.2, 100);
            } else if (preset.recipe === "crt") {
                _tbBlinds(layer, 2);
                _tbGlow(layer, 25, 1.1);
                var crtTimes = [0, 0.2, 0.32, 0.55, 0.7, 1];
                var crtValues = [0, 100, 66, 100, 88, 100];
                for (var c = 0; c < crtTimes.length; c++) {
                    opacity.setValueAtTime(t0 + dur * crtTimes[c], crtValues[c]);
                }
            } else if (preset.recipe === "echo") {
                for (var e = 3; e >= 1; e--) {
                    var trail = layer.duplicate();
                    trail.name = layer.name + "_ECHO" + e;
                    trail.moveToEnd();
                    try {
                        trail.startTime = layer.startTime - e * 0.07;
                    } catch (eTrailStart) {}
                    try {
                        trail.opacity.setValue(e === 3 ? 25 : 55);
                    } catch (eTrailOpacity) {}
                    try {
                        trail.motionBlur = true;
                    } catch (eTrailBlur) {}
                }
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t0 + dur * 0.4, 100);
            } else {
                opacity.setValueAtTime(t0, 0);
                opacity.setValueAtTime(t1, 100);
            }

            app.endUndoGroup();
            alert("Text preset added: " + preset.label);
        } catch (err) {
            app.endUndoGroup();
            alert("Text bundle error: " + err.toString());
        }
    }

    // =========================================================================
    // 9. CUTOUT RIG (TEXT BEHIND SUBJECT) WITH SLIDER CONTROLS
    // =========================================================================
    function tryAddEffect(layer, matchNames) {
        for (var i = 0; i < matchNames.length; i++) {
            try {
                var fx = layer.effect.addProperty(matchNames[i]);
                if (fx) return fx;
            } catch (e) {}
        }
        return null;
    }

    function findOrCreateController(comp, name) {
        for (var i = 1; i <= comp.numLayers; i++) {
            if (comp.layer(i).name === name) return comp.layer(i);
        }
        var ctrl = comp.layers.addNull();
        ctrl.name = name;
        ctrl.label = 9;
        ctrl.enabled = false;
        return ctrl;
    }

    function addSlider(controller, name, value, minValue, maxValue) {
        var existing = null;
        try { existing = controller.effect(name); } catch (e) {}
        var fx = existing || controller.Effects.addProperty("ADBE Slider Control");
        fx.name = name;
        var slider = fx.property("Slider");
        slider.setValue(value);
        try { slider.setMinimum(minValue, false); slider.setMaximum(maxValue, false); } catch (e2) {}
        return slider;
    }

    function createCutoutRig(textValue, modeName, feather, expand) {
        var comp = app.project.activeItem;
        if (!comp || !(comp instanceof CompItem)) return alert("Select a composition first.");
        var sel = comp.selectedLayers;
        if (sel.length < 1) return alert("Select the subject layer first.");
        var subject = sel[0];
        if (!subject || subject.locked) return alert("Unlock the subject layer first.");

        app.beginUndoGroup("GHXZ Cutout Rig");
        try {
            // Text layer sits at the bottom of the stack, behind the subject.
            var textLayer = comp.layers.addText(textValue || "UNSTOPPABLE");
            textLayer.name = "GHXZ_CUTOUT_TEXT";
            var doc = textLayer.property("Source Text").value;
            doc.fontSize = Math.round(comp.height * 0.095);
            doc.fillColor = [1, 1, 1];
            doc.font = "Arial-BoldMT";
            doc.justification = ParagraphJustification.CENTER_JUSTIFY;
            textLayer.property("Source Text").setValue(doc);
            textLayer.position.setValue([comp.width / 2, comp.height * 0.38]);
            textLayer.moveToEnd(); // below everything
            textLayer.label = 11;

            // Controller null with real expression sliders.
            var ctrl = findOrCreateController(comp, "GHXZ_CUTOUT_CONTROLS");
            addSlider(ctrl, "Feather", feather, 0, 20);
            addSlider(ctrl, "Expand", expand, -8, 12);
            addSlider(ctrl, "Opacity", 100, 0, 100);
            addSlider(ctrl, "Text Y", comp.height * 0.38, 0, comp.height);

            textLayer.property("Position").expression =
                "var c=thisComp.layer('GHXZ_CUTOUT_CONTROLS');" +
                "var y=c.effect('Text Y')('Slider');[value[0],y];";
            textLayer.opacity.expression =
                "thisComp.layer('GHXZ_CUTOUT_CONTROLS').effect('Opacity')('Slider');";

            // Duplicate the subject as the cutout fill and key its background.
            var fill = subject.duplicate();
            fill.name = "GHXZ_CUTOUT_SUBJECT";
            fill.moveToBeginning();
            fill.label = 9;

            var choker = tryAddEffect(fill, ["ADBE Simple Choker", "Simple Choker"]);
            if (!choker) {
                textLayer.remove();
                throw new Error("Simple Choker is unavailable in this AE version.");
            }
            try {
                choker.property("Choke Matte").expression =
                    "var c=thisComp.layer('GHXZ_CUTOUT_CONTROLS');" +
                    "c.effect('Expand')('Slider') - c.effect('Feather')('Slider')*0.25;";
            } catch (chokeErr) {}

            var keyed = false;
            if (modeName === "Luma Key") {
                var luma = tryAddEffect(fill, ["ADBE Luma Key", "ADBE Extract", "ADBE Color Key"]);
                if (luma) {
                    try { luma.property("Key Color").setValue([0, 0, 0]); } catch (lumaErr) {}
                    keyed = true;
                }
            } else if (modeName === "Matte Layer" && sel.length > 1) {
                var setMatte = tryAddEffect(fill, ["ADBE Set Matte3", "ADBE Set Matte"]);
                if (setMatte) {
                    try { setMatte.property("Take Matte From Layer").setValue(sel[1].index); } catch (smErr) {}
                    keyed = true;
                }
            } else {
                var keylight = tryAddEffect(fill, ["ADBE Keylight 1.2", "ADBE Color Key"]);
                if (keylight) {
                    try {
                        keylight.property("Screen Colour").setValue([0, 1, 0]);
                        keylight.property("Screen Gain").setValue(100);
                    } catch (klErr) {}
                    keyed = true;
                }
            }
            if (!keyed) {
                // Native fallback: a track matte using the original subject so the
                // rig still renders text behind an isolated silhouette.
                try {
                    fill.trackMatteType = TrackMatteType.ALPHA;
                } catch (tmErr) {}
            }

            textLayer.moveBefore(fill);
            alert("Cutout rig built.\nText: " + textLayer.name +
                  "\nFill: " + fill.name +
                  "\nMode: " + modeName +
                  "\nFeather/Expand/Opacity/Text Y sliders are on GHXZ_CUTOUT_CONTROLS.");
        } catch (err) {
            alert("Cutout rig error: " + err.toString());
        }
        app.endUndoGroup();
    }

    // =========================================================================
    // 10. EXPRESSION SLIDER RIG FOR SELECTED LAYERS
    // =========================================================================
    function applyExpressionSliderRig(values) {
        var comp = app.project.activeItem;
        if (!comp || !(comp instanceof CompItem)) return alert("Select a composition first.");
        var sel = comp.selectedLayers;
        if (sel.length < 1) return alert("Select one or more video layers first.");

        app.beginUndoGroup("GHXZ Expression Sliders");
        try {
            var ctrl = findOrCreateController(comp, "GHXZ_FX_CONTROLS");
            addSlider(ctrl, "Shake Amp", values.shakeAmp, 0, 80);
            addSlider(ctrl, "Shake Freq", values.shakeFreq, 1, 30);
            addSlider(ctrl, "Zoom Punch", values.punch, 0, 60);
            addSlider(ctrl, "Flash", values.flash, 0, 4);
            addSlider(ctrl, "Micro Drift", values.drift, 0, 20);

            var positionExpr =
                "var c=thisComp.layer('GHXZ_FX_CONTROLS');" +
                "var amp=c.effect('Shake Amp')('Slider');" +
                "var freq=c.effect('Shake Freq')('Slider');" +
                "var drift=c.effect('Micro Drift')('Slider');" +
                "var n=0;if(marker.numKeys>0){n=marker.nearestKey(time).index;if(marker.key(n).time>time)n--;}" +
                "var dx=drift*Math.sin(time*1.7);" +
                "var dy=drift*0.6*Math.cos(time*1.3);" +
                "if(n>0){var t=time-marker.key(n).time;" +
                "dx+=Math.sin(freq*t*2*Math.PI)*amp*Math.exp(-5.5*t);" +
                "dy+=Math.cos(freq*t*2*Math.PI)*amp*0.7*Math.exp(-5.5*t);}" +
                "value+[dx,dy];";

            var scaleExpr =
                "var c=thisComp.layer('GHXZ_FX_CONTROLS');" +
                "var punch=c.effect('Zoom Punch')('Slider');" +
                "var n=0;if(marker.numKeys>0){n=marker.nearestKey(time).index;if(marker.key(n).time>time)n--;}" +
                "var s=0;if(n>0){var t=time-marker.key(n).time;s=punch*Math.exp(-6.5*t);}" +
                "value+[s,s];";

            for (var i = 0; i < sel.length; i++) {
                var layer = sel[i];
                tryAddEffect(layer, ["ADBE Motion Tile"]);
                var mt = null;
                try { mt = layer.effect("Motion Tile"); } catch (e) {}
                if (mt) {
                    try {
                        mt.property("Output Width").setValue(200);
                        mt.property("Output Height").setValue(200);
                        mt.property("Mirror Edges").setValue(true);
                    } catch (mtErr) {}
                }
                layer.property("Position").expression = positionExpr;
                layer.property("Scale").expression = scaleExpr;
                // Bind any existing flash layers to the Flash slider.
                if (layer.name.indexOf("FLASH_") === 0) {
                    try {
                        var exposure = layer.effect("Exposure").property("Exposure");
                        exposure.expression = "thisComp.layer('GHXZ_FX_CONTROLS').effect('Flash')('Slider');";
                    } catch (flashErr) {}
                }
            }

            alert("Expression sliders created on GHXZ_FX_CONTROLS.\n" +
                  "Shake Amp, Shake Freq, Zoom Punch, Flash and Micro Drift now drive " +
                  sel.length + " selected layer(s).");
        } catch (err) {
            alert("Expression slider error: " + err.toString());
        }
        app.endUndoGroup();
    }

    // Build UI
    var myPanel = buildUI(thisObj);
    if (myPanel instanceof Window) {
        myPanel.center();
        myPanel.show();
    }

})(this);
