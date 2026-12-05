import { useEffect, useState } from 'react';
import { Activity, Boxes, BrainCircuit, Check, RefreshCw, Sparkles, Download, ExternalLink } from 'lucide-react';

type Model = { id: string; owned_by?: string };
type Provider = { id: string; name: string; connected: boolean; models: Model[]; error?: string | null };
const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export default function ModelsPanel() {
 const [providers,setProviders]=useState<Provider[]>([]);
 const [selected,setSelected]=useState(()=>localStorage.getItem('tomos-selected-model')||'');
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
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
 useEffect(()=>{void refresh();},[]);
 useEffect(()=>{localStorage.setItem('tomos-selected-model',selected);window.dispatchEvent(new CustomEvent('tomos-model-selected',{detail:selected}));},[selected]);
 const [providerId,modelId]=selected.includes('::')?selected.split('::',2):['lm-studio',selected];
 const chosen=providers.find(p=>p.id===providerId);
 return <section className="provider-layout">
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
