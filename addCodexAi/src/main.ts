import {
  AudioInputSource,
  CreateStartUpPageContainer,
  OsEventTypeList,
  StartUpPageCreateResult,
  TextContainerProperty,
  TextContainerUpgrade,
  waitForEvenAppBridge,
  type EvenAppBridge,
  type EvenHubEvent
} from "@evenrealities/even_hub_sdk";

import "./styles.css";

type AppState =
  | "boot"
  | "idle"
  | "connecting"
  | "recording"
  | "processing"
  | "thinking"
  | "answer"
  | "error";

type ServerMessage = {
  type?: string;
  text?: string;
  message?: string;
};

const TITLE_ID = 1;
const STATUS_ID = 2;
const BODY_ID = 3;
const FOOTER_ID = 4;
const CAPTURE_ID = 5;
const MAX_PAGE_CHARS = 560;
const SINGLE_TAP_DELAY_MS = 280;
const AUTO_STOP_RECORDING_MS = 8000;
const app = document.querySelector<HTMLDivElement>("#app");
const params = new URLSearchParams(window.location.search);
const wsUrl =
  params.get("ws") ??
  import.meta.env.VITE_GLASS_AGENT_WS_URL ??
  "";
const audioSource =
  params.get("source") === "phone"
    ? AudioInputSource.Phone
    : AudioInputSource.Glasses;

let bridge: EvenAppBridge | null = null;
let ws: WebSocket | null = null;
let state: AppState = "boot";
let answerPages: string[] = [];
let pageIndex = 0;
let transcript = "";
let audioOpen = false;
let shuttingDown = false;
let lastEventLabel = "";
let pendingTapTimer: number | null = null;
let pointerHoldTimer: number | null = null;
let recordingTimer: number | null = null;
let pointerHoldFired = false;
let suppressNextDomClick = false;

function setBrowserStatus(title: string, body = "", footer = "") {
  if (!app) {
    return;
  }

  app.innerHTML = "";

  const titleElement = document.createElement("h1");
  titleElement.textContent = title;
  app.append(titleElement);

  if (body) {
    const bodyElement = document.createElement("p");
    bodyElement.textContent = body;
    app.append(bodyElement);
  }

  if (footer) {
    const footerElement = document.createElement("small");
    footerElement.textContent = footer;
    app.append(footerElement);
  }
}

function textContainer(
  containerID: number,
  containerName: string,
  content: string,
  xPosition: number,
  yPosition: number,
  width: number,
  height: number,
  isEventCapture = 0
) {
  return new TextContainerProperty({
    xPosition,
    yPosition,
    width,
    height,
    containerID,
    containerName,
    content,
    isEventCapture
  });
}

function startupPage() {
  return new CreateStartUpPageContainer({
    containerTotalNum: 5,
    textObject: [
      textContainer(TITLE_ID, "title", "addCodexAi", 32, 24, 512, 44),
      textContainer(STATUS_ID, "status", "Tap or hold", 32, 76, 512, 44),
      textContainer(BODY_ID, "body", "Ready", 32, 128, 512, 96),
      textContainer(FOOTER_ID, "footer", "", 32, 236, 512, 32),
      textContainer(CAPTURE_ID, "capture", "", 0, 0, 576, 288, 1)
    ]
  });
}

async function updateText(containerID: number, containerName: string, content: string) {
  if (!bridge) {
    return;
  }

  await bridge.textContainerUpgrade(
    new TextContainerUpgrade({
      containerID,
      containerName,
      content
    })
  );
}

async function render(title: string, status: string, body = "", footer = "") {
  const footerWithEvent = lastEventLabel
    ? `${footer ? `${footer} | ` : ""}${lastEventLabel}`
    : footer;

  setBrowserStatus(title, body || status, footerWithEvent);
  await updateText(TITLE_ID, "title", title);
  await updateText(STATUS_ID, "status", status);
  await updateText(BODY_ID, "body", body);
  await updateText(FOOTER_ID, "footer", footerWithEvent.slice(0, 90));
}

