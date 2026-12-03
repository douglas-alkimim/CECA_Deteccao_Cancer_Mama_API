"use strict";

const DemoPortal = (() => {
  const MAX_BYTES = 20 * 1024 * 1024;
  const REPORT_KEY = "ifes.histopathology.reportId";
  const PLACEHOLDER_IMAGE = "/demo/assets/image-placeholder.svg";
  const TERMINAL = new Set(["finish", "err_internal", "err_model", "err_timeout", "err_image"]);
  const STAGES = ["proc", "running_inference", "generating_heatmap", "generating_report", "persisting_results", "finish"];
  const state = {csrf: null, file: null, previewUrl: null, controller: null, reportId: null, modelVersion: "breakhis-three-model-v3"};
  const el = id => document.getElementById(id);
  const delayForAttempt = attempt => Math.min(5000, 1000 * Math.max(1, attempt));
  const isTerminal = status => TERMINAL.has(status) || String(status || "").startsWith("err_");
  const formatBytes = bytes => bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KiB` : `${(bytes / 1024 / 1024).toFixed(1)} MiB`;
  const imageData = value => value ? `data:image/png;base64,${value}` : "";
  const splitReportParagraphs = value => String(value || "").split(/\n\n+/).map(item => item.trim()).filter(Boolean);
  const classificationTitle = result => {
    const label = result.classification_label || "";
    const id = result.final_class || result.classification || "";
    if (label && id && label !== id && !label.endsWith(`(${id})`)) return `${label} (${id})`;
    return label || id || "Indisponível";
  };

  function announce(message) {
    el("liveMessage").textContent = message;
    el("liveMessage").dataset.visible = "true";
    window.setTimeout(() => { el("liveMessage").dataset.visible = "false"; }, 5000);
  }
  async function request(url, options = {}, handleExpiredSession = true) {
    const response = await fetch(url, {credentials: "same-origin", cache: "no-store", ...options});
    if (response.status === 401) {
      if (handleExpiredSession) showLogin("Sua sessão expirou. Entre novamente para continuar.");
      throw new Error(handleExpiredSession ? "session_expired" : "unauthorized");
    }
    const body = response.status === 204 ? null : await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body?.message || body?.code || "Não foi possível concluir a solicitação.");
    return {response, body};
  }
  function showLogin(message = "") {
    state.csrf = null;
    discardSessionArtifacts();
    document.body.dataset.authenticated = "false";
    el("loginPanel").hidden = false; el("workspace").hidden = true; el("sessionTools").hidden = true;
    if (message) announce(message);
    el("login").focus();
  }
  function showWorkspace(session) {
    state.csrf = session.csrf_token;
    document.body.dataset.authenticated = "true";
    el("profileName").textContent = session.user?.name || session.profile?.name || "IFES";
    el("loginPanel").hidden = true; el("workspace").hidden = false; el("sessionTools").hidden = false;
    el("dropzone").focus();
  }
  async function bootstrap() {
    try { const {body} = await request("/api/portal/session", {}, false); showWorkspace(body); await loadModels(); resumeReport(); }
    catch (error) { if (error.message !== "session_expired") showLogin(); }
  }
  async function login(event) {
    event.preventDefault();
    const button = el("loginButton"); button.disabled = true; button.textContent = "Entrando…";
    try {
      const {body} = await request("/api/portal/session", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({login:el("login").value.trim(), password:el("password").value})}, false);
      el("password").value = ""; discardSessionArtifacts(); showWorkspace(body); await loadModels(); announce("Sessão iniciada.");
    } catch (error) { if (error.message !== "session_expired") announce("Não foi possível entrar. Verifique as credenciais."); }
    finally { button.disabled = false; button.textContent = "Entrar"; }
  }
  async function logout() {
    try { await request("/api/portal/session", {method:"DELETE", headers:{"X-CSRF-Token":state.csrf}}); }
    catch (_) { /* The local session is cleared even if already expired. */ }
    showLogin("Sessão encerrada.");
  }
  async function loadModels() {
    try { const {body} = await request("/api/v1/model-versions"); state.modelVersion = body.active_pre_diagnosis_version || state.modelVersion; }
    catch (_) { announce("Usando a versão composta padrão do ambiente."); }
  }
  function validateFile(file) {
    if (!file || !["image/png", "image/jpeg"].includes(file.type)) throw new Error("Escolha uma imagem PNG ou JPEG.");
    if (file.size < 1 || file.size > MAX_BYTES) throw new Error("A imagem precisa ter até 20 MiB.");
    return file;
  }
  function selectFile(file) {
    try {
      validateFile(file); clearFile(); state.file = file; state.previewUrl = URL.createObjectURL(file);
      el("previewImage").src = state.previewUrl; el("previewImage").alt = "Pré-visualização local da imagem selecionada";
      el("fileType").textContent = file.type === "image/png" ? "Imagem PNG" : "Imagem JPEG";
      el("fileSize").textContent = formatBytes(file.size); el("previewPanel").dataset.empty = "false";
      el("removeFileButton").hidden = false; el("submitButton").disabled = false;
      setStatus("idle", "Imagem pronta", "Inicie a análise quando desejar.", 0);
    } catch (error) { announce(error.message); }
  }
  function clearFile() {
    if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
    state.file = null; state.previewUrl = null; el("fileInput").value = ""; el("previewImage").src = PLACEHOLDER_IMAGE;
    el("previewImage").alt = "Espaço reservado para a pré-visualização da imagem";
    el("fileType").textContent = "Nenhuma imagem selecionada"; el("fileSize").textContent = "A pré-visualização aparecerá aqui.";
    el("previewPanel").dataset.empty = "true"; el("removeFileButton").hidden = true; el("submitButton").disabled = true;
  }
  function setStatus(kind, title, detail, progress) {
    el("statusOrb").dataset.state = kind; el("statusTitle").textContent = title; el("statusDetail").textContent = detail;
    el("progressBar").value = progress ?? 0;
  }
  function markStage(stage) {
    const index = STAGES.indexOf(stage);
    document.querySelectorAll(".timeline li").forEach(item => { item.dataset.complete = String(STAGES.indexOf(item.dataset.stage) <= index); });
  }
  async function submit() {
    if (!state.file) return;
    state.controller = new AbortController(); el("submitButton").disabled = true; el("cancelButton").hidden = false;
    setStatus("working", "Enviando com segurança", "Normalizando e criando o trabalho assíncrono.", 8);
    const form = new FormData(); form.append("file", state.file); form.append("format", "default"); form.append("llm_version", "v3"); form.append("pre_diagnosis_version", state.modelVersion);
    try {
      const {body} = await request("/api/v1/laudo/upload", {method:"POST", headers:{"X-CSRF-Token":state.csrf}, body:form, signal:state.controller.signal});
      state.reportId = body.laudo_id; sessionStorage.setItem(REPORT_KEY, state.reportId); markStage("proc");
      setStatus("working", "Recebido e enfileirado", "O processamento acontece no worker; esta página apenas acompanha.", 16); await poll(state.reportId);
    } catch (error) { if (error.name !== "AbortError" && error.message !== "session_expired") { setStatus("error", "Não foi possível enviar", error.message, 0); announce(error.message); } }
    finally { el("cancelButton").hidden = true; if (state.file) el("submitButton").disabled = false; state.controller = null; }
  }
  async function poll(reportId) {
    for (let attempt = 1; attempt <= 180; attempt += 1) {
      if (state.controller?.signal.aborted) return;
      const {response, body} = await request(`/api/v1/laudo/${encodeURIComponent(reportId)}/status`, {signal:state.controller?.signal});
      const status = body.status; markStage(status); const progress = body.progress ?? Math.min(92, 15 + STAGES.indexOf(status) * 16);
      setStatus("working", stageTitle(status), "Processamento assíncrono em andamento.", progress);
      if (isTerminal(status)) { if (status === "finish") await loadResult(reportId); else setStatus("error", "Processamento encerrado", "O pipeline não produziu um resultado. Tente outra imagem.", progress); return; }
      const retry = Number(response.headers.get("Retry-After")); await new Promise(resolve => window.setTimeout(resolve, Number.isFinite(retry) && retry > 0 ? retry * 1000 : delayForAttempt(attempt)));
    }
    setStatus("error", "Acompanhamento pausado", "O limite de polling foi atingido. Você pode retomar pelo navegador.", 0);
  }
  const stageTitle = status => ({proc:"Recebido e enfileirado",running_inference:"Executando os modelos",generating_heatmap:"Gerando mapas de relevância",generating_report:"Preparando texto assistivo",persisting_results:"Salvando o resultado",finish:"Resultado disponível"}[status] || "Processando");
  async function loadResult(reportId) {
    const {body} = await request(`/api/v1/laudo/${encodeURIComponent(reportId)}`); renderResult(body);
    setStatus("done", "Resultado disponível", "A análise composta foi concluída.", 100); markStage("finish");
  }
  function renderScores(target, scores) {
    target.replaceChildren(); Object.entries(scores || {}).sort((a,b)=>b[1]-a[1]).forEach(([label,value]) => {
      const row=document.createElement("div"); row.className="score-row"; const name=document.createElement("span"); name.textContent=label.replaceAll("_"," ");
      const score=document.createElement("strong"); score.textContent=Number(value).toFixed(3); const track=document.createElement("progress"); track.className="score-track";
      track.max=1; track.value=Math.max(0,Math.min(1,Number(value))); track.setAttribute("aria-label",`${label}: ${score.textContent}`); row.append(name,score,track); target.append(row);
    });
  }
  function setImage(id, data) { const image=el(id); if(data){image.src=imageData(data); image.closest("figure").hidden=false;} else {image.removeAttribute("src"); image.closest("figure").hidden=true;} }
  function clearResult() {
    el("resultsPanel").hidden=true; el("pdfLink").removeAttribute("href");
    ["binaryScores","branchScores"].forEach(id=>el(id).replaceChildren());
    ["sourceResultImage","binaryHeatmap","branchHeatmap"].forEach(id=>setImage(id,""));
    ["binaryResult","routeResult","classResult","modelVersion"].forEach(id=>{el(id).textContent="";});
    el("reportText").replaceChildren();
  }
  function discardSessionArtifacts() {
    if (state.controller) state.controller.abort();
    state.controller = null; state.reportId = null; sessionStorage.removeItem(REPORT_KEY);
    clearFile(); clearResult();
  }
  function renderReportText(value) {
    const paragraphs = splitReportParagraphs(value);
    if (!paragraphs.length) paragraphs.push("Texto assistivo indisponível para este resultado.");
    el("reportText").replaceChildren(...paragraphs.map((text, index) => {
      const paragraph = document.createElement("p"); paragraph.textContent = text;
      if (index === 1) paragraph.className = "report-review-note";
      return paragraph;
    }));
  }
  function renderResult(result) {
    el("binaryResult").textContent=result.binary_classification || result.route || "Indisponível"; el("routeResult").textContent=result.route || "Legado / indisponível";
    el("classResult").textContent=classificationTitle(result);
    el("modelVersion").textContent=result.model?.pre_diagnosis_version ? `Modelo ${result.model.pre_diagnosis_version}` : "Versão indisponível";
    renderScores(el("binaryScores"),result.binary_scores); renderScores(el("branchScores"),result.branch_scores || result.class_scores);
    setImage("sourceResultImage",result.input_image_base64); setImage("binaryHeatmap",result.binary_heatmap_base64); setImage("branchHeatmap",result.heatmap_base64);
    renderReportText(result.report); el("pdfLink").href=`/api/v1/laudo/${encodeURIComponent(result.laudo_id)}/pre-laudo.pdf`;
    el("resultsPanel").hidden=false; el("resultsPanel").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});
  }
  function cancel() { if(state.controller) state.controller.abort(); el("cancelButton").hidden=true; setStatus("idle","Acompanhamento cancelado","O trabalho no servidor continua; você pode retomar nesta sessão.",0); }
  function resumeReport() { const id=sessionStorage.getItem(REPORT_KEY); if(!id)return; state.reportId=id; state.controller=new AbortController(); el("cancelButton").hidden=false; poll(id).catch(()=>{}).finally(()=>{el("cancelButton").hidden=true;state.controller=null;}); }
  function bind() {
    el("loginForm").addEventListener("submit",login); el("logoutButton").addEventListener("click",logout); el("submitButton").addEventListener("click",submit); el("cancelButton").addEventListener("click",cancel); el("removeFileButton").addEventListener("click",clearFile);
    el("dropzone").addEventListener("click",()=>el("fileInput").click()); el("dropzone").addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();el("fileInput").click();}});
    el("fileInput").addEventListener("change",e=>selectFile(e.target.files[0])); ["dragenter","dragover"].forEach(type=>el("dropzone").addEventListener(type,e=>{e.preventDefault();el("dropzone").dataset.active="true";}));
    ["dragleave","drop"].forEach(type=>el("dropzone").addEventListener(type,e=>{e.preventDefault();el("dropzone").dataset.active="false";})); el("dropzone").addEventListener("drop",e=>selectFile(e.dataTransfer.files[0]));
    window.addEventListener("beforeunload",()=>{if(state.previewUrl)URL.revokeObjectURL(state.previewUrl);if(state.controller)state.controller.abort();}); bootstrap();
  }
  return {bind,delayForAttempt,isTerminal,formatBytes,validateFile,splitReportParagraphs,classificationTitle};
})();

if (typeof document !== "undefined") document.addEventListener("DOMContentLoaded", DemoPortal.bind);
if (typeof module !== "undefined" && module.exports) module.exports = DemoPortal;
