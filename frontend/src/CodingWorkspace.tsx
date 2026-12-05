import { useEffect, useMemo, useState } from 'react';
import { Code2, GitBranch, GitCommit, GitPullRequest, FolderGit2, FileCode2, Play, ShieldCheck, RotateCcw, Search, RefreshCw, Sparkles, Wrench, Microscope, ChevronRight, CheckCircle2, AlertTriangle } from 'lucide-react';

const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
type Workspace = { id: string; name: string; url: string; branch: string };
type FileEntry = { path: string; name: string; type: string; size: number | null };
type Edit = { path: string; content: string; is_new: boolean };
type Plan = { id: string; summary: string; steps: string[]; edits: Edit[] };
type ReaStatus = { available: boolean; execution_enabled?: boolean; node_version: string | null; npx_available: boolean; package: string; license: string; note: string };
type SandboxStatus = { enabled: boolean; available: boolean; ready: boolean; platform: string; runtime: string | null; runtime_probe: string; network: string; reason: string | null };
type Specialist = { role: string; result: string };
const request = async (path: string, init?: RequestInit) => {
  const response = await fetch(API + path, { ...init, headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) } });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || 'Coding workspace request failed.');
  return payload;
};

export default function CodingWorkspacePanel({ selectedModel }: { selectedModel: string }) {
  const [workspaces,setWorkspaces]=useState<Workspace[]>([]);
  const [workspaceId,setWorkspaceId]=useState('');
  const [repoUrl,setRepoUrl]=useState('');
  const [files,setFiles]=useState<FileEntry[]>([]);
  const [selectedPaths,setSelectedPaths]=useState<string[]>([]);
  const [opened,setOpened]=useState('');
  const [fileContent,setFileContent]=useState('');
  const [task,setTask]=useState('');
  const [plan,setPlan]=useState<Plan|null>(null);
  const [specialists,setSpecialists]=useState<Specialist[]>([]);
  const [rea,setRea]=useState<ReaStatus|null>(null);
  const [sandbox,setSandbox]=useState<SandboxStatus|null>(null);
  const [reaPath,setReaPath]=useState('');
  const [reaMode,setReaMode]=useState<'javascript'|'artifact'>('javascript');
  const [check,setCheck]=useState('npm run build');
  const [branch,setBranch]=useState('feature/tomos-ai-task');
  const [commitMessage,setCommitMessage]=useState('Implement coding workspace changes');
  const [prTitle,setPrTitle]=useState('TomOS AI coding changes');
  const [gitStatus,setGitStatus]=useState('');
  const [notice,setNotice]=useState('');
  const [output,setOutput]=useState('');
  const [busy,setBusy]=useState(false);
  const [provider,model]=selectedModel.includes('::')?selectedModel.split('::',2):['lm-studio',selectedModel];

  const active=useMemo(()=>workspaces.find(x=>x.id===workspaceId),[workspaces,workspaceId]);
  const refresh=async()=>{
    const payload=await request('/api/coding/workspaces');
    setWorkspaces(payload.workspaces||[]);
    if(!workspaceId&&payload.workspaces?.length)setWorkspaceId(payload.workspaces[0].id);
    const r=await request('/api/coding/rea');setRea(r);
    const s=await request('/api/coding/sandbox');setSandbox(s);
  };
  const refreshFiles=async()=>{
    if(!workspaceId)return;
    const payload=await request('/api/coding/workspaces/'+workspaceId+'/files');
    setFiles(payload.files||[]);
    const status=await request('/api/coding/workspaces/'+workspaceId+'/git');
    setGitStatus(status.status||'');
  };
  useEffect(()=>{void refresh().catch(e=>setNotice(e.message));},[]);
  useEffect(()=>{void refreshFiles().catch(e=>setNotice(e.message));},[workspaceId]);

  const connect=async()=>{
    if(!repoUrl.trim())return;
    setBusy(true);setNotice('Cloning repository into the isolated TomOS workspace…');
    try{const item=await request('/api/coding/workspaces',{method:'POST',body:JSON.stringify({url:repoUrl.trim()})});
      setWorkspaces(current=>[...current.filter(x=>x.id!==item.id),item]);setWorkspaceId(item.id);setRepoUrl('');setNotice('Repository cloned. Select source files to give the coding agent context.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not clone repository.');}finally{setBusy(false);}
  };
  const openFile=async(path:string)=>{
    try{const item=await request('/api/coding/workspaces/'+workspaceId+'/file?path='+encodeURIComponent(path));
      setOpened(path);setFileContent(item.content||'');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not open file.');}
  };
  const togglePath=(path:string)=>{
    setSelectedPaths(current=>current.includes(path)?current.filter(x=>x!==path):[...current,path].slice(0,8));
  };
  const generatePlan=async()=>{
    if(!active||!task.trim()||!model){setNotice('Connect a repository, choose a model and describe the coding task.');return;}
    if(!selectedPaths.length){setNotice('Select at least one source file to provide context to the coding agent.');return;}
    setBusy(true);setPlan(null);setNotice('Planning the change with the selected AI model…');
    try{const result=await request('/api/coding/workspaces/'+workspaceId+'/plan',{method:'POST',body:JSON.stringify({task,provider,model,paths:selectedPaths})});
      setPlan(result);setNotice('Plan ready. Review every proposed file replacement before applying it.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not create coding plan.');}finally{setBusy(false);}
  };

  const collaborate=async()=>{
    if(!active||!task.trim()||!model||!selectedPaths.length){setNotice('Connect a repository, select a model and source files, and describe the task.');return;}
    setBusy(true);setSpecialists([]);setNotice('Delegating research, architecture and QA review to specialist agents…');
    try{const result=await request('/api/coding/workspaces/'+workspaceId+'/collaborate',{method:'POST',body:JSON.stringify({task,provider,model,paths:selectedPaths})});
      setSpecialists(result.specialists||[]);setNotice('Specialist handoff complete. Use their findings to refine the coding task.');
    }catch(e){setNotice(e instanceof Error?e.message:'Specialist agents could not complete.');}finally{setBusy(false);}
  };
  const applyPlan=async()=>{
    if(!plan||!window.confirm('Apply the reviewed AI-generated file changes? TomOS will create a rollback backup first.'))return;
    setBusy(true);
    try{const result=await request('/api/coding/plans/'+plan.id+'/apply',{method:'POST',body:JSON.stringify({approved:true})});
      setOutput('Applied files: '+result.paths.join(', ')+'\nRollback backup: '+result.backup_id);
      setPlan(null);await refreshFiles();setNotice('Changes applied. Review the Git diff and run tests before committing.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not apply plan.');}finally{setBusy(false);}
  };
  const runCheck=async()=>{
    if(!window.confirm('Run '+check+' inside this repository? Project scripts can execute code.'))return;
    setBusy(true);setOutput('Running '+check+'…');
    try{const result=await request('/api/coding/workspaces/'+workspaceId+'/check',{method:'POST',body:JSON.stringify({check,approved:true})});
      setOutput((result.stdout||'')+'\n'+(result.stderr||''));setNotice('Check passed: '+check);
    }catch(e){setOutput(e instanceof Error?e.message:'Test command failed.');setNotice('Check did not pass.');}finally{setBusy(false);}
  };
  const createBranch=async()=>{
    if(!window.confirm('Create branch '+branch+'?'))return;
    setBusy(true);try{await request('/api/coding/workspaces/'+workspaceId+'/branch',{method:'POST',body:JSON.stringify({branch,approved:true})});await refreshFiles();setNotice('Feature branch created.');}
    catch(e){setNotice(e instanceof Error?e.message:'Could not create branch.');}finally{setBusy(false);}
  };
  const commit=async()=>{
    if(!selectedPaths.length||!window.confirm('Commit the selected paths to the current feature branch?'))return;
    setBusy(true);try{const result=await request('/api/coding/workspaces/'+workspaceId+'/commit',{method:'POST',body:JSON.stringify({message:commitMessage,paths:selectedPaths,approved:true})});setNotice('Commit created: '+result.commit);await refreshFiles();}
    catch(e){setNotice(e instanceof Error?e.message:'Commit failed.');}finally{setBusy(false);}
  };
  const createPr=async()=>{
    if(!window.confirm('Push the current branch to GitHub and open a pull request?'))return;
    setBusy(true);try{const result=await request('/api/coding/workspaces/'+workspaceId+'/pull-request',{method:'POST',body:JSON.stringify({title:prTitle,body:'Created from TomOS AI Coding Workspace. Please review before merging.',base:'main',approved:true})});setOutput('Pull request: '+result.url);setNotice('Pull request opened.');}
    catch(e){setNotice(e instanceof Error?e.message:'Could not open pull request.');}finally{setBusy(false);}
  };
  const review=async()=>{
    if(!model)return;
    setBusy(true);setOutput('Reviewing current Git diff…');
    try{const result=await request('/api/coding/workspaces/'+workspaceId+'/review',{method:'POST',body:JSON.stringify({task:'Review the current changes',provider,model,paths:[]})});setOutput(result.review||'No review returned.');setNotice('AI code review complete.');}
    catch(e){setNotice(e instanceof Error?e.message:'Code review failed.');}finally{setBusy(false);}
  };
  const analyzeWithRea=async()=>{
    if(!reaPath.trim()||!window.confirm('Allow REA to inspect '+reaPath+'? The REA CLI package may be downloaded on first use.'))return;
    setBusy(true);setOutput('REA analysis running…');
    try{const result=await request('/api/coding/workspaces/'+workspaceId+'/rea/analyze',{method:'POST',body:JSON.stringify({path:reaPath,mode:reaMode,approved:true})});setOutput(result.output||'REA returned no output.');setNotice('REA analysis completed.');}
    catch(e){setOutput(e instanceof Error?e.message:'REA analysis failed.');setNotice('REA analysis could not complete.');}finally{setBusy(false);}
  };

  return <section className="coding-workspace">
    <div className="coding-hero panel"><div className="coding-hero-icon"><Code2 size={24}/></div><div><div className="eyebrow">TOMOS AGENTIC DEVELOPMENT</div><h2>Coding Workspace</h2><p>Connect a repository, ask an AI coding agent to plan changes, inspect its proposed edits, test them and manage Git.</p></div><span className="coding-core-badge">CORE FEATURE</span></div>
    <div className="panel coding-sandbox-card">
      <div className="coding-sandbox-heading"><ShieldCheck size={17}/><b>Execution sandbox</b><span className={sandbox?.ready?'sandbox-ready':'sandbox-blocked'}>{sandbox?.ready?'READY':sandbox?.available?'DISABLED':'BLOCKED'}</span></div>
      <p>{sandbox?.ready?'Approved build and test commands can run inside the isolated Linux workspace.':sandbox?.available?'Bubblewrap passed its runtime probe, but sandbox execution has not been enabled by the backend administrator.':'The isolated execution runtime is unavailable. TomOS will refuse project commands rather than run them directly on the host.'}</p>
      <small>Runtime: {sandbox?.runtime||'not available'} · Platform: {sandbox?.platform||'checking'} · Namespace probe: {sandbox?.runtime_probe||'pending'}</small>
      {!sandbox?.ready&&sandbox?.reason&&<small className="sandbox-reason">{sandbox.reason}</small>}
    </div>
    <div className="panel coding-connect"><div className="coding-section-title"><FolderGit2 size={17}/><b>Repository workspaces</b></div><div className="coding-connect-row"><input value={repoUrl} onChange={e=>setRepoUrl(e.target.value)} placeholder="https://github.com/owner/repository"/><button className="coding-primary" disabled={busy} onClick={()=>void connect()}>Connect repository</button></div>
      {workspaces.length>0&&<select value={workspaceId} onChange={e=>{setWorkspaceId(e.target.value);setPlan(null);setOpened('');}}>{workspaces.map(item=><option key={item.id} value={item.id}>{item.name} · {item.branch}</option>)}</select>}
      {active&&<div className="coding-workspace-meta"><span><GitBranch size={13}/> {active.branch}</span><a href={active.url} target="_blank" rel="noreferrer">{active.url}</a></div>}
    </div>
    {!active?<div className="panel coding-empty"><FolderGit2 size={28}/><b>No repository connected</b><p>Connect a GitHub repository to start an agentic coding session.</p></div>:<>
      <div className="coding-grid">
        <div className="panel coding-files"><div className="coding-section-title"><FileCode2 size={16}/><b>Repository files</b><button onClick={()=>void refreshFiles()} aria-label="Refresh files"><RefreshCw size={13}/></button></div><p className="coding-help">Choose up to 8 source files as context for the coding agent.</p>
          <div className="coding-file-list">{files.map(file=><div className="coding-file" key={file.path}><label><input type="checkbox" checked={selectedPaths.includes(file.path)} disabled={file.type!=='file'} onChange={()=>togglePath(file.path)}/><span>{file.type==='directory'?'▸':'•'} {file.name}</span></label>{file.type==='file'&&<button onClick={()=>void openFile(file.path)} title="Preview file"><Search size={13}/></button>}</div>)}</div>
          {opened&&<div className="coding-file-preview"><b>{opened}</b><pre>{fileContent}</pre></div>}
        </div>
        <div className="panel coding-agent"><div className="coding-section-title"><Sparkles size={17}/><b>Autonomous coding agent</b></div><p className="coding-help">The selected provider plans a focused change and returns complete file edits for review. No files are changed until you approve.</p>
          <textarea value={task} onChange={e=>setTask(e.target.value)} placeholder="Describe the bug or feature. Include expected behaviour and acceptance criteria…"/>
          <div className="coding-model-line">Model: <b>{selectedModel||'No model selected'}</b></div>
          <div className="coding-agent-actions"><button className="coding-primary" disabled={busy||!model} onClick={()=>void generatePlan()}><Sparkles size={15}/> {busy?'Working…':'Plan coding task'}</button><button className="coding-secondary" disabled={busy||!model} onClick={()=>void collaborate()}><ChevronRight size={15}/> Delegate to specialist agents</button></div>
          {specialists.length>0&&<div className="coding-specialists"><h3>Specialist agent handoff</h3>{specialists.map(item=><details key={item.role} open><summary>{item.role}</summary><pre>{item.result}</pre></details>)}</div>}
          {plan&&<div className="coding-plan"><h3>Proposed plan</h3><p>{plan.summary}</p><ol>{plan.steps.map((step,i)=><li key={i}>{step}</li>)}</ol><h4>Proposed file changes ({plan.edits.length})</h4>{plan.edits.map(edit=><details key={edit.path}><summary>{edit.is_new?'Create':'Edit'} · {edit.path}</summary><pre>{edit.content}</pre></details>)}<button className="coding-primary" disabled={busy} onClick={()=>void applyPlan()}><ShieldCheck size={15}/> Approve and apply changes</button></div>}
        </div>
      </div>
      <div className="panel coding-tools"><div className="coding-section-title"><Wrench size={16}/><b>Development tools</b></div><div className="coding-tool-row"><select value={check} onChange={e=>setCheck(e.target.value)}>{['npm run build','npm test','pytest','python -m pytest','cargo test','go test ./...'].map(x=><option key={x}>{x}</option>)}</select><button onClick={()=>void runCheck()} disabled={busy}><Play size={14}/> Run approved check</button><button onClick={()=>void review()} disabled={busy||!model}>AI code review</button></div><pre className="coding-output">{output||'Test results, code reviews and analysis output will appear here.'}</pre></div>
      <div className="panel coding-git"><div className="coding-section-title"><GitBranch size={16}/><b>Git integration</b></div><pre className="coding-output">{gitStatus||'Git status not loaded.'}</pre><div className="coding-tool-row"><input value={branch} onChange={e=>setBranch(e.target.value)} aria-label="New branch name"/><button onClick={()=>void createBranch()} disabled={busy}>Create branch</button></div><div className="coding-tool-row"><input value={commitMessage} onChange={e=>setCommitMessage(e.target.value)} aria-label="Commit message"/><button onClick={()=>void commit()} disabled={busy||!selectedPaths.length}><GitCommit size={14}/> Commit selected files</button></div><div className="coding-tool-row"><input value={prTitle} onChange={e=>setPrTitle(e.target.value)} aria-label="Pull request title"/><button onClick={()=>void createPr()} disabled={busy}><GitPullRequest size={14}/> Push and open PR</button></div></div>
      <div className="panel coding-rea"><div className="coding-section-title"><Microscope size={17}/><b>REA · Reverse Engineer Anything</b><span className={rea?.available?'rea-ready':'rea-unavailable'}>{rea?.available?'READY':'NOT READY'}</span></div><p className="coding-help">Optional reverse-engineering tools for inspecting JavaScript applications and binary/artifact files. REA execution is temporarily disabled until it can run inside the isolated sandbox.</p><div className="coding-rea-status">Package: {rea?.package||'rea-agents@7.0.0'} · Licence: MIT · Node: {rea?.node_version||'not detected'} · Execution: disabled pending sandbox integration</div><div className="coding-tool-row"><input value={reaPath} onChange={e=>setReaPath(e.target.value)} placeholder="Path inside repository (e.g. dist/app.js)"/><select value={reaMode} onChange={e=>setReaMode(e.target.value as 'javascript'|'artifact')}><option value="javascript">JavaScript application</option><option value="artifact">Binary / artifact</option></select><button onClick={()=>void analyzeWithRea()} disabled={busy||!rea?.available}><Microscope size={14}/> Analyse with REA</button></div><p className="coding-help">REA will remain unavailable until sandbox integration and security tests are complete.</p></div>
    </>}
    {notice&&<p className="coding-notice" role="status">{notice}</p>}
    <div className="coding-safety"><AlertTriangle size={15}/><p><b>Safety controls:</b> repository commands are allowlisted, shell execution is disabled, source paths are restricted to the workspace, AI edits require approval and create rollback backups. Running project build/test scripts and REA analysis still executes repository or analysis code, so only connect repositories you trust.</p></div>
  </section>;
}
