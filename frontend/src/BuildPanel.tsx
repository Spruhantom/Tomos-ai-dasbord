import { useEffect, useState } from 'react';
import { Activity, ArrowDown, ArrowUp, Bot, Boxes, Check, CirclePlay, GitBranch, GripVertical, Plus, Save, Sparkles, Trash2, Workflow, X } from 'lucide-react';

type Agent = { id: string; name: string; role: string; instructions: string; provider: string; model: string; skill_ids?: string[] };
type Node = { id: string; type: 'prompt' | 'agent' | 'output' | 'branch' | 'end'; title: string; prompt: string; agent_id: string; condition?: string; true_next?: string | null; false_next?: string | null };
type ExecutionStep = { node_id: string; type: Node['type']; title?: string; status: string; output: string; duration_ms?: number; condition?: string; matched?: boolean; selected_next?: string | null };
type RunRecord = { id: string; workflow_id?: string; name: string; status: string; result: string; at: string; nodes?: ExecutionStep[] };
type SavedWorkflow = { id: string; name: string; input: string; nodes: Node[]; created_at: string; updated_at: string };
type Skill = { id: string; name: string; description: string; instructions: string; status: 'pending' | 'active' };
const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const defaults: Node[] = [
 { id:'step-1',type:'prompt',title:'Prepare the task',prompt:'Understand the request and identify the key requirements.',agent_id:'' },
 { id:'step-2',type:'agent',title:'Specialist agent',prompt:'',agent_id:'' },
 { id:'step-3',type:'output',title:'Final result',prompt:'',agent_id:'' },
];
const makeId=()=>`node-${Date.now()}-${Math.random().toString(36).slice(2,6)}`;
export default function BuildPanel({ mode, selectedModel }: { mode: 'workflows' | 'agents'; selectedModel: string }) {
 const [agents,setAgents]=useState<Agent[]>([]);
 const [skills,setSkills]=useState<Skill[]>([]);
 const [skillTask,setSkillTask]=useState('');
 const [skillBusy,setSkillBusy]=useState(false);
 const [selectedSkillIds,setSelectedSkillIds]=useState<string[]>([]);
 const [pendingSkillAgents,setPendingSkillAgents]=useState<Record<string,string>>({});
 const [loading,setLoading]=useState(false);
 const [error,setError]=useState('');
 const [notice,setNotice]=useState('');
 const [agentName,setAgentName]=useState('');
 const [agentRole,setAgentRole]=useState('');
 const [instructions,setInstructions]=useState('');
 const [task,setTask]=useState<Record<string,string>>({});
 const [agentResults,setAgentResults]=useState<Record<string,string>>({});
 const [nodes,setNodes]=useState<Node[]>(()=>{try{return JSON.parse(localStorage.getItem('tomos-workflow-nodes')||'null')||defaults;}catch{return defaults;}});
 const [workflowId,setWorkflowId]=useState(()=>localStorage.getItem('tomos-workflow-id')||('workflow-'+Date.now()+'-'+Math.random().toString(36).slice(2,7)));
 const [workspaceReady,setWorkspaceReady]=useState(false);
 const [savedWorkflows,setSavedWorkflows]=useState<SavedWorkflow[]>([]);
 const [workflowInput,setWorkflowInput]=useState('');
 const [workflowName,setWorkflowName]=useState('My first workflow');
 const [workflowResult,setWorkflowResult]=useState('');
 const [executionSteps,setExecutionSteps]=useState<ExecutionStep[]>([]);
 const [runs,setRuns]=useState<RunRecord[]>(()=>{try{return JSON.parse(localStorage.getItem('tomos-workflow-runs')||'[]');}catch{return [];}});
 const [busyId,setBusyId]=useState('');
 const [newType,setNewType]=useState<'prompt'|'agent'|'output'|'branch'|'end'>('prompt');
 const [draggedIndex,setDraggedIndex]=useState<number|null>(null);
 const [agentProvider,agentModel]=selectedModel.includes('::')?selectedModel.split('::',2):['lm-studio',selectedModel];
 const loadAgents=async()=>{
  setLoading(true);setError('');
  try{const r=await fetch(API+'/api/agents');if(!r.ok)throw new Error('Could not load agents.');const data=await r.json();setAgents(data.agents||[]);}
  catch(e){setError(e instanceof Error?e.message:'Backend unavailable.');}
  finally{setLoading(false);}
 };
 const loadSkills=async()=>{try{const r=await fetch(API+'/api/skills');if(!r.ok)throw new Error('Could not load skills.');const data=await r.json();setSkills(data.skills||[]);}catch(e){setError(e instanceof Error?e.message:'Could not load skills.');}};
 const draftSkill=async()=>{
  if(skillTask.trim().length<10)return setError('Describe the missing capability in at least 10 characters.');
  if(!selectedModel)return setError('Select a model before generating a skill draft.');
  setSkillBusy(true);setError('');setNotice('');
  try{const r=await fetch(API+'/api/skills/draft',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({task:skillTask,provider:agentProvider,model:agentModel,skill_ids:selectedSkillIds})});const data=await r.json();if(!r.ok)throw new Error(data.detail||'Could not generate skill draft.');setSkills(old=>[data,...old]);setSkillTask('');setNotice('Skill draft created. Review it and approve it before use.');}
  catch(e){setError(e instanceof Error?e.message:'Could not generate skill draft.');}
  finally{setSkillBusy(false);}
 };
 const approveSkill=async(id:string)=>{
  try{const agentId=pendingSkillAgents[id];const r=await fetch(API+'/api/skills/'+id+'/approve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(agentId?{agent_id:agentId}:{})});const data=await r.json();if(!r.ok)throw new Error(data.detail||'Could not approve skill.');setSkills(old=>old.map(skill=>skill.id===id?data:skill));if(agentId){setAgents(old=>old.map(agent=>agent.id===agentId?{...agent,skill_ids:[...(agent.skill_ids||[]),id]}:agent));setPendingSkillAgents(old=>{const next={...old};delete next[id];return next;});}setNotice(agentId?'Skill approved and assigned to the requesting agent.':'Skill approved. It is now available for agent assignment.');}
  catch(e){setError(e instanceof Error?e.message:'Could not approve skill.');}
 };
 const loadWorkflowWorkspace=async()=>{
  try{
   const workflowResponse=await fetch(API+'/api/workspace/workflows');
   if(!workflowResponse.ok)throw new Error('Could not load saved workflows.');
   const workflowData=await workflowResponse.json();
   const saved:SavedWorkflow[]=workflowData.workflows||[];setSavedWorkflows(saved);
   if(saved.length){const active=saved[0];setWorkflowId(active.id);setWorkflowName(active.name);setWorkflowInput(active.input||'');setNodes(active.nodes||defaults);const history=await fetch(API+'/api/workspace/workflows/runs?workflow_id='+encodeURIComponent(active.id)+'&limit=20');if(history.ok){const runData=await history.json();setRuns(runData.runs||[]);}}else{setRuns([]);}
  }catch(e){setError(e instanceof Error?e.message:'Could not load saved workflows.');}
  finally{setWorkspaceReady(true);}
 };
 const createWorkflow=()=>{setWorkflowId('workflow-'+Date.now()+'-'+Math.random().toString(36).slice(2,7));setWorkflowName('New workflow');setWorkflowInput('');setNodes(defaults);setRuns([]);setWorkflowResult('');setExecutionSteps([]);};
 const selectWorkflow=(id:string)=>{
  const selected=savedWorkflows.find(item=>item.id===id);if(!selected)return;
  setWorkflowId(selected.id);setWorkflowName(selected.name);setWorkflowInput(selected.input||'');setNodes(selected.nodes||defaults);setWorkflowResult('');
  void fetch(API+'/api/workspace/workflows/runs?workflow_id='+encodeURIComponent(selected.id)+'&limit=20').then(r=>r.json()).then(data=>setRuns(data.runs||[])).catch(()=>setError('Could not load workflow run history.'));
 };
 useEffect(()=>{void loadAgents();void loadSkills();void loadWorkflowWorkspace();},[]);
 useEffect(()=>{localStorage.setItem('tomos-workflow-nodes',JSON.stringify(nodes));},[nodes]);
 useEffect(()=>{localStorage.setItem('tomos-workflow-runs',JSON.stringify(runs.slice(0,20)));},[runs]);
 useEffect(()=>{localStorage.setItem('tomos-workflow-id',workflowId);},[workflowId]);
 useEffect(()=>{
  if(!workspaceReady||mode!=='workflows')return;
  const timeout=window.setTimeout(async()=>{
   try{
    const response=await fetch(API+'/api/workspace/workflows',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:workflowId,name:workflowName,input:workflowInput,nodes})});
    const data=await response.json();if(!response.ok)throw new Error(data.detail||'Could not save workflow.');
    setSavedWorkflows(current=>[data.workflow,...current.filter(item=>item.id!==data.workflow.id)]);
   }catch(e){setError(e instanceof Error?e.message:'Could not save workflow.');}
  },500);
  return ()=>window.clearTimeout(timeout);
 },[workspaceReady,mode,workflowId,workflowName,workflowInput,nodes]);
 const createAgent=async()=>{
  if(!agentName.trim()||!agentRole.trim()||!instructions.trim())return setError('Complete the agent name, role and instructions.');
  if(!selectedModel)return setError('Select a model in Models & providers first.');
  setBusyId('create');setError('');setNotice('');
  try{const r=await fetch(API+'/api/agents',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:agentName,role:agentRole,instructions,provider:agentProvider,model:agentModel,skill_ids:selectedSkillIds})});const data=await r.json();if(!r.ok)throw new Error(data.detail||'Could not create agent.');setAgents(a=>[...a,data]);setAgentName('');setAgentRole('');setInstructions('');setSelectedSkillIds([]);setNotice('Agent created and ready to work.');}
  catch(e){setError(e instanceof Error?e.message:'Could not create agent.');}
  finally{setBusyId('');}
 };
 const deleteAgent=async(id:string)=>{
  try{const r=await fetch(API+'/api/agents/'+id,{method:'DELETE'});if(!r.ok)throw new Error('Could not delete agent.');setAgents(a=>a.filter(x=>x.id!==id));setNodes(n=>n.map(x=>x.agent_id===id?{...x,agent_id:''}:x));}
  catch(e){setError(e instanceof Error?e.message:'Could not delete agent.');}
 };
 const runAgent=async(agent:Agent)=>{
  if(!task[agent.id]?.trim())return setError('Enter a task for '+agent.name+'.');
  if(task[agent.id].trim().length<10)return setError('Enter at least 10 characters so the agent can check its required capabilities.');
  setBusyId(agent.id);setError('');setNotice('');
  try{
   const prepare=await fetch(API+'/api/agents/'+agent.id+'/prepare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({task:task[agent.id]})});
   const readiness=await prepare.json();if(!prepare.ok)throw new Error(readiness.detail||'Could not check agent capabilities.');
   if(readiness.status==='skill_draft_pending_approval'){const draft=readiness.draft;setSkills(old=>[draft,...old.filter(skill=>skill.id!==draft.id)]);setPendingSkillAgents(old=>({...old,[draft.id]:agent.id}));setNotice(agent.name+' needs a new capability. Review and approve the generated skill before running this task.');return;}
   if(readiness.assigned_skill){const skill=readiness.assigned_skill;setAgents(old=>old.map(item=>item.id===agent.id?{...item,skill_ids:[...new Set([...(item.skill_ids||[]),skill.id])]}:item));}
   const r=await fetch(API+'/api/agents/'+agent.id+'/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({task:task[agent.id]})});const data=await r.json();if(!r.ok)throw new Error(data.detail||'Agent run failed.');setAgentResults(x=>({...x,[agent.id]:data.result||'(No response text returned)'}));
  }
  catch(e){setError(e instanceof Error?e.message:'Agent run failed.');}
  finally{setBusyId('');}
 };
 const addNode=()=>setNodes(n=>[...n.slice(0,-1),{id:makeId(),type:newType,title:newType==='prompt'?'New prompt':newType==='agent'?'Run an agent':newType==='branch'?'Check a condition':newType==='end'?'End this path':'Output',prompt:newType==='prompt'?'Add instructions for this step.':'',agent_id:'',condition:'approved',true_next:null,false_next:null},...n.slice(-1)]);
 const updateNode=(id:string,patch:Partial<Node>)=>setNodes(n=>n.map(x=>x.id===id?{...x,...patch}:x));
 const moveNode=(index:number,delta:number)=>setNodes(n=>{const target=index+delta;if(target<0||target>=n.length)return n;const copy=[...n];[copy[index],copy[target]]=[copy[target],copy[index]];return copy;});
 const runWorkflow=async()=>{
  if(!nodes.length)return setError('Add at least one workflow step.');
  if(nodes.some(n=>n.type==='agent'&&!n.agent_id))return setError('Choose an agent for every agent step.');
  setBusyId('workflow');setError('');setWorkflowResult('');setExecutionSteps([]);
  try{
   const r=await fetch(API+'/api/workspace/workflows/'+encodeURIComponent(workflowId)+'/run/stream',{method:'POST',headers:{'Content-Type':'application/json','Accept':'text/event-stream'},body:JSON.stringify({name:workflowName,input:workflowInput,nodes})});
   if(!r.ok){const failure=await r.json().catch(()=>({}));throw new Error(failure.detail||'Workflow execution failed.');}
   if(!r.body)throw new Error('This browser does not support streamed workflow responses.');
   const reader=r.body.getReader();const decoder=new TextDecoder();let buffer='';let completed=false;
   const handleEvent=(event:{event:string;node_id?:string;type?:Node['type'];title?:string;node?:ExecutionStep;result?:string;nodes?:ExecutionStep[];run?:RunRecord;message?:string})=>{
    if(event.event==='node_started'&&event.node_id){setExecutionSteps(current=>[...current.filter(step=>step.node_id!==event.node_id),{node_id:event.node_id!,type:event.type||'output',title:event.title,status:'running',output:''}]);}
    else if(event.event==='node_completed'&&event.node){setExecutionSteps(current=>[...current.filter(step=>step.node_id!==event.node!.node_id),event.node!]);}
    else if(event.event==='node_failed'&&event.node_id){setExecutionSteps(current=>[...current.filter(step=>step.node_id!==event.node_id),{node_id:event.node_id!,type:event.type||'output',title:event.title,status:'failed',output:event.message||'Step failed.'}]);}
    else if(event.event==='completed'){completed=true;const result=String(event.result||'Workflow completed with no text output.');const trace:ExecutionStep[]=event.nodes||[];setWorkflowResult(result);setExecutionSteps(trace);setRuns(old=>[event.run||{id:makeId(),workflow_id:workflowId,name:workflowName,status:'completed',result,at:new Date().toLocaleString('en-GB'),nodes:trace},...old].slice(0,20));}
    else if(event.event==='error')throw new Error(event.message||'Workflow execution failed.');
   };
   while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});const blocks=buffer.split('\n\n');buffer=blocks.pop()||'';for(const block of blocks){const line=block.split('\n').find(part=>part.startsWith('data:'));if(line)handleEvent(JSON.parse(line.slice(5).trim()));}}
   if(buffer.trim()){const line=buffer.split('\n').find(part=>part.startsWith('data:'));if(line)handleEvent(JSON.parse(line.slice(5).trim()));}
   if(!completed)throw new Error('Workflow stream ended before a completion event was received.');
  }catch(e){setError(e instanceof Error?e.message:'Workflow execution failed.');}
  finally{setBusyId('');}
 };
 if(mode==='agents')return <section className="builder-layout">
  <div className="builder-intro"><div><div className="eyebrow"><Bot size={14}/> YOUR SPECIALIST WORKFORCE</div><h2>Build your AI team.</h2><p>Create focused agents with their own role, instructions and selected model.</p></div><span className="builder-count">{agents.length} AGENTS</span></div>
  <div className="builder-columns">
   <div className="panel builder-form"><div className="panel-heading"><div><div className="panel-icon"><Plus size={18}/></div><div><h3>Create an agent</h3><p>Give your assistant a clear speciality</p></div></div></div>
    <label>Agent name<input value={agentName} onChange={e=>setAgentName(e.target.value)} placeholder="e.g. Research analyst"/></label>
    <label>Specialist role<input value={agentRole} onChange={e=>setAgentRole(e.target.value)} placeholder="e.g. Research and fact checking"/></label>
    <label>Instructions<textarea value={instructions} onChange={e=>setInstructions(e.target.value)} rows={5} placeholder="Describe the agent's responsibilities, approach and boundaries…"/></label>
    <div className="skill-assignment"><b>Approved skills</b>{skills.filter(skill=>skill.status==='active').length?skills.filter(skill=>skill.status==='active').map(skill=><label key={skill.id}><input type="checkbox" checked={selectedSkillIds.includes(skill.id)} onChange={e=>setSelectedSkillIds(ids=>e.target.checked?[...ids,skill.id]:ids.filter(id=>id!==skill.id))}/><span>{skill.name}</span></label>):<small>Approve a skill below to make it available here.</small>}</div>
    <div className="builder-model">Model assignment <b>{selectedModel?selectedModel.replace('::',' / '):'Select a model first'}</b></div>
    <button className="hero-button" onClick={()=>void createAgent()} disabled={busyId==='create'}><Plus size={16}/>{busyId==='create'?'Creating…':'Create agent'}</button>
   </div>
   <div className="panel agent-list"><div className="panel-heading"><div><div className="panel-icon"><Boxes size={18}/></div><div><h3>Your agents</h3><p>Run a task with a specialist</p></div></div><button className="subtle-button" onClick={()=>void loadAgents()}><Activity size={14}/> Refresh</button></div>
    {loading&&<p className="builder-muted">Loading agents…</p>}
    {!loading&&!agents.length&&<div className="builder-empty"><Bot size={28}/><b>Your AI team starts here</b><p>Create your first agent to give it a dedicated role and instructions.</p></div>}
    {agents.map(agent=><article className="agent-card" key={agent.id}><div className="agent-card-head"><div className="agent-avatar"><Bot size={18}/></div><div className="agent-card-title"><b>{agent.name}</b><small>{agent.role}</small></div><button className="danger-icon" onClick={()=>void deleteAgent(agent.id)} title="Delete agent"><Trash2 size={15}/></button></div><p className="agent-instructions">{agent.instructions}</p>{(agent.skill_ids?.length ?? 0)>0&&<div className="agent-skills"><b>Skills</b>{(agent.skill_ids ?? []).map(id=><span key={id}>{skills.find(skill=>skill.id===id)?.name||'Approved skill'}</span>)}</div>}<div className="agent-model-line">{agent.provider} · {agent.model}</div><textarea rows={2} value={task[agent.id]||''} onChange={e=>setTask(t=>({...t,[agent.id]:e.target.value}))} placeholder="Give this agent a task…"/><button className="run-agent-button" onClick={()=>void runAgent(agent)} disabled={busyId===agent.id}><CirclePlay size={15}/>{busyId===agent.id?'Working…':'Run agent'}</button>{agentResults[agent.id]&&<div className="agent-output"><b>Latest result</b><p>{agentResults[agent.id]}</p></div>}</article>)}
   </div>
  </div>
  <div className="panel skill-studio">
   <div className="panel-heading"><div><div className="panel-icon"><Sparkles size={18}/></div><div><h3>Self-extending skills</h3><p>Ask AI to draft a missing capability for review</p></div></div><button className="subtle-button" onClick={()=>void loadSkills()}><Activity size={14}/> Refresh</button></div>
   <label>What capability is missing?<textarea rows={3} value={skillTask} onChange={e=>setSkillTask(e.target.value)} placeholder="Describe what you want an agent to be able to do…"/></label>
   <button className="hero-button" onClick={()=>void draftSkill()} disabled={skillBusy}><Sparkles size={16}/>{skillBusy?'Drafting skill…':'Generate skill draft'}</button>
   <p className="builder-footnote">Drafts contain model instructions only. They cannot run code or access tools, and remain inactive until you approve them.</p>
   <div className="skill-list">{skills.map(skill=><article className="agent-card" key={skill.id}><div className="agent-card-head"><div className="agent-avatar"><Sparkles size={17}/></div><div className="agent-card-title"><b>{skill.name}</b><small>{skill.description}</small></div><span className={skill.status==='active'?'run-complete':'beta-tag'}>{skill.status==='active'?'APPROVED':'PENDING'}</span></div><p className="agent-instructions">{skill.instructions}</p>{skill.status==='pending'&&<button className="run-agent-button" onClick={()=>void approveSkill(skill.id)}>Approve skill</button>}</article>)}
   {!skills.length&&<p className="builder-muted">No skills yet. Generate a draft when an agent needs a capability it does not have.</p>}</div>
  </div>
  {error&&<div className="builder-error">{error}</div>}{notice&&<div className="builder-success"><Check size={15}/>{notice}</div>}
 </section>;
 return <section className="builder-layout">
  <div className="builder-intro"><div><div className="eyebrow"><Workflow size={14}/> VISUAL AUTOMATION STUDIO</div><h2>Connect the steps.</h2><p>Build workflows with prompts, specialist agents and conditional true/false routes.</p></div><span className="builder-count">{nodes.length} STEPS</span></div>
  <div className="workflow-toolbar panel">{savedWorkflows.length>0&&<label>Saved workflow<select value={workflowId} onChange={e=>selectWorkflow(e.target.value)}>{savedWorkflows.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}<button className="subtle-button" onClick={createWorkflow}><Plus size={14}/> New workflow</button><label>Workflow name<input value={workflowName} onChange={e=>setWorkflowName(e.target.value)}/></label><label className="workflow-input-label">Starting task<input value={workflowInput} onChange={e=>setWorkflowInput(e.target.value)} placeholder="What should this workflow accomplish?"/></label><button className="hero-button run-workflow" onClick={()=>void runWorkflow()} disabled={busyId==='workflow'}><CirclePlay size={16}/>{busyId==='workflow'?'Running workflow…':'Run workflow'}</button></div>
  <div className="workflow-builder panel"><div className="workflow-canvas-head"><div><h3><GitBranch size={17}/> Workflow canvas</h3><p>Arrange steps in the order they should run</p></div><div className="add-node-control"><select value={newType} onChange={e=>setNewType(e.target.value as Node['type'])}><option value="prompt">Prompt step</option><option value="agent">Agent step</option><option value="output">Output step</option><option value="branch">Condition branch</option><option value="end">End branch</option></select><button className="subtle-button" onClick={addNode}><Plus size={14}/> Add step</button></div></div>
   <div className="workflow-graph" aria-label="Workflow execution graph">
    <div className="workflow-graph-heading"><div><b>Execution map</b><small>Live path through your workflow</small></div><span>{executionSteps.filter(step=>step.status==='completed').length}/{nodes.length} DONE</span></div>
    <div className="workflow-graph-list">{nodes.map((node,index)=>{const step=executionSteps.find(item=>item.node_id===node.id);const state=step?.status||'waiting';const next=nodes[index+1];const trueTarget=nodes.find(item=>item.id===(node.true_next||next?.id));const falseTarget=nodes.find(item=>item.id===(node.false_next||next?.id));return <div className={draggedIndex===index?'graph-node-wrap graph-dragging':'graph-node-wrap'} key={node.id} draggable onDragStart={event=>{setDraggedIndex(index);event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/plain',node.id);}} onDragOver={event=>{event.preventDefault();event.dataTransfer.dropEffect='move';}} onDrop={event=>{event.preventDefault();if(draggedIndex!==null&&draggedIndex!==index){setNodes(current=>{const copy=[...current];const [moved]=copy.splice(draggedIndex,1);copy.splice(index,0,moved);return copy;});}setDraggedIndex(null);}} onDragEnd={()=>setDraggedIndex(null)}>
      <article className={`graph-node graph-${state} graph-type-${node.type}`}><span className="graph-drag-handle" title="Drag to rearrange"><GripVertical size={17}/></span><div className="graph-node-symbol">{node.type==='agent'?<Bot size={16}/>:node.type==='branch'?<GitBranch size={16}/>:node.type==='end'?<Check size={16}/>:node.type==='prompt'?<Sparkles size={16}/>:<Save size={16}/>}</div><div className="graph-node-copy"><b>{node.title||node.type}</b><small>{node.type.toUpperCase()} · {state==='running'?'RUNNING':state==='completed'?'COMPLETED':state==='failed'?'FAILED':'WAITING'}</small></div><span className="graph-node-state">{state==='completed'?<Check size={15}/>:state==='running'?<Activity size={15}/>:state==='failed'?<X size={15}/>:String(index+1).padStart(2,'0')}</span></article>
      {node.type==='branch'&&<div className="graph-branch-routes">
       <label className={step?.selected_next===(trueTarget?.id||null)?'graph-route selected true-route':'graph-route true-route'}><b>TRUE →</b><span>{trueTarget?.title||'Next step'}</span><select aria-label={`TRUE destination for ${node.title}`} value={node.true_next||''} onChange={event=>updateNode(node.id,{true_next:event.target.value||null})}><option value="">Next step in order</option>{nodes.filter(target=>target.id!==node.id).map(target=><option key={target.id} value={target.id}>{target.title||target.type}</option>)}</select></label>
       <label className={step?.selected_next===(falseTarget?.id||null)?'graph-route selected false-route':'graph-route false-route'}><b>FALSE →</b><span>{falseTarget?.title||'Next step'}</span><select aria-label={`FALSE destination for ${node.title}`} value={node.false_next||''} onChange={event=>updateNode(node.id,{false_next:event.target.value||null})}><option value="">Next step in order</option>{nodes.filter(target=>target.id!==node.id).map(target=><option key={target.id} value={target.id}>{target.title||target.type}</option>)}</select></label>
      </div>}
      {index<nodes.length-1&&<div className={state==='completed'?'graph-edge edge-complete':state==='running'?'graph-edge edge-running':'graph-edge'}><span/></div>}
    </div>})}</div>
    {!nodes.length&&<p className="graph-empty">Add workflow steps to see the execution map.</p>}
   </div>
   <div className="workflow-nodes">{nodes.map((node,index)=><div className={draggedIndex===index?'workflow-node-wrap is-dragging':'workflow-node-wrap'} key={node.id} draggable onDragStart={event=>{setDraggedIndex(index);event.dataTransfer.effectAllowed='move';}} onDragOver={event=>event.preventDefault()} onDrop={event=>{event.preventDefault();if(draggedIndex!==null&&draggedIndex!==index){setNodes(current=>{const copy=[...current];const [moved]=copy.splice(draggedIndex,1);copy.splice(index,0,moved);return copy;});}setDraggedIndex(null);}} onDragEnd={()=>setDraggedIndex(null)}><article className={'workflow-node node-'+node.type}><div className="workflow-node-top"><span className="node-type-icon">{node.type==='prompt'?<Sparkles size={17}/>:node.type==='agent'?<Bot size={17}/>:node.type==='branch'||node.type==='end'?<GitBranch size={17}/>:<Save size={17}/> }</span><div className="node-heading"><small>STEP {String(index+1).padStart(2,'0')} · {node.type.toUpperCase()}</small><input value={node.title} onChange={e=>updateNode(node.id,{title:e.target.value})}/></div><div className="node-controls"><button onClick={()=>moveNode(index,-1)} disabled={index===0} title="Move up"><ArrowUp size={14}/></button><button onClick={()=>moveNode(index,1)} disabled={index===nodes.length-1} title="Move down"><ArrowDown size={14}/></button><button onClick={()=>setNodes(n=>n.filter(x=>x.id!==node.id))} title="Remove step"><X size={14}/></button></div></div>
    {node.type==='prompt'&&<textarea rows={3} value={node.prompt} onChange={e=>updateNode(node.id,{prompt:e.target.value})} placeholder="Instructions added to the workflow context…"/>}
    {node.type==='agent'&&<label className="node-agent-select">Choose specialist<select value={node.agent_id} onChange={e=>updateNode(node.id,{agent_id:e.target.value})}><option value="">Select an agent…</option>{agents.map(agent=><option value={agent.id} key={agent.id}>{agent.name} — {agent.role}</option>)}</select>{!agents.length&&<small>Create an agent in the AI agents section first.</small>}</label>}
    {node.type==='branch'&&<div className="branch-settings"><label>Condition — continue on TRUE if the current text contains<input value={node.condition||''} onChange={e=>updateNode(node.id,{condition:e.target.value})} placeholder="e.g. approved"/></label><div className="branch-targets"><label>TRUE path<select value={node.true_next||''} onChange={e=>updateNode(node.id,{true_next:e.target.value||null})}><option value="">Next step</option>{nodes.filter(target=>target.id!==node.id).map(target=><option key={target.id} value={target.id}>{target.title}</option>)}</select></label><label>FALSE path<select value={node.false_next||''} onChange={e=>updateNode(node.id,{false_next:e.target.value||null})}><option value="">Next step</option>{nodes.filter(target=>target.id!==node.id).map(target=><option key={target.id} value={target.id}>{target.title}</option>)}</select></label></div><small>Checks the latest workflow text without calling an AI model. Leave a path on “Next step” to continue in canvas order. Add an End branch step to stop each alternative path.</small></div>}
    {node.type==='end'&&<p className="node-description">Stops the selected branch here. Add one end step to each alternative path.</p>}{node.type==='output'&&<p className="node-description">Captures the latest result and makes it available in the run summary.</p>}
   </article>{index<nodes.length-1&&<div className="node-connector"><span/><small>THEN</small><span/></div>}</div>)}</div>
   {!nodes.length&&<div className="builder-empty"><Workflow size={28}/><b>No workflow steps</b><p>Add a prompt, agent or output step to start building.</p></div>}
  </div>
  {error&&<div className="builder-error">{error}</div>}
  {busyId==='workflow'&&<div className="panel execution-live"><Activity size={16}/><div><b>Workflow running</b><small>Receiving live node updates from the backend…</small></div></div>}
   {workflowResult&&<div className="panel workflow-result"><div className="workflow-result-title"><Check size={17}/><div><b>Workflow completed</b><small>{workflowName} · {executionSteps.length} steps executed</small></div></div><p>{workflowResult}</p></div>}
   {(executionSteps.length>0||busyId==='workflow')&&<div className="panel execution-trace"><div className="panel-heading"><div><div className="panel-icon"><Activity size={18}/></div><div><h3>Execution trace</h3><p>Step results, branch decisions and execution time</p></div></div><span className="beta-tag">{executionSteps.filter(step=>step.status==='completed').length} COMPLETED · {executionSteps.filter(step=>step.status==='running').length} RUNNING</span></div>
    {executionSteps.map((step,index)=>{const node=nodes.find(item=>item.id===step.node_id);return <article className="trace-step" key={step.node_id}><div className="trace-step-top"><span className="trace-step-number">{String(index+1).padStart(2,'0')}</span><div className="trace-step-title"><b>{step.title||node?.title||step.node_id}</b><small>{step.type.toUpperCase()} · {step.status==='running'?'RUNNING':step.status.toUpperCase()}</small></div><span className="trace-duration">{typeof step.duration_ms==='number'?`${step.duration_ms} ms`:step.status==='running'?'LIVE':'—'}</span></div>
     {step.type==='branch'&&<div className="trace-branch"><span className={step.matched?'trace-true':'trace-false'}>{step.matched?'TRUE':'FALSE'}</span><span>Condition: “{step.condition}”</span><span>Next: {nodes.find(item=>item.id===step.selected_next)?.title||step.selected_next||'Workflow end'}</span></div>}
     {step.output&&<details className="trace-output"><summary>View step output</summary><p>{step.output}</p></details>}
    </article>})}
    {busyId==='workflow'&&<div className="trace-pending"><span className="trace-pulse"/> Execution is in progress. Detailed steps appear when the backend returns the run trace.</div>}
   </div>}
  <div className="panel run-history"><div className="panel-heading"><div><div className="panel-icon"><Activity size={18}/></div><div><h3>Run history</h3><p>Recent executions stored by the shared backend</p></div></div><span className="beta-tag">{runs.length} RUNS</span></div>
   {!runs.length?<p className="builder-muted">Your workflow runs will appear here.</p>:runs.map(run=><div className="run-history-row" key={run.id}><div><b>{run.name}</b><small>{run.at}</small></div><span className="run-complete"><Check size={13}/>{run.status}</span><p>{run.result}</p></div>)}
  </div>
  <p className="builder-footnote">Workflow definitions, execution traces and run history are saved in the backend SQLite workspace and are available to connected web and desktop clients. The execution map updates live as the backend streams node progress and branch decisions.</p>
 </section>;
}
