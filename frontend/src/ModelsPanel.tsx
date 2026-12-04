import { useEffect, useState } from 'react';
import { Activity, Boxes, BrainCircuit, Check, RefreshCw, Sparkles } from 'lucide-react';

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
 </section>;
}
