const $ = (id) => document.getElementById(id);
let latestPlan = null;
let latestJobId = null;
const MIN_CLIPS = 3;
const MAX_CLIPS = 12;

$("clips").addEventListener("change", (event) => {
  const files = [...event.target.files];
  $("clipsName").textContent = files.length
    ? files.length + " clip(s): " + files.map(file => file.name).join(", ")
    : "Choose multiple clips";
  invalidateCurrentJob();
});
$("audio").addEventListener("change", (event) => {
  $("audioName").textContent = event.target.files[0]?.name || "Choose your music";
  invalidateCurrentJob();
});
$("voiceover").addEventListener("change", (event) => {
  $("voiceoverName").textContent = event.target.files[0]?.name || "Choose voiceover";
});
$("prompt").addEventListener("input", () => { invalidateCurrentJob(); });
$("perfMode").addEventListener("change", () => { invalidateCurrentJob(); });
document.querySelectorAll("[data-prompt]").forEach((button) =>
  button.addEventListener("click", () => { $("prompt").value = button.dataset.prompt; invalidateCurrentJob(); })
);

$("wmPreset").addEventListener("change", () => {
  $("wmBrand").value = $("wmPreset").value;
});
$("punchIntensity").addEventListener("input", () => {
  $("punchValue").textContent = Number($("punchIntensity").value).toFixed(1);
  invalidateCurrentJob();
});
[["fxGlowAmount", "fxGlowValue"], ["fxGrainAmount", "fxGrainValue"],
 ["fxCaAmount", "fxCaValue"], ["fxShakeAmount", "fxShakeValue"],
 ["fxVignetteAmount", "fxVignetteValue"], ["fxTrapSpeed", "fxTrapValue"]].forEach(([input, output]) => {
  const el = $(input);
  if (el) el.addEventListener("input", () => {
    $(output).textContent = Number(el.value).toFixed(2);
    invalidateCurrentJob();
  });
});
document.querySelectorAll("#fxParticle, #fxTransition, #fxCorner, #fxTextStyle").forEach((el) =>
  el.addEventListener("change", () => { invalidateCurrentJob(); })
);
["nichePreset", "cutoutMode", "safeZone", "quality", "hardwareAccel", "reframe", "proxyPreview", "smartShots"].forEach((id) => {
  const el = $(id);
  if (el) el.addEventListener("change", () => { invalidateCurrentJob(); });
});

// CC Preset + Enhance Suite UI
["ccPreset", "ccIntensity"].forEach((id) => {
  const el = $(id);
  if (el) el.addEventListener("change", () => { invalidateCurrentJob(); });
});
["enhance4k", "enhanceHalation", "enhanceDenoise", "enhanceDeband", "enhanceGrain", "enhanceVignette"].forEach((id) => {
  const el = $(id);
  if (el) el.addEventListener("change", () => { invalidateCurrentJob(); });
});

// Sync intensity output value
$("ccIntensity").addEventListener("input", () => {
  $("ccIntensityValue").textContent = Number($("ccIntensity").value);
});

// --- 4 pro CC presets + dynamic sliders + Enhance Suite --------------------
const CC_FIELDS = {
  enhance_4k_clarity: ["enhance4k", "enhance4kAmount"],
  enhance_halation: ["enhanceHalation", "enhanceHalationAmount"],
  enhance_denoise: ["enhanceDenoise", "enhanceDenoiseAmount"],
  enhance_deband: ["enhanceDeband", null],
  enhance_film_grain: ["enhanceGrain", "enhanceGrainAmount"],
  enhance_vignette: ["enhanceVignette", "enhanceVignetteAmount"],
};
// Planner defaults use short names; the form uses the canonical field names.
const CC_DEFAULT_TO_FIELD = {
  "4k_clarity_enhance": "enhance_4k_clarity",
  "halation": "enhance_halation",
  "denoise_smooth": "enhance_denoise",
  "deband": "enhance_deband",
  "film_grain": "enhance_film_grain",
  "vignette": "enhance_vignette",
};
const ccTouched = new Set();
let ccPresets = [];
let ccSliderValues = {};
let ccDefaultPreset = "vibrance_glow";

