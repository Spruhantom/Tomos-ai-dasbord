import { useEffect, useRef, useState } from 'react';
import ModelsPanel from './ModelsPanel';
import BuildPanel from './BuildPanel';
import MemoryVault from './MemoryVault';
import HereticPanel from './HereticPanel';
import CodingWorkspacePanel from './CodingWorkspace';
import type { MicTranscriber as MoonshineMicTranscriber } from '@moonshine-ai/moonshine-wasm';
import { Activity, AudioLines, Bot, BookOpen, Boxes, BrainCircuit, Check, ChevronDown, CircleHelp, Command, FileText, Gauge, Headphones, LayoutDashboard, Mic, MicOff, Plus, Send, Settings2, ShieldCheck, Sparkles, Volume2, VolumeX, Workflow, X, Trash2, Radio, Cpu, Play, Download, Code2 } from 'lucide-react';

type Message = { role: 'assistant' | 'user'; content: string };
type SpeechRecognitionLike = {
  lang: string; continuous: boolean; interimResults: boolean;
  onresult: ((event: any) => void) | null; onerror: ((event: { error?: string }) => void) | null; onend: (() => void) | null;
  start(): void; stop(): void;
};
declare global { interface Window { SpeechRecognition?: new () => SpeechRecognitionLike; webkitSpeechRecognition?: new () => SpeechRecognitionLike } }

const fortyBars = Array.from({ length: 40 }, (_, index) => index);

const nav = [
  { label: 'Workspace', items: [{ name: 'Overview', icon: LayoutDashboard }, { name: 'AI Assistant', icon: Bot }, { name: 'Voice centre', icon: Headphones }] },
  { label: 'Build', items: [{ name: 'Workflows', icon: Workflow }, { name: 'AI agents', icon: Boxes }, { name: 'Documents', icon: FileText }, { name: 'Memory Vault', icon: BookOpen }, { name: 'Heretic tools', icon: Cpu }, { name: 'Coding Workspace', icon: Code2 }] },
  { label: 'System', items: [{ name: 'Models & providers', icon: BrainCircuit }, { name: 'Settings', icon: Settings2 }] },
];