function compactError(error: unknown) {
  const message = error instanceof Error ? error.message : String(error);
  return message.length > 260 ? `${message.slice(0, 257)}...` : message;
}

function parseServerMessage(raw: string | ArrayBuffer | Blob): ServerMessage | null {
  if (typeof raw !== "string") {
    return null;
  }

  try {
    return JSON.parse(raw) as ServerMessage;
  } catch {
    return { type: "error", message: raw };
  }
}

function paginate(text: string) {
  const normalized = text.trim().replace(/\r\n/g, "\n");

  if (!normalized) {
    return ["No answer."];
  }

  const pages: string[] = [];
  let remaining = normalized;

  while (remaining.length > MAX_PAGE_CHARS) {
    const candidate = remaining.slice(0, MAX_PAGE_CHARS);
    const splitAt = Math.max(
      candidate.lastIndexOf("\n"),
      candidate.lastIndexOf(". "),
      candidate.lastIndexOf("? "),
      candidate.lastIndexOf("! "),
      candidate.lastIndexOf(" ")
    );
    const end = splitAt > 220 ? splitAt + 1 : MAX_PAGE_CHARS;
    pages.push(remaining.slice(0, end).trim());
    remaining = remaining.slice(end).trim();
  }

  if (remaining) {
    pages.push(remaining);
  }

  return pages;
}

async function showIdle() {
  state = "idle";
  transcript = "";
  answerPages = [];
  pageIndex = 0;
  clearRecordingTimer();
  await render("addCodexAi", "Tap or hold", "Ready", "Auto stop: 8s");
}

async function showAnswer() {
  state = "answer";
  const total = answerPages.length || 1;
  const current = Math.min(pageIndex + 1, total);
  await render(
    "Codex",
    `Page ${current}/${total}`,
    answerPages[pageIndex] ?? "No answer.",
    total > 1 ? "Swipe pages, tap ask" : "Tap/hold to ask"
  );
}

async function showError(message: string) {
  state = "error";
  await render("addCodexAi", "Error", message, "Tap to retry");
}

async function closeAudio() {
  if (!bridge || !audioOpen) {
    return;
  }

  audioOpen = false;
  await bridge.audioControl(false);
}

function closeSocket() {
  if (!ws) {
    return;
  }

  const socket = ws;
  ws = null;
  socket.onopen = null;
  socket.onmessage = null;
  socket.onerror = null;
  socket.onclose = null;

  if (
    socket.readyState === WebSocket.CONNECTING ||
    socket.readyState === WebSocket.OPEN
  ) {
    socket.close();
  }
}

async function cleanup() {
  clearRecordingTimer();
  closeSocket();
  try {
    await closeAudio();
  } catch {
    audioOpen = false;
  }
}

async function startRecording() {
  if (!bridge || state === "connecting" || state === "recording") {
    return;
  }

  if (!isValidPrivateWsUrl(wsUrl)) {
    await showError("No valid private voice bridge URL is configured.");
    return;
  }

  await cleanup();
  state = "connecting";
  transcript = "";
  await render("addCodexAi", "Connecting...", "", "Tap/hold cancels");

  const socket = new WebSocket(wsUrl);
  ws = socket;
  socket.binaryType = "arraybuffer";

  socket.onopen = async () => {
    if (ws !== socket || !bridge) {
      return;
    }

    try {
      socket.send(
        JSON.stringify({
          type: "start",
          sampleRate: 16000,
          format: "pcm_s16le_mono"
        })
      );

      const opened = await bridge.audioControl(true, audioSource);

      if (!opened) {
        closeSocket();
        await showError("Microphone permission denied or unavailable.");
        return;
      }

      audioOpen = true;
      state = "recording";
      clearRecordingTimer();
      recordingTimer = window.setTimeout(() => {
        recordingTimer = null;
        void stopRecording();
      }, AUTO_STOP_RECORDING_MS);
      await render("addCodexAi", "Listening...", "Speak now", "Auto stop in 8s");
    } catch (error) {
      await cleanup();
      await showError(compactError(error));
    }
  };

  socket.onmessage = (event: MessageEvent<string>) => {
    void handleServerMessage(event.data);
  };

  socket.onerror = () => {
    void (async () => {
      await cleanup();
      await showError("Voice bridge connection failed.");
    })();
  };

  socket.onclose = () => {
    if (
      ws === socket &&
      (state === "connecting" ||
        state === "recording" ||
        state === "processing" ||
        state === "thinking")
    ) {
      ws = null;
      void (async () => {
        await closeAudio();
        await showError("Voice bridge disconnected.");
      })();
    }
  };
}

function isValidPrivateWsUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return (url.protocol === "ws:" || url.protocol === "wss:") && Boolean(url.hostname);
  } catch {
    return false;
  }
}

async function stopRecording() {
  if (state === "connecting") {
    await cleanup();
    await showIdle();
    return;
  }

  if (state !== "recording") {
    return;
  }

  state = "processing";
  clearRecordingTimer();
  await closeAudio();

  if (ws?.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "stop" }));
  }

  await render("addCodexAi", "Transcribing...", "", "Please wait");
}

async function handleServerMessage(raw: string | ArrayBuffer | Blob) {
  const message = parseServerMessage(raw);

  if (!message?.type) {
    return;
  }

  if (message.type === "status") {
    const status = message.text ?? "Working...";

    if (/thinking/i.test(status)) {
      state = "thinking";
      await render("addCodexAi", "Thinking...", transcript, "Please wait");
      return;
    }

    if (/transcribing/i.test(status)) {
      state = "processing";
      await render("addCodexAi", "Transcribing...", "", "Please wait");
      return;
    }

    await render("addCodexAi", status, transcript, "");
    return;
  }

  if (message.type === "transcript") {
    transcript = message.text ?? "";
    await render("addCodexAi", "Heard", transcript, "Thinking next");
    return;
  }

  if (message.type === "answer") {
    await cleanup();
    answerPages = paginate(message.text ?? "");
    pageIndex = 0;
    await showAnswer();
    return;
  }

  if (message.type === "error") {
    await cleanup();
    await showError(message.message ?? message.text ?? "Server error.");
  }
}

function rawEventType(event: EvenHubEvent) {
  return (
    event.textEvent?.eventType ??
    event.listEvent?.eventType ??
    event.sysEvent?.eventType ??
    event.jsonData?.eventType ??
    event.jsonData?.Event_Type ??
    event.jsonData?.event_type
  );
}

function eventType(event: EvenHubEvent) {
  return OsEventTypeList.fromJson(rawEventType(event));
}

function isHoldLikeEvent(event: EvenHubEvent) {
  const raw = rawEventType(event);
  return typeof raw === "string" && /hold|long|press/i.test(raw);
}

function eventLabel(type: OsEventTypeList | undefined, source = "g2") {
  if (type === undefined) {
    return `${source}:event`;
  }

  return `${source}:${OsEventTypeList[type] ?? type}`;
}

function clearPendingTap() {
  if (pendingTapTimer !== null) {
    window.clearTimeout(pendingTapTimer);
    pendingTapTimer = null;
  }
}

function clearRecordingTimer() {
  if (recordingTimer !== null) {
    window.clearTimeout(recordingTimer);
    recordingTimer = null;
  }
}

async function toggleListening() {
  if (state === "idle" || state === "answer" || state === "error") {
    await startRecording();
    return;
  }

  if (state === "connecting" || state === "recording") {
    await stopRecording();
  }
}

function scheduleSingleTap() {
  clearPendingTap();
  pendingTapTimer = window.setTimeout(() => {
    pendingTapTimer = null;
    void toggleListening();
  }, SINGLE_TAP_DELAY_MS);
}