function renderCcOptions(filter = "") {
  const select = $("ccPreset");
  if (!select) return;
  const needle = filter.trim().toLowerCase();
  const previous = select.value;
  select.innerHTML = '<option value="">Auto (from prompt)</option>';
  const groups = {};
  ccPresets.forEach((preset) => {
    const haystack = [preset.id, preset.label, preset.category_label, preset.description]
      .join(" ").toLowerCase();
    if (needle && !haystack.includes(needle)) return;
    const label = preset.category_label || "Other";
    if (!groups[label]) {
      groups[label] = document.createElement("optgroup");
      groups[label].label = label;
    }
    const option = document.createElement("option");
    option.value = preset.id;
    option.textContent = preset.label;
    option.title = preset.description || "";
    groups[label].appendChild(option);
  });
  Object.values(groups).forEach((group) => select.appendChild(group));
  if ([...select.options].some((option) => option.value === previous)) select.value = previous;
}

function applyCcDefaults(presetId) {
  const preset = ccPresets.find((item) => item.id === presetId);
  const defaults = (preset && preset.enhancers) || [];
  Object.entries(CC_FIELDS).forEach(([field, [boxId]]) => {
    const box = $(boxId);
    if (!box) return;
    box.checked = defaults.some((name) => CC_DEFAULT_TO_FIELD[name] === field);
  });
  renderCcSliders(presetId);
  ccTouched.clear();
}

// Render the three tunable sliders returned by /api/presets for the selected CC.
function renderCcSliders(presetId) {
  const host = $("ccSliders");
  if (!host) return;
  const preset = ccPresets.find((item) => item.id === presetId)
    || ccPresets.find((item) => item.id === ccDefaultPreset)
    || ccPresets[0];
  host.innerHTML = "";
  ccSliderValues = {};
  if (!preset || !Array.isArray(preset.sliders) || !preset.sliders.length) return;

  const title = document.createElement("span");
  title.textContent = `${preset.label} Adjustments`;
  host.appendChild(title);

  preset.sliders.forEach((slider) => {
    const id = slider.id;
    const value = Number(slider.default ?? 0);
    ccSliderValues[id] = value;

    const label = document.createElement("label");
    label.style.display = "block";
    const text = document.createElement("span");
    const output = document.createElement("output");
    output.textContent = String(value);
    text.textContent = `${slider.label || id}: `;
    text.appendChild(output);

    const input = document.createElement("input");
    input.type = "range";
    input.id = `cc_${id}`;
    input.min = String(slider.min ?? 0);
    input.max = String(slider.max ?? 1);
    input.step = String(slider.step ?? 0.01);
    input.value = String(value);
    input.addEventListener("input", () => {
      ccSliderValues[id] = Number(input.value);
      output.textContent = String(input.value);
    });
    input.addEventListener("change", () => { invalidateCurrentJob(); });

    label.appendChild(text);
    label.appendChild(input);
    host.appendChild(label);
  });
}

function ccPayload() {
  const payload = {
    cc_preset: $("ccPreset") ? $("ccPreset").value : "",
    cc_intensity: String((Number($("ccIntensity").value) || 0) / 100),
    cc_params: JSON.stringify(ccSliderValues),
  };
  Object.entries(CC_FIELDS).forEach(([field, [boxId, amountId]]) => {
    const box = $(boxId);
    // -1 tells the backend to keep the planner default for the chosen preset.
    let value = -1;
    if (box && ccTouched.has(field)) {
      value = box.checked ? (amountId ? Number($(amountId).value) / 100 : 1) : 0;
    }
    payload[field] = String(value);
  });
  return payload;
}

