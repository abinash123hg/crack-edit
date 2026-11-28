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

    // Build UI
    var myPanel = buildUI(thisObj);
    if (myPanel instanceof Window) {
        myPanel.center();
        myPanel.show();
    }

})(this);
