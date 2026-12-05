import { useEffect, useState } from 'react';
import CloudGpuPanel from './CloudGpuPanel';
import { Activity, Boxes, BrainCircuit, Check, RefreshCw, Sparkles, Download, ExternalLink, Cpu, HardDrive, Search, Monitor, Zap } from 'lucide-react';

type Model = { id: string; owned_by?: string };
type Provider = { id: string; name: string; connected: boolean; models: Model[]; error?: string | null };
type Hardware = { ram_gb: number; vram_gb: number | null; cpu_cores: number; gpu_name: string; cpu_name: string; platform: string };
type Recommendation = { id: string; url: string; downloads: number; likes: number; parameters_b: number; quantisation: string; estimated_memory_gb: number; fit: string; score: number; gated: boolean };
type ModelFile = { filename: string; size_bytes: number | null; sha256: string | null; download_url: string };
type DownloadRecord = { id: string; model_id: string; filename: string; status: string; downloaded_bytes?: number; total_bytes?: number | null; progress?: number | null; error?: string | null; path?: string; size_bytes?: number };
const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export default function ModelsPanel() {
 const [providers,setProviders]=useState<Provider[]>([]);
 const [selected,setSelected]=useState(()=>localStorage.getItem('tomos-selected-model')||'');
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const [hardware,setHardware]=useState<Hardware>({ram_gb:8,vram_gb:null,cpu_cores:4,gpu_name:'Unknown GPU',cpu_name:'Unknown CPU',platform:navigator.platform||'Unknown'});
 const [hardwareScanned,setHardwareScanned]=useState(false),[recommendations,setRecommendations]=useState<Recommendation[]>([]),[scanBusy,setScanBusy]=useState(false),[scanError,setScanError]=useState(''),[scanNote,setScanNote]=useState('');
 const [expandedModel,setExpandedModel]=useState(''),[modelFiles,setModelFiles]=useState<Record<string,ModelFile[]>>({}),[fileBusy,setFileBusy]=useState(''),[fileError,setFileError]=useState(''),[downloads,setDownloads]=useState<DownloadRecord[]>([]);
 const scanHardware=()=>{
  const nav=navigator as Navigator & {deviceMemory?:number};
  let gpu='GPU details unavailable';
  try{const canvas=document.createElement('canvas');const gl=canvas.getContext('webgl') as WebGLRenderingContext|null;const ext=gl?.getExtension('WEBGL_debug_renderer_info');if(gl&&ext)gpu=String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)||gpu);else if(gl)gpu='Graphics device detected (details hidden by browser)';}catch{/* WebGL can be disabled by privacy settings. */}
  setHardware(current=>({...current,ram_gb:nav.deviceMemory||current.ram_gb,cpu_cores:navigator.hardwareConcurrency||current.cpu_cores,gpu_name:gpu,platform:navigator.platform||current.platform}));
  setHardwareScanned(true);
  setScanNote(nav.deviceMemory?'Browser reported an approximate memory class. Enter exact installed RAM and dedicated GPU memory below for a better match.':'Your browser hides installed RAM. Enter your PC specifications below; CPU cores and available GPU name were checked where permitted.');
 };
 const findModels=async()=>{
  setScanBusy(true);setScanError('');setRecommendations([]);
  try{const response=await fetch(API+'/api/models/recommend',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(hardware)});const payload=await response.json();if(!response.ok)throw new Error(payload.detail||'Could not search Hugging Face.');setRecommendations(payload.recommendations||[]);setScanNote(payload.note||'Estimates only.');if(!(payload.recommendations||[]).length)setScanError('No suitable GGUF models were found in the current Hugging Face search. Try entering more accurate RAM/VRAM details or retry later.');}
  catch(e){setScanError(e instanceof Error?e.message:'Model search failed. Check your internet connection and try again.');}
  finally{setScanBusy(false);}
 };
 const refreshDownloads=async()=>{try{const response=await fetch(API+'/api/models/downloads');const payload=await response.json();if(response.ok)setDownloads(payload.downloads||[]);}catch{/* Keep last known download state visible during a transient connection error. */}};
 const browseModelFiles=async(modelId:string)=>{if(expandedModel===modelId){setExpandedModel('');return;}setExpandedModel(modelId);setFileError('');if(modelFiles[modelId])return;setFileBusy(modelId);try{const response=await fetch(API+'/api/models/files',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model_id:modelId})});const payload=await response.json();if(!response.ok)throw new Error(payload.detail||'Could not list model files.');setModelFiles(current=>({...current,[modelId]:payload.files||[]}));if(!(payload.files||[]).length)setFileError('No individual GGUF files were listed for this repository.');}catch(e){setFileError(e instanceof Error?e.message:'Could not list model files.');}finally{setFileBusy('');}};
 const beginModelDownload=async(modelId:string,file:ModelFile)=>{setFileError('');setFileBusy(modelId+'/'+file.filename);try{const response=await fetch(API+'/api/models/download',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model_id:modelId,filename:file.filename,sha256:file.sha256||undefined})});const payload=await response.json();if(!response.ok)throw new Error(payload.detail||'Could not start download.');await refreshDownloads();}catch(e){setFileError(e instanceof Error?e.message:'Could not start model download.');}finally{setFileBusy('');}};
 const stopModelDownload=async(id:string)=>{try{const response=await fetch(API+'/api/models/downloads/'+encodeURIComponent(id),{method:'DELETE'});if(!response.ok){const payload=await response.json();throw new Error(payload.detail||'Could not cancel download.');}await refreshDownloads();}catch(e){setFileError(e instanceof Error?e.message:'Could not cancel download.');}};
 const removeModelFile=async(item:DownloadRecord)=>{if(!window.confirm('Delete '+item.filename+' from this PC?'))return;try{const response=await fetch(API+'/api/models/files',{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({model_id:item.model_id,filename:item.filename})});if(!response.ok){const payload=await response.json();throw new Error(payload.detail||'Could not delete model file.');}await refreshDownloads();}catch(e){setFileError(e instanceof Error?e.message:'Could not delete model file.');}};
 useEffect(()=>{void refreshDownloads();const timer=window.setInterval(()=>{void refreshDownloads();},2500);return()=>window.clearInterval(timer);},[]);
 const refresh=async()=>{
  setBusy(true);setError('');
  try{
   const response=await fetch(API+'/api/providers');const payload=await response.json();
   if(!response.ok)throw new Error(payload.detail||'Could not load provider status.');
   const list:Provider[]=payload.providers||[];setProviders(list);
   const current=selected.includes('::')?selected:'lm-studio::'+selected;
   const [providerId,modelId]=current.split('::',2);
   const stillAvailable=list.find(p=>p.id===providerId)?.models.some(m=>m.id===modelId);
   const first=list.find(p=>p.connected&&p.models.length);
   if(!stillAvailable&&first)setSelected(first.id+'::'+first.models[0].id);
   if(!list.some(p=>p.connected))setError('No providers are currently reachable. Start LM Studio or Ollama, or configure OPENAI_API_KEY on the backend.');
  }catch(e){setError(e instanceof Error?e.message:'Could not contact backend.');}
  finally{setBusy(false);}
 };
 useEffect(()=>{void refresh();const sync=()=>void refresh();window.addEventListener('tomos-providers-refresh',sync);return()=>window.removeEventListener('tomos-providers-refresh',sync);},[]);
 useEffect(()=>{localStorage.setItem('tomos-selected-model',selected);window.dispatchEvent(new CustomEvent('tomos-model-selected',{detail:selected}));},[selected]);
 const [providerId,modelId]=selected.includes('::')?selected.split('::',2):['lm-studio',selected];
 const chosen=providers.find(p=>p.id===providerId);
 return <section className="provider-layout">
  <CloudGpuPanel />
  <div className="panel provider-card">
   <div className="provider-title"><div className="provider-logo"><BrainCircuit size={24}/></div><div><h2>AI providers</h2><p>Local and cloud model connections</p></div><span className="connection-pill">{providers.filter(p=>p.connected).length} ONLINE</span></div>
   <p className="provider-description">Connect to local inference servers or a cloud model provider. Credentials remain on the backend.</p>
   {providers.map(p=><div className="provider-meta provider-status-row" key={p.id}><span><b>{p.name}</b><small>{p.id==='lm-studio'?'OpenAI-compatible local server':p.id==='ollama'?'Local Ollama runtime':'Cloud API'}</small></span><span className={p.connected?'provider-state online':'provider-state'}>{p.connected?'Connected':'Unavailable'}</span></div>)}
   {error&&<div className="provider-notice">{error}</div>}
   <div className="provider-actions"><button className="hero-button" onClick={()=>void refresh()} disabled={busy}>{busy?<RefreshCw size={16} className="spin"/>:<Activity size={16}/>} {busy?'Checking…':'Refresh providers'}</button></div>
  </div>
  <div className="panel model-list-card">
   <div className="panel-heading"><div><div className="panel-icon"><Boxes size={18}/></div><div><h3>Choose your AI model</h3><p>Available models across connected providers</p></div></div><span className="beta-tag">{providers.reduce((n,p)=>n+p.models.length,0)} MODELS</span></div>
   {providers.filter(p=>p.models.length).map(p=><div className="provider-model-group" key={p.id}><div className="provider-group-title">{p.name}<span>{p.models.length}</span></div>{p.models.map(model=>{const value=p.id+'::'+model.id;return <button key={value} className={selected===value?'model-row selected':'model-row'} onClick={()=>setSelected(value)}><span className="model-symbol"><BrainCircuit size={17}/></span><span className="model-info"><b>{model.id}</b><small>{p.name} · {model.owned_by||'Available model'}</small></span><span className="model-select">{selected===value?<><Check size={15}/> Selected</>:'Select'}</span></button>;})}</div>)}
   {!providers.some(p=>p.models.length)&&<div className="empty-models"><Boxes size={27}/><b>No models discovered yet</b><p>Start LM Studio or Ollama and load a model. OpenAI models appear after an API key is configured on the backend.</p></div>}
   <div className="model-footer">Selected: <b>{chosen?.name||'No provider'} / {modelId||'No model'}</b></div>
  </div>
  <div className="panel hardware-model-panel">
   <div className="panel-heading"><div><div className="panel-icon"><Monitor size={18}/></div><div><h3>Find a model for this PC</h3><p>Check hardware, then search Hugging Face for suitable local LLM downloads</p></div></div><span className="beta-tag">HARDWARE MATCH</span></div>
   <div className="hardware-intro"><p>TomOS checks the browser-visible hardware details, then searches public Hugging Face GGUF models and estimates which quantised models should fit your memory budget.</p><button className="hero-button" onClick={scanHardware}><Cpu size={15}/> {hardwareScanned?'Rescan this PC':'Scan this PC'}</button></div>
   <div className="hardware-fields">
    <label>System RAM (GB)<input type="number" min="1" max="2048" step="1" value={hardware.ram_gb} onChange={e=>setHardware({...hardware,ram_gb:Number(e.target.value)})}/></label>
    <label>Dedicated GPU VRAM (GB)<input type="number" min="0" max="2048" step="1" placeholder="Unknown / integrated" value={hardware.vram_gb??''} onChange={e=>setHardware({...hardware,vram_gb:e.target.value===''?null:Number(e.target.value)})}/></label>
    <label>CPU threads / cores<input type="number" min="1" max="1024" value={hardware.cpu_cores} onChange={e=>setHardware({...hardware,cpu_cores:Number(e.target.value)})}/></label>
    <label>GPU model<input type="text" maxLength={200} value={hardware.gpu_name} onChange={e=>setHardware({...hardware,gpu_name:e.target.value})}/></label>
   </div>
   <div className="hardware-detected"><span><HardDrive size={13}/> {hardware.platform}</span><span><Cpu size={13}/> {hardware.cpu_cores} threads reported</span><span><Zap size={13}/> {hardware.gpu_name}</span></div>
   {scanNote&&<p className="hardware-note">{scanNote}</p>}
   <button className="hardware-search-button" onClick={()=>void findModels()} disabled={scanBusy||hardware.ram_gb<=0||hardware.cpu_cores<=0}>{scanBusy?<RefreshCw size={15} className="spin"/>:<Search size={15}/>} {scanBusy?'Searching Hugging Face…':'Find recommended local models'}</button>
   {scanError&&<div className="provider-notice">{scanError}</div>}
   {recommendations.length>0&&<div className="hardware-results"><div className="hardware-results-title"><b>Recommended downloads</b><span>{recommendations.length} matches from Hugging Face</span></div>
    {recommendations.map((model,index)=><article className="hardware-model-result" key={model.id}><div className="hardware-result-top"><span className="hardware-rank">#{index+1}</span><span className={model.score>=70?'hardware-fit good':model.score>=35?'hardware-fit caution':'hardware-fit poor'}>{model.fit}</span></div><h4>{model.id}</h4><div className="hardware-result-meta"><span>{model.parameters_b}B parameters</span><span>{model.quantisation}</span><span>~{model.estimated_memory_gb} GB memory</span><span>{model.downloads.toLocaleString()} downloads</span></div><div className="model-card-actions"><a href={model.url} target="_blank" rel="noreferrer"><ExternalLink size={13}/> Model card</a><button className="model-small-action" onClick={()=>void browseModelFiles(model.id)}><Download size={13}/> {expandedModel===model.id?'Hide files':'Choose GGUF file'}</button></div>{expandedModel===model.id&&<div className="model-file-list">{fileBusy===model.id?<small>Loading repository files…</small>:(modelFiles[model.id]||[]).map(file=><div className="model-file-choice" key={file.filename}><span><b>{file.filename}</b><small>{file.size_bytes?((file.size_bytes/1024**3).toFixed(2)+' GB'):'Size unavailable'}{file.sha256?' · SHA-256 available':''}</small></span><button className="model-small-action" disabled={fileBusy===model.id+'/'+file.filename} onClick={()=>void beginModelDownload(model.id,file)}>{fileBusy===model.id+'/'+file.filename?'Starting…':'Download'}</button></div>)}</div>}{model.gated&&<small>This repository may require Hugging Face access approval.</small>}</article>)}
   </div>}
   {fileError&&<div className="provider-notice">{fileError}</div>}
   {downloads.length>0&&<div className="local-model-library"><div className="hardware-results-title"><b>Local model downloads</b><span>Stored on this PC</span></div>{downloads.map(item=><div className="local-model-row" key={item.id||item.model_id+'/'+item.filename}><div className="local-model-row-title"><b>{item.filename}</b><span>{item.status}</span></div><small>{item.model_id} · {item.status==='installed'||item.status==='completed'?((item.size_bytes||item.downloaded_bytes||0)/1024/1024).toFixed(0)+' MB':((item.downloaded_bytes||0)/1024/1024).toFixed(0)+' MB downloaded'}</small>{item.status==='downloading'&&<><div className="model-download-track"><span style={{width:(item.progress??0)+'%'}}/></div><button className="model-small-action" onClick={()=>void stopModelDownload(item.id)}>Cancel download</button></>}{item.status==='failed'&&<small className="model-download-error">{item.error}</small>}{(item.status==='installed'||item.status==='completed')&&<button className="model-small-action danger" onClick={()=>void removeModelFile(item)}>Delete local file</button>}</div>)}</div>}
   <p className="hardware-disclaimer">Hardware detection is browser-limited: installed RAM is approximate or hidden, and browsers do not expose reliable GPU VRAM. Enter exact RAM/VRAM manually when possible. Model memory estimates are not benchmarks and leave headroom for the OS; context length, runtime, other apps and quantisation can change actual requirements. Downloaded files are stored in the backend's local model directory and are not automatically loaded or executed.</p>
  </div>
  <div className="provider-help"><Sparkles size={17}/><div><b>Provider setup</b><p>LM Studio: start its Local Server. Ollama: run <code>ollama pull llama3.2</code>. OpenAI: set OPENAI_API_KEY in the backend environment and restart the API. Never put API keys in frontend settings.</p></div></div>
  <div className="voice-module-section">
   <div className="voice-module-heading"><div><div className="eyebrow"><Sparkles size={13}/> OFFLINE VOICE OPTIONS</div><h2>Voice-to-text modules</h2><p>Free engines and model downloads. They run locally after setup; live cockpit integration is the next development step.</p></div><span className="beta-tag">OPTIONAL DOWNLOADS</span></div>
   <div className="voice-module-grid">
    <article className="voice-module-card recommended"><div className="voice-module-top"><span className="voice-module-icon"><Activity size={19}/></span><span className="connection-pill">RECOMMENDED</span></div><h3>Moonshine Voice · Tiny Streaming</h3><p>Low-latency English speech recognition that can produce partial text while you speak. Runs on-device, with no API key or cloud service.</p><div className="voice-module-meta"><span>34M parameters</span><span>MIT licence</span><span>English</span></div><div className="voice-module-actions"><a href="https://pypi.org/project/moonshine-voice/" target="_blank" rel="noreferrer"><Download size={14}/> Get module <ExternalLink size={12}/></a><code>pip install moonshine-voice</code></div><small>Install the runtime package; it fetches the selected model on first use. <a href="https://moonshine-voice.readthedocs.io/" target="_blank" rel="noreferrer">Setup guide</a></small></article>
    <article className="voice-module-card"><div className="voice-module-top"><span className="voice-module-icon"><BrainCircuit size={19}/></span><span className="module-size">75 MiB</span></div><h3>Whisper.cpp · Tiny</h3><p>Compact multilingual speech model for a broad range of languages. A useful fallback where language flexibility matters more than streaming partials.</p><div className="voice-module-meta"><span>Multilingual</span><span>MIT</span><span>CPU capable</span></div><div className="voice-module-actions"><a href="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.bin" target="_blank" rel="noreferrer"><Download size={14}/> Download model <ExternalLink size={12}/></a></div><small>Requires the <a href="https://github.com/ggml-org/whisper.cpp" target="_blank" rel="noreferrer">whisper.cpp runtime</a>.</small></article>
    <article className="voice-module-card"><div className="voice-module-top"><span className="voice-module-icon"><Activity size={19}/></span><span className="module-size">~40 MB</span></div><h3>VOSK · Small English</h3><p>Very lightweight offline recogniser for modest CPUs. This listed small English model is US English, not a British English model.</p><div className="voice-module-meta"><span>English (US)</span><span>Apache 2.0</span><span>CPU / offline</span></div><div className="voice-module-actions"><a href="https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip" target="_blank" rel="noreferrer"><Download size={14}/> Download model <ExternalLink size={12}/></a></div><small>Requires the <a href="https://github.com/alphacep/vosk-api" target="_blank" rel="noreferrer">VOSK runtime</a>.</small></article>
   </div>
   <p className="voice-module-footnote">Downloads are hosted by their upstream projects. Check each project's current licence and hardware requirements before installation. TomOS does not upload microphone audio to these providers.</p>
  </div>
 </section>;
}
