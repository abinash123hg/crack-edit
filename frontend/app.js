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
  latestPlan = null; latestJobId = null;
});
$("audio").addEventListener("change", (event) => {
  $("audioName").textContent = event.target.files[0]?.name || "Choose your music";
  latestPlan = null; latestJobId = null;
});
$("voiceover").addEventListener("change", (event) => {
  $("voiceoverName").textContent = event.target.files[0]?.name || "Choose voiceover";
});
$("prompt").addEventListener("input", () => { latestPlan = null; latestJobId = null; });
$("perfMode").addEventListener("change", () => { latestPlan = null; latestJobId = null; });
document.querySelectorAll("[data-prompt]").forEach((button) =>
  button.addEventListener("click", () => { $("prompt").value = button.dataset.prompt; latestPlan = null; latestJobId = null; })
);

$("wmPreset").addEventListener("change", () => {
  $("wmBrand").value = $("wmPreset").value;
});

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
    $("plan").textContent = JSON.stringify({source: result.source, bpm: result.bpm_estimate, confidence: result.beat_confidence, plan: result.plan}, null, 2);
    $("beatCount").textContent = (result.source?.clip_count || 0) + " CLIPS · " +
      result.beat_markers.length + " BEATS" + (result.bpm_estimate ? " · ~" + result.bpm_estimate + " BPM" : "");
    if (latestPlan) {
      setStatus("Timeline ready. Clip boundaries are " + (result.source?.beat_synced ? "snapped to the music beat." : "not beat-snapped (BPM unavailable)."), "ok");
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
    $("download").href = result.download_url;
    $("download").classList.remove("hidden");
    $("plan").textContent = JSON.stringify({source: result.source, performance: result.performance, speed_ramp: result.speed_ramp, audio_mix: result.audio_mix, quality_check: result.quality_check, studio: result.studio, text: result.text_template, plan: result.plan}, null, 2);
    const qc = result.quality_check?.status || "QC unavailable";
    setStatus("Export ready · " + (result.size_bytes / 1024 / 1024).toFixed(1) +
      " MB · " + (result.performance?.label || "CPU") + " · QC " + qc, "ok");
  } catch (error) { setStatus(error.message, "error"); }
  finally { $("render").disabled = false; $("analyze").disabled = false; }
});
