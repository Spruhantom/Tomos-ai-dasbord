import { useCallback, useEffect, useState } from 'react';
import { Activity, Search, RefreshCw, Zap } from 'lucide-react';

type Offer = {
 id: number; gpu_name?: string; num_gpus?: number; gpu_ram?: number;
 cpu_cores?: number; cpu_ram?: number; dph_total?: number;
 reliability?: number; geolocation?: string;
};
type Instance = {
 id?: number; machine_id?: number; actual_status?: string; gpu_name?: string;
 num_gpus?: number; dph_total?: number; disk_space?: number;
};
const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export default function CloudGpuPanel() {
 const [configured,setConfigured]=useState(false);
 const [offers,setOffers]=useState<Offer[]>([]);
 const [instances,setInstances]=useState<Instance[]>([]);
 const [gpu,setGpu]=useState('');
 const [vram,setVram]=useState('24');
 const [maxPrice,setMaxPrice]=useState('1.00');
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 const [notice,setNotice]=useState('');

 const refresh=useCallback(async()=>{
  try {
   const status=await fetch(API+'/api/cloud/vast/status');
   const data=await status.json();
   if(!status.ok) throw new Error(data.detail||'Could not read Vast.ai configuration.');
   setConfigured(Boolean(data.configured));
   if(data.configured) {
    const response=await fetch(API+'/api/cloud/vast/instances');
    const payload=await response.json();
    if(!response.ok) throw new Error(payload.detail||'Could not list Vast.ai instances.');
    setInstances(payload.instances||[]);
   } else setInstances([]);
  } catch(e) { setError(e instanceof Error?e.message:'Could not connect to the Vast.ai integration.'); }
 },[]);

 useEffect(()=>{
  void refresh();
  const timer=window.setInterval(()=>void refresh(),15000);
  return ()=>window.clearInterval(timer);
 },[refresh]);

 const search=async()=>{
  setBusy(true);setError('');setNotice('');setOffers([]);
  try {
   const response=await fetch(API+'/api/cloud/vast/offers',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({gpu_name:gpu,min_vram_gb:Number(vram)||0,max_hourly_usd:Number(maxPrice),limit:20})});
   const payload=await response.json();
   if(!response.ok) throw new Error(payload.detail||'GPU search failed.');
   setOffers(payload.offers||[]);
   if(!(payload.offers||[]).length) setNotice('No matching offers. Try a lower VRAM requirement, another GPU name or a higher hourly ceiling.');
  } catch(e) { setError(e instanceof Error?e.message:'GPU search failed.'); }
  finally { setBusy(false); }
 };

 const rent=async(offer:Offer)=>{
  const price=Number(offer.dph_total||0);
  if(!window.confirm('Rent '+(offer.gpu_name||'this GPU')+' for $'+price.toFixed(3)+'/hour? Maximum allowed: $'+Number(maxPrice).toFixed(2)+'/hour. Compute and storage charges may apply.')) return;
  setBusy(true);setError('');setNotice('');
  try {
   const response=await fetch(API+'/api/cloud/vast/launch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({offer_id:offer.id,max_hourly_usd:Number(maxPrice),disk_gb:40,confirm:true})});
   const payload=await response.json();
   if(!response.ok) throw new Error(payload.detail||'GPU rental failed.');
   setNotice('Rental request submitted. Instance ID: '+(payload.result?.new_contract??'check your instances'));
   await refresh();
  } catch(e) { setError(e instanceof Error?e.message:'GPU rental failed.'); }
  finally { setBusy(false); }
 };

 const instanceAction=async(id:number,action:'start'|'stop'|'destroy')=>{
  const message=action==='destroy'?'Destroy this instance permanently? This removes its data and ends ongoing instance billing.':action==='stop'?'Stop this instance? Disk/storage charges may continue.':'Start this instance? Compute billing will resume.';
  if(!window.confirm(message)) return;
  setBusy(true);setError('');setNotice('');
  try {
   const url=API+'/api/cloud/vast/instance'+(action==='destroy'?'':'/'+action);
   const response=await fetch(url,{method:action==='destroy'?'DELETE':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({instance_id:id,confirm:true})});
   const payload=await response.json();
   if(!response.ok) throw new Error(payload.detail||'Instance action failed.');
   setNotice(action==='destroy'?'Instance destroyed.':('Instance '+action+' request submitted.'));
   await refresh();
  } catch(e) { setError(e instanceof Error?e.message:'Instance action failed.'); }
  finally { setBusy(false); }
 };

 return <div className="panel vast-centre">
  <div className="panel-heading">
   <div><div className="panel-icon"><Zap size={18}/></div><div><h3>Cloud GPU Centre · Vast.ai</h3><p>Find and rent remote GPUs when local hardware is not enough</p></div></div>
   <span className="beta-tag">{configured?'CONNECTED':'SETUP REQUIRED'}</span>
  </div>
  <p className="vast-status">{configured?'Vast.ai API key detected on backend. Your key is never sent to this browser.':'Not configured. Set VAST_API_KEY in the backend environment and restart TomOS.'}</p>
  {!configured&&<p className="vast-warning">Create an API key in the Vast.ai console, then configure it as a backend environment variable. Never paste it into this page or commit it to Git.</p>}
  {configured&&<>
   <div className="vast-form">
    <label>GPU model (optional)<input value={gpu} onChange={e=>setGpu(e.target.value)} placeholder="e.g. RTX 4090"/></label>
    <label>Minimum VRAM (GB)<input type="number" min="0" max="2048" value={vram} onChange={e=>setVram(e.target.value)}/></label>
    <label>Maximum hourly price (USD)<input type="number" min="0.01" max="100" step="0.01" value={maxPrice} onChange={e=>setMaxPrice(e.target.value)}/></label>
   </div>
   <button className="hardware-search-button" disabled={busy||Number(maxPrice)<=0} onClick={()=>void search()}>{busy?<RefreshCw size={15} className="spin"/>:<Search size={15}/>} Search verified GPU offers</button>
   {offers.map(offer=><article className="vast-offer" key={offer.id}>
    <div className="vast-offer-head"><h4>{offer.gpu_name||'GPU offer'} × {offer.num_gpus||1}</h4><span className="vast-price">${Number(offer.dph_total||0).toFixed(3)}/hour</span></div>
    <div className="vast-meta"><span>{offer.gpu_ram??'?'} GB VRAM</span><span>{offer.cpu_cores??'?'} CPU cores</span><span>{offer.cpu_ram??'?'} GB system RAM</span><span>Reliability {offer.reliability??'n/a'}</span><span>{offer.geolocation||'Location not supplied'}</span></div>
    <button className="model-small-action" disabled={busy||Number(offer.dph_total||0)>Number(maxPrice)} onClick={()=>void rent(offer)}>Review & rent GPU</button>
   </article>)}
   <div className="hardware-results-title vast-instance-heading"><b>Your Vast.ai instances</b><button className="model-small-action" disabled={busy} onClick={()=>void refresh()}><Activity size={12}/> Refresh</button></div>
   {instances.length===0?<p className="vast-empty">No instances found on the connected Vast.ai account.</p>:instances.map((instance,index)=>{
    const id=Number(instance.id||instance.machine_id);
    const status=String(instance.actual_status||'unknown');
    return <div className="vast-instance" key={id||index}>
     <div className="vast-instance-head"><b>Instance {id||'unknown'}</b><span>{status}</span></div>
     <div className="vast-meta"><span>{instance.gpu_name||'GPU'}</span><span>{instance.num_gpus||1} GPU(s)</span><span>${Number(instance.dph_total||0).toFixed(3)}/hour</span></div>
     <div className="vast-actions">{status==='stopped'?<button className="model-small-action" disabled={busy||!id} onClick={()=>void instanceAction(id,'start')}>Start</button>:<button className="model-small-action" disabled={busy||!id} onClick={()=>void instanceAction(id,'stop')}>Stop</button>}<button className="model-small-action danger" disabled={busy||!id} onClick={()=>void instanceAction(id,'destroy')}>Destroy</button></div>
    </div>;
   })}
   <p className="vast-warning">Stopping can halt compute charges while storage charges continue. Destroy instances when finished. This first version provisions a GPU machine; remote model-serving and TomOS chat connection are a later milestone.</p>
  </>}
  {error&&<div className="provider-notice">{error}</div>}
  {notice&&<div className="provider-notice">{notice}</div>}
 </div>;
}
