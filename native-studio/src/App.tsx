import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Bot, ChevronDown, ChevronLeft, Download, ExternalLink, FolderOpen, Image, MessageSquare, Monitor, Pencil, Plus, RefreshCw, Send, Settings2, Trash2, Video, WandSparkles, X } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import studioLogo from "../src-tauri/icons/icon.png";
import "./App.css";

type Json = Record<string, any>;
type Tool = "home" | "chat" | "agent" | "image" | "photo" | "video" | "orchestrator";
type ChatAction = { kind: "rename"; id: string; title: string } | { kind: "delete"; id: string; title: string };
type ProjectAction = { kind: "create" | "rename" | "delete"; id: string; name: string };
type PendingTransition = { kind: "close" } | { kind: "tool"; tool: Tool };
type PhotoScope = "auto" | "local" | "global";
type AgentPhase = "idle" | "analyzing" | "handoff" | "starting" | "working" | "approval" | "clarification" | "completed" | "failed" | "cancelled";
const api = (path: string, method = "GET", body?: Json) => invoke<Json>("studio_api", { path, method, body: body ?? null });
const metric = (value: unknown) => typeof value === "number" && Number.isFinite(value) ? value.toFixed(1) : "—";
const AGENT_PHASE_COPY: Record<Exclude<AgentPhase, "idle">, { title: string; detail: string }> = {
  analyzing: { title: "Analizando con Qwen4", detail: "Qwen4 está preparando el plan de la tarea." },
  handoff: { title: "Pasando al agente", detail: "El análisis terminó; se está iniciando el agente local." },
  starting: { title: "Iniciando el agente", detail: "Preparando el workspace y las herramientas locales." },
  working: { title: "Agente trabajando", detail: "La tarea está en curso. Aquí aparecerán sus respuestas y acciones." },
  approval: { title: "Revisión necesaria", detail: "El agente espera la decisión visible en esta conversación." },
  clarification: { title: "Falta una aclaración", detail: "Qwen4 necesita que respondas a la pregunta del análisis." },
  completed: { title: "Tarea completada", detail: "El turno del agente ha terminado." },
  failed: { title: "La tarea se ha detenido", detail: "Revisa el detalle del error y vuelve a intentarlo cuando el motor esté disponible." },
  cancelled: { title: "Tarea detenida", detail: "El agente canceló el turno solicitado." },
};

