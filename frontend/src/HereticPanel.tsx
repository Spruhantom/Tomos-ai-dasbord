import { useEffect, useState } from 'react';
import { Cpu, ExternalLink, ShieldAlert, Terminal } from 'lucide-react';

const api = (path: string) => (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000') + path;
type Status = { enabled: boolean; installed: boolean; executable: string | null; installation: string; runs_in_dashboard: boolean; note: string };

export default function HereticPanel() {
  const [status, setStatus] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);
  const [model, setModel] = useState('');
  const [notice, setNotice] = useState('');

  const refresh = async () => {
    const response = await fetch(api('/api/integrations/heretic'));
    if (!response.ok) throw new Error('Could not read Heretic integration status.');
    setStatus(await response.json());
  };
  useEffect(() => { void refresh().catch(error => setNotice(error.message)); }, []);

  const toggle = async (enabled: boolean) => {
    setBusy(true);
    try {
      const response = await fetch(api('/api/integrations/heretic'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled }),
      });
      if (!response.ok) throw new Error('Could not update the Heretic setting.');
      setStatus(await response.json());
      setNotice(enabled ? 'Heretic support enabled.' : 'Heretic support disabled.');
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Update failed.');
    } finally { setBusy(false); }
  };

  const command = model.trim() ? `heretic ${model.trim()}` : 'heretic <hugging-face-model-id>';
  const copy = () => {
    void navigator.clipboard.writeText(command)
      .then(() => setNotice('Heretic command copied.'))
      .catch(() => setNotice('Clipboard access is unavailable.'));
  };

  return <section className="heretic-panel">
    <div className="panel heretic-intro">
      <div className="heretic-icon"><Cpu size={22}/></div>
      <div><h2>Heretic model tools</h2><p>Optional integration for experimenting with local model behaviour. Heretic modifies model weights; it is not a chat provider.</p></div>
      <span className={status?.enabled ? 'heretic-enabled' : 'heretic-disabled'}>{status?.enabled ? 'ENABLED' : 'DISABLED'}</span>
    </div>
    <div className="panel heretic-settings">
      <div className="heretic-toggle-row">
        <div><b>Enable Heretic integration</b><small>Off by default. This setting enables the TomOS integration panel; it does not install or run Heretic.</small></div>
        <label className="heretic-switch"><input type="checkbox" checked={status?.enabled || false} disabled={!status || busy} onChange={event => void toggle(event.target.checked)}/><span/></label>
      </div>
      <div className="heretic-status-grid">
        <div><small>CLI status</small><b>{status?.installed ? 'Detected in backend environment' : 'Not detected'}</b></div>
        <div><small>Execution</small><b>External terminal</b></div>
        <div><small>Integration mode</small><b>Optional / isolated</b></div>
      </div>
      {!status?.installed && <div className="heretic-warning"><ShieldAlert size={16}/><p>Heretic is not installed in the backend environment. Install it in its own Python virtual environment, with a PyTorch build suitable for your GPU, then ensure the <code>heretic</code> command is on the backend PATH.</p></div>}
      <div className="heretic-install">
        <b>Installation guidance</b>
        <code>python -m venv heretic-venv
source heretic-venv/bin/activate
# Install the matching PyTorch build for your GPU first
pip install -U heretic-llm</code>
        <a href="https://heretic-project.org/installation" target="_blank" rel="noreferrer">Official installation guide <ExternalLink size={12}/></a>
      </div>
      <div className="heretic-launch">
        <label>Hugging Face model ID<input value={model} onChange={event => setModel(event.target.value)} placeholder="Qwen/Qwen3.5-4B"/></label>
        <div className="heretic-command"><code>{command}</code><button className="memory-button" onClick={copy}><Terminal size={14}/> Copy command</button></div>
        <p>Run the copied command in the dedicated Heretic virtual environment and complete its interactive prompts there. TomOS does not yet supervise the optimisation process or import the resulting model automatically.</p>
      </div>
      {notice && <p className="memory-notice" role="status">{notice}</p>}
    </div>
    <div className="heretic-disclaimer"><ShieldAlert size={15}/><p><b>Important:</b> Heretic can materially change a model's refusal behaviour and outputs. Keep the original model unchanged, review the output and model licence, and evaluate modified models before using them. Heretic is licensed AGPL-3.0-or-later; check the licence before redistributing an integrated or modified copy. Its upstream GitHub repository is archived, so review release provenance before installing.</p></div>
  </section>;
}
