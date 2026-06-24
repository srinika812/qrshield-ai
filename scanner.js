const video = document.getElementById("camera");
const canvas = document.getElementById("captureCanvas");
const startButton = document.getElementById("startCamera");
const scanAgainButton = document.getElementById("scanAgain");
const statusText = document.querySelector("[data-camera-status]");
const placeholder = document.querySelector("[data-camera-placeholder]");
const livePill = document.querySelector(".live-pill");
const uploadForm = document.getElementById("uploadForm");
const resultPanel = document.getElementById("inlineResult");
const resultVerdict = document.querySelector("[data-result-verdict]");
const resultScore = document.querySelector("[data-result-score]");
const resultThreat = document.querySelector("[data-result-threat]");
const resultSource = document.querySelector("[data-result-source]");
const resultContent = document.querySelector("[data-result-content]");
const resultLink = document.querySelector("[data-result-link]");

let stream = null;
let scanning = false;
let scanTimer = null;

const setStatus = (message, active = false) => {
  if (statusText) statusText.textContent = message;
  livePill?.classList.toggle("active", active);
};

const stopCamera = () => {
  scanning = false;
  clearInterval(scanTimer);
  stream?.getTracks().forEach((track) => track.stop());
  stream = null;
  setStatus("Stopped", false);
};

const showResult = (payload) => {
  resultPanel.hidden = false;
  resultVerdict.textContent = payload.analysis.verdict;
  resultScore.textContent = payload.analysis.risk_score;
  resultThreat.textContent = payload.analysis.threat_level;
  resultSource.textContent = payload.source;
  resultContent.textContent = payload.content;
  resultLink.href = payload.result_url;
  resultPanel.scrollIntoView({ behavior: "smooth", block: "center" });
  window.showToast?.("QR decoded and analyzed");
};

const postFrame = async () => {
  if (!scanning || !video.videoWidth) return;
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext("2d").drawImage(video, 0, 0);
  const image = canvas.toDataURL("image/jpeg", 0.82);
  try {
    const response = await fetch("/api/decode-frame", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image }),
    });
    if (!response.ok) return;
    const payload = await response.json();
    stopCamera();
    scanAgainButton.hidden = false;
    startButton.hidden = true;
    setStatus("Detected", false);
    showResult(payload);
  } catch {
    window.showToast?.("Camera decoding failed. Please try again.", "error");
  }
};

startButton?.addEventListener("click", async () => {
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
    video.srcObject = stream;
    placeholder.hidden = true;
    scanning = true;
    setStatus("Scanning", true);
    scanTimer = setInterval(postFrame, 850);
    window.showToast?.("Camera permission granted. Scanning started.");
  } catch {
    setStatus("Blocked", false);
    window.showToast?.("Camera access was blocked or unavailable.", "error");
  }
});

scanAgainButton?.addEventListener("click", () => {
  scanAgainButton.hidden = true;
  startButton.hidden = false;
  resultPanel.hidden = true;
  startButton.click();
});

uploadForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.getElementById("qrImage");
  if (!input.files.length) {
    window.showToast?.("Choose a QR image first.", "error");
    return;
  }
  const formData = new FormData(uploadForm);
  window.showToast?.("Decoding uploaded QR image...");
  try {
    const response = await fetch("/api/decode-upload", { method: "POST", body: formData });
    const payload = await response.json();
    if (!response.ok) {
      window.showToast?.(payload.message || "Invalid QR image.", "error");
      return;
    }
    showResult(payload);
  } catch {
    window.showToast?.("Upload failed. Please try again.", "error");
  }
});

window.addEventListener("beforeunload", stopCamera);