if ($("ccPreset")) {
  $("ccPreset").addEventListener("change", () => applyCcDefaults($("ccPreset").value));
  // Keep the manual slider handlers in sync with the dynamically rebuilt panel.
  if ($("ccSliders")) renderCcSliders($("ccPreset").value || ccDefaultPreset);
  Object.entries(CC_FIELDS).forEach(([field, [boxId, amountId]]) => {
    const box = $(boxId);
    if (box) box.addEventListener("change", () => ccTouched.add(field));
    const amount = amountId ? $(amountId) : null;
    if (amount) amount.addEventListener("input", () => ccTouched.add(field));
  });
  const search = $("ccSearch");
  if (search) search.addEventListener("input", () => renderCcOptions(search.value));
  fetch("/api/presets")
    .then((response) => response.json())
    .then((body) => {
      ccPresets = body.cc_presets || [];
      ccDefaultPreset = body.cc_default || "vibrance_glow";
      renderCcOptions();
      renderCcSliders($("ccPreset").value || ccDefaultPreset);
    })
    .catch(() => {});
}


function invalidateCurrentJob() {
  latestPlan = null;
  const staleJobId = latestJobId;
  latestJobId = null;
  if (staleJobId) {
    fetch("/api/jobs/" + encodeURIComponent(staleJobId), { method: "DELETE" }).catch(() => {});
  }
  updateDeleteButton();
}

function updateDeleteButton() {
  const button = $("deleteCurrentEdit");
  if (button) button.disabled = !latestJobId;
}

async function apiJson(url, options = {}) {
  const response = await fetch(url, options);
  let body;
  try { body = await response.json(); }
  catch { throw new Error("Server returned an invalid response."); }
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : "Storage request failed.");
  }
  return body;
}

async function refreshStorage() {
  const summary = $("storageSummary");
  if (!summary) return;
  try {
    const info = await apiJson("/api/storage");
    summary.textContent = info.job_count + " generated job(s) · " +
      Number(info.megabytes_used || 0).toFixed(2) + " MB in the CRACK EDIT workspace";
  } catch (error) {
    summary.textContent = "Storage status unavailable: " + error.message;
  }
}

async function deleteCurrentEdit() {
  if (!latestJobId) return;
  const button = $("deleteCurrentEdit");
  const jobId = latestJobId;
  button.disabled = true;
  $("storageStatus").textContent = "Deleting the edit, uploaded copies and temporary render/cache files…";
  $("storageStatus").className = "status";
  try {
    const result = await apiJson("/api/jobs/" + encodeURIComponent(jobId), { method: "DELETE" });
    if (latestJobId === jobId) {
      latestJobId = null;
      latestPlan = null;
      $("download").classList.add("hidden");
      $("plan").textContent = "This generated edit and its working files have been deleted.";
      updateDeleteButton();
    }
    $("storageStatus").textContent = "Deleted · " +
      (result.bytes_freed / 1024 / 1024).toFixed(2) + " MB released from the app workspace.";
    $("storageStatus").className = "status ok";
    await refreshStorage();
  } catch (error) {
    $("storageStatus").textContent = error.message;
    $("storageStatus").className = "status error";
    updateDeleteButton();
  }
}

async function cleanupAllGeneratedFiles() {
  const button = $("cleanupAllStorage");
  button.disabled = true;
  $("storageStatus").textContent = "Cleaning generated edits and temporary files…";
  $("storageStatus").className = "status";
  try {
    const result = await apiJson("/api/storage/cleanup", { method: "POST" });
    latestJobId = null;
    latestPlan = null;
    $("download").classList.add("hidden");
    $("plan").textContent = "Generated edits and their working files have been cleared.";
    updateDeleteButton();
    const released = (result.bytes_freed / 1024 / 1024).toFixed(2);
    $("storageStatus").textContent = "Cleanup finished · " + result.deleted_jobs +
      " job(s) removed · " + released + " MB released" +
      (result.failed_jobs.length ? " · " + result.failed_jobs.length + " folder(s) could not be removed" : "");
    $("storageStatus").className = result.failed_jobs.length ? "status error" : "status ok";
    await refreshStorage();
  } catch (error) {
    $("storageStatus").textContent = error.message;
    $("storageStatus").className = "status error";
  } finally {
    button.disabled = false;
  }
}

