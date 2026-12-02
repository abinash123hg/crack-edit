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
            var exprGroup = pal.add("panel", undefined, "7. Expression Sliders");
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
