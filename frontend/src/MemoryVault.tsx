import { useEffect, useState } from 'react';
import { BookOpen, Download, Pencil, Plus, Search, ShieldCheck, Trash2, X, Sparkles, Check } from 'lucide-react';

type Memory = { id: string; title: string; content: string; category: string; tags: string[]; source: string; created_at: string; updated_at: string };
type Message = { role: 'assistant' | 'user'; content: string };
type Suggestion = { title: string; content: string; category: string; tags: string[] };
const api = (path: string) => (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000') + path;

export default function MemoryVault({ messages, includeContext, onIncludeContextChange, selectedModel }: {
  messages: Message[]; includeContext: boolean; onIncludeContextChange: (value: boolean) => void; selectedModel: string;
}) {
  const [memories, setMemories] = useState<Memory[]>([]);
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('All');
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [tags, setTags] = useState('');
  const [source, setSource] = useState('');
  const [editId, setEditId] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const [editorCategory, setEditorCategory] = useState('General');
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [suggesting, setSuggesting] = useState(false);
  const categories = ['All', 'Personal', 'Projects', 'Preferences', 'Instructions', 'Technical', 'General'];

  const refresh = async () => {
    const params = new URLSearchParams();
    if (query.trim()) params.set('q', query.trim());
    if (category !== 'All') params.set('category', category);
    const response = await fetch(api('/api/memory?' + params.toString()));
    if (!response.ok) throw new Error('Could not load the Memory Vault.');
    setMemories((await response.json()).memories);
  };
  useEffect(() => { void refresh().catch(error => setNotice(error.message)); }, [query, category]);

  const resetEditor = () => { setTitle(''); setContent(''); setTags(''); setSource(''); setEditId(null); setEditorCategory('General'); setShowEditor(false); };
  const edit = (memory: Memory) => {
    setEditId(memory.id); setTitle(memory.title); setContent(memory.content);
    setTags(memory.tags.join(', ')); setSource(memory.source); setEditorCategory(memory.category);
    setShowEditor(true);
  };
  const importConversation = () => {
    const transcript = messages.filter(message => message.content.trim()).map(message => `${message.role === 'user' ? 'You' : 'TomOS AI'}: ${message.content}`).join('\n\n');
    if (!transcript) { setNotice('There is no conversation to import yet.'); return; }
    setTitle('Conversation notes'); setContent(transcript); setSource('Imported from current conversation');
    setEditorCategory('Projects'); setShowEditor(true); setNotice('Review the transcript and save only what you want to keep.');
  };
  const findSuggestions = async () => {
    if (!selectedModel) { setNotice('Select a connected model before asking AI to find memories.'); return; }
    if (!messages.some(message => message.role === 'user' && message.content.trim())) { setNotice('There are no user messages to review yet.'); return; }
    const [provider, model] = selectedModel.includes('::') ? selectedModel.split('::', 2) : ['lm-studio', selectedModel];
    setSuggesting(true); setNotice('Reviewing this conversation for useful long-term memories…'); setSuggestions([]);
    try {
      const response = await fetch(api('/api/memory/suggest'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ provider, model, messages: messages.slice(-40).map(message => ({ role: message.role, content: message.content })).filter(message => message.content.trim()) }) });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Could not generate memory suggestions.');
      setSuggestions(payload.suggestions || []);
      setNotice(payload.suggestions?.length ? 'Review each suggestion. Nothing has been saved yet.' : 'No durable memories were identified in this conversation.');
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Could not generate suggestions.'); }
    finally { setSuggesting(false); }
  };
  const saveSuggestion = async (suggestion: Suggestion) => {
    const response = await fetch(api('/api/memory'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...suggestion, source: 'AI suggestion from current conversation' }) });
    if (!response.ok) { setNotice('Could not save this suggestion.'); return; }
    setSuggestions(current => current.filter(item => item !== suggestion));
    await refresh(); setNotice('Approved memory saved to this device.');
  };
  const save = async () => {
    if (!title.trim() || !content.trim()) { setNotice('Add a title and some information first.'); return; }
    setBusy(true); setNotice('');
    try {
      const response = await fetch(api('/api/memory'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: editId, title, content, category: editorCategory,
          tags: tags.split(',').map(tag => tag.trim()).filter(Boolean), source }),
      });
      if (!response.ok) { const payload = await response.json().catch(() => ({})); throw new Error(payload.detail || 'Could not save memory.'); }
      await refresh(); resetEditor(); setNotice('Memory saved on this device.');
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Could not save memory.'); }
    finally { setBusy(false); }
  };
  const remove = async (memory: Memory) => {
    if (!window.confirm(`Delete "${memory.title}" from the local vault?`)) return;
    const response = await fetch(api('/api/memory/' + encodeURIComponent(memory.id)), { method: 'DELETE' });
    if (!response.ok) { setNotice('Could not delete that memory.'); return; }
    await refresh(); setNotice('Memory deleted.');
  };
  const exportVault = () => {
    const markdown = memories.map(memory => `# ${memory.title}\n\nCategory: ${memory.category}\nTags: ${memory.tags.join(', ')}\nSource: ${memory.source}\n\n${memory.content}`).join('\n\n---\n\n');
    const url = URL.createObjectURL(new Blob([markdown], { type: 'text/markdown;charset=utf-8' }));
    const link = document.createElement('a'); link.href = url; link.download = 'tomos-memory-vault.md'; link.click(); URL.revokeObjectURL(url);
  };

  return <section className="memory-vault">
    <div className="memory-intro panel">
      <div className="memory-intro-icon"><BookOpen size={23}/></div>
      <div><h2>Your information, kept close.</h2><p>A searchable, editable text vault stored in TomOS's local data directory. Nothing is automatically sent to a model.</p></div>
      <span className="memory-local"><ShieldCheck size={14}/> LOCAL STORAGE</span>
    </div>
    <div className="memory-controls panel">
      <label className="memory-context-toggle"><input type="checkbox" checked={includeContext} onChange={event => onIncludeContextChange(event.target.checked)}/><span><b>Allow AI to use relevant memories</b><small>When enabled, matching notes are added to chat context and sent to the selected provider. Cloud providers may process that context.</small></span></label>
      <div className="memory-toolbar">
        <div className="memory-search"><Search size={16}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search your vault…"/></div>
        <select value={category} onChange={event => setCategory(event.target.value)}>{categories.map(item => <option key={item}>{item}</option>)}</select>
        <button className="memory-button" onClick={() => void findSuggestions()} disabled={suggesting || !selectedModel}><Sparkles size={15}/>{suggesting ? "Finding memories…" : "Find memories with AI"}</button>
        <button className="memory-button" onClick={importConversation}><Download size={15}/> Import conversation</button>
        <button className="memory-button primary" onClick={() => { resetEditor(); setShowEditor(true); }}><Plus size={15}/> New memory</button>
        <button className="memory-button" onClick={exportVault} disabled={!memories.length}>Export Markdown</button>
      </div>
      {notice && <p className="memory-notice" role="status">{notice}</p>}
      {suggestions.length > 0 && <div className="memory-suggestions"><h3>Suggested memories · approval required</h3>{suggestions.map((suggestion,index)=><article className="memory-suggestion" key={index}><div><span>{suggestion.category}</span><b>{suggestion.title}</b><p>{suggestion.content}</p><small>{suggestion.tags.join(" · ")}</small></div><div><button className="memory-button primary" onClick={() => void saveSuggestion(suggestion)}><Check size={13}/> Save</button><button className="memory-button" onClick={() => setSuggestions(current => current.filter((_,i)=>i!==index))}>Dismiss</button></div></article>)}</div>}
    </div>
    {showEditor && <div className="memory-editor panel">
      <div className="memory-editor-head"><h3>{editId ? 'Edit memory' : 'New memory'}</h3><button onClick={resetEditor} aria-label="Close editor"><X size={16}/></button></div>
      <div className="memory-form-grid">
        <label>Title<input value={title} onChange={event => setTitle(event.target.value)} maxLength={160} placeholder="A useful fact or decision"/></label>
        <label>Category<select value={editorCategory} onChange={event => setEditorCategory(event.target.value)}>{categories.filter(item => item !== 'All').map(item => <option key={item}>{item}</option>)}</select></label>
        <label className="memory-wide">Information<textarea value={content} onChange={event => setContent(event.target.value)} rows={7} maxLength={20000} placeholder="Write the information you want TomOS to remember…"/></label>
        <label>Tags<input value={tags} onChange={event => setTags(event.target.value)} placeholder="comma, separated, tags"/></label>
        <label>Source<input value={source} onChange={event => setSource(event.target.value)} placeholder="Conversation, project or note"/></label>
      </div>
      <div className="memory-editor-actions"><button className="memory-button" onClick={resetEditor}>Cancel</button><button className="memory-button primary" onClick={() => void save()} disabled={busy}>{busy ? 'Saving…' : 'Save memory'}</button></div>
    </div>}
    <div className="memory-list-heading"><div><h3>Saved memories</h3><p>{memories.length} {memories.length === 1 ? 'entry' : 'entries'} in your vault</p></div></div>
    {memories.length ? <div className="memory-grid">{memories.map(memory => <article className="memory-card panel" key={memory.id}>
      <div className="memory-card-head"><span>{memory.category}</span><div><button onClick={() => edit(memory)} aria-label={`Edit ${memory.title}`}><Pencil size={14}/></button><button onClick={() => void remove(memory)} aria-label={`Delete ${memory.title}`}><Trash2 size={14}/></button></div></div>
      <h3>{memory.title}</h3><p>{memory.content}</p>
      {memory.tags.length > 0 && <div className="memory-tags">{memory.tags.map(tag => <span key={tag}>{tag}</span>)}</div>}
      {memory.source && <small className="memory-source">Source: {memory.source}</small>}
    </article>)}</div> : <div className="memory-empty panel"><BookOpen size={25}/><b>Your vault is ready.</b><p>Save a project decision, preference, instruction or conversation note to get started.</p></div>}
  </section>;
}
