const $ = (id) => document.getElementById(id);
let latestPlan = null;

$("video").addEventListener("change", (e) => {
  $("videoName").textContent = e.target.files[0]?.name || "Choose a video file";
});
$("audio").addEventListener("change", (e) => {
  $("audioName").textContent = e.target.files[0]?.name || "Choose an audio file";
});
$("voiceover").addEventListener("change", (e) => {
  $("voiceoverName").textContent = e.target.files[0]?.name || "Choose voiceover";
});

document.querySelectorAll("[data-prompt]").forEach((button) =>
  button.addEventListener("click", () => {
    $("prompt").value = button.dataset.prompt;
  })
);

function setStatus(message, type = "") {
  $("status").textContent = message;
  $("status").className = "status " + type;
}

function formData() {
  const video = $("video").files[0];
  if (!video) throw new Error("Choose a source video first.");
  const data = new FormData();
  data.append("video", video);
  if ($("audio").files[0]) data.append("audio", $("audio").files[0]);
  if ($("voiceover").files[0]) data.append("voiceover", $("voiceover").files[0]);
  data.append("captions", $("captions").checked ? "true" : "false");
  data.append("caption_language", $("captionLanguage").value);
  data.append("prompt", $("prompt").value);
  data.append("performance_mode", $("perfMode").value || "auto");
  return data;
}

async function request(url, data) {
  const response = await fetch(url, { method: "POST", body: data });
  let body;
  try {
    body = await response.json();
  } catch {
    throw new Error("Server returned an invalid response.");
  }
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(
      typeof detail === "string" ? detail : detail?.[0]?.msg || "Request failed."
    );
  }
  return body;
}

$("analyze").addEventListener("click", async () => {
  try {
    $("analyze").disabled = true;
    $("render").disabled = true;
    setStatus("Analysing media and detecting beat candidates…");
    const result = await request("/api/analyze", formData());
    latestPlan = result.plan;
    $("plan").textContent = JSON.stringify(result.plan, null, 2);
    $("beatCount").textContent =
      result.beat_markers.length + " BEAT CANDIDATES" + (result.bpm_estimate ? " · ~" + result.bpm_estimate + " BPM" : "");
    setStatus("Timeline generated. Review the plan, then render when ready.", "ok");
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    $("analyze").disabled = false;
    $("render").disabled = false;
  }
});

$("render").addEventListener("click", async () => {
  try {
    $("render").disabled = true;
    $("analyze").disabled = true;
    setStatus("Rendering with libx264 (CPU only). This can take a few minutes…");
    const data = formData();
    if (latestPlan) data.append("plan", JSON.stringify(latestPlan));
    const result = await request("/api/render", data);
    $("download").href = result.download_url;
    $("download").classList.remove("hidden");
    $("plan").textContent = JSON.stringify(result.plan, null, 2);
    const mode = result.performance ? result.performance.label : "CPU";
    const qc = result.quality_check?.status || "QC unavailable";
    const audioNote = result.audio_mix?.ducking ? " · voice/music ducking" : "";
    const captionNote = result.captions ? " · captions burned" : "";
    setStatus(
      "Export ready · " +
        (result.size_bytes / 1024 / 1024).toFixed(1) +
        " MB · " + mode + " · QC " + qc + audioNote + captionNote,
      "ok"
    );
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    $("render").disabled = false;
    $("analyze").disabled = false;
  }
});