function fxPayload() {
  const fx = {};
  if ($("fxReverse").checked) fx.time_reverse = {};
  if ($("fxPingPong").checked) fx.ping_pong = {};
  if ($("fxTrap").checked) fx.trap_edit = { slow_speed: Number($("fxTrapSpeed").value), ramp: 0.15 };
  if ($("fxGlow").checked) fx.glow = { intensity: Number($("fxGlowAmount").value) };
  if ($("fxMotionBlur").checked) fx.motion_blur = { shutter_angle: 180 };
  if ($("fxEcho").checked) fx.echo_trail = { fade: 0.7 };
  if ($("fxScanlines").checked) fx.scanlines = { spacing: 4, opacity: 0.12 };
  if ($("fxBlinds").checked) fx.venetian_blinds = { slats: 10, opacity: 0.3 };
  if ($("fxEdges").checked) fx.find_edges = {};
  if ($("fxDolly").checked) fx.dolly_zoom = { zoom_in: true };
  if ($("fxDof").checked) fx.depth_of_field = { aperture: 8 };
  if ($("fxRack").checked) fx.rack_focus = { focus_b: 8, transition_at: 2 };
  if ($("fxDelogo").checked) fx.content_aware_fill = { x: 40, y: 40, width: 180, height: 110 };
  const grain = Number($("fxGrainAmount").value);
  if (grain > 0) fx.grain = { amount: grain };
  const ca = Number($("fxCaAmount").value);
  const transition = $("fxTransition").value;
  if (transition) fx[transition] = transition === "shake"
    ? { amplitude: Number($("fxShakeAmount").value) }
    : {};
  if (ca > 0) fx.chromatic_aberration = { offset: ca };
  if (Number($("fxVignetteAmount").value) > 0) {
    fx.vignette = { intensity: Number($("fxVignetteAmount").value) };
  }
  const textStyle = $("fxTextStyle").value;
  if (textStyle === "lower_third") fx.lower_third = { name: $("videoText").value || "NAME", title: "" };
  else if (textStyle) fx[textStyle] = {};
  const particle = $("fxParticle").value;
  if (particle) fx[particle] = { count: 60 };
  const corner = $("fxCorner").value;
  if (corner) fx.corner_lock = { corner, brand_text: $("wmBrand").value || "EMERALD PULSE" };
  return fx;
}