export default function App() {
  const [active, setActive] = useState('Overview');
  const [input, setInput] = useState('');
  const [listening, setListening] = useState(false);
  const [offlineListening, setOfflineListening] = useState(false);
  const [offlineLoading, setOfflineLoading] = useState(false);
  const [offlineProgress, setOfflineProgress] = useState(0);
  const [offlineStatus, setOfflineStatus] = useState('Model not loaded');
  const [speechInputMode, setSpeechInputMode] = useState<'browser' | 'offline'>(() => localStorage.getItem('tomos-speech-input-mode') === 'offline' ? 'offline' : 'browser');
  const offlineMic = useRef<MoonshineMicTranscriber | null>(null);
  const offlineModelReady = useRef(false);
  const offlineFinalLines = useRef<string[]>([]);
  const [voiceNotice, setVoiceNotice] = useState('');
  const voiceFailed = useRef(false);
  const speechDetected = useRef(false);
  const [messages, setMessages] = useState<Message[]>(() => {
    try { const saved = localStorage.getItem('tomos-chat-history'); return saved ? JSON.parse(saved) as Message[] : [{ role: 'assistant', content: 'Welcome to TomOS AI Command Centre. Select a model from any connected provider to start chatting.' }]; }
    catch { return [{ role: 'assistant', content: 'Welcome to TomOS AI Command Centre. Select a model from any connected provider to start chatting.' }]; }
  });
  const [apiStatus, setApiStatus] = useState('Checking');
  const [selectedModel, setSelectedModel] = useState(() => localStorage.getItem('tomos-selected-model') || '');
  const [sending, setSending] = useState(false);
  const [includeVaultContext, setIncludeVaultContext] = useState(() => localStorage.getItem('tomos-memory-context') === 'true');
  const [speakReplies, setSpeakReplies] = useState(() => localStorage.getItem('tomos-speak-replies') === 'true');
  const [speechVoices, setSpeechVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [selectedSpeechVoice, setSelectedSpeechVoice] = useState(() => localStorage.getItem('tomos-speech-voice') || '');
  const [speechRate, setSpeechRate] = useState(() => Number(localStorage.getItem('tomos-speech-rate') || '0.92'));
  const [speechPitch, setSpeechPitch] = useState(() => Number(localStorage.getItem('tomos-speech-pitch') || '0.88'));
  const [speechOutputMode, setSpeechOutputMode] = useState<'browser' | 'piper'>(() => localStorage.getItem('tomos-speech-output-mode') === 'piper' ? 'piper' : 'browser');
  const [piperVoices, setPiperVoices] = useState<Array<{ id: string; name: string; language: string; quality: string }>>([]);
  const [piperVoiceId, setPiperVoiceId] = useState(() => localStorage.getItem('tomos-piper-voice') || '');
  const [piperRuntimeAvailable, setPiperRuntimeAvailable] = useState(false);
  const [piperVoiceDirectory, setPiperVoiceDirectory] = useState('');
  const [piperCatalog, setPiperCatalog] = useState<Array<{ id: string; name: string; language: string; quality: string; size_bytes: number; license: string; installed: boolean }>>([]);
  const [piperDownloads, setPiperDownloads] = useState<Record<string, { status: string; progress?: number; downloaded_bytes?: number; total_bytes?: number; error?: string }>>({});
  const piperAudio = useRef<HTMLAudioElement | null>(null);
  const recognition = useRef<SpeechRecognitionLike | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const [micLevel, setMicLevel] = useState(0);
  const audioStream = useRef<MediaStream | null>(null);
  const audioContext = useRef<AudioContext | null>(null);
  const audioFrame = useRef<number | null>(null);

  const stopAudioMeter = () => {
    if (audioFrame.current !== null) cancelAnimationFrame(audioFrame.current);
    audioFrame.current = null;
    audioStream.current?.getTracks().forEach(track => track.stop());
    audioStream.current = null;
    const context = audioContext.current;
    audioContext.current = null;
    if (context && context.state !== 'closed') void context.close().catch(() => undefined);
    setMicLevel(0);
  };

  const startAudioMeter = async () => {
    if (!navigator.mediaDevices?.getUserMedia) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      if (!recognition.current) { stream.getTracks().forEach(track => track.stop()); return; }
      audioStream.current = stream;
      const context = new AudioContext();
      audioContext.current = context;
      const analyser = context.createAnalyser();
      analyser.fftSize = 256;
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      const measure = () => {
        analyser.getByteTimeDomainData(samples);
        let energy = 0;
        for (const sample of samples) { const value = (sample - 128) / 128; energy += value * value; }
        setMicLevel(Math.min(1, Math.sqrt(energy / samples.length) * 4));
        audioFrame.current = requestAnimationFrame(measure);
      };
      measure();
    } catch {
      // SpeechRecognition can still work when a separate analyser stream is unavailable.
      setMicLevel(0);
    }
  };

  useEffect(() => {
    fetch((import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000') + '/health')
      .then(r => r.ok ? r.json() : Promise.reject())
      .then(() => setApiStatus('Backend online'))
      .catch(() => setApiStatus('Backend not connected'));
  }, []);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages]);
  useEffect(() => { localStorage.setItem('tomos-chat-history', JSON.stringify(messages.slice(-100))); }, [messages]);
  useEffect(() => { localStorage.setItem('tomos-speak-replies', String(speakReplies)); }, [speakReplies]);
  useEffect(() => { localStorage.setItem('tomos-speech-input-mode', speechInputMode); }, [speechInputMode]);
  useEffect(() => { localStorage.setItem('tomos-memory-context', String(includeVaultContext)); }, [includeVaultContext]);
  useEffect(() => {
    if (!('speechSynthesis' in window)) return;
    const updateVoices = () => {
      const voices = window.speechSynthesis.getVoices();
      setSpeechVoices(voices);
      if (!selectedSpeechVoice && voices.length) {
        const british = voices.find(voice => voice.lang.toLowerCase() === 'en-gb');
        if (british) setSelectedSpeechVoice(british.voiceURI);
      }
    };
    updateVoices();
    window.speechSynthesis.addEventListener('voiceschanged', updateVoices);
    return () => window.speechSynthesis.removeEventListener('voiceschanged', updateVoices);
  }, [selectedSpeechVoice]);
  useEffect(() => { localStorage.setItem('tomos-speech-voice', selectedSpeechVoice); }, [selectedSpeechVoice]);
  useEffect(() => { localStorage.setItem('tomos-speech-rate', String(speechRate)); }, [speechRate]);
  useEffect(() => { localStorage.setItem('tomos-speech-pitch', String(speechPitch)); }, [speechPitch]);
  useEffect(() => { localStorage.setItem('tomos-speech-output-mode', speechOutputMode); }, [speechOutputMode]);
  useEffect(() => { localStorage.setItem('tomos-piper-voice', piperVoiceId); }, [piperVoiceId]);
  useEffect(() => {
    let active = true;
    const refreshPiper = async () => {
      const api = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
      try {
        const [voicesResponse, catalogResponse] = await Promise.all([
          fetch(api + '/api/voice/piper/voices'),
          fetch(api + '/api/voice/piper/catalog'),
        ]);
        if (!voicesResponse.ok || !catalogResponse.ok) throw new Error('Piper status unavailable');
        const [voicesData, catalogData] = await Promise.all([voicesResponse.json(), catalogResponse.json()]);
        if (!active) return;
        setPiperVoices(voicesData.voices || []);
        setPiperRuntimeAvailable(Boolean(voicesData.runtime_available));
        setPiperVoiceDirectory(voicesData.voice_directory || '');
        setPiperCatalog(catalogData.voices || []);
        setPiperDownloads(catalogData.downloads || {});
        if (!piperVoiceId && voicesData.voices?.length) setPiperVoiceId(voicesData.voices[0].id);
      } catch {
        if (active) setPiperRuntimeAvailable(false);
      }
    };
    void refreshPiper();
    const timer = window.setInterval(refreshPiper, 2500);
    return () => { active = false; window.clearInterval(timer); };
  }, [piperVoiceId]);

  const installPiperVoice = async (voiceId: string) => {
    const api = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
    try {
      const response = await fetch(api + '/api/voice/piper/catalog/install/' + encodeURIComponent(voiceId), { method: 'POST' });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || 'Could not start voice download.');
      setVoiceNotice('Downloading Piper voice. Progress and checksum verification are shown below.');
    } catch (error) {
      setVoiceNotice(error instanceof Error ? error.message : 'Could not download Piper voice.');
    }
  };

  const uninstallPiperVoice = async (voiceId: string) => {
    const api = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
    try {
      const response = await fetch(api + '/api/voice/piper/catalog/installed/' + encodeURIComponent(voiceId), { method: 'DELETE' });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || 'Could not remove voice.');
      if (piperVoiceId === voiceId) setPiperVoiceId('');
      setVoiceNotice('Piper voice removed from local storage.');
    } catch (error) {
      setVoiceNotice(error instanceof Error ? error.message : 'Could not remove Piper voice.');
    }
  };
  useEffect(() => { const sync = (event: Event) => setSelectedModel((event as CustomEvent<string>).detail || ''); window.addEventListener('tomos-model-selected', sync); return () => window.removeEventListener('tomos-model-selected', sync); }, []);
  useEffect(() => () => { recognition.current?.stop(); const mic = offlineMic.current; if (mic) { void mic.stop().catch(() => undefined).finally(() => mic.close()); offlineMic.current = null; } piperAudio.current?.pause(); stopAudioMeter(); }, []);

  const playPiperSpeech = async (text: string) => {
    if (!piperRuntimeAvailable || !piperVoiceId) { setVoiceNotice('Piper is selected, but its runtime or a voice model is not installed. Check the Piper setup details below.'); return; }
    try {
      const response = await fetch((import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000') + '/api/voice/piper/speak', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: text.slice(0, 5000), voice_id: piperVoiceId, length_scale: 1 / speechRate }),
      });
      if (!response.ok) { const detail = await response.json().catch(() => ({})); throw new Error(detail.detail || 'Piper speech generation failed.'); }
      const audioUrl = URL.createObjectURL(await response.blob());
      piperAudio.current?.pause();
      const audio = new Audio(audioUrl);
      piperAudio.current = audio;
      audio.onended = () => { URL.revokeObjectURL(audioUrl); if (piperAudio.current === audio) piperAudio.current = null; };
      audio.onerror = () => { URL.revokeObjectURL(audioUrl); if (piperAudio.current === audio) piperAudio.current = null; setVoiceNotice('The generated Piper audio could not be played.'); };
      await audio.play();
      setVoiceNotice('Speaking with Piper. Audio was generated by your local backend.');
    } catch (error) { setVoiceNotice(error instanceof Error ? error.message : 'Piper could not generate speech.'); }
  };

  const toggleOfflineVoice = async () => {
    if (offlineLoading) return;
    if (offlineListening) {
      try {
        await offlineMic.current?.stop();
        setVoiceNotice('Offline transcription finished. Review the text before sending.');
      } catch (error) {
        setVoiceNotice(error instanceof Error ? error.message : 'Offline speech could not stop cleanly.');
      }
      setOfflineListening(false);
      setListening(false);
      return;
    }
    if (!window.isSecureContext) {
      setVoiceNotice('Offline microphone access requires a secure context (HTTPS or localhost).');
      return;
    }
    if (!window.crossOriginIsolated) {
      setVoiceNotice('Offline speech needs cross-origin isolation. Use the TomOS Vite server or a deployment configured with COOP/COEP headers.');
      return;
    }
    setOfflineLoading(true);
    setOfflineProgress(0);
    try {
      let mic = offlineMic.current;
      if (!mic) {
        const moonshineUrl = 'https://cdn.jsdelivr.net/npm/@moonshine-ai/moonshine-wasm@0.1.6/dist/index.js';
        const moonshine = await import(/* @vite-ignore */ moonshineUrl) as typeof import('@moonshine-ai/moonshine-wasm');
        mic = new moonshine.MicTranscriber()
          .language('en')
          .modelArch(moonshine.ModelArch.TinyStreaming)
          .onProgress((fraction, file) => {
            setOfflineProgress(Math.round(fraction * 100));
            setOfflineStatus(file ? 'Downloading ' + file : 'Downloading offline speech model');
          })
          .onText(text => {
            const draft = [...offlineFinalLines.current, text].filter(Boolean).join(' ');
            setInput(draft);
            setVoiceNotice('On-device transcription in progress. Audio stays on this device.');
          })
          .onLine(line => {
            const finalText = line.text.trim();
            if (finalText) offlineFinalLines.current = [...offlineFinalLines.current, finalText];
            setInput(offlineFinalLines.current.join(' '));
          });
        offlineMic.current = mic;
      }
      if (!offlineModelReady.current) {
        setOfflineStatus('Preparing offline speech model');
        await mic.load();
        offlineModelReady.current = true;
        setOfflineProgress(100);
        setOfflineStatus('Ready · cached on this device');
      }
      await mic.start();
      setOfflineListening(true);
      setListening(true);
      setVoiceNotice('Offline listening is active. Speak naturally, then stop and review your transcript.');
    } catch (error) {
      setOfflineStatus('Unavailable');
      setVoiceNotice(error instanceof Error ? error.message : 'Could not load or start offline speech recognition.');
      setOfflineListening(false);
      setListening(false);
    } finally {
      setOfflineLoading(false);
    }
  };

  const toggleVoice = () => {
    if (offlineListening) { void toggleOfflineVoice(); return; }
    if (listening) { recognition.current?.stop(); recognition.current = null; stopAudioMeter(); setListening(false); return; }
    window.speechSynthesis?.cancel();
    const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Speech) { const notice = 'Speech recognition is not supported by this browser. Try a supported Chromium-based browser or type your message.'; setVoiceNotice(notice); setMessages(m => [...m, { role: 'assistant', content: notice }]); return; }
    voiceFailed.current = false;
    speechDetected.current = false;
    setVoiceNotice('Listening… speak clearly.');
    const rec = new Speech();
    recognition.current = rec;
    rec.lang = 'en-GB'; rec.continuous = false; rec.interimResults = true;
    rec.onresult = event => {
      let transcript = '';
      for (let i = event.resultIndex; i < event.results.length; i++) transcript += event.results[i][0].transcript;
      setInput(transcript);
      speechDetected.current = true;
      setVoiceNotice('Speech detected. Review the transcript before sending.');
    };
    rec.onerror = event => {
      voiceFailed.current = true;
      const errors: Record<string, string> = {
        'not-allowed': 'Microphone access was blocked. Allow microphone access in your browser settings, then try again.',
        'service-not-allowed': 'The browser blocked its speech service. Check your browser permissions and try again.',
        'audio-capture': 'No microphone was detected. Connect or enable a microphone and try again.',
        'no-speech': 'No speech was detected. Check your microphone and try again.',
        network: 'The speech recognition service could not be reached. Check your connection and retry.',
        aborted: 'Voice capture was cancelled.',
      };
      setVoiceNotice(errors[event.error || ''] || 'Voice input stopped unexpectedly. Check your microphone and try again.');
      recognition.current = null; stopAudioMeter(); setListening(false);
    };
    rec.onend = () => {
      if (!voiceFailed.current && !speechDetected.current) setVoiceNotice('No speech was captured. Check your microphone and try again.');
      recognition.current = null; stopAudioMeter(); setListening(false);
    };
    rec.start(); setListening(true); void startAudioMeter();
  };

  const clearConversation = () => {
    window.speechSynthesis?.cancel();
    setMessages([{ role: 'assistant', content: 'Conversation cleared. TomOS AI is ready for your next request.' }]);
  };

  const send = async () => {
    const text = input.trim(); if (!text || sending) return;
    if (!selectedModel) { setMessages(m => [...m, { role: 'user', content: text }, { role: 'assistant', content: 'Choose a loaded model in Models & providers before starting an AI chat.' }]); setInput(''); return; }
    const [provider, model] = selectedModel.includes('::') ? selectedModel.split('::', 2) : ['lm-studio', selectedModel];
    const history = [...messages, { role: 'user' as const, content: text }];
    setMessages([...history, { role: 'assistant', content: '' }]); setInput(''); setSending(true);
    try {
      const response = await fetch((import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000') + '/api/chat/stream', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider, model, include_memory: includeVaultContext, messages: history.map(message => ({ role: message.role, content: message.content })) }),
      });
      if (!response.ok) { const payload = await response.json().catch(() => ({})); throw new Error(payload.detail || 'The model request failed.'); }
      if (!response.body) throw new Error('This browser does not support streaming responses.');
      const reader = response.body.getReader(); const decoder = new TextDecoder();
      let buffer = '', answer = '', finished = false;
      while (!finished) {
        const { value, done } = await reader.read(); if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split(/\r?\n\r?\n/); buffer = frames.pop() || '';
        for (const frame of frames) {
          const data = frame.split(/\r?\n/).filter(line => line.startsWith('data:')).map(line => line.slice(5).trim()).join('\n');
          if (!data) continue;
          if (data === '[DONE]') { finished = true; break; }
          const event = JSON.parse(data);
          if (event.error) throw new Error(event.error);
          if (typeof event.token === 'string') {
            answer += event.token;
            setMessages(current => current.map((message, index) => index === current.length - 1 ? { ...message, content: answer } : message));
          }
        }
      }
      if (!answer.trim()) throw new Error('The model returned an empty response.');
      if (speakReplies && speechOutputMode === 'piper') {
        void playPiperSpeech(answer);
      } else if (speakReplies && 'speechSynthesis' in window) {
        const utterance = new SpeechSynthesisUtterance(answer);
        utterance.lang = 'en-GB';
        utterance.rate = speechRate;
        utterance.pitch = speechPitch;
        utterance.voice = speechVoices.find(voice => voice.voiceURI === selectedSpeechVoice) || speechVoices.find(voice => voice.lang.toLowerCase() === 'en-gb') || null;
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utterance);
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Unable to contact the selected model.';
      setMessages(current => current.map((item, index) => index === current.length - 1 ? { ...item, content: message } : item));
    } finally { setSending(false); }
  };

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><BrainCircuit size={22}/></div><div><strong>TomOS <span>AI</span></strong><small>COMMAND CENTRE</small></div></div>
      <button className="workspace-switch"><div className="workspace-avatar">T</div><span><b>Personal workspace</b><small>Local environment</small></span><ChevronDown size={15}/></button>
      {nav.map(group => <div className="nav-group" key={group.label}><p>{group.label}</p>{group.items.map(item => <button key={item.name} onClick={() => setActive(item.name)} className={active === item.name ? 'nav-item active' : 'nav-item'}><item.icon size={17}/>{item.name}{item.name === 'Voice centre' && <span className="nav-new">NEW</span>}</button>)}</div>)}
      <div className="sidebar-bottom"><div className="plan-card"><div className="plan-icon"><ShieldCheck size={17}/></div><b>Your AI, your control</b><small>Cloud and local models. Your credentials stay private.</small></div><button className="profile"><div className="profile-avatar">T</div><span><b>Workspace owner</b><small>Personal edition</small></span><Settings2 size={16}/></button></div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="crumb">Workspace <span>/</span> <b>{active}</b></div><div className="top-actions"><span className="status"><i/> {apiStatus}</span><button className="icon-button" aria-label="Help"><CircleHelp size={18}/></button><div className="profile-avatar small">T</div></div></header>
      <div className="content">
        <section className="welcome-row"><div><div className="eyebrow"><Sparkles size={14}/> YOUR INTELLIGENCE HUB</div><h1>{active === 'Overview' ? 'Your command centre.' : active + '.'}</h1><p>One workspace for your ideas, AI models and everyday workflows.</p></div><button className="date-chip"><Activity size={15}/> System overview</button></section>
        {active === "Models & providers" && <ModelsPanel />}
        {active === "Heretic tools" && <HereticPanel />}\n        {active === "Coding Workspace" && <CodingWorkspacePanel selectedModel={selectedModel} />}
        {active === "Memory Vault" && <MemoryVault messages={messages} includeContext={includeVaultContext} onIncludeContextChange={setIncludeVaultContext} selectedModel={selectedModel} />}
        {(active === "Workflows" || active === "AI agents") && <BuildPanel mode={active === "Workflows" ? "workflows" : "agents"} selectedModel={selectedModel} />}
        {(active === "AI Assistant" || active === "Voice centre") && <section className={`ai-cockpit ${active === 'Voice centre' ? 'voice-cockpit' : ''}`}>
          <div className="cockpit-topline"><div><div className="eyebrow"><Sparkles size={14}/> TOMOS INTELLIGENCE INTERFACE</div><h1>{active === 'Voice centre' ? 'Voice command.' : 'At your service.'}</h1><p>{active === 'Voice centre' ? 'Speak naturally. Your assistant is listening when you are.' : 'A live interface for your connected AI intelligence.'}</p></div><div className="cockpit-live"><span className={apiStatus === 'Backend online' ? 'live-dot' : 'idle-dot'}/>{apiStatus.toUpperCase()}</div></div>
          <div className="cockpit-grid">
            <div className="cockpit-core-panel">
              <div className={`cockpit-core ai-core-wrap ${listening ? 'core-listening' : sending ? 'core-thinking' : selectedModel ? 'core-online' : 'core-standby'}`} role="img" aria-label={listening ? 'TomOS AI is listening' : sending ? 'TomOS AI is thinking' : selectedModel ? 'TomOS AI is online' : 'TomOS AI is standing by'}>
                <div className="core-orbit orbit-a"/><div className="core-orbit orbit-b"/><div className="core-orbit orbit-c"/><div className="core-halo"/>
                <div className="core-eye"><div className="core-eye-glass"><div className="core-pupil"/><div className="core-glint"/></div><div className="core-crosshair crosshair-x"/><div className="core-crosshair crosshair-y"/></div>
                <div className="core-scanline"/><div className="core-data data-top">TOMOS / CORE 01</div><div className="core-data data-bottom">{listening ? 'AUDIO INPUT ACTIVE' : sending ? 'GENERATING RESPONSE' : selectedModel ? 'NEURAL LINK READY' : 'AWAITING MODEL'}</div>
              </div>
              <div className="cockpit-state"><span className={listening ? 'state-listening' : sending ? 'state-thinking' : 'state-idle'}/><b>{listening ? 'Listening to you' : sending ? 'Processing your request' : selectedModel ? 'AI system online' : 'System standing by'}</b><small>{selectedModel ? selectedModel.replace('::', ' / ') : 'Connect a model to begin'}</small></div>
              <div className={`voice-wave ${listening ? 'wave-active' : sending ? 'wave-thinking' : ''}`} role="img" aria-label={`Microphone input level ${Math.round(micLevel * 100)} percent`}>{fortyBars.map((_, i) => <i key={i} style={{'--bar': (i % 7) + 1, height: `${3 + micLevel * (12 + (i % 6) * 5)}px`, opacity: 0.3 + micLevel * 0.7} as React.CSSProperties}/>)}</div>
              <div className="cockpit-controls">
                <button className={listening ? 'cockpit-control active' : 'cockpit-control primary'} onClick={speechInputMode === 'offline' ? () => void toggleOfflineVoice() : toggleVoice} disabled={offlineLoading}><Mic size={17}/>{offlineLoading ? 'Loading offline model…' : offlineListening ? 'Stop offline listening' : 'Speak to TomOS'}</button>
                <button className={speakReplies ? 'cockpit-control active' : 'cockpit-control'} onClick={() => { setSpeakReplies(value => { if (value) { window.speechSynthesis?.cancel(); piperAudio.current?.pause(); } return !value; }); }}><Volume2 size={16}/>{speakReplies ? 'Voice replies on' : 'Voice replies off'}</button>
              </div>
              {voiceNotice && <p className="voice-notice" role="status" aria-live="polite">{voiceNotice}</p>}
              {active === 'Voice centre' && <div className="jarvis-voice-settings">
                <div className="jarvis-voice-heading"><div><b>JARVIS voice profile</b><small>British Executive · calm, measured delivery</small></div><span className="voice-profile-chip">LOCAL / FREE</span></div>
                <label className="voice-setting-label">Speech recognition mode</label>
                <select className="voice-setting-select" value={speechInputMode} disabled={offlineLoading || offlineListening} onChange={event => setSpeechInputMode(event.target.value as 'browser' | 'offline')}>
                  <option value="browser">Browser speech recognition</option>
                  <option value="offline">Moonshine · on-device offline</option>
                </select>
                {speechInputMode === 'offline' && <div className="offline-voice-status">
                  <div><b>{offlineStatus}</b><span>{offlineProgress}%</span></div>
                  <div className="offline-voice-track"><span style={{ width: offlineProgress + '%' }}/></div>
                  <small>English Tiny Streaming · 34M parameters. The first use downloads the model; it is cached by your browser for later offline use. Microphone audio is processed on this device.</small>
                </div>}
                <label className="voice-setting-label">Speech output engine</label>
                <select className="voice-setting-select" value={speechOutputMode} onChange={event => setSpeechOutputMode(event.target.value as 'browser' | 'piper')}>
                  <option value="browser">Browser / system voice</option>
                  <option value="piper">Piper · local offline voice</option>
                </select>
                {speechOutputMode === 'piper' ? <>
                  <label className="voice-setting-label">Installed Piper voice</label>
                  <select className="voice-setting-select" value={piperVoiceId} onChange={event => setPiperVoiceId(event.target.value)} disabled={!piperVoices.length}>
                    {piperVoices.length ? piperVoices.map(voice => <option key={voice.id} value={voice.id}>{voice.name} · {voice.language} · {voice.quality}</option>) : <option value="">No Piper voices installed</option>}
                  </select>
                  <div className="offline-voice-status">
                    <div><b>{piperRuntimeAvailable ? 'Piper runtime detected' : 'Piper runtime not detected'}</b><span>{piperVoices.length} installed</span></div>
                    <small>Voice directory: {piperVoiceDirectory || 'Backend unavailable'}. The runtime is installed separately; TomOS can download and verify supported voice models here.</small>
                  </div>
                  <div className="offline-voice-status">
                    <div><b>Available Piper voices</b><span>{piperCatalog.length} in catalogue</span></div>
                    {piperCatalog.map(voice => {
                      const download = piperDownloads[voice.id];
                      const downloading = download?.status === 'downloading' || download?.status === 'starting';
                      const installed = voice.installed || download?.status === 'complete';
                      const size = (voice.size_bytes / (1024 * 1024)).toFixed(1);
                      return <div key={voice.id} className="piper-catalog-item">
                        <div><b>{voice.name} · {voice.language}</b><span>{voice.quality} · {size} MB · {voice.license}</span></div>
                        {downloading ? <>
                          <div className="offline-voice-track"><span style={{ width: (download?.progress || 0) + '%' }}/></div>
                          <small>Downloading and verifying · {download?.progress || 0}%</small>
                        </> : download?.status === 'failed' ? <small role="alert">{download.error || 'Download failed checksum or network verification.'}</small> : null}
                        {installed
                          ? <button className="jarvis-preview-button" onClick={() => void uninstallPiperVoice(voice.id)}>Remove voice</button>
                          : <button className="jarvis-preview-button" onClick={() => void installPiperVoice(voice.id)} disabled={downloading}>Download voice</button>}
                      </div>;
                    })}
                  </div>
                  <div className="voice-slider-row"><label htmlFor="piper-rate">Speaking speed <b>{speechRate.toFixed(2)}×</b></label><input id="piper-rate" type="range" min="0.65" max="1.2" step="0.05" value={speechRate} onChange={event => setSpeechRate(Number(event.target.value))}/></div>
                  <button className="jarvis-preview-button" onClick={() => void playPiperSpeech('Good afternoon. All systems are operational. How may I assist you today?')} disabled={!piperRuntimeAvailable || !piperVoiceId}><Play size={14}/> Preview offline Piper voice</button>
                  <p className="voice-settings-note">Piper speech is generated by the local TomOS backend. Text is not sent to a cloud speech service.</p>
                </> : <>
                  <label className="voice-setting-label">Speech voice</label>
                  <select className="voice-setting-select" value={selectedSpeechVoice} onChange={event => setSelectedSpeechVoice(event.target.value)}>
                    <option value="">System default · en-GB preferred</option>
                    {speechVoices.map(voice => <option value={voice.voiceURI} key={voice.voiceURI}>{voice.name} ({voice.lang}){voice.default ? ' · Default' : ''}</option>)}
                  </select>
                  <div className="voice-slider-row"><label htmlFor="jarvis-rate">Speaking speed <b>{speechRate.toFixed(2)}×</b></label><input id="jarvis-rate" type="range" min="0.65" max="1.2" step="0.05" value={speechRate} onChange={event => setSpeechRate(Number(event.target.value))}/></div>
                  <div className="voice-slider-row"><label htmlFor="jarvis-pitch">Voice pitch <b>{speechPitch.toFixed(2)}</b></label><input id="jarvis-pitch" type="range" min="0.65" max="1.2" step="0.05" value={speechPitch} onChange={event => setSpeechPitch(Number(event.target.value))}/></div>
                  <button className="jarvis-preview-button" onClick={() => { if (!('speechSynthesis' in window)) return; window.speechSynthesis.cancel(); const sample = new SpeechSynthesisUtterance('Good afternoon. All systems are operational. How may I assist you today?'); sample.lang = 'en-GB'; sample.rate = speechRate; sample.pitch = speechPitch; sample.voice = speechVoices.find(voice => voice.voiceURI === selectedSpeechVoice) || speechVoices.find(voice => voice.lang.toLowerCase() === 'en-gb') || null; window.speechSynthesis.speak(sample); }}><Play size={14}/> Preview JARVIS voice</button>
                  <p className="voice-settings-note">Browser speech uses voices supplied by your browser or operating system. Offline support depends on the installed system voice.</p>
                </>}
              </div>}
              <div className="cockpit-telemetry"><div><Radio size={14}/><span>INPUT</span><b>{listening ? `${Math.round(micLevel * 100)}% LEVEL` : 'STANDBY'}</b></div><div><Cpu size={14}/><span>ENGINE</span><b>{sending ? 'WORKING' : selectedModel ? 'READY' : 'IDLE'}</b></div><div><Activity size={14}/><span>SESSION</span><b>{messages.length} MESSAGES</b></div></div>
            </div>
            <div className="cockpit-chat panel">
              <div className="cockpit-chat-head"><div><div className="panel-icon"><Bot size={18}/></div><div><h3>Conversation</h3><p>{selectedModel ? selectedModel.replace('::', ' / ') : 'No model selected'}</p></div></div><button className="cockpit-clear" onClick={clearConversation} title="Clear conversation" aria-label="Clear conversation"><Trash2 size={15}/></button></div>
              <div className="cockpit-messages">{messages.map((m,i)=><div className={`cockpit-message ${m.role}`} key={i}><div className="message-avatar">{m.role === 'assistant' ? <Sparkles size={14}/> : 'T'}</div><div><small>{m.role === 'assistant' ? 'TOMOS AI' : 'YOU'}</small><p>{m.content || (sending && i === messages.length - 1 ? 'Thinking…' : '')}</p></div></div>)}<div ref={endRef}/></div>
              <div className="cockpit-composer"><textarea value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();void send();}}} placeholder="Send a command to your AI…" rows={2}/><button className="cockpit-send" onClick={() => void send()} disabled={sending || !input.trim()} aria-label="Send command"><Send size={17}/></button></div>
              <div className="cockpit-chat-foot"><span><Command size={12}/> Enter to send · Shift + Enter for a new line</span><span>{sending ? 'GENERATING' : 'LIVE SESSION'}</span></div>
            </div>
          </div>
        </section>}
        {active !== "Models & providers" && active !== "Workflows" && active !== "AI agents" && active !== "AI Assistant" && active !== "Voice centre" && active !== "Memory Vault" && active !== "Heretic tools" && <>
        <section className="hero-card"><div className="hero-copy"><div className="live-label"><span/> READY WHEN YOU ARE</div><h2>Think bigger.<br/><em>Make it happen.</em></h2><p>Your voice-first AI workspace is ready. Connect a local model or speak a request.</p><button className="hero-button" onClick={speechInputMode === 'offline' ? () => void toggleOfflineVoice() : toggleVoice}>{listening ? <MicOff size={17}/> : <Mic size={17}/>} {listening ? 'Stop listening' : 'Talk to your assistant'}</button></div><div className={`orb-wrap ai-core-wrap ${listening ? 'core-listening' : sending ? 'core-thinking' : selectedModel ? 'core-online' : 'core-standby'}`} role="img" aria-label={listening ? 'TomOS AI is listening' : sending ? 'TomOS AI is thinking' : selectedModel ? 'TomOS AI is online' : 'TomOS AI is standing by'}>
            <div className="core-orbit orbit-a"/><div className="core-orbit orbit-b"/><div className="core-orbit orbit-c"/>
            <div className="core-halo"/><div className="core-eye"><div className="core-eye-glass"><div className="core-pupil"/><div className="core-glint"/></div><div className="core-crosshair crosshair-x"/><div className="core-crosshair crosshair-y"/></div>
            <div className="core-scanline"/><div className="core-data data-top">TOMOS / INTELLIGENCE</div><div className="core-data data-bottom">{listening ? 'AUDIO INPUT ACTIVE' : sending ? 'PROCESSING REQUEST' : selectedModel ? 'NEURAL LINK READY' : 'AWAITING CONNECTION'}</div>
            <div className="orb-caption"><span/> {listening ? 'LISTENING' : sending ? 'THINKING' : selectedModel ? 'AI ONLINE' : 'AI STANDBY'}</div>
          </div><div className="hero-glow"/></section>
        <section className="stats-grid"><div className="stat-card"><div className="stat-top"><span>AI PROVIDERS</span><BrainCircuit size={17}/></div><strong>0 <small>connected</small></strong><p>Connect cloud or local models</p></div><div className="stat-card"><div className="stat-top"><span>ACTIVE AGENTS</span><Bot size={17}/></div><strong>0 <small>running</small></strong><p>Your specialised AI workforce</p></div><div className="stat-card"><div className="stat-top"><span>WORKFLOWS</span><Workflow size={17}/></div><strong>0 <small>created</small></strong><p>Automate your repeatable tasks</p></div><div className="stat-card"><div className="stat-top"><span>USAGE</span><Gauge size={17}/></div><strong>— <small>tokens</small></strong><p>Usage appears when models connect</p></div></section>
        <section className="lower-grid"><div className="panel assistant-panel"><div className="panel-heading"><div><div className="panel-icon"><Bot size={18}/></div><div><h3>AI Assistant</h3><p>{selectedModel ? 'Connected to ' + selectedModel.replace('::', ' / ') : 'Choose a model in Models & providers'}</p></div></div><span className="beta-tag">STREAMING</span></div><div className="chat-stream">{messages.map((m,i)=><div className={'message '+m.role} key={i}><div className="message-avatar">{m.role === 'assistant' ? <Sparkles size={15}/> : 'T'}</div><div><small>{m.role === 'assistant' ? 'COMMAND CENTRE' : 'YOU'}</small><p>{m.content}</p></div></div>)}{sending && <div className="message assistant"><div className="message-avatar"><Sparkles size={15}/></div><div><small>COMMAND CENTRE</small><p>Thinking with {selectedModel.replace('::', ' / ')}…</p></div></div>}<div ref={endRef}/></div><div className="composer"><textarea value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send();}}} placeholder="Ask your selected local AI model…" rows={2}/><div className="composer-actions"><button className="mic-button" onClick={() => { setSpeakReplies(value => { if (value) window.speechSynthesis?.cancel(); return !value; }); }} aria-label={speakReplies ? "Turn spoken replies off" : "Turn spoken replies on"} title={speakReplies ? "Spoken replies on" : "Spoken replies off"}>{speakReplies ? <Volume2 size={17}/> : <VolumeX size={17}/>}</button><button className={listening?'mic-button recording':'mic-button'} onClick={speechInputMode === 'offline' ? () => void toggleOfflineVoice() : toggleVoice} aria-label="Voice input">{listening?<MicOff size={17}/>:<Mic size={17}/>}</button><button className="send-button" onClick={() => void send()} aria-label="Send message"><Send size={16}/></button></div></div><div className="composer-hint"> <Command size={12}/> Enter to send · Shift + Enter for a new line</div></div>
        <div className="right-column"><div className="panel quick-panel"><div className="panel-heading"><div><div className="panel-icon"><Workflow size={18}/></div><div><h3>Quick actions</h3><p>Jump into your workspace</p></div></div></div>{[{name:'Connect an AI model',desc:'Cloud or local provider',icon:BrainCircuit},{name:'Create a workflow',desc:'Build your first automation',icon:Workflow},{name:'Explore AI agents',desc:'Set up a specialist assistant',icon:Boxes}].map(x=><button className="quick-action" key={x.name} onClick={()=>setActive(x.name==='Connect an AI model'?'Models & providers':x.name==='Create a workflow'?'Workflows':'AI agents')}><x.icon size={18}/><span><b>{x.name}</b><small>{x.desc}</small></span><Plus size={16}/></button>)}</div><div className="panel status-panel"><div className="panel-heading"><div><div className="panel-icon"><Activity size={18}/></div><div><h3>System status</h3><p>Workspace services</p></div></div></div><div className="service-row"><span>Dashboard</span><b className="ok"><Check size={13}/> Operational</b></div><div className="service-row"><span>API backend</span><b className={apiStatus==='Backend online'?'ok':'pending'}><i/> {apiStatus}</b></div><div className="service-row"><span>AI providers</span><b className="pending"><i/> Not configured</b></div><div className="service-row"><span>Voice input</span><b className="ok"><Check size={13}/> Browser-ready</b></div></div><div className="tip-card"><Sparkles size={17}/><div><b>A workspace that grows with you</b><p>Next up: connect your first AI model and give your assistant a voice.</p></div></div></div></section>
        
        </>}
        <footer>TomOS AI Command Centre <span>·</span> Building intelligence, one connection at a time.</footer>
      </div>
    </main>
  </div>;
}