async function handleTapEvent(type: OsEventTypeList | undefined, source = "g2") {
  if (shuttingDown) {
    return;
  }

  lastEventLabel = eventLabel(type, source);

  if (type === OsEventTypeList.CLICK_EVENT) {
    scheduleSingleTap();
    return;
  }

  if (type === OsEventTypeList.FOREGROUND_ENTER_EVENT) {
    await render("addCodexAi", state === "recording" ? "Listening..." : "Tap or hold", state === "recording" ? "Speak now" : "Ready", state === "recording" ? "Auto stop in 8s" : "Auto stop: 8s");
    return;
  }

  if (type === OsEventTypeList.DOUBLE_CLICK_EVENT) {
    clearPendingTap();
    shuttingDown = true;
    await cleanup();
    await bridge?.shutDownPageContainer(1);
    return;
  }

  if (type === OsEventTypeList.SCROLL_TOP_EVENT && state === "answer") {
    clearPendingTap();
    pageIndex = Math.max(0, pageIndex - 1);
    await showAnswer();
    return;
  }

  if (type === OsEventTypeList.SCROLL_BOTTOM_EVENT && state === "answer") {
    clearPendingTap();
    pageIndex = Math.min(answerPages.length - 1, pageIndex + 1);
    await showAnswer();
    return;
  }

  if (
    type === OsEventTypeList.FOREGROUND_EXIT_EVENT ||
    type === OsEventTypeList.SYSTEM_EXIT_EVENT ||
    type === OsEventTypeList.ABNORMAL_EXIT_EVENT
  ) {
    clearPendingTap();
    shuttingDown = true;
    await cleanup();
  }
}

async function handleHubEvent(event: EvenHubEvent) {
  const audio = event.audioEvent;
  const rawType = rawEventType(event);

  if (isHoldLikeEvent(event)) {
    lastEventLabel = "g2:hold";
    clearPendingTap();
    await toggleListening();
    return;
  }

  if (rawType !== undefined) {
    await handleTapEvent(eventType(event));
  }

  if (audio && state === "recording" && ws?.readyState === WebSocket.OPEN) {
    ws.send(audio.audioPcm);
  }
}

function installDomFallbackControls() {
  document.addEventListener("click", () => {
    if (suppressNextDomClick) {
      suppressNextDomClick = false;
      return;
    }

    lastEventLabel = "dom:click";
    scheduleSingleTap();
  });

  document.addEventListener("pointerdown", () => {
    pointerHoldFired = false;

    if (pointerHoldTimer !== null) {
      window.clearTimeout(pointerHoldTimer);
    }

    pointerHoldTimer = window.setTimeout(() => {
      pointerHoldFired = true;
      suppressNextDomClick = true;
      lastEventLabel = "dom:hold";
      void toggleListening();
    }, 700);
  });

  document.addEventListener("pointerup", () => {
    if (pointerHoldTimer !== null) {
      window.clearTimeout(pointerHoldTimer);
      pointerHoldTimer = null;
    }

    if (pointerHoldFired) {
      pointerHoldFired = false;
      return;
    }
  });

  document.addEventListener("pointercancel", () => {
    if (pointerHoldTimer !== null) {
      window.clearTimeout(pointerHoldTimer);
      pointerHoldTimer = null;
    }

    pointerHoldFired = false;
  });
}

async function main() {
  setBrowserStatus("addCodexAi", "Waiting for Even bridge...");
  bridge = await waitForEvenAppBridge();

  const result = await bridge.createStartUpPageContainer(startupPage());

  if (result !== StartUpPageCreateResult.success) {
    setBrowserStatus("addCodexAi", `Startup page failed: ${result}`);
    return;
  }

  bridge.onEvenHubEvent((event) => {
    void handleHubEvent(event);
  });
  installDomFallbackControls();

  window.addEventListener("beforeunload", () => {
    void cleanup();
  });

  await showIdle();
}

main().catch((error: unknown) => {
  void (async () => {
    await cleanup();
    await showError(compactError(error));
  })();
});
