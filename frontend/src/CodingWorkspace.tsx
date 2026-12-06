import { useEffect, useMemo, useState } from 'react';
import { Code2, GitBranch, GitCommit, GitPullRequest, FolderGit2, FileCode2, Play, ShieldCheck, RotateCcw, Search, RefreshCw, Sparkles, Wrench, Microscope, ChevronRight, CheckCircle2, AlertTriangle } from 'lucide-react';

const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
type Workspace = { id: string; name: string; url: string; branch: string };
type FileEntry = { path: string; name: string; type: string; size: number | null };
type Edit = { path: string; content: string; is_new: boolean };
type Plan = { id: string; summary: string; steps: string[]; edits: Edit[] };
type ReaStatus = { available: boolean; execution_enabled?: boolean; node_version: string | null; npx_available: boolean; package: string; license: string; note: string };
type SandboxStatus = { diagnostics?: { id: string; status: string; detail: string; action: string | null }[]; enabled: boolean; available: boolean; ready: boolean; platform: string; runtime: string | null; runtime_probe: string; network: string; reason: string | null; cgroup?: { configured: boolean; available: boolean; required: boolean; reason: string | null; controllers?: string[] }; seccomp?: { enabled: boolean; required: boolean; library_detected: boolean }; runtimes?: { configured: boolean; runtimes: { name: string; version: string; executables: string[] }[]; reason: string | null } };
type CodingSession = { id: string; title: string; status: string; updated_at: number };
type AgentRun = { id: string; summary: string; steps: string[]; current_step: number; completed_steps: number; total_steps: number; status: string; current_plan_id: string | null; next_step: string | null };
type AgentToolRequest = { id: string; check_name: string; rationale: string; status: string; job_id: string | null; inspection: { summary: string; findings: string[]; suggested_changes: string[]; next_action: string } | null; job?: CodingJob };
type CodingJob = { id: string; attempt?: number; retry_of?: string | null; failure_code?: string | null; retryable?: number; check_name: string; status: string; progress: string; stdout: string; stderr: string; error: string | null; created_at: number; started_at: number | null; finished_at: number | null };
type Specialist = { role: string; result: string };
type Recovery = { id: string; status: string; attempt_count: number; max_attempts: number; plan: Plan | null; backup_id: string | null; last_inspection: { summary: string } | null };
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
  const [job,setJob]=useState<CodingJob|null>(null);
  const [jobHistory,setJobHistory]=useState<CodingJob[]>([]);
  const [sessions,setSessions]=useState<CodingSession[]>([]);
  const [sessionId,setSessionId]=useState('');
  const [agentRun,setAgentRun]=useState<AgentRun|null>(null);
  const [toolRequest,setToolRequest]=useState<AgentToolRequest|null>(null);
  const [toolInspection,setToolInspection]=useState<AgentToolRequest['inspection']>(null);
  const [recovery,setRecovery]=useState<Recovery|null>(null);
  const [toolRationale,setToolRationale]=useState('Verify the current implementation before proceeding.');
  const [approvedPaths,setApprovedPaths]=useState<string[]>([]);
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
    const history=await request('/api/coding/workspaces/'+workspaceId+'/jobs?limit=10');
    setJobHistory(history.jobs||[]);
    const activeJob=(history.jobs||[]).find((item:CodingJob)=>['queued','running','cancelling'].includes(item.status));
    if(activeJob)setJob(activeJob);
    const sessionData=await request('/api/coding/workspaces/'+workspaceId+'/sessions?limit=20');
    setSessions(sessionData.sessions||[]);
    const runData=await request('/api/coding/workspaces/'+workspaceId+'/agent-runs?limit=10');
    const activeRun=(runData.runs||[]).find((item:AgentRun)=>item.status!=='completed')||(runData.runs||[])[0]||null;
    setAgentRun(activeRun);
    if(activeRun){
      const toolData=await request('/api/coding/agent-runs/'+activeRun.id+'/tool-requests/latest');
      setToolRequest(toolData.tool_request||null);
      setToolInspection(toolData.tool_request?.inspection||null);
      if(toolData.tool_request?.job)setJob(toolData.tool_request.job);
      const recoveryData=await request('/api/coding/agent-runs/'+activeRun.id+'/recovery');
      setRecovery(recoveryData.recovery||null);
    }else{setToolRequest(null);setToolInspection(null);setRecovery(null);}
    if(activeRun?.status==='awaiting_approval'&&activeRun.current_plan_id){
      const stepData=await request('/api/coding/agent-runs/'+activeRun.id+'/step');
      setPlan(stepData.plan||null);
    }else if(activeRun){ 
      const recoveryData=await request('/api/coding/agent-runs/'+activeRun.id+'/recovery');
      if(recoveryData.recovery?.status==='proposed'&&recoveryData.recovery.plan){
        setRecovery(recoveryData.recovery);setPlan(recoveryData.recovery.plan);
      }else{setRecovery(recoveryData.recovery||null);setPlan(null);}
    }else{setPlan(null);}
    setSessionId('');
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
  const createSession=async()=>{
    if(!active)return;
    try{
      const session=await request('/api/coding/workspaces/'+workspaceId+'/sessions',{method:'POST',body:JSON.stringify({title:task.trim().slice(0,160)||'Coding session'})});
      setSessionId(session.id);setSessions(current=>[session,...current]);
      if(task.trim())await request('/api/coding/sessions/'+session.id+'/events',{method:'POST',body:JSON.stringify({role:'user',content:task.trim()})});
      await request('/api/coding/sessions/'+session.id+'/checkpoint',{method:'PUT',body:JSON.stringify({checkpoint:{task,selected_paths:selectedPaths}})});
      setNotice('Resumable coding session created.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not create session.');}
  };
  const resumeSession=async(id:string)=>{
    if(!id)return;
    try{
      const session=await request('/api/coding/sessions/'+id);
      setSessionId(id);setTask(session.checkpoint?.task||'');
      setSelectedPaths(session.checkpoint?.selected_paths||[]);
      setPlan(null);setApprovedPaths([]);
      setNotice('Session restored. Review the saved context and regenerate the plan before applying new edits.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not restore session.');}
  };
  const generatePlan=async()=>{
    if(!active||!task.trim()||!model){setNotice('Connect a repository, choose a model and describe the coding task.');return;}
    if(!selectedPaths.length){setNotice('Select at least one source file to provide context to the coding agent.');return;}
    setBusy(true);setPlan(null);setApprovedPaths([]);setNotice('Planning the change with the selected AI model…');
    try{const result=await request('/api/coding/workspaces/'+workspaceId+'/plan',{method:'POST',body:JSON.stringify({task,provider,model,paths:selectedPaths})});
      setPlan(result);
      setApprovedPaths([]);
      if(sessionId){
        await request('/api/coding/sessions/'+sessionId+'/events',{method:'POST',body:JSON.stringify({role:'assistant',content:'Plan: '+result.summary})});
        await request('/api/coding/sessions/'+sessionId+'/checkpoint',{method:'PUT',body:JSON.stringify({checkpoint:{task,selected_paths:selectedPaths,plan_summary:result.summary,plan_steps:result.steps,updated_at:Date.now()}})});
      }
      setNotice('Plan ready. Select each file you approve before applying its patch.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not create coding plan.');}finally{setBusy(false);}
  };

  const startAgentRun=async()=>{
    if(!active||!task.trim()||!model||!selectedPaths.length){setNotice('Connect a repository, select a model and source files, and describe the task.');return;}
    setBusy(true);setPlan(null);setApprovedPaths([]);setNotice('Breaking the task into independently reviewable steps…');
    try{const result=await request('/api/coding/workspaces/'+workspaceId+'/agent-runs',{method:'POST',body:JSON.stringify({task,provider,model,paths:selectedPaths})});setAgentRun(result.run);setNotice('Multi-step plan saved. Generate the first step when ready.');}
    catch(e){setNotice(e instanceof Error?e.message:'Could not start autonomous run.');}finally{setBusy(false);}
  };
  const generateAgentStep=async()=>{
    if(!agentRun)return;
    setBusy(true);setPlan(null);setApprovedPaths([]);setNotice('Generating only the current agent step…');
    try{const result=await request('/api/coding/agent-runs/'+agentRun.id+'/step',{method:'POST'});setAgentRun(result.run);setPlan(result.plan);setNotice('Step plan ready. Review every file and approve only the changes you want.');}
    catch(e){setNotice(e instanceof Error?e.message:'Could not generate agent step.');}finally{setBusy(false);}
  };
  const suggestAgentTool=async()=>{
    if(!agentRun)return;
    setBusy(true);
    try{
      const result=await request('/api/coding/agent-runs/'+agentRun.id+'/tool-suggestion',{method:'POST'});
      setToolRequest(result.tool_request);setToolInspection(null);
      setToolRationale(result.tool_request.rationale);
      setCheck(result.tool_request.check_name);
      setNotice('The agent requested '+result.tool_request.check_name+'. Review and approve before it runs.');
    }catch(e){setNotice(e instanceof Error?e.message:'The agent could not suggest a sandbox check.');}
    finally{setBusy(false);}
  };
  const requestAgentTool=async()=>{
    if(!agentRun)return;
    try{
      const result=await request('/api/coding/agent-runs/'+agentRun.id+'/tool-requests',{method:'POST',body:JSON.stringify({check,rationale:toolRationale})});
      setToolRequest(result.tool_request);setToolInspection(null);
      setNotice('Sandbox check requested. Review the command and approve it before execution.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not request sandbox check.');}
  };
  const approveAgentTool=async(approved:boolean)=>{
    if(!toolRequest)return;
    if(approved&&!window.confirm('Approve '+toolRequest.check_name+' inside the isolated sandbox? Repository test/build scripts can execute code.'))return;
    try{
      const result=await request('/api/coding/agent-tool-requests/'+toolRequest.id+'/approve',{method:'POST',body:JSON.stringify({approved})});
      setToolRequest(result.tool_request);
      if(result.job)setJob(result.job);
      if(agentRun){const latest=await request('/api/coding/agent-runs/'+agentRun.id+'/recovery');setRecovery(latest.recovery||null);}
      setNotice(approved?'Sandbox check approved and started.':'Sandbox check request rejected.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not process tool approval.');}
  };
  const inspectAgentTool=async()=>{
    if(!toolRequest)return;
    setBusy(true);
    try{
      const result=await request('/api/coding/agent-tool-requests/'+toolRequest.id+'/inspect',{method:'POST'});
      setToolRequest(result.tool_request);setToolInspection(result.inspection);
      setRecovery(result.recovery||recovery);
      setNotice('The agent inspected the sandbox output and proposed next steps. No files were changed.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not inspect sandbox result.');}
    finally{setBusy(false);}
  };
  const proposeRecovery=async()=>{
    if(!agentRun)return;
    setBusy(true);setNotice('Analysing the inspected failure and preparing a focused patch…');
    try{
      const result=await request('/api/coding/agent-runs/'+agentRun.id+'/recovery/propose',{method:'POST'});
      setRecovery(result.recovery);setPlan(result.plan);setApprovedPaths([]);
      setNotice('Recovery patch proposed. Review every file and approve each file before applying.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not propose a recovery patch.');}
    finally{setBusy(false);}
  };
  const applyRecovery=async()=>{
    if(!recovery||!plan||!approvedPaths.length)return;
    const allPaths=plan.edits.map(edit=>edit.path);
    if(allPaths.some(path=>!approvedPaths.includes(path))){setNotice('Recovery requires review and approval of every proposed file.');return;}
    if(!window.confirm('Apply the complete reviewed recovery patch? A rollback backup will be created. A separate approval will still be required to rerun tests.'))return;
    setBusy(true);
    try{
      const result=await request('/api/coding/recoveries/'+recovery.id+'/apply',{method:'POST',body:JSON.stringify({approved:true,approved_paths:approvedPaths})});
      setRecovery(result.recovery);setPlan(null);setApprovedPaths([]);
      setOutput('Recovery patch applied: '+result.result.paths.join(', ')+'\\nRollback backup: '+result.result.backup_id);
      setNotice('Fix applied. Request a separate test approval before verification can run.');
      await refreshFiles();
    }catch(e){setNotice(e instanceof Error?e.message:'Could not apply recovery patch.');}
    finally{setBusy(false);}
  };
  const requestRecoveryTest=async()=>{
    if(!recovery)return;
    setBusy(true);
    try{
      const result=await request('/api/coding/recoveries/'+recovery.id+'/test-request',{method:'POST',body:JSON.stringify({check,rationale:toolRationale})});
      setToolRequest(result.tool_request);setRecovery(result.recovery);
      setNotice('Verification request created. Approve the exact check before it runs.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not request recovery verification.');}
    finally{setBusy(false);}
  };
  const collaborate=async()=>{
    if(!active||!task.trim()||!model||!selectedPaths.length){setNotice('Connect a repository, select a model and source files, and describe the task.');return;}
    setBusy(true);setSpecialists([]);setNotice('Delegating research, architecture and QA review to specialist agents…');
    try{const result=await request('/api/coding/workspaces/'+workspaceId+'/collaborate',{method:'POST',body:JSON.stringify({task,provider,model,paths:selectedPaths})});
      setSpecialists(result.specialists||[]);setNotice('Specialist handoff complete. Use their findings to refine the coding task.');
    }catch(e){setNotice(e instanceof Error?e.message:'Specialist agents could not complete.');}finally{setBusy(false);}
  };
  const applyPlan=async()=>{
    if(!plan||!approvedPaths.length||!window.confirm('Apply only the individually approved file patches? TomOS will create a rollback backup first.'))return;
    setBusy(true);
    try{
      const result=await request('/api/coding/plans/'+plan.id+'/apply',{method:'POST',body:JSON.stringify({approved:true,approved_paths:approvedPaths})});
      setOutput('Applied files: '+result.paths.join(', ')+'\nRollback backup: '+result.backup_id);
      setPlan(result.remaining_paths?.length?{...plan,edits:plan.edits.filter(edit=>result.remaining_paths.includes(edit.path))}:null);
      setApprovedPaths([]);
      if(result.plan_completed&&agentRun&&agentRun.current_plan_id===plan.id){
        const advanced=await request('/api/coding/agent-runs/'+agentRun.id+'/complete-step',{method:'POST',body:JSON.stringify({approved:true,plan_id:plan.id})});
        setAgentRun(advanced.run);
        setNotice(advanced.run.status==='completed'?'Autonomous task completed. Review the Git diff and run the required checks.':'Step approved and completed. Generate the next step to continue.');
      }
      await refreshFiles();
      if(!result.plan_completed||!agentRun||agentRun.current_plan_id!==plan.id){setNotice(result.plan_completed?'All approved patches applied. Review the Git diff and run tests.':'Approved patches applied. Remaining files still require individual approval.');}
    }catch(e){setNotice(e instanceof Error?e.message:'Could not apply plan.');}finally{setBusy(false);}
  };
  const runCheck=async()=>{
    if(!window.confirm('Start '+check+' inside the isolated sandbox? Project scripts can execute code.'))return;
    setBusy(true);setOutput('Queueing '+check+'…');
    try{
      const result=await request('/api/coding/workspaces/'+workspaceId+'/jobs',{method:'POST',body:JSON.stringify({check,approved:true})});
      setJob(result);setNotice('Background check started. Progress will update here.');
    }catch(e){setOutput(e instanceof Error?e.message:'Could not start check.');setNotice('Check could not be started.');}
    finally{setBusy(false);}
  };
  const cancelJob=async()=>{
    if(!job)return;
    try{const result=await request('/api/coding/jobs/'+job.id+'/cancel',{method:'POST'});setJob(result);setNotice('Cancellation requested.');}
    catch(e){setNotice(e instanceof Error?e.message:'Could not cancel job.');}
  };
  const retryJob=async(jobId:string)=>{
    if(!window.confirm('Retry this previously approved build/test command inside the sandbox?'))return;
    try{
      const result=await request('/api/coding/jobs/'+jobId+'/retry',{method:'POST',body:JSON.stringify({approved:true})});
      setJob(result);setNotice('Retry started with explicit approval.');
    }catch(e){setNotice(e instanceof Error?e.message:'Could not retry job.');}
  };
  useEffect(()=>{
    if(!job)return;
    if(['succeeded','failed','cancelled','interrupted'].includes(job.status)){
      setOutput([job.stdout,job.stderr,job.error].filter(Boolean).join('\n'));
      void request('/api/coding/workspaces/'+workspaceId+'/jobs?limit=10')
        .then(history=>setJobHistory(history.jobs||[])).catch(()=>{});
      if(agentRun){
        void request('/api/coding/agent-runs/'+agentRun.id+'/tool-requests/latest')
          .then(data=>{setToolRequest(data.tool_request||null);setToolInspection(data.tool_request?.inspection||null);}).catch(()=>{});
        void request('/api/coding/agent-runs/'+agentRun.id+'/recovery')
          .then(data=>setRecovery(data.recovery||null)).catch(()=>{});
      }
      return;
    }
    let active=true;
    const timer=window.setInterval(async()=>{
      try{
        const latest=await request('/api/coding/jobs/'+job.id);
        if(!active)return;
        setJob(latest);
        if(['succeeded','failed','cancelled','interrupted'].includes(latest.status)){
          setOutput([latest.stdout,latest.stderr,latest.error].filter(Boolean).join('\n'));
          setNotice(latest.status==='succeeded'?'Check passed: '+latest.check_name:'Check '+latest.status+': '+latest.check_name);
          const history=await request('/api/coding/workspaces/'+workspaceId+'/jobs?limit=10');
          if(active)setJobHistory(history.jobs||[]);
        }
      }catch(e){if(active)setNotice(e instanceof Error?e.message:'Could not refresh job status.');}
    },1000);
    return()=>{active=false;window.clearInterval(timer);};
  },[job?.id,job?.status,workspaceId]);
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
  return <section className="coding-workspace">
    <div className="coding-hero panel"><div className="coding-hero-icon"><Code2 size={24}/></div><div><div className="eyebrow">TOMOS AGENTIC DEVELOPMENT</div><h2>Coding Workspace</h2><p>Connect a repository, ask an AI coding agent to plan changes, inspect its proposed edits, test them and manage Git.</p></div><span className="coding-core-badge">CORE FEATURE</span></div>
    <div className="panel coding-sandbox-card">
      <div className="coding-sandbox-heading"><ShieldCheck size={17}/><b>Execution sandbox</b><span className={sandbox?.ready?'sandbox-ready':'sandbox-blocked'}>{sandbox?.ready?'READY':sandbox?.available?'LIMITED / DISABLED':'BLOCKED'}</span></div>
      <p>{sandbox?.ready?'Approved checks run in bubblewrap with network isolation and workspace-only writes.':sandbox?.reason||'Sandbox status is being checked.'}</p>
      <small>Runtime: {sandbox?.runtime||'not available'} · Platform: {sandbox?.platform||'checking'} · Namespace probe: {sandbox?.runtime_probe||'pending'}</small>
      <small>Cgroup v2: {sandbox?.cgroup?.available?'active':sandbox?.cgroup?.required?'required but unavailable':'not configured (RLIMIT fallback)'}</small>
      <small>Seccomp: {sandbox?.seccomp?.library_detected?(sandbox?.seccomp?.enabled?'libseccomp available; syscall filter enabled':'available but disabled'):'libseccomp unavailable'}{sandbox?.seccomp?.required?' · required':''}</small>
      <small>Curated runtimes: {sandbox?.runtimes?.runtimes?.length?sandbox.runtimes.runtimes.map(x=>x.name+' '+x.version).join(' · '):'none configured'}</small>
      {sandbox?.diagnostics&&<details className="coding-sandbox-diagnostics"><summary>Linux sandbox diagnostics ({sandbox.diagnostics.filter(x=>x.status!=='ok').length} attention items)</summary>{sandbox.diagnostics.map(item=><div key={item.id} className="coding-diagnostic-row"><b>{item.id.replaceAll('_',' ')}</b><span className={'sandbox-diagnostic-state '+item.status}>{item.status}</span><small>{item.detail}</small>{item.action&&<small><b>Suggested action:</b> {item.action}</small>}</div>)}</details>}
    </div>
    <div className="panel coding-connect"><div className="coding-section-title"><FolderGit2 size={17}/><b>Repository workspaces</b></div><div className="coding-connect-row"><input value={repoUrl} onChange={e=>setRepoUrl(e.target.value)} placeholder="https://github.com/owner/repository"/><button className="coding-primary" disabled={busy} onClick={()=>void connect()}>Connect repository</button></div>
      {workspaces.length>0&&<select value={workspaceId} onChange={e=>{setWorkspaceId(e.target.value);setPlan(null);setAgentRun(null);setOpened('');setJob(null);setJobHistory([]);}}>{workspaces.map(item=><option key={item.id} value={item.id}>{item.name} · {item.branch}</option>)}</select>}
      {active&&<div className="coding-workspace-meta"><span><GitBranch size={13}/> {active.branch}</span><a href={active.url} target="_blank" rel="noreferrer">{active.url}</a></div>}
      {active&&<div className="coding-session-bar"><b>Agent sessions</b><select value={sessionId} onChange={e=>void resumeSession(e.target.value)}><option value="">Select a saved session…</option>{sessions.map(item=><option key={item.id} value={item.id}>{item.title} · {item.status}</option>)}</select><button className="coding-secondary" onClick={()=>void createSession()}>Save / start session</button></div>}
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
          <div className="coding-agent-actions"><button className="coding-secondary" disabled={busy||!model||!selectedPaths.length} onClick={()=>void startAgentRun()}><Sparkles size={15}/> Start multi-step run</button>{agentRun&&<button className="coding-primary" disabled={busy||agentRun.status==='completed'||(agentRun.status==='awaiting_approval'&&!!plan)} onClick={()=>void generateAgentStep()}><ChevronRight size={15}/> Generate next step</button>}</div>
          {agentRun&&<div className="coding-agent-run"><div><b>Autonomous task progress</b><span>{agentRun.completed_steps}/{agentRun.total_steps} steps · {agentRun.status.replaceAll('_',' ')}</span></div><p>{agentRun.summary}</p>
            <div className="coding-agent-tool-request">
              <b>Supervised sandbox tools</b>
              <p>Ask to run an allowlisted test or build. Nothing executes until you approve the exact check.</p>
              <textarea value={toolRationale} onChange={e=>setToolRationale(e.target.value)} aria-label="Reason for sandbox check" placeholder="Why should this check run?"/>
              <div className="coding-agent-actions">
                <button className="coding-secondary" disabled={busy||!['ready','completed'].includes(agentRun.status)||!sandbox?.ready||!!(toolRequest&&['pending','starting','approved'].includes(toolRequest.status))} onClick={()=>void suggestAgentTool()}>Ask agent to request a check</button>
                <button className="coding-secondary" disabled={busy||!['ready','completed'].includes(agentRun.status)||!sandbox?.ready||!!(toolRequest&&['pending','starting','approved'].includes(toolRequest.status))} onClick={()=>void requestAgentTool()}>Request {check}</button>
              </div>
              {toolRequest&&<div className="coding-agent-tool-status">
                <b>{toolRequest.check_name} · {toolRequest.status.replaceAll('_',' ')}</b>
                <small>{toolRequest.rationale}</small>
                {toolRequest.status==='pending'&&<div className="coding-agent-actions"><button className="coding-primary" onClick={()=>void approveAgentTool(true)}>Approve and run</button><button className="coding-secondary" onClick={()=>void approveAgentTool(false)}>Reject</button></div>}
                {toolRequest.status==='approved'&&<small>Job: {toolRequest.job_id||'starting'} · execution remains inside the sandbox</small>}
                {toolRequest.status==='inspected'&&<small>Result inspected and saved as evidence for the next agent step.</small>}
                {toolRequest.job&&['succeeded','failed','cancelled','interrupted'].includes(toolRequest.job.status)&&toolRequest.status==='approved'&&<button className="coding-secondary" disabled={busy} onClick={()=>void inspectAgentTool()}>Agent: inspect test result</button>}
              </div>}
              {toolInspection&&<div className="coding-agent-tool-inspection">
                <b>Agent inspection</b><p>{toolInspection.summary}</p>
                {toolInspection.findings.length>0&&<><b>Findings</b><ul>{toolInspection.findings.map((item,i)=><li key={i}>{item}</li>)}</ul></>}
                {toolInspection.suggested_changes.length>0&&<><b>Suggested fixes</b><ul>{toolInspection.suggested_changes.map((item,i)=><li key={i}>{item}</li>)}</ul></>}
                <small>Next: {toolInspection.next_action}</small>
              </div>}
              {recovery&&<div className="coding-recovery-panel">
                <b>Supervised failure recovery · {recovery.status.replaceAll('_',' ')}</b>
                <p>Verification attempts: {recovery.attempt_count}/{recovery.max_attempts}. Every fix and every rerun requires a separate approval.</p>
                {recovery.last_inspection&&<small>Latest result: {recovery.last_inspection.summary}</small>}
                {recovery.status==='awaiting_test_approval'&&<button className="coding-primary" disabled={busy||recovery.attempt_count>=recovery.max_attempts} onClick={()=>void requestRecoveryTest()}>Request approval to rerun {check}</button>}
                {recovery.status==='running'&&<small>Approved verification is running in the isolated sandbox.</small>}
                {recovery.status==='completed'&&<small>Recovery verified successfully. Review the final diff before committing.</small>}
                {recovery.status==='stopped'&&<small>Retry limit reached. Further changes require manual review.</small>}
                {recovery.status==='failed_review'&&<button className="coding-secondary" disabled={busy||recovery.attempt_count>=recovery.max_attempts} onClick={()=>void proposeRecovery()}>Analyse failure and propose next fix</button>}
              </div>}
              {toolRequest?.status==='inspected'&&job&&['failed','interrupted'].includes(job.status)&&(!recovery||recovery.status==='completed'||recovery.status==='stopped')&&<button className="coding-secondary" disabled={busy} onClick={()=>void proposeRecovery()}>Analyse failure and propose recovery</button>}
            </div>
            <ol>{agentRun.steps.map((step,index)=><li key={index} className={index<agentRun.current_step?'completed':index===agentRun.current_step?'current':''}>{step}</li>)}</ol>{agentRun.status==='awaiting_approval'&&<small>Review and apply the current step's selected file changes before continuing.</small>}{agentRun.status==='completed'&&<small>All planned steps have been explicitly approved and completed. Run checks and review the final diff.</small>}</div>}
          {specialists.length>0&&<div className="coding-specialists"><h3>Specialist agent handoff</h3>{specialists.map(item=><details key={item.role} open><summary>{item.role}</summary><pre>{item.result}</pre></details>)}</div>}
          {plan&&<div className="coding-plan"><h3>Proposed plan</h3><p>{plan.summary}</p><ol>{plan.steps.map((step,i)=><li key={i}>{step}</li>)}</ol><h4>Proposed file changes ({plan.edits.length})</h4>{plan.edits.map(edit=><details key={edit.path}><summary><label><input type="checkbox" checked={approvedPaths.includes(edit.path)} onChange={e=>setApprovedPaths(current=>e.target.checked?[...current,edit.path]:current.filter(path=>path!==edit.path))}/> {edit.is_new?'Create':'Edit'} · {edit.path}</label></summary><pre>{edit.content}</pre></details>)}<button className="coding-primary" disabled={busy||!approvedPaths.length||(recovery?.status==='proposed'&&approvedPaths.length!==plan.edits.length)} onClick={()=>void (recovery?.status==='proposed'?applyRecovery():applyPlan())}><ShieldCheck size={15}/> {recovery?.status==='proposed'?'Apply complete recovery patch':'Apply '+approvedPaths.length+' approved file(s)'}</button></div>}
        </div>
      </div>
      <div className="panel coding-tools"><div className="coding-section-title"><Wrench size={16}/><b>Development tools</b></div><div className="coding-tool-row"><select value={check} onChange={e=>setCheck(e.target.value)}>{['npm run build','npm test','pytest','python -m pytest','cargo test','go test ./...'].map(x=><option key={x}>{x}</option>)}</select><button onClick={()=>void runCheck()} disabled={busy||!sandbox?.ready||!!(job&&['queued','running','cancelling'].includes(job.status))}><Play size={14}/> Start background check</button><button onClick={()=>void review()} disabled={busy||!model}>AI code review</button></div>
        {job&&<div className="coding-job"><div><b>{job.check_name}</b><span>{job.status.toUpperCase()} · attempt {job.attempt||1}</span></div><p>{job.progress}</p>{job.failure_code&&<small>Failure category: {job.failure_code.replaceAll('_',' ')}{job.retryable?' · retry available':''}</small>}{['queued','running','cancelling'].includes(job.status)&&<button className="coding-secondary" onClick={()=>void cancelJob()}>Cancel job</button>}</div>}
        {jobHistory.length>0&&<details className="coding-job-history"><summary>Recent task history ({jobHistory.length})</summary>{jobHistory.map(item=><div key={item.id}><b>{item.check_name}</b><span>{item.status}</span><small>{item.progress} · attempt {item.attempt||1}{item.failure_code?' · '+item.failure_code.replaceAll('_',' '):''}</small>{['failed','cancelled','interrupted'].includes(item.status)&&<button className="coding-secondary" onClick={()=>void retryJob(item.id)}>Retry</button>}</div>)}</details>}
        <pre className="coding-output">{output||'Test results, code reviews and analysis output will appear here.'}</pre></div>
      <div className="panel coding-git"><div className="coding-section-title"><GitBranch size={16}/><b>Git integration</b></div><pre className="coding-output">{gitStatus||'Git status not loaded.'}</pre><div className="coding-tool-row"><input value={branch} onChange={e=>setBranch(e.target.value)} aria-label="New branch name"/><button onClick={()=>void createBranch()} disabled={busy}>Create branch</button></div><div className="coding-tool-row"><input value={commitMessage} onChange={e=>setCommitMessage(e.target.value)} aria-label="Commit message"/><button onClick={()=>void commit()} disabled={busy||!selectedPaths.length}><GitCommit size={14}/> Commit selected files</button></div><div className="coding-tool-row"><input value={prTitle} onChange={e=>setPrTitle(e.target.value)} aria-label="Pull request title"/><button onClick={()=>void createPr()} disabled={busy}><GitPullRequest size={14}/> Push and open PR</button></div></div>
      <div className="panel coding-rea"><div className="coding-section-title"><Microscope size={17}/><b>REA · Reverse Engineer Anything</b><span className="rea-unavailable">EXECUTION DISABLED</span></div><p className="coding-help">REA reverse-engineering support is temporarily unavailable. The previous execution path is disabled because it has not yet been integrated into the isolated sandbox.</p><div className="coding-rea-status">Package: {rea?.package||'rea-agents@7.0.0'} · Licence: MIT · Node: {rea?.node_version||'not detected'}</div><p className="coding-help">No REA command can be launched from this workspace. It will return only after sandbox integration and security tests are complete.</p></div>
    </>}
    {notice&&<p className="coding-notice" role="status">{notice}</p>}
    <div className="coding-safety"><AlertTriangle size={15}/><p><b>Safety controls:</b> repository commands are allowlisted, shell execution is disabled, source paths are restricted to the workspace, AI edits require approval and create rollback backups. Running project build/test scripts executes code from the connected repository, so only connect repositories you trust. REA execution is currently disabled.</p></div>
  </section>;
}