function setStatus(message, type = "") {
  $("status").textContent = message;
  $("status").className = "status " + type;
}
function editKey() {
  const clips = [...$("clips").files].map(file => [file.name, file.size, file.lastModified]);
  const audio = $("audio").files[0];
  return JSON.stringify({
    prompt: $("prompt").value,
    clips,
    audio: audio ? [audio.name, audio.size, audio.lastModified] : null,
    wmBrand: $("wmBrand").value,
    wmStyle: $("wmStyle").value,
    cameraMode: $("cameraMode").value,
    videoText: $("videoText").value,
    textTemplate: $("textTemplate").value,
    performanceMode: $("perfMode").value,
    niche: $("nichePreset").value,
    cutoutMode: $("cutoutMode").value,
    punch: $("punchIntensity").value,
    safeZone: $("safeZone").value,
    reframe: $("reframe").checked,
    quality: $("quality").value,
    hardwareAccel: $("hardwareAccel").value,
    proxyPreview: $("proxyPreview").checked,
    textBehind: $("enableTextBehind").checked,
    fx: fxPayload(),
  });
}
function formData(reuseAnalysis = false) {
  const clips = [...$("clips").files];
  if (clips.length < MIN_CLIPS || clips.length > MAX_CLIPS) {
    throw new Error("Choose between " + MIN_CLIPS + " and " + MAX_CLIPS + " raw clips.");
  }
  if (!$("audio").files[0]) throw new Error("Add one phonk or music track.");
  const data = new FormData();
  if (!reuseAnalysis) {
    clips.forEach(file => data.append("clips", file, file.name));
    data.append("audio", $("audio").files[0]);
  }
  if ($("voiceover").files[0]) data.append("voiceover", $("voiceover").files[0]);
  data.append("captions", $("captions").checked ? "true" : "false");
  data.append("caption_language", $("captionLanguage").value);
  data.append("prompt", $("prompt").value);
  data.append("performance_mode", $("perfMode").value || "auto");

  data.append("watermark_brand", $("wmBrand").value || "EMERALD PULSE");
  data.append("watermark_style", $("wmStyle").value || "chroma_red_green");
  data.append("camera_mode", $("cameraMode").value || "pulse_in_out");
  data.append("enable_bezier_ramp", $("enableBezierRamp").checked ? "true" : "false");
  data.append("enable_text_behind", $("enableTextBehind").checked ? "true" : "false");
  data.append("enable_neon_outline", $("enableNeonOutline").checked ? "true" : "false");
  data.append("behind_text", $("behindText").value || "UNSTOPPABLE");

  data.append("video_text", $("videoText").value || "");
  data.append("text_template", $("textTemplate").value || "royal_gold");
  data.append("text_placement", $("textPlacement").value || "center_3d");
  data.append("sync_text_to_beats", $("syncTextToBeats").checked ? "true" : "false");
  if ($("logoIntro")) data.append("logo_intro", $("logoIntro").checked ? "true" : "false");
  if ($("dropTime") && $("dropTime").value !== "") data.append("drop_time", $("dropTime").value);
  if ($("velocityTransitions") && $("velocityTransitions").value !== "auto") data.append("transition_style", $("velocityTransitions").value);
  data.append("fx_json", JSON.stringify(fxPayload()));
  data.append("per_clip_fx", $("perClipFx").value || "");

  data.append("style", $("nichePreset").value || "");
  data.append("niche", $("nichePreset").value || "");
  data.append("cutout_mode", $("cutoutMode").value || "auto");
  data.append("punch_intensity", $("punchIntensity").value || "1");
  data.append("safe_zone_preset", $("safeZone").value || "standard");
  data.append("reframe", $("reframe").checked ? "true" : "false");
  data.append("quality", $("quality").value || "auto");
  data.append("hardware_accel", $("hardwareAccel").value === "true" ? "true" : "false");
  data.append("proxy", $("proxyPreview").checked ? "true" : "false");
  const smartShots = $("smartShots");
  data.append("smart_shot_selection", smartShots && !smartShots.checked ? "false" : "true");
  data.append("enable_text_behind", $("enableTextBehind").checked ? "true" : "false");
  data.append("behind_text", $("behindText").value || "UNSTOPPABLE");

  // CC preset + Enhance Suite
  const cc = ccPayload();
  Object.entries(cc).forEach(([key, value]) => data.append(key, value));

  return data;
}
async function request(url, data) {
  const response = await fetch(url, { method: "POST", body: data });
  let body;
  try { body = await response.json(); }
  catch { throw new Error("Server returned an invalid response."); }
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : detail?.[0]?.msg || "Request failed.");
  }
  return body;
}
$("analyze").addEventListener("click", async () => {
  try {
    $("analyze").disabled = true; $("render").disabled = true;
    setStatus("Checking clips, joining a low-resolution preview and analysing music beats…");
    const submittedKey = editKey();
    const result = await request("/api/analyze", formData());
    latestPlan = editKey() === submittedKey ? result.plan : null;
    latestJobId = latestPlan ? result.job_id : null;
    $("plan").textContent = JSON.stringify({style: result.style, source: result.source, bpm: result.bpm_estimate, confidence: result.beat_confidence, retention: result.retention, plan: result.plan}, null, 2);
    $("beatCount").textContent = (result.source?.clip_count || 0) + " CLIPS · " +
      result.beat_markers.length + " BEATS" + (result.bpm_estimate ? " · ~" + result.bpm_estimate + " BPM" : "");
    if ($("dropInfo")) {
      const d1 = result.drop_time == null ? "none" : result.drop_time + "s";
      const d2 = result.drop2_time == null ? "none" : result.drop2_time + "s";
      $("dropInfo").textContent = "Detected drop: " + d1 + " · drop2: " + d2 +
        (result.onsets && result.onsets.length ? " · " + result.onsets.length + " onsets" : "");
    }
    if (latestPlan) {
      const retention = result.retention || {};
      setStatus("Timeline ready · " + (result.style || "auto style") +
        " · hook " + (retention.hook_time ?? "?") + "s · first cut " +
        (retention.first_cut ?? "?") + "s · longest shot " + (retention.longest_shot ?? "?") + "s", "ok");
    } else {
      setStatus("Your media or prompt changed during analysis. Analyse again before using that timeline.", "error");
    }
  } catch (error) { setStatus(error.message, "error"); }
  finally { $("analyze").disabled = false; $("render").disabled = false; }
});
$("render").addEventListener("click", async () => {
  try {
    $("render").disabled = true; $("analyze").disabled = true;
    setStatus("Rendering studio viral reel with text templates…");
    const data = formData(Boolean(latestJobId));
    if (latestPlan) data.append("plan", JSON.stringify(latestPlan));
    if (latestJobId) data.append("job_id", latestJobId);
    const result = await request("/api/render", data);
    latestJobId = result.job_id || latestJobId;
    updateDeleteButton();
    $("download").href = result.download_url;
    $("download").classList.remove("hidden");
    const pdl = $("progressDownload");
    if (pdl) { pdl.href = result.download_url; pdl.classList.remove("hidden"); }
    $("plan").textContent = JSON.stringify({source: result.source, performance: result.performance, speed_ramp: result.speed_ramp, audio_mix: result.audio_mix, quality_check: result.quality_check, qa_report: result.qa_report, studio: result.studio, text: result.text_template, plan: result.plan}, null, 2);
    const qc = result.quality_check?.status || "QC unavailable";
    const qa = result.qa_report?.status || "QA unavailable";
    setStatus("Export ready · " + (result.size_bytes / 1024 / 1024).toFixed(1) +
      " MB · " + (result.performance?.encoder || result.performance?.label || "CPU") +
      " · QC " + qc + " · QA " + qa, qa === "FAIL" ? "error" : "ok");
  } catch (error) { setStatus(error.message, "error"); }
  finally { $("render").disabled = false; $("analyze").disabled = false; }
});