function App() {
  const [tool, setTool] = useState<Tool>("home");
  const [status, setStatus] = useState<Json | null>(null);
  const [workspaces, setWorkspaces] = useState<Json[]>([]);
  const [project, setProject] = useState(".");
  const [chats, setChats] = useState<Json[]>([]);
  const [chatAction, setChatAction] = useState<ChatAction | null>(null);
  const [projectAction, setProjectAction] = useState<ProjectAction | null>(null);
  const [chatId, setChatId] = useState("");
  const [messages, setMessages] = useState<Json[]>([]);
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [orchestratorManifest, setOrchestratorManifest] = useState<Json | null>(null);
  const [orchestratorConnections, setOrchestratorConnections] = useState<Json | null>(null);
  const [agent, setAgent] = useState<Json | null>(null);
  const [agentPhase, setAgentPhase] = useState<AgentPhase>("idle");
  const [planWithQwen, setPlanWithQwen] = useState(true);
  const [imagePrompt, setImagePrompt] = useState("");
  const [photoPrompt, setPhotoPrompt] = useState("");
  const [photoImageData, setPhotoImageData] = useState("");
  const [photoImageName, setPhotoImageName] = useState("");
  const [photoLora, setPhotoLora] = useState("none");
  const [photoScope, setPhotoScope] = useState<PhotoScope>("auto");
  const [photoAnalysis, setPhotoAnalysis] = useState<Json | null>(null);
  const [photoLayerVisible, setPhotoLayerVisible] = useState(true);
  const [photoLayerMask, setPhotoLayerMask] = useState("");
  const [photoBrush, setPhotoBrush] = useState(28);
  const [photoErase, setPhotoErase] = useState(false);
  const [photoMaskDrawn, setPhotoMaskDrawn] = useState(false);
  const photoBaseCanvasRef = useRef<HTMLCanvasElement>(null);
  const photoOverlayCanvasRef = useRef<HTMLCanvasElement>(null);
  const photoMaskCanvasRef = useRef<HTMLCanvasElement>(null);
  const photoDrawingRef = useRef(false);
  const [videoPrompt, setVideoPrompt] = useState("");
  const [videoImageData, setVideoImageData] = useState("");
  const [videoImageName, setVideoImageName] = useState("");
  const [videoDuration, setVideoDuration] = useState(5);
  const [videoAudioLanguage, setVideoAudioLanguage] = useState("es-ES");
  const [videoNarration, setVideoNarration] = useState("");
  const [negative, setNegative] = useState("");
  const [generated, setGenerated] = useState("");
  const [imageFilename, setImageFilename] = useState("");
  const [resolution, setResolution] = useState("1.0");
  const [orientation, setOrientation] = useState("square");
  const [imageLora, setImageLora] = useState("moss-photo");
  const [imageProgress, setImageProgress] = useState<{ label: string; percent: number | null; phase?: number; total?: number } | null>(null);
  const [imageZoom, setImageZoom] = useState(1);
  const [imagePan, setImagePan] = useState({ x: 0, y: 0 });
  const [imageOrigin, setImageOrigin] = useState("50% 50%");
  const previewImageRef = useRef<HTMLImageElement>(null);
  const previewDragRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const [pendingTransition, setPendingTransition] = useState<PendingTransition | null>(null);
  const [transitionBusy, setTransitionBusy] = useState(false);
  const allowCloseRef = useRef(false);
  const transitionTokenRef = useRef(0);

  async function refresh() {
    try {
      const [s, w] = await Promise.all([api("/api/status"), api("/api/workspaces")]);
      const rows = Array.isArray(w) ? w : [];
      setStatus(s); setWorkspaces(rows);
      if (rows.length && !rows.some((item: Json) => item.id === project)) setProject(rows[0].id);
    } catch (e) { setNotice(String(e)); }
  }
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => { void api("/api/status").then(setStatus).catch(() => undefined); }, 5000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => {
    if (tool !== "orchestrator") return;
    const poll = () => { void api("/api/orchestrator/connections").then(setOrchestratorConnections).catch(() => undefined); };
    poll();
    const timer = window.setInterval(poll, 3000);
    return () => window.clearInterval(timer);
  }, [tool]);
  useEffect(() => {
    let unlisten: (() => void) | undefined;
    let disposed = false;
    void getCurrentWindow().onCloseRequested((event) => {
      if (allowCloseRef.current) return;
      event.preventDefault();
      void beginTransition({ kind: "close" });
    }).then((stop) => { if (disposed) stop(); else unlisten = stop; });
    return () => { disposed = true; unlisten?.(); };
  }, []);

  async function completeTransition(request: PendingTransition, force: boolean) {
    const target = request.kind === "close" ? "home" : request.tool === "home" || request.tool === "video" ? "home" : request.tool === "image" || request.tool === "photo" ? "image" : "chat";
    if (request.kind === "close") await api("/api/editor/close", "POST", {});
    if (force) await api("/api/runtime/force-close", "POST", {});
    await api("/api/runtime/mode", "POST", { mode: target });
    if (request.kind === "close") {
      allowCloseRef.current = true;
      await invoke("close_studio_window");
      return;
    }
    setPendingTransition(null);
    setTool(request.tool);
    if (request.tool === "chat" || request.tool === "agent") await loadChats();
    setNotice(request.tool === "image" ? "MOSS está listo. Escribe un prompt nuevo para generar una imagen." : request.tool === "photo" ? "Editor listo. Se usará Qwen Image 2.1 local al editar." : request.tool === "video" ? "FramePack instalado; la generación desde Studio todavía no está conectada." : "Motores anteriores cerrados; herramienta local preparada.");
    await refresh();
  }
  async function beginTransition(request: PendingTransition) {
    try {
      const queue = await api("/api/image/queue");
      if (queue.active) { setPendingTransition(request); return; }
    } catch { /* The regular mode change below reports whether Studio can release its engines. */ }
    try { await completeTransition(request, false); }
    catch (error) { setNotice(String(error)); }
  }
  async function waitForTransition() {
    if (!pendingTransition || transitionBusy) return;
    const request = pendingTransition;
    const token = ++transitionTokenRef.current;
    setTransitionBusy(true);
    setNotice("");
    try {
      while (token === transitionTokenRef.current) {
        try { await completeTransition(request, false); return; }
        catch (error) {
          if (!String(error).includes("HTTP 409")) throw error;
          await new Promise((resolve) => window.setTimeout(resolve, 2000));
        }
      }
    } catch (error) { setNotice(String(error)); }
    finally { if (token === transitionTokenRef.current) setTransitionBusy(false); }
  }
  async function forceTransition() {
    if (!pendingTransition || transitionBusy) return;
    const request = pendingTransition;
    transitionTokenRef.current++;
    setTransitionBusy(true);
    setNotice("");
    try { await completeTransition(request, true); }
    catch (error) { setNotice(String(error)); }
    finally { setTransitionBusy(false); }
  }
  function cancelTransition() {
    transitionTokenRef.current++;
    setTransitionBusy(false);
    setPendingTransition(null);
  }

  function handlePreviewWheel(event: React.WheelEvent<HTMLDivElement>) {
    if (!generated) return;
    event.preventDefault();
    const image = previewImageRef.current;
    if (image) {
      const rect = image.getBoundingClientRect();
      const x = Math.max(0, Math.min(100, (event.clientX - rect.left) * 100 / rect.width));
      const y = Math.max(0, Math.min(100, (event.clientY - rect.top) * 100 / rect.height));
      setImageOrigin(`${x}% ${y}%`);
    }
    setImageZoom((scale) => Math.max(1, Math.min(4, scale * (event.deltaY < 0 ? 1.15 : 1 / 1.15))));
  }
  function startPreviewPan(event: React.MouseEvent<HTMLDivElement>) {
    if (imageZoom <= 1) return;
    previewDragRef.current = { x: event.clientX, y: event.clientY, panX: imagePan.x, panY: imagePan.y };
  }
  function movePreviewPan(event: React.MouseEvent<HTMLDivElement>) {
    const drag = previewDragRef.current;
    if (drag) setImagePan({ x: drag.panX + event.clientX - drag.x, y: drag.panY + event.clientY - drag.y });
  }
  function endPreviewPan() { previewDragRef.current = null; }

  const photoResolvedScope = photoScope === "auto"
    ? (photoAnalysis?.scope === "global" || photoAnalysis?.scope === "local" ? photoAnalysis.scope : /(?:\b(?:colorea|colorear|coloriza|colorizar|restaura|restaurar|reconstruye|reconstruir)\b.{0,45}\b(?:foto|imagen|fotografía)\b|\b(?:toda|entera|completa)\b.{0,16}\b(?:foto|imagen|fotografía)\b|\b(?:blanco y negro|b\/n)\b.{0,30}\b(?:a color|colorear|colorea)\b)/i.test(photoPrompt) ? "global" : "local")
    : photoScope;

  useEffect(() => {
    const base = photoBaseCanvasRef.current;
    const overlay = photoOverlayCanvasRef.current;
    const mask = photoMaskCanvasRef.current;
    if (!photoImageData || !base || !overlay || !mask) return;
    const image = new window.Image();
    image.onload = () => {
      const downscale = Math.min(1, 8192 / image.naturalWidth, 8192 / image.naturalHeight, Math.sqrt(16_000_000 / (image.naturalWidth * image.naturalHeight)));
      const width = Math.max(1, Math.round(image.naturalWidth * downscale));
      const height = Math.max(1, Math.round(image.naturalHeight * downscale));
      for (const canvas of [base, overlay, mask]) { canvas.width = width; canvas.height = height; }
      const baseContext = base.getContext("2d");
      const overlayContext = overlay.getContext("2d");
      const maskContext = mask.getContext("2d");
      if (!baseContext || !overlayContext || !maskContext) return;
      baseContext.drawImage(image, 0, 0);
      overlayContext.clearRect(0, 0, overlay.width, overlay.height);
      maskContext.fillStyle = "#000";
      maskContext.fillRect(0, 0, mask.width, mask.height);
      setPhotoMaskDrawn(false);
    };
    image.src = photoImageData;
  }, [photoImageData]);

  function drawPhotoMask(event: React.PointerEvent<HTMLCanvasElement>) {
    if (!photoDrawingRef.current) return;
    const overlay = photoOverlayCanvasRef.current;
    const mask = photoMaskCanvasRef.current;
    if (!overlay || !mask) return;
    const rect = overlay.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const x = (event.clientX - rect.left) * overlay.width / rect.width;
    const y = (event.clientY - rect.top) * overlay.height / rect.height;
    const radius = Math.max(2, photoBrush * overlay.width / rect.width / 2);
    const drawStroke = (canvas: HTMLCanvasElement, color: string, operation: GlobalCompositeOperation) => {
      const context = canvas.getContext("2d");
      if (!context) return;
      context.save();
      context.globalCompositeOperation = operation;
      context.fillStyle = color;
      context.strokeStyle = color;
      context.lineWidth = radius * 2;
      context.lineCap = "round";
      context.lineJoin = "round";
      const previous = (canvas as any).__lastPhotoPoint as { x: number; y: number } | undefined;
      if (previous) { context.beginPath(); context.moveTo(previous.x, previous.y); context.lineTo(x, y); context.stroke(); }
      else { context.beginPath(); context.arc(x, y, radius, 0, Math.PI * 2); context.fill(); }
      (canvas as any).__lastPhotoPoint = { x, y };
      context.restore();
    };
    drawStroke(overlay, "rgba(167, 112, 255, 0.48)", photoErase ? "destination-out" : "source-over");
    drawStroke(mask, photoErase ? "#000" : "#fff", "source-over");
    if (!photoErase) setPhotoMaskDrawn(true);
  }

  function clearPhotoMask() {
    const overlay = photoOverlayCanvasRef.current;
    const mask = photoMaskCanvasRef.current;
    if (!overlay || !mask) return;
    overlay.getContext("2d")?.clearRect(0, 0, overlay.width, overlay.height);
    const context = mask.getContext("2d");
    if (context) { context.fillStyle = "#000"; context.fillRect(0, 0, mask.width, mask.height); }
    setPhotoMaskDrawn(false);
  }
  function makePhotoLayerMask(canvas: HTMLCanvasElement | null) {
    if (!canvas || !canvas.width || !canvas.height) return "";
    const feather = document.createElement("canvas");
    feather.width = canvas.width; feather.height = canvas.height;
    const featherContext = feather.getContext("2d");
    if (!featherContext) return "";
    featherContext.filter = `blur(${Math.max(12, Math.round(Math.min(canvas.width, canvas.height) * 0.035))}px)`;
    featherContext.drawImage(canvas, 0, 0);
    featherContext.filter = "none";
    const pixels = featherContext.getImageData(0, 0, feather.width, feather.height);
    for (let i = 0; i < pixels.data.length; i += 4) {
      const alpha = pixels.data[i];
      pixels.data[i] = 255; pixels.data[i + 1] = 255; pixels.data[i + 2] = 255;
      pixels.data[i + 3] = alpha;
    }
    featherContext.putImageData(pixels, 0, 0);
    return feather.toDataURL("image/png");
  }
  function finishPhotoMaskDraw() {
    photoDrawingRef.current = false;
    delete (photoOverlayCanvasRef.current as any)?.__lastPhotoPoint;
    delete (photoMaskCanvasRef.current as any)?.__lastPhotoPoint;
    const mask = photoMaskCanvasRef.current;
    if (!mask) return;
    const context = mask.getContext("2d");
    if (!context || !mask.width || !mask.height) return;
    const sample = context.getImageData(0, 0, mask.width, mask.height).data;
    let hasMarkedPixels = false;
    for (let i = 0; i < sample.length; i += 4 * 4) if (sample[i] > 127) { hasMarkedPixels = true; break; }
    setPhotoMaskDrawn(hasMarkedPixels);
  }
  async function analyzePhotoEdit() {
    if (!photoImageData || !photoPrompt.trim() || busy) return;
    const comma = photoImageData.indexOf(",");
    if (comma < 0) { setNotice("No se pudo leer la foto seleccionada."); return; }
    setBusy(true); setNotice("Qwen4 local está analizando la petición y proponiendo una zona; los motores se cargarán por turnos…");
    setPhotoAnalysis(null); clearPhotoMask();
    try {
      const contentType = photoImageData.slice(5, photoImageData.indexOf(";"));
      const proposed = await api("/api/image/analyze-edit", "POST", { prompt: (typeof photoAnalysis?.edit_prompt === "string" && photoAnalysis.edit_prompt.trim()) ? photoAnalysis.edit_prompt : photoPrompt, image_base64: photoImageData.slice(comma + 1), content_type: contentType });
      setPhotoAnalysis(proposed);
      setPhotoScope("auto");
      const mask = photoMaskCanvasRef.current;
      const overlay = photoOverlayCanvasRef.current;
      const polygon = Array.isArray(proposed.polygon) ? proposed.polygon : [];
      if (proposed.scope === "local" && polygon.length >= 3 && mask && overlay) {
        const paintPolygon = (canvas: HTMLCanvasElement, color: string) => {
          const context = canvas.getContext("2d");
          if (!context) return;
          if (canvas === mask) { context.fillStyle = "#000"; context.fillRect(0, 0, canvas.width, canvas.height); }
          else context.clearRect(0, 0, canvas.width, canvas.height);
          context.beginPath();
          polygon.forEach((point: number[], index: number) => index ? context.lineTo(point[0] * canvas.width, point[1] * canvas.height) : context.moveTo(point[0] * canvas.width, point[1] * canvas.height));
          context.closePath(); context.fillStyle = color; context.fill();
        };
        paintPolygon(mask, "#fff"); paintPolygon(overlay, "rgba(167, 112, 255, 0.48)");
        setPhotoMaskDrawn(true);
      }
      await refresh();
      setNotice(proposed.scope === "global" ? "Qwen4 propone una transformación global. Revisa el alcance antes de editar." : `Qwen4 propone editar «${proposed.target || "la zona marcada"}». Revisa y corrige la máscara antes de editar.`);
    } catch (error) { setNotice(String(error)); }
    finally { setBusy(false); }
  }

  async function openTool(next: Tool) {
    const previousTool = tool;
    if ((previousTool === "image" || previousTool === "photo") && next !== previousTool) {
      try {
        const queue = await api("/api/image/queue");
        if (queue.active) { setPendingTransition({ kind: "tool", tool: next }); return; }
      } catch { /* The mode transition below will report a local runtime error if needed. */ }
    }
    setNotice("");
    setTool(next);
    if (next === "orchestrator") {
      try { setOrchestratorManifest(await api("/api/orchestrator")); const connections = await api("/api/orchestrator/connections"); await copyOrchestratorInstructions(); setNotice(connections.connected ? "Codex/IA conectada: manifiesto registrado." : "Manifiesto cargado e instrucciones para Codex copiadas."); }
      catch (e) { setNotice(String(e)); }
      return;
    }
    if (next === "image") {
      setImagePrompt(""); setNegative(""); setGenerated(""); setImageFilename("");
      setImageProgress(null);
      setNotice("Abriendo el generador local; la pantalla ya está lista mientras MOSS se prepara…");
    } else if (next === "photo") {
      setPhotoPrompt(""); setPhotoImageData(""); setPhotoImageName(""); setGenerated(""); setImageFilename(""); setImageProgress(null);
      setPhotoScope("auto"); setPhotoAnalysis(null); setPhotoMaskDrawn(false); setPhotoLayerVisible(false); setPhotoLayerMask("");
      setNotice("Abriendo el editor local con Qwen Image 2.1…");
    } else if (next === "video") {
      setVideoPrompt(""); setVideoImageData(""); setVideoImageName(""); setImageProgress(null);
      setNotice("FramePack y Piper están instalados en local; la integración de generación en Studio está pendiente.");
    } else if (next === "chat") {
      setChats([]); setChatId(""); setMessages([]);
      setNotice("Conectando con el motor local…");
    }
    setBusy(true);
    try {
      if (next === "home") {
        const r = await api("/api/runtime/mode", "POST", { mode: "home" });
        setNotice(r.memory_released ? "Motores detenidos; memoria liberada." : "Se ha solicitado cerrar los motores locales.");
      } else {
        const mode = next === "image" || next === "photo" ? "image" : next === "video" ? "home" : "chat";
        await api("/api/runtime/mode", "POST", { mode });
        if (next === "chat" || next === "agent") await loadChats();
        if (next === "image") setNotice("MOSS está listo. Escribe un prompt nuevo para generar una imagen.");
        if (next === "photo") setNotice("Editor listo. Se usará Qwen Image 2.1 local al editar.");
        if (next === "video") setNotice("FramePack y Piper están instalados en local; la integración de generación aún está pendiente.");
      }
      await refresh();
    } catch (e) {
      if ((previousTool === "image" || previousTool === "photo") && next !== previousTool && String(e).includes("HTTP 409")) {
        setTool(previousTool); setPendingTransition({ kind: "tool", tool: next });
      } else setNotice(String(e));
    }
    finally { setBusy(false); }
  }  async function loadChats() {
    const rows = await api(`/api/chats?project=${encodeURIComponent(project)}`);
    setChats(Array.isArray(rows) ? rows : []);
    if (Array.isArray(rows) && rows.length) await selectChat(rows[0].id);
    else { setChatId(""); setMessages([]); }
  }
  async function copyOrchestratorInstructions() {
    const text = `Conecta UG.IA Studio mediante el orquestador local.\n\nURL de descubrimiento: http://127.0.0.1:8765/api/orchestrator\n\nElige el proyecto con el parámetro ?project=<id> (por ejemplo ?project=zoccer). Consulta primero el manifiesto y después usa sus endpoints. Para ejecutar tareas: POST /api/studio-chat/start. Para consultar el progreso: POST /api/codex-agent/status. Respeta las autorizaciones: dentro del workspace seleccionado está permitido; fuera del workspace o para acciones de administrador/Defender pide confirmación humana. Revisa siempre output, events, errors, approvals, file changes y mcpToolCall; no supongas que una tarea terminó sin verificar esos datos. MCP OpenSky: D:/ugia_studio/integrations/opensky/opensky_mcp_server.py (stdio).`;
    try { await navigator.clipboard.writeText(text); setNotice("Instrucciones para Codex copiadas al portapapeles."); }
    catch (e) { setNotice(`No se pudo copiar: ${String(e)}`); }
  }
  async function selectChat(id: string) {
    setChatId(id);
    const history = await api(`/api/chats/${encodeURIComponent(id)}?project=${encodeURIComponent(project)}`);
    setMessages(Array.isArray(history) ? history : []);
  }
  async function newChat() {
    setBusy(true);
    try {
      const created = await api("/api/chats", "POST", { title: "Nuevo chat", project });
      setChats((old) => [created, ...old]); setChatId(created.id); setMessages([]);
    } catch (e) { setNotice(String(e)); }
    finally { setBusy(false); }
  }
  function requestRename(chat: Json) {
    setChatAction({ kind: "rename", id: chat.id, title: chat.title || "Nuevo chat" });
  }
  function requestDelete(chat: Json) {
    setChatAction({ kind: "delete", id: chat.id, title: chat.title || "Nuevo chat" });
  }
  async function applyChatAction() {
    const action = chatAction;
    if (!action || busy) return;
    if (action.kind === "rename" && !action.title.trim()) { setNotice("Escribe un nombre para la conversación."); return; }
    setBusy(true); setNotice("");
    try {
      if (action.kind === "rename") {
        const result = await api("/api/rename-chat", "POST", { chat: action.id, title: action.title.trim(), project });
        setChats((rows) => rows.map((row) => row.id === action.id ? { ...row, title: result.title } : row));
        setNotice("Conversación renombrada.");
      } else {
        await api("/api/delete-chat", "POST", { chat: action.id, project });
        const remaining = chats.filter((row) => row.id !== action.id);
        setChats(remaining);
        if (chatId === action.id) {
          if (remaining.length) await selectChat(remaining[0].id);
          else { setChatId(""); setMessages([]); }
        }
        setNotice("Conversación eliminada.");
      }
      setChatAction(null);
    } catch (e) { setNotice(String(e)); }
    finally { setBusy(false); }
  }  async function sendMessage() {
    const text = prompt.trim(); if (!text || busy) return;
    setBusy(true); setNotice("");
    try {
      let id = chatId;
      if (!id) { const created = await api("/api/chats", "POST", { title: text.slice(0, 60), project }); id = created.id; setChatId(id); }
      setMessages((old) => [...old, { role: "user", content: text }]); setPrompt("");
      const result = await api("/api/message", "POST", { chat: id, prompt: text, mode: "Chat", project });
      setMessages((old) => [...old, { role: "assistant", content: result.answer }]); await loadChats();
    } catch (e) { setNotice(String(e)); }
    finally { setBusy(false); }
  }
  function requestProjectAction(kind: ProjectAction["kind"]) {
    const selected = workspaces.find((row) => row.id === project);
    const managed = Boolean(selected && selected.id !== "." && !String(selected.id).startsWith("ws-"));
    if (kind !== "create" && !managed) return;
    setProjectAction({ kind, id: kind === "create" ? "" : project, name: kind === "create" ? "" : String(selected?.label || selected?.name || project) });
  }
  async function applyProjectAction() {
    const action = projectAction;
    if (!action || busy) return;
    if (action.kind !== "delete" && !action.name.trim()) { setNotice("Escribe un nombre para el proyecto."); return; }
    setBusy(true); setNotice("");
    try {
      let selectedProject = project;
      if (action.kind === "create") {
        const result = await api("/api/agent/create-project", "POST", { name: action.name.trim() });
        selectedProject = result.project; setProject(selectedProject); setNotice("Proyecto creado.");
      } else if (action.kind === "rename") {
        const result = await api("/api/agent/rename-project", "POST", { project: action.id, name: action.name.trim() });
        selectedProject = result.project; setProject(selectedProject); setNotice("Proyecto renombrado. Sus conversaciones se han conservado.");
      } else {
        await api("/api/agent/delete-project", "POST", { project: action.id, consent: true });
        selectedProject = "."; setProject(selectedProject); setChatId(""); setMessages([]); setChats([]);
        setNotice("Proyecto y conversaciones eliminados.");
      }
      setProjectAction(null); await refresh();
      const rows = await api(`/api/chats?project=${encodeURIComponent(selectedProject)}`);
      setChats(Array.isArray(rows) ? rows : []);
      if (Array.isArray(rows) && rows.length) await selectChat(rows[0].id);
    } catch (e) { setNotice(String(e)); }
    finally { setBusy(false); }
  }
  async function continueAgentRun(run: Json, conversationId: string) {
    let current = run;
    setAgent(current);
    setAgentPhase(current.state === "starting" ? "starting" : current.state === "running" || current.state === "cancelling" ? "working" : current.state === "approval" ? "approval" : "idle");
    while (["starting", "running", "cancelling"].includes(current.state)) {
      await new Promise((resolve) => setTimeout(resolve, 750));
      current = await api("/api/codex-agent/status", "POST", { id: current.id });
      setAgent(current);
      setAgentPhase(current.state === "starting" ? "starting" : current.state === "running" || current.state === "cancelling" ? "working" : current.state === "approval" ? "approval" : current.state === "finished" ? "completed" : current.state === "failed" ? "failed" : current.state === "cancelled" ? "cancelled" : "idle");
    }
    setAgentPhase(current.state === "approval" ? "approval" : current.state === "finished" ? "completed" : current.state === "failed" ? "failed" : current.state === "cancelled" ? "cancelled" : "idle");
    if (["finished", "failed", "cancelled"].includes(current.state)) {
      while (current.finalizing) {
        await new Promise((resolve) => setTimeout(resolve, 350));
        current = await api("/api/codex-agent/status", "POST", { id: current.id });
        setAgent(current);
      }
      const history = await api(`/api/chats/${encodeURIComponent(conversationId)}?project=${encodeURIComponent(project)}`);
      setMessages(Array.isArray(history) ? history : []);
      const rows = await api(`/api/chats?project=${encodeURIComponent(project)}`);
      setChats(Array.isArray(rows) ? rows : []);
      setNotice(current.state === "finished" ? "Turno del agente completado." : current.state === "cancelled" ? "Turno detenido." : "El agente terminó con un error. Revisa el detalle de actividad.");
    } else if (current.state === "approval") {
      setAgentPhase("approval");
      setNotice("El agente necesita que revises una acción antes de continuar.");
    }
    return current;
  }
  async function startAgent() {
    const text = prompt.trim(); if (!text || busy) return;
    setBusy(true); setNotice("");
    setAgentPhase(planWithQwen ? "analyzing" : "starting");
    try {
      let id = chatId;
      if (!id) {
        const created = await api("/api/chats", "POST", { title: text.slice(0, 60), project });
        id = created.id; setChatId(id); setChats((rows) => [created, ...rows]);
      }
      setMessages((rows) => [...rows, { role: "user", content: text }]);
      setPrompt(""); setAgent(null); setAgentPhase(planWithQwen ? "analyzing" : "starting"); setNotice(planWithQwen ? "Qwen4 está analizando tu petición antes de entregársela al agente local…" : "Conectando el agente local con Qwen4…");
      const run = await api("/api/studio-chat/start", "POST", { project, chat: id, objective: text, plan_first: planWithQwen }); if (run.state === "clarification") { const history = await api(`/api/chats/${encodeURIComponent(id)}?project=${encodeURIComponent(project)}`); setMessages(Array.isArray(history) ? history : []); setAgent(null); setAgentPhase("clarification"); setNotice("Qwen4 ha detectado que falta un dato imprescindible. Responde en el chat para continuar."); await loadChats(); return; } if (run.planning_message) { setMessages((rows) => [...rows, { role: "assistant", content: run.planning_message }]); setAgentPhase("handoff"); setNotice("Análisis de Qwen4 terminado. Pasando la tarea al agente local…"); await new Promise((resolve) => setTimeout(resolve, 900)); }
      await continueAgentRun(run, id);
    } catch (e) { setAgentPhase("failed"); setNotice(String(e)); }
    finally { setBusy(false); }
  }
  async function decide(allow: boolean) {
    if (!agent?.id || !agent.approval || busy) return;
    setBusy(true); setNotice("");
    try {
      const updated = await api("/api/codex-agent/approve", "POST", { id: agent.id, token: agent.approval.token, allow });
      setAgent(updated);
      await continueAgentRun(updated, chatId);
    } catch (e) { setNotice(String(e)); }
    finally { setBusy(false); }
  }
  async function cancelAgent() {
    if (!agent?.id || busy) return;
    setBusy(true);
    try {
      const stopped = await api("/api/codex-agent/cancel", "POST", { id: agent.id });
      await continueAgentRun(stopped, chatId);
    } catch (e) { setNotice(String(e)); }
    finally { setBusy(false); }
  }  function showImage(filename: string) {
    setImageZoom(1); setImagePan({ x: 0, y: 0 }); setImageOrigin("50% 50%");
    setImageFilename(filename);
    setGenerated(`http://127.0.0.1:8765/api/image/files/${encodeURIComponent(filename)}`);
  }
  async function openWorkspace() {
    const selected = workspaces.find((w) => w.id === project);
    if (!selected) { setNotice("No se encontró el workspace seleccionado."); return; }
    try { await invoke("open_workspace_folder", { project, label: selected.label }); }
    catch (e) { setNotice(String(e)); }
  }
  async function runImageWorkflow(endpoint: string, request: Json, engineLabel: string, resultLabel: string) {
    setBusy(true); setNotice(engineLabel);
    setImageProgress({ label: "Conectando con el motor local…", percent: null });
    const clientId = crypto.randomUUID();
    let activePromptId = "";
    let socket: WebSocket | null = null;
    let progressPlan: Array<{ id: string; title: string; class_type: string }> = [];
    const completedNodes = new Set<string>();
    const earlyEvents: Array<{ type: string; data: Json }> = [];
    let currentNode = "";
    let nodeFraction = 0;
    let planReady = false;
    const updateNodeProgress = () => {
      if (!progressPlan.length) return;
      const currentIndex = progressPlan.findIndex((node) => node.id === currentNode);
      const fraction = currentIndex >= 0 ? nodeFraction : 0;
      const measured = Math.max(0, Math.min(100, Math.floor((completedNodes.size + fraction) * 100 / progressPlan.length)));
      const current = currentIndex >= 0 ? progressPlan[currentIndex] : null;
      const next = progressPlan.find((node) => !completedNodes.has(node.id));
      const displayed = current || next;
      const phase = displayed ? Math.max(1, progressPlan.findIndex((node) => node.id === displayed.id) + 1) : progressPlan.length;
      const label = displayed ? `Fase ${phase}/${progressPlan.length} · ${displayed.title}${current && nodeFraction > 0 ? ` · ${Math.floor(nodeFraction * 100)}%` : ""}` : "Imagen lista";
      setImageProgress((previous) => ({ label, phase, total: progressPlan.length,
        percent: previous?.percent == null ? measured : Math.max(previous.percent, measured) }));
    };
    const handleComfyEvent = (type: string, data: Json) => {
      if (type === "execution_start") {
        completedNodes.clear(); currentNode = ""; nodeFraction = 0;
        if (progressPlan.length) updateNodeProgress();
        else setImageProgress({ label: "Ejecución iniciada; leyendo el flujo local…", percent: null });
      } else if (type === "execution_cached" && Array.isArray(data.nodes)) {
        for (const id of data.nodes) if (typeof id === "string") completedNodes.add(id);
        updateNodeProgress();
      } else if (type === "executing") {
        currentNode = typeof data.node === "string" ? data.node : "";
        nodeFraction = 0;
        updateNodeProgress();
      } else if (type === "progress" && Number(data.max) > 0) {
        const nodeId = typeof data.node === "string" ? data.node : currentNode;
        if (nodeId) currentNode = nodeId;
        nodeFraction = Math.max(0, Math.min(1, Number(data.value) / Number(data.max)));
        updateNodeProgress();
      } else if (type === "executed" && typeof data.node === "string") {
        completedNodes.add(data.node);
        if (currentNode === data.node) { currentNode = ""; nodeFraction = 0; }
        updateNodeProgress();
      } else if (type === "execution_success") {
        for (const node of progressPlan) completedNodes.add(node.id);
        setImageProgress({ label: "Imagen lista", percent: 100, phase: progressPlan.length || undefined, total: progressPlan.length || undefined });
      } else if (type === "execution_error") {
        setImageProgress({ label: "El motor ha informado de un error.", percent: null });
      }
    };
    try {
      try {
        socket = new WebSocket(`ws://127.0.0.1:8188/ws?clientId=${encodeURIComponent(clientId)}`);
        socket.onmessage = (event) => {
          try {
            const message = JSON.parse(String(event.data));
            const data = message?.data ?? {};
            if (activePromptId && data.prompt_id && data.prompt_id !== activePromptId) return;
            if (!planReady) earlyEvents.push({ type: String(message.type || ""), data });
            else handleComfyEvent(String(message.type || ""), data);
          } catch { /* Ignore non-JSON WebSocket frames. */ }
        };
        await new Promise<void>((resolve) => {
          const timer = window.setTimeout(resolve, 2500);
          socket!.addEventListener("open", () => { window.clearTimeout(timer); resolve(); }, { once: true });
          socket!.addEventListener("error", () => { window.clearTimeout(timer); resolve(); }, { once: true });
        });
        if (socket.readyState !== WebSocket.OPEN) { socket.close(); socket = null; }
      } catch { socket = null; }
      const result = await api(endpoint, "POST", { ...request, client_id: clientId });
      activePromptId = result.prompt_id;
      progressPlan = Array.isArray(result.progress_plan) ? result.progress_plan : [];
      planReady = true;
      for (const event of earlyEvents.splice(0)) {
        if (!event.data.prompt_id || event.data.prompt_id === activePromptId) handleComfyEvent(event.type, event.data);
      }
      if (progressPlan.length && imageProgress?.percent == null) updateNodeProgress();
      setImageProgress((current) => current?.percent !== null && current?.percent !== undefined ? current : { label: "Generación en cola local…", percent: null });
      for (let attempt = 0; attempt < 1200; attempt++) {
        const job = await api(`/api/image/jobs/${encodeURIComponent(result.prompt_id)}`);
        if (job.state === "complete" && job.filename) { showImage(job.filename); if (endpoint === "/api/image/edit") setPhotoLayerVisible(true); setImageProgress({ label: `${resultLabel} lista`, percent: 100 }); setNotice(`${resultLabel} · ${job.width} × ${job.height} px.`); return; }
        if (job.state === "error") throw new Error(job.reason || "El motor de imagen informó un error.");
        setNotice(job.state === "queued" ? "Tarea en cola local…" : engineLabel);
        setImageProgress((current) => current?.percent !== null && current?.percent !== undefined ? current : { label: job.state === "queued" ? "Tarea en cola local…" : engineLabel, percent: null });
        await new Promise((resolve) => setTimeout(resolve, 1500));
      }
      throw new Error("La generación sigue en curso. Puedes volver a consultar el resultado más tarde.");
    }
    catch (e) { setNotice(String(e)); setImageProgress({ label: String(e), percent: null }); }
    finally { socket?.close(); setBusy(false); }
  }
  async function generateImage() {
    if (!imagePrompt.trim() || busy) return;
    await runImageWorkflow("/api/image/generate", { prompt: imagePrompt, negative_prompt: negative, orientation, megapixels: resolution, lora: imageLora }, "MOSS está generando la imagen…", "Imagen generada");
  }
  async function editPhoto() {
    if (!photoPrompt.trim() || !photoImageData || busy) return;
    const maskCanvas = photoMaskCanvasRef.current;
    if (photoResolvedScope === "local" && (!maskCanvas || !photoMaskDrawn)) {
      setNotice("La petición parece localizada. Pinta en la foto la zona que puede cambiar; el resto se conservará del original.");
      return;
    }
    const comma = photoImageData.indexOf(",");
    if (comma < 0) { setNotice("No se pudo leer la foto seleccionada."); return; }
    const contentType = photoImageData.slice(5, photoImageData.indexOf(";"));
    const maskData = photoResolvedScope === "local" && maskCanvas ? maskCanvas.toDataURL("image/png").split(",")[1] : undefined;
    setPhotoLayerMask(photoResolvedScope === "local" ? makePhotoLayerMask(maskCanvas) : "");
    const plannedPrompt = typeof photoAnalysis?.edit_prompt === "string" ? photoAnalysis.edit_prompt.trim() : "";
    const insertionGuidance = photoAnalysis?.operation === "insert"
      ? "For an insertion, place the complete requested object near the center of the editable region, with visible margin on every side. Keep its full silhouette, paws, and shadow inside the editable region; do not clip it at the mask boundary. Match the requested scale relative to nearby subjects."
      : "";
    const editInstruction = [
      `Petición exacta del usuario: ${photoPrompt.trim()}`,
      plannedPrompt ? `Plan visual de Qwen4: ${plannedPrompt}` : "",
      insertionGuidance,
      photoResolvedScope === "local" ? "Realiza claramente el cambio solicitado dentro de la máscara. Mantén intactos los píxeles fuera de la máscara. No omitas ni sustituyas el objeto solicitado." : "Realiza claramente el cambio solicitado en la foto completa. No omitas ni sustituyas el objeto solicitado."
    ].filter(Boolean).join("\n\n");
    await runImageWorkflow("/api/image/edit", { prompt: editInstruction, image_base64: photoImageData.slice(comma + 1), content_type: contentType, lora: photoLora, scope: photoResolvedScope, mask_base64: maskData }, photoResolvedScope === "local" ? "Qwen Image 2.1 está editando solo la zona marcada…" : "Qwen Image 2.1 está transformando la foto completa…", "Foto editada");
  }
  async function loadPhotoFile(file: File | undefined, target: "photo" | "video") {
    if (!file) return;
    if (file.size > 12 * 1024 * 1024) { setNotice("La imagen debe ocupar como máximo 12 MiB."); return; }
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) { setNotice("Formato admitido: PNG, JPEG o WebP."); return; }
    const reader = new FileReader();
    const data = await new Promise<string>((resolve, reject) => {
      reader.onload = () => typeof reader.result === "string" ? resolve(reader.result) : reject(new Error("No se pudo leer la imagen."));
      reader.onerror = () => reject(new Error("No se pudo leer la imagen."));
      reader.readAsDataURL(file);
    });
    if (target === "photo") { setPhotoImageData(data); setPhotoImageName(file.name); setPhotoScope("auto"); setPhotoAnalysis(null); setPhotoMaskDrawn(false); setPhotoLayerVisible(false); setPhotoLayerMask(""); setGenerated(""); setImageFilename(""); }
    else { setVideoImageData(data); setVideoImageName(file.name); }
    setNotice("");
  }
  function generateVideo() {
    setNotice("FramePack y Piper están instalados en D:, pero Studio todavía no conecta la generación del vídeo. No se inició ninguna inferencia.");
  }
  async function saveImage() {
    if (!imageFilename) return;
    try {
      const saved = await invoke<boolean>("save_generated_image", { filename: imageFilename });
      setNotice(saved ? "Imagen guardada." : "Guardado cancelado.");
    } catch (e) { setNotice(String(e)); }
  }

  const cards = [
    { id: "chat" as const, icon: MessageSquare, title: "Chat con Qwen4", desc: "Conversación local y tu historial de chats.", tag: status?.llm ? "Modelo listo" : "Motor detenido" },
    { id: "agent" as const, icon: Bot, title: "Agente con Qwen4", desc: "Trabaja en un workspace y crea archivos con revisión.", tag: "Agent Engine local" },
    { id: "orchestrator" as const, icon: Settings2, title: "Orquestador", desc: "Descubre la API, CLI, MCP y estado en vivo para Codex u otra IA.", tag: "API local · descubrimiento" },
    { id: "image" as const, icon: WandSparkles, title: "Generar imágenes", desc: "MOSS local con LoRA, orientación y resolución.", tag: status?.image_generation ? "Disponible" : "No configurado" },
    { id: "photo" as const, icon: Pencil, title: "Editor de fotos con IA", desc: "Carga una foto y pide cambios con Qwen Image 2.1 local.", tag: status?.photo_edit ? "Modelo instalado" : "No configurado" },
    { id: "video" as const, icon: Video, title: "Generar vídeo", desc: "Anima una imagen o crea el fotograma inicial desde texto.", tag: status?.video_generation?.available ? "Disponible" : status?.video_generation?.installed ? "Instalado · conexión pendiente" : "Motor pendiente" },
  ];

  return <div className="app-shell">
    <aside className="sidebar">
      <button className="brand" onClick={() => void openTool("home")}><span className="brand-mark"><img src={studioLogo} alt=""/></span><span>UG.IA <b>Studio</b><small>LOCAL AI WORKSPACE</small></span></button>
      <section className="resource-monitor" aria-label="Uso de memoria del Lenovo">
        <div className="resource-line"><b>RAM · EN USO</b><span>{metric(status?.resources?.ram_used_gib)} / {metric(status?.resources?.ram_total_gib)} GiB</span></div>
        <small>Disponible: {metric(status?.resources?.ram_free_gib)} GiB</small>
        <div className="resource-track"><span style={{ width: `${status?.resources?.ram_total_gib ? Math.min(100, status.resources.ram_used_gib * 100 / status.resources.ram_total_gib) : 0}%` }}/></div>
        <div className="resource-line"><b>VRAM · EN USO</b><span>{status?.resources?.vram_used_mib == null ? "Sin lectura" : `${metric(status.resources.vram_used_mib / 1024)} / ${metric(status.resources.vram_total_mib / 1024)} GiB`}</span></div>
        <small>{status?.resources?.vram_free_mib == null ? "GPU no disponible" : `Disponible: ${metric(status.resources.vram_free_mib / 1024)} GiB`}</small>
        <div className="resource-track"><span className="vram-fill" style={{ width: `${status?.resources?.vram_total_mib ? Math.min(100, status.resources.vram_used_mib * 100 / status.resources.vram_total_mib) : 0}%` }}/></div>
      </section>
      <div className="side-label">ESPACIO DE TRABAJO</div>
      <button className={`side-link ${tool === "home" ? "selected" : ""}`} onClick={() => void openTool("home")}><Monitor size={17}/> Inicio</button>
      <div className="side-label tools-label">HERRAMIENTAS</div>
      {cards.map(({id, icon: Icon, title}) => <button key={id} className={`side-link ${tool === id ? "selected" : ""}`} onClick={() => void openTool(id)}><Icon size={17}/>{title.replace(" con Qwen4", "").replace(" con Qwen4", "")}</button>)}

      <div className="sidebar-bottom"><span className={`status-dot ${status?.llm ? "online" : ""}`}/><div><b>{status?.llm ? "Modelo local activo" : "Studio local"}</b><small>{status?.model || "Comprobando motores…"}</small></div><button className="icon-btn" title="Actualizar estado" onClick={() => void refresh()}><RefreshCw size={15}/></button></div>
    </aside>
    <main className="main-area">
      <header className="topbar"><div className="crumb">{tool === "home" ? "Inicio" : <><button onClick={() => void openTool("home")}><ChevronLeft size={16}/> Herramientas</button><span>/</span>{tool === "chat" ? "Chat Qwen4" : tool === "agent" ? "Agente Qwen4" : tool === "orchestrator" ? "Orquestador" : tool === "image" ? "Generar imágenes" : tool === "photo" ? "Editor de fotos" : "Generar vídeo"}</>}</div><div className="top-actions"><button className="icon-btn" title="Estado" onClick={() => void refresh()}><Settings2 size={17}/></button></div></header>
      {notice && tool !== "orchestrator" && <div className="notice" role="status">{notice}</div>}
      {pendingTransition && <div className="dialog-backdrop"><section className="chat-action-dialog transition-dialog" role="alertdialog" aria-modal="true" aria-labelledby="transition-title"><div className="eyebrow">TAREA LOCAL EN CURSO</div><h2 id="transition-title">{pendingTransition.kind === "close" ? "Cerrar UG.IA Studio" : "Cambiar de herramienta"}</h2><p>{pendingTransition.kind === "close" ? "Hay una generación en marcha. ¿Quieres esperar a que termine o forzar el cierre?" : `Hay una generación en marcha. ¿Quieres esperar antes de cambiar a ${pendingTransition.tool === "home" ? "Inicio" : pendingTransition.tool === "agent" ? "Agente" : pendingTransition.tool === "photo" ? "Editor de fotos" : pendingTransition.tool === "video" ? "Generador de vídeo" : pendingTransition.tool === "image" ? "Generador de imágenes" : "Chat"}, o forzar el cambio?`}</p><p className="transition-warning">Forzar interrumpirá la generación activa y puede perder el resultado que aún no se haya guardado.</p>{transitionBusy && <div className="agent-live-status"><span className="status-dot online"/>Esperando a que el motor termine…</div>}<div className="dialog-actions"><button className="secondary-btn" onClick={cancelTransition}>{transitionBusy ? "Cancelar espera" : "Seguir aquí"}</button><button className="primary-btn" onClick={() => void waitForTransition()} disabled={transitionBusy}>Esperar a que termine</button><button className="primary-btn delete-btn" onClick={() => void forceTransition()} disabled={transitionBusy}>{pendingTransition.kind === "close" ? "Forzar cierre" : "Forzar cambio"}</button></div></section></div>}
      {tool === "home" && <section className="home-view"><div className="welcome"><div className="eyebrow">TU ESPACIO DE IA PRIVADO</div><h1>¿Qué quieres hacer?</h1><p>Elige una herramienta. Tus modelos y conversaciones permanecen en este equipo.</p></div><div className="tool-grid">{cards.map(({id, icon: Icon, title, desc, tag}, index) => <button className="tool-card" key={id} onClick={() => void openTool(id)} disabled={busy}><div className={`card-icon color-${index}`}><Icon size={21}/></div><div className="card-tag"><span/> {tag}</div><h2>{title}</h2><p>{desc}</p><div className="card-open">Abrir herramienta <span>↗</span></div></button>)}
</div><div className="privacy-note"><span className="privacy-icon">◈</span><div><b>Privado por diseño</b><p>Las solicitudes se procesan con los motores locales configurados. Al volver al inicio, Studio solicita detenerlos y liberar memoria.</p></div><button className="icon-btn" onClick={() => void refresh()}><RefreshCw size={15}/></button></div></section>}
      {tool === "orchestrator" && <section className="work-view"><div className="work-heading"><div><div className="eyebrow">DESCUBRIMIENTO LOCAL</div><h1>Orquestador</h1><p>Conexión y actividad de Codex en tiempo real.</p></div><div className="workspace-actions"><button className="secondary-btn" onClick={() => void copyOrchestratorInstructions()}>Copiar instrucciones</button><button className="primary-btn" onClick={async()=>{try{setOrchestratorManifest(await api("/api/orchestrator"));setOrchestratorConnections(await api("/api/orchestrator/connections"));setNotice("Manifiesto actualizado.")}catch(e){setNotice(String(e))}}}><RefreshCw size={16}/> Actualizar</button></div></div><div className="chat-pane orchestrator-console" style={{padding:16}}><p>Consola de eventos</p><code>GET http://127.0.0.1:8765/api/orchestrator?project=&lt;id&gt;</code><div className="event-line">{orchestratorConnections?.connected ? "● Codex/IA conectado" : "○ Esperando conexión externa"}</div>{(orchestratorConnections?.connections || []).slice(-12).reverse().map((event: Json, index: number) => <div className="event-line" key={`${event.at}-${index}`}>{event.at} · proyecto={event.project} · manifiesto consultado</div>)}<div className="event-line">Proveedor: {orchestratorManifest?.provider?.provider || "—"} · Modelo: {orchestratorManifest?.provider?.model || "—"}</div><div className="event-line">MCP: {orchestratorManifest?.mcp?.server || "—"}</div></div></section>}
      {tool === "chat" && <section className="work-view"><div className="work-heading"><div><div className="eyebrow">CONVERSACIÓN LOCAL</div><h1>Chat con Qwen4</h1></div><button className="primary-btn" onClick={() => void newChat()} disabled={busy}><Plus size={16}/> Nuevo chat</button></div><div className="chat-layout"><nav className="chat-list">{chats.map((c) => <div key={c.id} className={`chat-row ${chatId === c.id ? "active" : ""}`}><button className="chat-select" onClick={() => void selectChat(c.id)} title={c.title || "Nuevo chat"}>{c.title || "Nuevo chat"}</button><div className="chat-row-actions"><button className="chat-action-btn" title="Renombrar conversación" aria-label={`Renombrar ${c.title || "conversación"}`} onClick={() => requestRename(c)}><Pencil size={13}/></button><button className="chat-action-btn danger" title="Eliminar conversación" aria-label={`Eliminar ${c.title || "conversación"}`} onClick={() => requestDelete(c)}><Trash2 size={13}/></button></div></div>)}{!chats.length && <small>Tus chats guardados aparecerán aquí.</small>}</nav><div className="chat-pane"><div className="message-list">{messages.map((m, i) => <div key={i} className={`message ${m.role === "user" ? "from-user" : "from-ai"}`}><b>{m.role === "user" ? "Tú" : "Qwen4"}</b><div className="markdown-body"><ReactMarkdown remarkPlugins={[remarkGfm]}>{String(m.content ?? "")}</ReactMarkdown></div></div>)}{!messages.length && <div className="empty-chat"><div className="card-icon color-0"><MessageSquare size={22}/></div><h2>¿En qué trabajamos?</h2><p>La conversación se guarda en tus workspaces locales.</p></div>}</div><div className="composer"><textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} onKeyDown={(e) => {if(e.key === "Enter" && !e.shiftKey){e.preventDefault();void sendMessage();}}} placeholder="Escribe un mensaje…"/><button className="send-btn" onClick={() => void sendMessage()} disabled={busy || !prompt.trim()}><Send size={17}/></button></div></div></div></section>}
{chatAction && (tool === "chat" || tool === "agent") && <div className="dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setChatAction(null); }}><section className="chat-action-dialog" role="dialog" aria-modal="true" aria-labelledby="chat-action-title"><button className="dialog-close" aria-label="Cerrar" onClick={() => setChatAction(null)}><X size={17}/></button><div className="eyebrow">CONVERSACIONES</div><h2 id="chat-action-title">{chatAction.kind === "rename" ? "Renombrar conversación" : "Eliminar conversación"}</h2>{chatAction.kind === "rename" ? <label className="dialog-field">Nombre<input autoFocus maxLength={100} value={chatAction.title} onChange={(event) => setChatAction({ ...chatAction, title: event.target.value })} onKeyDown={(event) => { if (event.key === "Enter") void applyChatAction(); }}/></label> : <p>Se eliminará “{chatAction.title}” y su historial guardado. Esta acción no se puede deshacer desde Studio.</p>}<div className="dialog-actions"><button className="secondary-btn" onClick={() => setChatAction(null)}>Cancelar</button><button className={`primary-btn ${chatAction.kind === "delete" ? "delete-btn" : ""}`} onClick={() => void applyChatAction()} disabled={busy}>{chatAction.kind === "rename" ? "Guardar nombre" : "Eliminar conversación"}</button></div></section></div>}
      {projectAction && tool === "agent" && <div className="dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setProjectAction(null); }}><section className="chat-action-dialog" role="dialog" aria-modal="true" aria-labelledby="project-action-title"><button className="dialog-close" aria-label="Cerrar" onClick={() => setProjectAction(null)}><X size={17}/></button><div className="eyebrow">PROYECTOS LOCALES</div><h2 id="project-action-title">{projectAction.kind === "create" ? "Nuevo proyecto" : projectAction.kind === "rename" ? "Renombrar proyecto" : "Eliminar proyecto"}</h2>{projectAction.kind === "delete" ? <p>Se borrarán permanentemente la carpeta <b>{projectAction.name}</b>, sus archivos y las conversaciones asociadas. Esta acción no se puede deshacer.</p> : <label className="dialog-field">Nombre<input autoFocus maxLength={60} value={projectAction.name} onChange={(event) => setProjectAction({ ...projectAction, name: event.target.value })} onKeyDown={(event) => { if (event.key === "Enter") void applyProjectAction(); }}/></label>}<div className="dialog-actions"><button className="secondary-btn" onClick={() => setProjectAction(null)}>Cancelar</button><button className={`primary-btn ${projectAction.kind === "delete" ? "delete-btn" : ""}`} onClick={() => void applyProjectAction()} disabled={busy}>{projectAction.kind === "create" ? "Crear proyecto" : projectAction.kind === "rename" ? "Guardar nombre" : "Eliminar permanentemente"}</button></div></section></div>}
      {tool === "agent" && <section className="work-view"><div className="work-heading"><div><div className="eyebrow">AGENT ENGINE LOCAL</div><h1>Agente con Qwen4</h1></div><div className="workspace-actions"><label className="workspace-select"><FolderOpen size={16}/><select value={project} onChange={(e) => {const next=e.target.value;setProject(next);setChatId("");setMessages([]);void api(`/api/chats?project=${encodeURIComponent(next)}`).then(async (rows) => {const list=Array.isArray(rows)?rows:[];setChats(list);if(list.length){setChatId(list[0].id);const history=await api(`/api/chats/${encodeURIComponent(list[0].id)}?project=${encodeURIComponent(next)}`);setMessages(Array.isArray(history)?history:[]);}}).catch((error)=>setNotice(String(error)));}}>{workspaces.map((w) => <option key={w.id} value={w.id}>{w.label || w.name || w.id}</option>)}{!workspaces.length && <option value=".">Workspace actual</option>}</select><ChevronDown size={15}/></label><button className="icon-btn" title="Abrir carpeta del workspace" onClick={() => void openWorkspace()}><ExternalLink size={16}/></button><button className="icon-btn" title="Crear proyecto" onClick={() => requestProjectAction("create")} disabled={busy}><Plus size={16}/></button><button className="icon-btn" title="Renombrar proyecto" onClick={() => requestProjectAction("rename")} disabled={busy || project === "." || project.startsWith("ws-")}><Pencil size={15}/></button><button className="icon-btn danger" title="Eliminar proyecto" onClick={() => requestProjectAction("delete")} disabled={busy || project === "." || project.startsWith("ws-")}><Trash2 size={15}/></button></div></div><div className="chat-layout agent-chat-layout"><nav className="chat-list"><div className="conversation-list-heading"><span>Conversaciones</span><button className="chat-action-btn" title="Nueva conversación" onClick={() => void newChat()}><Plus size={14}/></button></div>{chats.map((c) => <div key={c.id} className={`chat-row ${chatId === c.id ? "active" : ""}`}><button className="chat-select" onClick={() => void selectChat(c.id)} disabled={busy} title={c.title || "Nuevo chat"}>{c.title || "Nuevo chat"}</button><div className="chat-row-actions"><button className="chat-action-btn" title="Renombrar conversación" aria-label={`Renombrar ${c.title || "conversación"}`} onClick={() => requestRename(c)}><Pencil size={13}/></button><button className="chat-action-btn danger" title="Eliminar conversación" aria-label={`Eliminar ${c.title || "conversación"}`} onClick={() => requestDelete(c)}><Trash2 size={13}/></button></div></div>)}{!chats.length && <small>Tus conversaciones con el agente aparecerán aquí.</small>}</nav><div className="chat-pane">{agentPhase !== "idle" && <div className={`agent-phase-banner phase-${agentPhase}`} role="status" aria-live="polite"><div className="agent-phase-copy"><b>{AGENT_PHASE_COPY[agentPhase].title}</b><small>{agentPhase === "failed" ? notice || AGENT_PHASE_COPY.failed.detail : AGENT_PHASE_COPY[agentPhase].detail}</small></div>{["analyzing","handoff","starting","working"].includes(agentPhase) && <div className="agent-phase-steps"><span className={agentPhase === "analyzing" ? "current" : "done"}>1 · Analizando con Qwen4</span><span className={agentPhase === "handoff" ? "current" : ["starting","working"].includes(agentPhase) ? "done" : ""}>2 · Pasando al agente</span><span className={["starting","working"].includes(agentPhase) ? "current" : ""}>3 · Agente trabajando</span></div>}</div>}<div className="message-list agent-transcript">{messages.map((m, i) => <div key={i} className={`message ${m.role === "user" ? "from-user" : "from-ai"}`}><b>{m.role === "user" ? "Tú" : "Agente · Qwen4"}</b><div className="markdown-body"><ReactMarkdown remarkPlugins={[remarkGfm]}>{String(m.content ?? "")}</ReactMarkdown></div></div>)}{agent && agent.output && <div className="message from-ai live-agent-message"><b>Agente · en curso</b><div className="markdown-body"><ReactMarkdown remarkPlugins={[remarkGfm]}>{String(agent.output)}</ReactMarkdown></div></div>}{agent && ["starting", "running", "cancelling"].includes(agent.state) && !agent.output && <div className="agent-live-status"><span className="status-dot online"/>El agente está trabajando en el workspace seleccionado…</div>}{!messages.length && !agent && <div className="empty-chat"><div className="card-icon color-1"><Bot size={22}/></div><h2>¿Qué quieres construir?</h2><p>Habla con el agente. Puedes continuar la conversación y revisar aquí las acciones que proponga.</p></div>}{agent?.approval && <div className="approval-box agent-approval"><b>Revisión necesaria</b><p>{agent.approval.reason || agent.approval.command || `El agente solicita permiso para ${agent.approval.kind === "file_change" ? "modificar archivos" : "ejecutar un comando"}.`}</p>{agent.approval.command && <pre>{agent.approval.command}{agent.approval.cwd ? `\nCarpeta: ${agent.approval.cwd}` : ""}</pre>}{agent.approval.grant_root && <small>Workspace: {agent.approval.grant_root}</small>}<div><button onClick={() => void decide(true)} disabled={busy}>Aprobar esta acción</button><button onClick={() => void decide(false)} disabled={busy}>Rechazar</button></div></div>}{agent?.error && <div className="notice agent-error">{agent.error}</div>}{agent && agent.events?.length > 0 && <details className="agent-activity"><summary>Actividad del agente · {agent.events.length} eventos</summary><div>{agent.events.slice(-20).map((event: Json, index: number) => <article key={`${event.time}-${index}`}><small>{event.time}s · {event.kind}</small><pre>{typeof event.value === "string" ? event.value : JSON.stringify(event.value, null, 2)}</pre></article>)}</div></details>}</div><div className="composer"><label className="planner-toggle"><input type="checkbox" checked={planWithQwen} onChange={(event) => setPlanWithQwen(event.target.checked)} disabled={busy}/><span><b>Analizar primero con Qwen4</b><small>El plan local se entrega al agente; puedes desactivarlo para comparar.</small></span></label><textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} onKeyDown={(e) => {if(e.key === "Enter" && !e.shiftKey){e.preventDefault();void startAgent();}}} placeholder="Escribe al agente…"/><button className="send-btn" onClick={() => void startAgent()} disabled={busy || !prompt.trim()} title="Enviar al agente"><Send size={17}/></button>{agent && ["starting", "running", "cancelling"].includes(agent.state) && <button className="chat-action-btn danger" title="Detener agente" onClick={() => void cancelAgent()} disabled={busy}><X size={17}/></button>}</div></div></div></section>}
      {tool === "image" && <section className="work-view image-view">
        <div className="work-heading"><div><div className="eyebrow">MOTOR DE IMAGEN LOCAL</div><h1>Generar imágenes</h1></div><span className="local-badge"><span/> MOSS</span></div>
        <div className="image-layout">
          <div className="image-form">
            <label>Prompt positivo<textarea value={imagePrompt} onChange={(e) => setImagePrompt(e.target.value)} placeholder="Describe la imagen que quieres crear…"/></label>
            <label>Prompt negativo<textarea value={negative} onChange={(e) => setNegative(e.target.value)} placeholder="Elementos que quieres evitar…"/></label>
            <label>Estilo / LoRA<select value={imageLora} onChange={(e) => setImageLora(e.target.value)}><option value="moss-photo">NSFW actual</option><option value="moss-realism">Hiperrealista · personas y piel</option><option value="moss-realism-nsfw">Hiperrealista + NSFW</option><option value="none">Sin LoRA</option></select></label>
            {imageLora === "moss-realism-nsfw" && <small className="resolution-note">Perfil combinado: aplica los dos LoRA en secuencia; los archivos originales no se modifican.</small>}
            <div className="image-options"><label>Resolución<select value={resolution} onChange={(e) => {setResolution(e.target.value);if(e.target.value === "4k")setOrientation("landscape");}}><option value="0.59">0,59 MP</option><option value="0.8">0,8 MP</option><option value="1.0">1 MP</option><option value="4k">4K UHD · 8,3 MP</option></select></label><label>Orientación<select value={orientation} onChange={(e) => setOrientation(e.target.value)}><option value="square">Cuadrada</option><option value="portrait">Vertical</option><option value="landscape">Horizontal</option></select></label></div>
            {resolution === "4k" && <small className="resolution-note">El preset 4K genera en horizontal 16:9.</small>}
            <button className="primary-btn generate-btn" onClick={() => void generateImage()} disabled={busy || !imagePrompt.trim()}><WandSparkles size={17}/>{busy ? (imageProgress ? "Generando…" : "Preparando…") : "Generar imagen"}</button>
            {busy && imageProgress && <div className="generation-progress" aria-live="polite"><div className="generation-progress-label"><span>{imageProgress.label}</span>{imageProgress.percent !== null && <b>{imageProgress.percent}%</b>}</div>{imageProgress.percent !== null ? <><div className="generation-progress-track" role="progressbar" aria-label="Progreso calculado con el flujo ejecutado por ComfyUI" aria-valuemin={0} aria-valuemax={100} aria-valuenow={imageProgress.percent}><span className="determinate" style={{ width: `${imageProgress.percent}%` }}/></div><small>Porcentaje calculado con los nodos completados y el muestreo que comunica ComfyUI.</small></> : <small className="generation-progress-note">Esperando datos medibles del motor local.</small>}</div>}
          </div>
          <div className={`image-preview ${generated ? "has-image" : ""}`}>
            {generated ? <>
              <div className={`image-preview-stage ${imageZoom > 1 ? "zoomed" : ""}`} onWheel={handlePreviewWheel} onMouseDown={startPreviewPan} onMouseMove={movePreviewPan} onMouseUp={endPreviewPan} onMouseLeave={endPreviewPan}>
                <img ref={previewImageRef} src={generated} alt="Última imagen generada localmente" draggable={false} style={{ transform: `translate(${imagePan.x}px, ${imagePan.y}px) scale(${imageZoom})`, transformOrigin: imageOrigin }}/>
              </div>
              <button className="preview-zoom-reset" onClick={() => {setImageZoom(1);setImagePan({x:0,y:0});setImageOrigin("50% 50%");}} title="Restablecer zoom">{Math.round(imageZoom * 100)}% · rueda</button>
              <button className="save-image-btn" onClick={() => void saveImage()}><Download size={15}/> Descargar imagen</button>
            </> : <div><Image size={34}/><b>Tu imagen aparecerá aquí</b><small>La generación utiliza el motor local configurado.</small></div>}
          </div>
        </div>
      </section>}
      {tool === "photo" && <section className="work-view image-view photo-view">
        <div className="work-heading"><div><div className="eyebrow">EDICIÓN LOCAL · QWEN IMAGE 2.1</div><h1>Editor de fotos con IA</h1></div><span className="local-badge"><span/> Qwen Image 2.1</span></div>
        <div className="image-layout">
          <div className="image-form">
            <label>Foto que quieres editar<input className="file-input" type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => void loadPhotoFile(event.target.files?.[0], "photo")}/></label>
            {photoImageName && <small className="upload-name">{photoImageName}</small>}
            {photoImageData && <div className="photo-mask-editor"><div className="photo-mask-canvas-wrap"><canvas ref={photoBaseCanvasRef} className="photo-mask-base" aria-label="Foto original"/><canvas ref={photoOverlayCanvasRef} className="photo-mask-overlay" aria-label="Pinta la zona que puede cambiar" onPointerDown={(event) => {photoDrawingRef.current = true; event.currentTarget.setPointerCapture(event.pointerId); drawPhotoMask(event);}} onPointerMove={drawPhotoMask} onPointerUp={finishPhotoMaskDraw} onPointerCancel={finishPhotoMaskDraw}/></div><div className="photo-mask-tools"><span>{photoMaskDrawn ? "Zona editable marcada" : "Sin zona marcada"}</span><button className={`secondary-btn ${photoErase ? "tool-selected" : ""}`} onClick={() => setPhotoErase((value) => !value)}>{photoErase ? "Pincel" : "Borrador"}</button><button className="secondary-btn" onClick={clearPhotoMask}>Limpiar selección</button><button className="secondary-btn" onClick={() => {setPhotoImageData("");setPhotoImageName("");setPhotoMaskDrawn(false);}}>Quitar foto</button></div></div>}
            <label>¿Qué quieres cambiar?<textarea value={photoPrompt} onChange={(event) => {setPhotoPrompt(event.target.value);setPhotoAnalysis(null);clearPhotoMask();}} placeholder="Describe el cambio que quieres hacer…"/></label>
            <button className="secondary-btn photo-analyze-btn" onClick={() => void analyzePhotoEdit()} disabled={busy || !photoImageData || !photoPrompt.trim() || !status?.vision_configured}><Bot size={14}/>{busy ? "Analizando con Qwen4…" : "Analizar foto y proponer zona"}</button>
            {!status?.vision_configured && <small className="resolution-note">La visión local de Qwen4 no está configurada en el lanzador de Studio.</small>}
            {photoAnalysis && <div className="photo-scope-note"><b>Propuesta de Qwen4 · {Math.round(Number(photoAnalysis.confidence || 0) * 100)}% de confianza</b><small>{photoAnalysis.target || photoAnalysis.reason || "Revisa la máscara sobre la imagen antes de continuar."} · La selección es aproximada; puedes retocarla con el pincel y el borrador.</small>{typeof photoAnalysis.edit_prompt === "string" && photoAnalysis.edit_prompt.trim() && <small className="photo-edit-plan"><b>Instrucciones para Qwen Image:</b> {photoAnalysis.edit_prompt}</small>}</div>}
            <label>Alcance de la edición<select value={photoScope} onChange={(event) => setPhotoScope(event.target.value as PhotoScope)}><option value="auto">Decidir automáticamente</option><option value="local">Solo la zona marcada</option><option value="global">Foto completa</option></select></label>
            <div className="photo-scope-note"><b>{photoScope === "auto" ? (photoResolvedScope === "global" ? "El editor propone transformar toda la foto" : "El editor propone un cambio localizado") : photoScope === "global" ? "Se procesará toda la foto" : "Solo se procesará la zona marcada"}</b><small>{photoResolvedScope === "local" ? "Pinta sobre la imagen la zona que autorizas a cambiar. El resultado conservará el original fuera de la máscara." : "Se permite cambiar toda la imagen; el resultado es una interpretación del modelo."}</small></div>
            {photoImageData && photoResolvedScope === "local" && <label className="photo-brush-size">Tamaño del pincel <span>{photoBrush} px</span><input type="range" min="8" max="80" value={photoBrush} onChange={(event) => setPhotoBrush(Number(event.target.value))}/></label>}
            <label>LoRA compatible<select value={photoLora} onChange={(event) => setPhotoLora(event.target.value)}><option value="none">Sin LoRA</option><option value="qwen21-nsfw">Qwen Image 2.1 · NSFW</option></select></label>
            <small className="resolution-note">Los LoRA de MOSS de la herramienta de imágenes no son compatibles con Qwen Image 2.1. Este editor usa el LoRA Qwen compatible que ya está en D:.</small>
            <canvas ref={photoMaskCanvasRef} className="photo-mask-data" aria-hidden="true"/>
            {!status?.photo_edit && <div className="engine-warning">Qwen Image 2.1 no está configurado. No se iniciará una petición externa.</div>}
            <button className="primary-btn generate-btn" onClick={() => void editPhoto()} disabled={busy || !photoImageData || !photoPrompt.trim() || !status?.photo_edit}><Pencil size={16}/>{busy ? "Editando…" : "Editar foto"}</button>
            {busy && imageProgress && <div className="generation-progress" aria-live="polite"><div className="generation-progress-label"><span>{imageProgress.label}</span>{imageProgress.percent !== null && <b>{imageProgress.percent}%</b>}</div>{imageProgress.percent !== null ? <><div className="generation-progress-track" role="progressbar" aria-label="Progreso según los nodos locales ejecutados" aria-valuemin={0} aria-valuemax={100} aria-valuenow={imageProgress.percent}><span className="determinate" style={{width:`${imageProgress.percent}%`}}/></div><small>Progreso medido con los nodos y el muestreo que comunica ComfyUI.</small></> : <small className="generation-progress-note">Esperando datos medibles del motor local.</small>}</div>}
          </div>
          <div className={`image-preview ${generated ? "has-image" : ""}`}>
            {generated ? <><div className={`image-preview-stage ${imageZoom > 1 ? "zoomed" : ""}`} onWheel={handlePreviewWheel} onMouseDown={startPreviewPan} onMouseMove={movePreviewPan} onMouseUp={endPreviewPan} onMouseLeave={endPreviewPan}>{photoImageData && <img className="photo-layer-image" src={photoImageData} alt="Capa base · foto original" draggable={false} style={{transform:`translate(${imagePan.x}px, ${imagePan.y}px) scale(${imageZoom})`,transformOrigin:imageOrigin}}/>}{photoLayerVisible && <img ref={previewImageRef} className="photo-layer-image" src={generated} alt="Capa de edición · resultado Qwen Image" draggable={false} style={{transform:`translate(${imagePan.x}px, ${imagePan.y}px) scale(${imageZoom})`,transformOrigin:imageOrigin,...(photoLayerMask ? {maskImage:`url(${photoLayerMask})`,WebkitMaskImage:`url(${photoLayerMask})`,maskSize:"100% 100%",WebkitMaskSize:"100% 100%",maskRepeat:"no-repeat",WebkitMaskRepeat:"no-repeat"} : {})}}/>}</div><div className="photo-layer-panel"><b>Capas</b><label><input type="checkbox" checked={Boolean(photoImageData)} onChange={() => undefined} disabled/> Foto original</label><label><input type="checkbox" checked={photoLayerVisible} onChange={(event) => setPhotoLayerVisible(event.target.checked)}/> Edición Qwen Image</label><small>La foto base se conserva; alterna la capa para comparar.</small></div><button className="preview-zoom-reset" onClick={() => {setImageZoom(1);setImagePan({x:0,y:0});setImageOrigin("50% 50%");}}>{Math.round(imageZoom*100)}% · rueda</button><button className="save-image-btn" onClick={() => void saveImage()}><Download size={15}/> Descargar foto editada</button></> : <div><Image size={34}/><b>La foto editada aparecerá aquí</b><small>La imagen original no se modifica; la salida se guarda aparte.</small></div>}
          </div>
        </div>
      </section>}
      {tool === "video" && <section className="work-view image-view video-view">
        <div className="work-heading"><div><div className="eyebrow">VÍDEO LOCAL</div><h1>Generar vídeo</h1></div><span className="local-badge"><span className={status?.video_generation?.available ? "" : "offline"}/>{status?.video_generation?.available ? "FramePack" : status?.video_generation?.installed ? "Instalado · integración pendiente" : "Motor no instalado"}</span></div>
        <div className="image-layout video-layout"><div className="image-form">
          <label>Imagen inicial (opcional)<input className="file-input" type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => void loadPhotoFile(event.target.files?.[0], "video")}/></label>
          {videoImageName && <small className="upload-name">{videoImageName}</small>}
          {videoImageData && <div className="source-image-preview"><img src={videoImageData} alt="Fotograma inicial seleccionado"/><button className="secondary-btn" onClick={() => {setVideoImageData("");setVideoImageName("");}}>Quitar imagen</button></div>}
          <label>Prompt<textarea value={videoPrompt} onChange={(event) => setVideoPrompt(event.target.value)} placeholder="Describe la acción y el movimiento de cámara…"/></label>
          <div className="video-controls"><label>Duración<select value={videoDuration} onChange={(event) => setVideoDuration(Number(event.target.value))}>{[5,10,15,30,60,90,120].map((seconds) => <option key={seconds} value={seconds}>{seconds} s</option>)}</select></label><label>Idioma de voz<select value={videoAudioLanguage} onChange={(event) => setVideoAudioLanguage(event.target.value)}><option value="none">Sin voz</option><option value="es-ES">Español</option><option value="en-US">English</option><option value="fr-FR">Français</option><option value="de-DE">Deutsch</option></select></label></div>
          {videoAudioLanguage !== "none" && <label>Texto de la voz en off (opcional)<textarea value={videoNarration} onChange={(event) => setVideoNarration(event.target.value)} placeholder="Texto que se narrará en el idioma seleccionado…"/></label>}
          <div className="engine-warning"><b>Motor pendiente</b><p>FramePack está instalado en D: con sus pesos verificados. El flujo de generación desde Studio aún no está conectado; no se ha iniciado ninguna inferencia. FramePack requiere una imagen inicial. La opción de generar ese fotograma con MOSS se integrará en el siguiente paso.</p><p>Duración solicitada: {videoDuration} s. FramePack alarga el mismo vídeo por fases y entrega un MP4 acumulado (máximo 120 s).</p></div>
          {videoAudioLanguage !== "none" && <small className="resolution-note">Piper y las voces locales de español, inglés, francés y alemán están instalados. Falta integrar la locución y mezclarla con el vídeo desde Studio.</small>}
          <button className="primary-btn generate-btn" onClick={generateVideo} disabled={!status?.video_generation?.available || busy || !videoPrompt.trim()}><Video size={16}/>{busy ? "Generando…" : "Generar vídeo"}</button>
        </div><div className="image-preview video-preview"><div><Video size={34}/><b>Tu vídeo aparecerá aquí</b><small>Motor y pesos locales instalados; se habilitará la generación al conectar el flujo de Studio.</small></div></div></div>
      </section>}

    </main>
  </div>;
}

export default App;