$("deleteCurrentEdit")?.addEventListener("click", deleteCurrentEdit);
$("cleanupAllStorage")?.addEventListener("click", cleanupAllGeneratedFiles);
$("refreshStorage")?.addEventListener("click", refreshStorage);
refreshStorage();
updateDeleteButton();

// ---- LIVE PROGRESS (wrapped fetch + panel) ----
const PROGRESS_STAGES = ["Upload received","Beat analysis","Shot selection","Planning","Joining clips","Effects & speed ramps","Optical flow","Motion blur","Text & titles","Encoding","Audio mix","Quality check","Done"];
let progressES = null;
let progressTimer = null;
let progressStart = 0;

function genProgressId() {
  if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
  return Date.now().toString(36) + Math.random().toString(36).slice(2);
}
function escHtml(s){ return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;"); }

function initProgressPanel() {
  const ul = $("progressChecklist");
  if (!ul) return;
  ul.innerHTML = "";
  PROGRESS_STAGES.forEach((s) => {
    const li = document.createElement("li");
    li.dataset.stage = s;
    li.className = "pending";
    li.innerHTML = '<span class="dot"></span><span>'+escHtml(s)+'</span>';
    ul.appendChild(li);
  });
  const log = $("progressLog"); if (log) log.innerHTML = "";
  const err = $("progressError"); if (err) { err.classList.add("hidden"); err.textContent = ""; }
  const dl = $("progressDownload"); if (dl) dl.classList.add("hidden");
  const bar = $("progressBar"); if (bar) bar.style.width = "0%";
  const pct = $("progressPct"); if (pct) pct.textContent = "0%";
  const stage = $("progressStage"); if (stage) stage.textContent = "Queued";
  const panel = $("progressPanel"); if (panel) panel.classList.remove("hidden");
  progressStart = Date.now();
  if (progressTimer) clearInterval(progressTimer);
  progressTimer = setInterval(() => {
    const el = $("progressElapsed");
    if (el) el.textContent = ((Date.now()-progressStart)/1000).toFixed(1)+"s";
  }, 200);
}

function setStageStatus(stage, status) {
  const ul = $("progressChecklist"); if (!ul) return;
  const li = [...ul.querySelectorAll("li")].find((x) => x.dataset.stage === stage);
  if (!li) return;
  li.classList.remove("pending","running","done");
  li.classList.add(status);
}

function handleProgressEvent(data) {
  const stage = data.stage || "Working";
  const pct = (typeof data.pct === "number") ? data.pct : 0;
  const stageEl = $("progressStage"); if (stageEl) stageEl.textContent = stage;
  const bar = $("progressBar"); if (bar) bar.style.width = pct+"%";
  const pctEl = $("progressPct"); if (pctEl) pctEl.textContent = pct+"%";
  const idx = PROGRESS_STAGES.indexOf(stage);
  PROGRESS_STAGES.forEach((s,i) => { if (idx >= 0 && i < idx) setStageStatus(s,"done"); });
  if (idx >= 0) {
    if (data.done) setStageStatus(stage,"done"); else setStageStatus(stage,"running");
  }
  const log = $("progressLog");
  if (log) {
    const line = document.createElement("div");
    line.className = "logline";
    const ts = data.ts ? new Date(data.ts*1000).toLocaleTimeString() : new Date().toLocaleTimeString();
    line.innerHTML = '<span class="ts">'+ts+'</span>'+escHtml(stage)+' '+escHtml(data.msg||"")+' ('+pct+'%)';
    log.appendChild(line);
    log.scrollTop = log.scrollHeight;
  }
  if (stage === "Failed" || data.error) {
    const err = $("progressError");
    if (err) { err.textContent = data.error || data.msg || "Failed"; err.classList.remove("hidden"); }
  }
  if (data.done) {
    PROGRESS_STAGES.forEach((s) => setStageStatus(s,"done"));
    if (progressES) { progressES.close(); progressES = null; }
    if (progressTimer) { clearInterval(progressTimer); progressTimer = null; }
  }
}

const _origFetch = window.fetch;
window.fetch = function(input, init) {
  let url = (typeof input === "string") ? input : (input && input.url) || "";
  const method = ((init && init.method) || (input && input.method) || "GET").toUpperCase();
  const isTarget = /\/api\/(analyze|render|edit)(\?|$)/.test(url);
  if (isTarget && method === "POST") {
    const id = genProgressId();
    init = init || {};
    init.headers = init.headers || {};
    if (init.headers instanceof Headers) init.headers.set("X-Progress-Id", id);
    else init.headers["X-Progress-Id"] = id;
    initProgressPanel();
    try {
      progressES = new EventSource("/api/progress/" + encodeURIComponent(id) + "/stream");
      progressES.onmessage = (e) => { try { handleProgressEvent(JSON.parse(e.data)); } catch (err) {} };
    } catch (e) {}
    const p = _origFetch(input, init);
    p.finally(() => { setTimeout(() => { if (progressES) { progressES.close(); progressES = null; } }, 1500); });
    return p;
  }
  return _origFetch(input, init);
};

document.addEventListener("DOMContentLoaded", () => {
  const closeBtn = $("progressClose");
  if (closeBtn) closeBtn.addEventListener("click", () => {
    const panel = $("progressPanel"); if (panel) panel.classList.add("hidden");
    if (progressES) { progressES.close(); progressES = null; }
    if (progressTimer) { clearInterval(progressTimer); progressTimer = null; }
  });
});

// show download link in progress panel when render finishes
const _origRenderHandler = null;
