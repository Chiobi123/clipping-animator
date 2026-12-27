const $ = (id) => document.getElementById(id);
const APP_CONFIG = window.APP_CONFIG || { API_BASE_URL: "", DEPLOYMENT_MODE: "local", ALLOW_REMOTE_API: false };
const API_BASE = (APP_CONFIG.API_BASE_URL || "").replace(/\/$/, "");
const apiUrl = (path) => {
  if (!path) return API_BASE;
  if (/^https?:\/\//i.test(path)) return path;
  return API_BASE + (path.startsWith("/") ? path : "/" + path);
};
let backendConnected = false;

async function checkBackend() {
  try {
    const r = await fetch(apiUrl('/api/system/health'), { method: 'GET' });
    if (!r.ok) throw new Error('health ' + r.status);
    backendConnected = true;
    return true;
  } catch (e) {
    backendConnected = false;
    return false;
  }
}

function setDisconnectedUI() {
  const isStatic = APP_CONFIG.DEPLOYMENT_MODE === 'static' && !API_BASE;
  const badge = $('svcBadge');
  if (badge) { badge.className = 'badge err'; badge.textContent = isStatic ? 'local engine disconnected' : 'backend disconnected'; }
  const sub = $('pageSub');
  if (sub) sub.textContent = isStatic
    ? 'Static dashboard (Netlify) — local processing engine not connected. Processing runs on your local machine only.'
    : 'Local dashboard — backend not reachable. Start/restart the local backend and retry.';
  const alert = $('storageAlert');
  if (alert) {
    alert.style.display = 'block';
    alert.innerHTML = isStatic
      ? '<div class="panel-head"><h2>Local processing engine not connected</h2><span class="badge warn">disconnected</span></div>' +
        '<div class="muted" style="line-height:1.6">This Netlify/static dashboard is UI-only. The processing backend (FastAPI/FFmpeg/Whisper/Ollama/DB/storage) runs on your local machine and is not exposed publicly. ' +
        'No processing is available from this page until a secure local connection is configured.</div>' +
        '<div class="muted small" style="margin-top:8px">Local mode: run the backend at http://127.0.0.1:8765 and open the local dashboard. Remote mode requires an approved secure connection architecture (not configured).</div>'
      : '<div class="panel-head"><h2>Backend not connected</h2><span class="badge err">disconnected</span></div>' +
        '<div class="muted" style="line-height:1.6">The local dashboard could not reach the FastAPI backend. Make sure the backend is running on this machine, then retry.</div>' +
        '<div class="actions" style="margin-top:10px"><button class="btn" onclick="initDashboard()">Retry connection</button></div>';
  }
  const ids = ['statCards','storageInfo','servicesInfo','recentJobs','videoList','jobsList','clipsList','analysisResult','historyList','approvalsList'];
  ids.forEach(id => { const el=$(id); if(el && !el.innerHTML.trim()) el.innerHTML = '<div class="muted">Unavailable — backend not connected.</div>'; });
  // disable actions only for true static/no-backend mode
  document.querySelectorAll('button').forEach(b => {
    if (b.classList.contains('nav-item')) return;
    const t=(b.textContent||'').toLowerCase();
    const action = ['run synthetic demo','upload','import local path','download & ingest','generate synthetic & process','process','regenerate candidates (new job)','apply','load','approve','reject','cancel'].some(x=>t.includes(x));
    if (isStatic && action) {
      b.disabled = true;
      b.title = 'Disabled: local processing engine not connected';
    } else if (!isStatic) {
      b.disabled = false;
      if (b.title === 'Disabled: local processing engine not connected') b.title = '';
    }
  });
  // keep auth controls usable
  document.querySelectorAll('button[onclick="doLogin()"],button[onclick="doLogout()"],button[onclick="adminCreateUser()"],button[onclick="loadAuthMe()"],button[onclick="loadUsers()"],button[onclick="initDashboard()"]').forEach(b=>{ b.disabled=false; b.title=''; });
  const demo = document.getElementById('quickDemoBtn');
  if (demo) demo.textContent = isStatic ? 'Demo (disconnected)' : 'Run synthetic demo';
}

const api = async (url, opts={}) => {
  const target = apiUrl(url);
  // Static-hosted dashboard with no configured backend: fail fast, never hit SPA fallback.
  if (APP_CONFIG.DEPLOYMENT_MODE === 'static' && !API_BASE) {
    throw new Error('Local processing engine not connected (static dashboard mode).');
  }
  const res = await fetch(target, { credentials: 'same-origin', ...opts });
  const ct = res.headers.get('content-type') || '';
  const data = ct.includes('application/json') ? await res.json() : await res.text();
  // Netlify SPA redirect can return index.html (200) for /api/* when no backend is connected.
  if (typeof data === 'string' && /^\s*<!doctype html/i.test(data)) {
    throw new Error('Local processing engine not connected (received frontend HTML instead of API response).');
  }
  if (!res.ok) {
    const err = new Error((data && data.detail) || (typeof data==='string'?data:JSON.stringify(data)));
    err.status = res.status;
    throw err;
  }
  return data;
};
const fmt = (n, d=2) => (n===null||n===undefined||Number.isNaN(Number(n))) ? '-' : Number(n).toFixed(d);
const esc = (s) => String(s??'').replace(/[&<>"']/g, c=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));
function toast(msg){ const t=$('toast'); t.textContent=msg; t.style.display='block'; clearTimeout(t._h); t._h=setTimeout(()=>t.style.display='none',3500); }
function badge(status){
  const s=(status||'').toLowerCase();
  let cls='badge'; if(['done','approved','ok','ready','generated','final_imported'].includes(s)) cls+=' ok';
  else if(['running','queued','processing','new'].includes(s)) cls+=' warn';
  else if(['failed','cancelled','rejected','approval_invalidated','error'].includes(s)) cls+=' err';
  return `<span class="${cls}">${esc(status||'-')}</span>`;
}

const tabs = ['overview','library','ingest','queue','analysis','clips','approval','history','settings'];
function showTab(name){
  tabs.forEach(t=>{ $('tab-'+t).classList.toggle('active', t===name); });
  document.querySelectorAll('.nav-item').forEach(b=>b.classList.toggle('active', b.dataset.tab===name));
  $('pageTitle').textContent = name.charAt(0).toUpperCase()+name.slice(1).replace('_',' ');
  const run = async (fn) => { try { await fn(); } catch(e){ if(!backendConnected) setDisconnectedUI(); if(e && e.status===401){ toast('Login required (Settings → Account).'); } console.warn('UI load failed:', e.message); } };
  if(name==='overview') run(loadOverview);
  if(name==='library') run(loadVideos);
  if(name==='queue') run(loadJobs);
  if(name==='analysis') run(loadAnalysisVideos);
  if(name==='clips') run(loadClips);
  if(name==='approval') run(loadApprovals);
  if(name==='history') run(loadHistory);
  if(name==='settings') run(loadAuthMe);
  if(name==='settings') run(loadSettings);
}
document.querySelectorAll('.nav-item').forEach(b=>b.addEventListener('click', ()=>showTab(b.dataset.tab)));
$('refreshBtn').onclick = ()=> showTab(document.querySelector('.nav-item.active').dataset.tab);

async function loadOverview(){
  try{
    const [ov, health, svc, jobs] = await Promise.all([api('/api/system/overview'), api('/api/system/health'), api('/api/system/services'), api('/api/jobs')]);
    backendConnected = true;
    $('statCards').innerHTML = [
      ['Videos',ov.videos],['Jobs',ov.jobs],['Running',ov.jobs_running],['Queued',ov.jobs_queued],['Clips',ov.clips],['Approved',ov.approved]
    ].map(([l,v])=>`<div class="card"><div class="label">${l}</div><div class="value">${v}</div></div>`).join('');
    const d = health.storage; const chk = health.storage_check;
    $('storageBadge').className = 'badge ' + (chk.ok ? 'ok':'err');
    $('storageBadge').textContent = chk.ok ? 'storage ok' : 'storage blocked';
    const alert=$('storageAlert');
    if(!chk.ok){ alert.style.display='block'; alert.innerHTML='<div class="panel-head"><h2>Real-video processing blocked (storage safety)</h2><span class="badge warn">blocked</span></div><div class="muted" style="line-height:1.6">'+esc(chk.message)+'</div><div class="muted small" style="margin-top:8px">Synthetic demo tests still work. To enable real videos later: free space or connect external SSD, set CLIP_STORAGE_ROOT in configuration/.env, restart.</div>'; }
    else { alert.style.display='none'; alert.innerHTML=''; }
    $('storageInfo').innerHTML = kv({
      'Storage root': health.settings.storage_root,
      'Disk free': d.free_gb+' GB', 'Disk total': d.total_gb+' GB', 'Disk used': d.used_gb+' GB',
      'Real-job check': chk.message,
      'DB': health.settings.db_path,
    });
    $('servicesInfo').innerHTML = kv({
      'FFmpeg': svc.ffmpeg.ok ? (svc.ffmpeg.version||'ok') : ('not ok: '+(svc.ffmpeg.error||'')),
      'Ollama': svc.ollama.ok ? 'reachable' : 'unavailable (optional)',
      'n8n': svc.n8n.ok ? 'reachable' : 'unavailable (optional)',
      'Whisper model': health.settings.whisper_model + ' ('+health.settings.whisper_device+'/'+health.settings.whisper_compute_type+')',
    });
    $('svcBadge').className = 'badge ' + (svc.ffmpeg.ok ? 'ok':'err');
    $('svcBadge').textContent = svc.ffmpeg.ok ? 'core services ok' : 'ffmpeg issue';
    $('recentJobs').innerHTML = jobsTable(jobs.slice(0,8));
  }catch(e){
    if(e && e.status===401){
      backendConnected = true;
      const alert=$('storageAlert'); if(alert){ alert.style.display='none'; alert.innerHTML=''; }
      $('statCards').innerHTML = ['Videos','Jobs','Running','Queued','Clips','Approved'].map(l=>`<div class="card"><div class="label">${l}</div><div class="value">-</div></div>`).join('');
      $('storageInfo').innerHTML = '<div class="muted">Sign in (Settings → Account) to load system details.</div>';
      $('servicesInfo').innerHTML = '<div class="muted">Sign in (Settings → Account) to load service status.</div>';
      $('recentJobs').innerHTML = '<div class="muted">Sign in (Settings → Account) to view jobs.</div>';
      const badge=$('svcBadge'); if(badge){ badge.className='badge warn'; badge.textContent='login required'; }
      return;
    }
    backendConnected = false;
    setDisconnectedUI();
    $('statCards').innerHTML = ['Videos','Jobs','Running','Queued','Clips','Approved'].map(l=>`<div class="card"><div class="label">${l}</div><div class="value">-</div></div>`).join('');
    $('storageInfo').innerHTML = '<div class="muted">Unavailable — backend not connected.</div>';
    $('servicesInfo').innerHTML = '<div class="muted">Unavailable — backend not connected.</div>';
    $('recentJobs').innerHTML = '<div class="muted">No data. Start backend and retry.</div>';
  }
}
function kv(obj){ return Object.entries(obj).map(([k,v])=>`<div class="k">${esc(k)}</div><div>${esc(String(v??'-'))}</div>`).join(''); }
function jobsTable(jobs){
  if(!jobs.length) return '<div class="muted">No jobs yet.</div>';
  return `<table><thead><tr><th>ID</th><th>Video</th><th>Status</th><th>Stage</th><th>Progress</th><th>Message</th><th>Action</th></tr></thead><tbody>${
    jobs.map(j=>`<tr>
      <td>#${j.id}</td><td>${esc(j.video_filename||j.video_id)}</td><td>${badge(j.status)}</td><td>${esc(j.stage||'-')}</td>
      <td><div class="progress"><div style="width:${Math.min(100,j.progress||0)}%"></div></div><div class="small muted">${fmt(j.progress,0)}%</div></td>
      <td class="small">${esc(j.message||'')}</td>
      <td>${(j.status==='running'||j.status==='queued')?`<button class="btn small-btn danger" onclick="cancelJob(${j.id})">Cancel</button>`:''}</td>
    </tr>`).join('')
  }</tbody></table>`;
}

async function loadVideos(){
  const vids = await api('/api/videos');
  if(!vids.length){ $('videoList').innerHTML='<div class="muted">No videos yet. Use Upload/URL or run synthetic demo.</div>'; return; }
  $('videoList').innerHTML = vids.map(v=>`<div class="item">
    <div>
      <div class="title">${esc(v.filename)}</div>
      <div class="meta">ID ${v.id} · ${esc(v.source_type)} · ${fmt(v.duration_s,1)}s · ${v.width||'-'}x${v.height||'-'} · ${esc(v.codec||'-')} · ${badge(v.status)}<br><span class="small">${esc(v.source_path||'')}</span></div>
    </div>
    <div class="actions">
      <button class="btn small-btn" onclick="processVideo(${v.id})">Process</button>
      <button class="btn small-btn ghost" onclick="viewAnalysis(${v.id})">Analysis</button>
    </div>
  </div>`).join('');
}
async function regenVideo(id){ try{ const pref=document.getElementById('regenPref')?.value||'general'; const r=await api(`/api/videos/${id}/process?preference=${encodeURIComponent(pref)}`,{method:'POST'}); toast('Regeneration queued #'+r.job_id+' ('+pref+')'); showTab('queue'); }catch(e){ toast(e.message); } }
async function processVideo(id){ try{ const r=await api(`/api/videos/${id}/process`,{method:'POST'}); toast('Job queued #'+r.job_id); showTab('queue'); }catch(e){ toast(e.message); } }
async function viewAnalysis(id){ showTab('analysis'); await loadAnalysisVideos(); $('analysisVideoSelect').value=String(id); loadAnalysis(); }

$('uploadForm').addEventListener('submit', async (e)=>{
  e.preventDefault();
  const f = $('uploadFile').files[0]; if(!f) return;
  const fd = new FormData(); fd.append('file', f); fd.append('auto_process', $('uploadAuto').checked ? 'true':'false'); fd.append('preference', $('uploadPref').value||'general');
  $('uploadMsg').textContent='Uploading...';
  try{ const r=await api('/api/videos/upload',{method:'POST',body:fd}); $('uploadMsg').textContent='Uploaded. video_id='+r.video_id+' job_id='+(r.job_id||'-')+' '+(r.storage||''); toast('Upload complete'); loadOverview(); }
  catch(err){ $('uploadMsg').textContent='Error: '+err.message; }
});
$('localForm').addEventListener('submit', async (e)=>{
  e.preventDefault();
  const fd=new FormData(); fd.append('path', $('localPath').value); fd.append('auto_process','true');
  $('ingestMsg').textContent='Importing...';
  try{ const r=await api('/api/videos/local',{method:'POST',body:fd}); $('ingestMsg').textContent='Imported. video_id='+r.video_id+' job_id='+(r.job_id||'-'); toast('Local file imported'); }
  catch(err){ $('ingestMsg').textContent='Error: '+err.message; }
});
$('urlForm').addEventListener('submit', async (e)=>{
  e.preventDefault();
  const fd=new FormData(); fd.append('url', $('urlInput').value); fd.append('auto_process','true');
  $('ingestMsg').textContent='Downloading via yt-dlp...';
  try{ const r=await api('/api/videos/url',{method:'POST',body:fd}); $('ingestMsg').textContent='Downloaded. video_id='+r.video_id+' job_id='+(r.job_id||'-'); toast('URL ingested'); }
  catch(err){ $('ingestMsg').textContent='Error: '+err.message; }
});
$('syntheticBtn').onclick = async ()=>{
  $('syntheticMsg').textContent='Generating synthetic video...';
  const fd=new FormData(); fd.append('duration', $('syntheticDur').value); fd.append('auto_process','true'); fd.append('preference', $('syntheticPref').value||'general');
  try{ const r=await api('/api/videos/synthetic',{method:'POST',body:fd}); $('syntheticMsg').textContent='Created synthetic video. video_id='+r.video_id+' job_id='+(r.job_id||'-')+' pref='+(r.preference||'general')+'. '+(r.note||''); toast('Synthetic demo started'); showTab('queue'); }
  catch(err){ $('syntheticMsg').textContent='Error: '+err.message; }
};
$('quickDemoBtn').onclick = async ()=>{ showTab('ingest'); $('syntheticBtn').click(); };

async function loadJobs(){
  const jobs = await api('/api/jobs');
  $('jobsList').innerHTML = jobsTable(jobs);
}
async function cancelJob(id){ try{ await api(`/api/jobs/${id}/cancel`,{method:'POST'}); toast('Cancel requested'); loadJobs(); }catch(e){ toast(e.message); } }

async function loadAnalysisVideos(){
  const vids = await api('/api/videos');
  $('analysisVideoSelect').innerHTML = '<option value="">Select video...</option>' + vids.map(v=>`<option value="${v.id}">#${v.id} ${esc(v.filename)} (${esc(v.status)})</option>`).join('');
}
async function loadAnalysis(){
  const id = $('analysisVideoSelect').value; if(!id){ $('analysisResult').innerHTML='<div class="muted">Select a processed video.</div>'; return; }
  const v = await api('/api/videos/'+id);
  const clipRows = v.clips || [];
  const transcript = (v.transcripts||[])[0];
  $('analysisResult').innerHTML = `
    <div class="kv" style="margin-bottom:14px">${kv({
      'Video':'#'+v.id+' '+v.filename,'Status':v.status,'Duration':fmt(v.duration_s,2)+'s','Resolution':(v.width||'-')+'x'+(v.height||'-'),
      'Transcript': transcript ? (transcript.is_mock ? 'MOCK transcript (model not downloaded/used)' : 'Whisper: '+transcript.model) : 'none',
      'Clips generated': clipRows.length
    })}</div>
    <div class="row" style="margin-bottom:12px"><label>Preference <select id="regenPref"><option value="general">General</option><option value="educational">Educational</option><option value="motivational">Motivational</option><option value="entertainment">Entertainment</option><option value="storytelling">Storytelling</option><option value="podcast">Podcast</option><option value="interview">Interview</option><option value="documentary">Documentary</option><option value="business">Business</option></select></label><button class="btn" onclick="regenVideo(${v.id})">Regenerate candidates (new job)</button></div>
    <h3>Candidates / clips</h3>
    ${clipRows.length?`<table><thead><tr><th>#</th><th>Start</th><th>End</th><th>Dur</th><th>Score</th><th>Reason</th><th>Status</th></tr></thead><tbody>
      ${clipRows.map(c=>`<tr><td>${c.idx}</td><td>${fmt(c.start_s,2)}s</td><td>${fmt(c.end_s,2)}s</td><td>${fmt(c.duration_s,2)}s</td><td>${fmt(c.score,1)}</td><td>${esc(c.reason||'')}</td><td>${badge(c.status)}</td></tr>`).join('')}
    </tbody></table>`:'<div class="muted">No clips yet.</div>'}
    ${transcript ? `<h3>Transcript (${transcript.is_mock?'MOCK / unreliable':'real'})</h3>
      ${transcript.is_mock ? '<div class="small" style="color:#f59e0b;margin-bottom:8px">Warning: mock transcript — not real speech transcription. Clip scoring/subtitles are unreliable.</div>' : '<div class="small muted" style="margin-bottom:8px">Check clip warnings for transcript reliability (wrong-language/low-confidence audio may be marked unreliable).</div>'}
      <div class="muted small">Transcript file: ${esc(transcript.json_path||'-')}</div>
      <pre>${esc((transcript.text||'').slice(0,4000))}</pre>`:''}
  `;
}
$('loadAnalysisBtn').onclick = loadAnalysis;

async function loadClips(){
  let clips = await api('/api/clips');
  if(!clips.length){ $('clipsList').innerHTML='<div class="muted">No clips yet. Run the synthetic demo or process a video.</div>'; return; }
  const minScore = Number($('clipMinScore')?.value||0);
  const pref = $('clipPrefFilter')?.value||'';
  const sort = $('clipSort')?.value||'score';
  clips = clips.map(c=>({...c, _meta:safeJson(c.meta_json), _bd:safeJson(c.score_breakdown_json||c._meta?.dimension_scores&&JSON.stringify(c._meta.dimension_scores)||'{}')}));
  clips = clips.filter(c=> (Number(c.score||0) >= minScore) && (!pref || (c._meta.preference===pref || c._meta?.preference===pref)));
  clips.sort((a,b)=>{
    const bdA=a._meta.dimension_scores||safeJson(a.score_breakdown_json||'{}');
    const bdB=b._meta.dimension_scores||safeJson(b.score_breakdown_json||'{}');
    if(sort==='hook') return (bdB.hook_strength||0)-(bdA.hook_strength||0);
    if(sort==='info') return (bdB.information_value||0)-(bdA.information_value||0);
    if(sort==='story') return (bdB.storytelling||0)-(bdA.storytelling||0);
    if(sort==='duration') return (b.duration_s||0)-(a.duration_s||0);
    if(sort==='newest') return (b.id||0)-(a.id||0);
    return (b.score||0)-(a.score||0);
  });
  $('clipsList').innerHTML = clips.map(c=>{
    const meta=c._meta; const bd=meta.dimension_scores||safeJson(c.score_breakdown_json||'{}');
    const conf = c.confidence ?? meta.confidence;
    const hook = c.hook_type || meta.hook_type || 'none';
    const weak = safeJson(c.weaknesses_json||'[]'); const weak2 = meta.weaknesses||weak;
    return `<div class="clip-card">
      <video controls preload="metadata" src="${apiUrl(`/api/clips/${c.id}/preview`)}"></video>
      <div class="body">
        <div class="title">Clip #${c.id} - ${esc(c.video_filename||'')}</div>
        <div class="meta">Idx ${c.idx} | ${fmt(c.start_s,1)}s-${fmt(c.end_s,1)}s (${fmt(c.duration_s,1)}s) | score ${fmt(c.score,1)} | conf ${conf??'-'}<br>
        Hook: ${esc(hook)} | Pref: ${esc(meta.preference||'-')}<br>
        ${badge(c.status)} ${c.approval_status?badge(c.approval_status):''}<br>
        ${esc(meta.title||'')}</div>
        <div class="small muted" style="margin-bottom:8px">${esc((c.explanation||meta.explanation||'').slice(0,140))}</div>
        <div class="actions">
          <button class="btn small-btn" onclick="showClip(${c.id})">Details / handoff</button>
          <a class="btn small-btn ghost" href="${apiUrl(`/api/clips/${c.id}/download-source`)}">Download source</a>
        </div>
      </div>
    </div>`;
  }).join('') || '<div class="muted">No clips match filter.</div>';
}
function safeJson(s){ try{return JSON.parse(s||'{}')}catch{return {}} }
async function showClip(id){
  const c = await api('/api/clips/'+id);
  const meta = safeJson(c.meta_json);
  const bd = meta.dimension_scores || safeJson(c.score_breakdown_json||'{}');
  const weights = meta.weights || {};
  const weaknesses = meta.weaknesses || safeJson(c.weaknesses_json||'[]');
  const measured = meta.measured_signals || {};
  $('clipDetailPanel').style.display='block';
  $('clipDetail').innerHTML = `
    <div class="grid2">
      <div><video controls style="width:100%;border-radius:10px;background:#000" src="${apiUrl(`/api/clips/${c.id}/preview`)}"></video></div>
      <div class="kv">${kv({
        'Clip ID':c.id,'Video':(c.video?.filename||c.video_id),'Window':`${fmt(c.start_s,2)}s - ${fmt(c.end_s,2)}s (${fmt(c.duration_s,2)}s)`,
        'Overall score (heuristic)':c.score,'Confidence (evidence, not quality)':(c.confidence ?? meta.confidence ?? '-'),
        'Hook type (heuristic)':(c.hook_type || meta.hook_type || 'none'),'Preference':(meta.preference||'-'),
        'Status':c.status,'Metadata source':meta.source||'-','Title':meta.title||'-'
      })}</div>
    </div>
    <h3>Why selected</h3>
    <p>${esc(c.explanation || meta.explanation || c.reason || '')}</p>
    ${(meta.transcript_reliability && meta.transcript_reliability.is_reliable===false) ? `<div style="margin:8px 0;padding:10px;border:1px solid #f59e0b;border-radius:8px;color:#fbbf24"><b>Transcript reliability warning:</b> ${(meta.transcript_reliability.warnings||[]).map(esc).join(' ') || 'Unreliable transcript.'}</div>` : ''}
    <h3>Dimension scores (heuristic/AI-assisted, not virality truth)</h3>
    <table><thead><tr><th>Dimension</th><th>Score</th><th>Weight</th></tr></thead><tbody>
      ${Object.keys(bd).length ? Object.entries(bd).map(([k,v])=>`<tr><td>${esc(k.replaceAll('_',' '))}</td><td>${fmt(v,1)}</td><td>${fmt(weights[k]??'-',1)}</td></tr>`).join('') : '<tr><td colspan="3" class="muted">No breakdown (older clip)</td></tr>'}
    </tbody></table>
    <h3>Transcript excerpt</h3>
    <pre>${esc(c.transcript_excerpt || meta.transcript_excerpt || meta.text || '')}</pre>
    <h3>Weaknesses / warnings</h3>
    ${weaknesses.length ? `<ul>${weaknesses.map(w=>`<li>${esc(w)}</li>`).join('')}</ul>` : '<div class="muted">No major weaknesses flagged.</div>'}
    <h3>Measured signals</h3>
    <div class="kv">${Object.keys(measured).length ? kv(measured) : '<div class="muted">No measured signals stored.</div>'}</div>
    <h3>Analysis coverage (labels)</h3>
    <div class="kv">${kv({
      'Transcript': (meta.is_mock_transcript ? 'MOCK (synthetic)' : ((meta.measured_signals?.segment_count||0) > 0 ? 'Real (Whisper)' : 'Unavailable')),
      'Visual': (measured.visual_available ? 'Measured (OpenCV sampled frames)' : 'Unavailable'),
      'Semantic (Ollama)': (meta.semantic_used ? 'AI-interpreted (advisory, bounded)' : 'Not used/unavailable'),
      'Scoring': 'Heuristic/weighted (not virality truth)'
    })}</div>
    <h3>CapCut handoff v2</h3>
    <p class="muted small">Open this folder in Explorer, import clip + subtitles into CapCut Desktop, finish/edit, export final render, then import it in Review & approval. No CapCut internal files are modified.</p>
    <pre>${esc(c.handoff_dir||'')}</pre>
    <div class="actions" style="margin:10px 0">
      <button class="btn small-btn" onclick="copyText(${JSON.stringify(c.handoff_dir||'')})">Copy handoff path</button>
      <a class="btn small-btn ghost" href="${apiUrl(`/api/clips/${c.id}/download-source`)}">Download clip source</a>
      <button class="btn small-btn ghost" onclick="loadHandoff(${c.id})">Load handoff details</button>
      <a class="btn small-btn" href="${apiUrl('/api/clips/'+c.id+'/handoff.zip')}" target="_blank" rel="noopener">Download ZIP</a>
    </div>
    <div id="handoffDetails" class="muted small">Handoff details not loaded.</div>
    <h3>Adjust / regenerate clip</h3>
    <div class="row" style="gap:8px;flex-wrap:wrap;margin:8px 0">
      <label class="small">Start (s) <input id="adjStart" type="number" step="0.1" value="${esc(c.start_s)}" style="width:110px"></label>
      <label class="small">End (s) <input id="adjEnd" type="number" step="0.1" value="${esc(c.end_s)}" style="width:110px"></label>
      <label class="small">Aspect <select id="adjAspect"><option value="source">Source</option><option value="9:16">9:16</option><option value="1:1">1:1</option><option value="16:9">16:9</option></select></label>
      <button class="btn small-btn" onclick="rerenderClip(${c.id})">Re-render adjusted clip</button>
      <button class="btn small-btn ghost" onclick="regenerateVideo(${c.video_id})">Regenerate candidates (new job)</button>
    </div>
    <div id="adjMsg" class="small muted"></div>
    <h3>Subtitle edit (SRT)</h3>
    <div class="small muted" style="margin-bottom:6px">Edit SRT text/timing then save. Saved to clip SRT and handoff package.</div>
    <textarea id="srtEdit" style="width:100%;min-height:140px;font-family:monospace;font-size:12px"></textarea>
    <div class="actions" style="margin:8px 0"><button class="btn small-btn" onclick="loadClipSrt(${c.id})">Load SRT</button><button class="btn small-btn" onclick="saveClipSrt(${c.id})">Save SRT</button></div>
    <div id="srtMsg" class="small muted"></div>
    <h3>Versions</h3>
    <div class="actions" style="margin:8px 0"><button class="btn small-btn ghost" onclick="loadVersions(${c.id})">Load versions</button></div>
    <div id="versionsList" class="small muted">Not loaded.</div>
    <h3>Exports / final renders</h3>
    ${(c.exports&&c.exports.length)?`<table><thead><tr><th>ID</th><th>Path</th><th>Size</th><th>SHA256</th><th>Imported</th><th>QA / Approve</th></tr></thead><tbody>
      ${c.exports.map(e=>`<tr><td>${e.id}</td><td class="small">${esc(e.path)}</td><td>${e.size_bytes||'-'}</td><td class="small">${esc((e.sha256||'').slice(0,16))}...</td><td class="small">${esc(e.imported_at||'')}</td><td><button class="btn small-btn" onclick="runQA(${e.id}, ${c.id})">Run QA</button> <button class="btn small-btn" onclick="prefillApprove(${c.id},${e.id})">Use for approval</button></td></tr>`).join('')}
    </tbody></table><div id="qaResult" class="small muted" style="margin-top:8px"></div>`:'<div class="muted">No final export imported yet.</div>'}
    <h3>Approval history</h3>
    ${(c.approvals&&c.approvals.length)?`<table><thead><tr><th>ID</th><th>Decision</th><th>Export</th><th>Note</th><th>When</th></tr></thead><tbody>
      ${c.approvals.map(a=>`<tr><td>${a.id}</td><td>${badge(a.decision)}</td><td>${a.export_id||'-'}</td><td>${esc(a.note||'')}</td><td class="small">${esc(a.created_at||'')}</td></tr>`).join('')}
    </tbody></table>`:'<div class="muted">No approvals yet.</div>'}
  `;
}
function copyText(t){ navigator.clipboard?.writeText(t).then(()=>toast('Copied')).catch(()=>toast('Copy failed')); }
async function loadHandoff(id){
  try{
    const h = await api('/api/clips/'+id+'/handoff');
    const m = h.metadata || {}; const sub = m.subtitle || {}; const crop = h.crop_recommendations || {}; const audio = h.audio_analysis || {}; const recs = h.editing_recommendations || {};
    const recList = (recs.recommendations||[]).slice(0,8).map(r=>`<li><b>${esc(r.timestamp||'')}</b> [${esc(r.mode||'')}/${esc(r.confidence||'')}] ${esc(r.recommendation||'')} <span class="muted">— ${esc(r.reason||'')}</span></li>`).join('');
    $('handoffDetails').innerHTML = `
      <div class="kv">${kv({'Files':(h.files||[]).join(', '),'Subtitle preset':sub.preset||'-','Subtitle cues':sub.cues??'-','Crop 9:16':crop.recommended_9x16||'-','Crop confidence':crop.confidence||'-','Audio mean dB':(audio.measured||{}).mean_volume_db??'-','Audio max dB':(audio.measured||{}).max_volume_db??'-'})}</div>
      <h4>Editing recommendations (sample)</h4><ul>${recList||'<li class="muted">None</li>'}</ul>
      <details><summary>edit_instructions.md</summary><pre style="white-space:pre-wrap">${esc((h.edit_instructions||'').slice(0,6000))}</pre></details>`;
  }catch(e){ $('handoffDetails').innerHTML = '<div class="muted">Handoff load failed: '+esc(e.message)+'</div>'; }
}
async function runQA(exportId, clipId){
  try{
    $('qaResult').textContent='Running QA...';
    const fd=new FormData(); fd.append('aspect','9:16');
    const r = await api('/api/exports/'+exportId+'/qa',{method:'POST',body:fd});
    const checks=(r.checks||[]).map(c=>{
      const sev=c.severity?` [${esc(c.severity)}]`:'';
      return `<li>${c.pass?'PASS':'FAIL'}${sev} - ${esc(c.name)}: ${esc(c.detail||'')}</li>`;
    }).join('');
    const blocking=(r.blocking_failures||[]).length?`<div class="muted">Blocking failures: ${esc((r.blocking_failures||[]).join(', '))}</div>`:'';
    $('qaResult').innerHTML = `<div><b>QA ${esc(r.summary||'')}</b> (ok=${r.ok})</div>${blocking}<ul>${checks}</ul><div class="muted">Warnings: ${esc((r.warnings||[]).join(' | ')||'none')}</div><div class="muted">Errors: ${esc((r.errors||[]).join(' | ')||'none')}</div>`;
    toast('QA complete: '+(r.summary||''));
  }catch(e){ $('qaResult').textContent='QA failed: '+e.message; }
}
async function rerenderClip(id){
  const start_s = $('adjStart').value, end_s = $('adjEnd').value;
  const aspect = ($('adjAspect') && $('adjAspect').value) || 'source';
  $('adjMsg').textContent = 'Re-rendering clip...';
  try{
    const fd = new FormData(); fd.append('start_s', start_s); fd.append('end_s', end_s); fd.append('aspect', aspect);
    const r = await api(`/api/clips/${id}/rerender`, {method:'POST', body:fd});
    $('adjMsg').textContent = `Re-rendered clip ${r.clip_id}: ${r.start_s}s - ${r.end_s}s (v${r.version_no||'?'}, ${aspect})`;
    toast('Clip re-rendered');
    await showClip(id); await loadClips();
  }catch(e){ $('adjMsg').textContent = 'Error: '+e.message; }
}
async function regenerateVideo(videoId){
  if(!confirm('Start a new processing job for this video? Existing clips remain.')) return;
  try{
    const r = await api(`/api/videos/${videoId}/process`, {method:'POST'});
    toast('New job queued: '+(r.job_id||''));
    showTab('queue'); loadJobs();
  }catch(e){ toast('Error: '+e.message); }
}
async function loadClipSrt(id){
  try{
    const r = await api('/api/clips/'+id+'/subtitles');
    $('srtEdit').value = r.content || '';
    $('srtMsg').textContent = 'Loaded SRT.';
  }catch(e){ $('srtMsg').textContent='Error: '+e.message; }
}
async function saveClipSrt(id){
  try{
    const fd=new FormData(); fd.append('content', $('srtEdit').value||'');
    const r = await api(`/api/clips/${id}/subtitles`, {method:'POST', body:fd});
    $('srtMsg').textContent='Saved.'; toast('Subtitles saved');
  }catch(e){ $('srtMsg').textContent='Error: '+e.message; }
}
async function loadVersions(id){
  try{
    const v = await api(`/api/clips/${id}/versions`);
    const cur = await api('/api/clips/'+id);
    if(!v.length){ $('versionsList').innerHTML='<div class="muted">No previous versions. Current: v'+esc(cur.version_no||1)+' '+esc(cur.start_s)+'-'+esc(cur.end_s)+'s</div>'; return; }
    $('versionsList').innerHTML = '<div class="small muted" style="margin-bottom:6px">Current: v'+esc(cur.version_no||'?')+' | '+esc(cur.start_s)+'s → '+esc(cur.end_s)+'s | '+esc(cur.duration_s)+'s</div>'+
      '<table><thead><tr><th>Ver</th><th>Start</th><th>End</th><th>Dur</th><th>Created</th><th>Compare</th><th></th></tr></thead><tbody>'+
      v.map(x=>`<tr><td>${x.version_no}</td><td>${x.start_s}</td><td>${x.end_s}</td><td>${x.duration_s}</td><td class="small">${esc(x.created_at||'')}</td><td class="small">${(Number(cur.start_s)!=Number(x.start_s)||Number(cur.end_s)!=Number(x.end_s))?'changed':'same'}</td><td><button class="btn small-btn ghost" onclick="restoreVersion(${id},${x.id})">Restore</button></td></tr>`).join('')+
      '</tbody></table>';
  }catch(e){ $('versionsList').textContent='Error: '+e.message; }
}
async function restoreVersion(clipId, versionId){
  if(!confirm('Restore this version boundaries and rerender?')) return;
  try{
    const r = await api(`/api/clips/${clipId}/versions/${versionId}/restore`, {method:'POST'});
    toast('Version restored/rerendered');
    await showClip(clipId); await loadClips();
  }catch(e){ toast('Error: '+e.message); }
}

function prefillApprove(clipId, exportId){ $('approveClipId').value=clipId; $('approveExportId').value=exportId; showTab('approval'); toast('Prefilled approval form'); }
$('closeClipDetail').onclick = ()=> $('clipDetailPanel').style.display='none';
$('applyClipFilter') && ($('applyClipFilter').onclick = loadClips);

$('importFinalForm').addEventListener('submit', async (e)=>{
  e.preventDefault();
  const id=$('importClipId').value; const f=$('importFile').files[0]; if(!f) return;
  const fd=new FormData(); fd.append('file', f); fd.append('note', $('importNote').value||'');
  $('importMsg').textContent='Importing...';
  try{ const r=await api(`/api/clips/${id}/import-final`,{method:'POST',body:fd}); $('importMsg').textContent='Imported export_id='+r.export_id+' path='+r.path; $('approveClipId').value=id; $('approveExportId').value=r.export_id; toast('Final export imported'); loadApprovals(); loadClips(); }
  catch(err){ $('importMsg').textContent='Error: '+err.message; }
});

$('approveBtn').onclick = async ()=>{
  const id=$('approveClipId').value, exportId=$('approveExportId').value;
  const fd=new FormData(); fd.append('export_id', exportId); fd.append('note', $('approveNote').value||'');
  try{ await api(`/api/clips/${id}/approve`,{method:'POST',body:fd}); $('approveMsg').textContent='Approved clip '+id+' (export '+exportId+').'; toast('Approved'); loadApprovals(); loadClips(); }
  catch(err){ $('approveMsg').textContent='Error: '+err.message; }
};
$('rejectBtn').onclick = async ()=>{
  const id=$('approveClipId').value;
  const fd=new FormData(); fd.append('note', $('approveNote').value||'');
  try{ await api(`/api/clips/${id}/reject`,{method:'POST',body:fd}); $('approveMsg').textContent='Rejected clip '+id+'.'; toast('Rejected'); loadApprovals(); loadClips(); }
  catch(err){ $('approveMsg').textContent='Error: '+err.message; }
};
$('checkApprovalBtn').onclick = async ()=>{
  const id=$('approveClipId').value;
  try{ const r=await api(`/api/clips/${id}/approval-status`); $('approveMsg').textContent=JSON.stringify(r,null,2); if(r.invalidation?.invalidated) toast('Approval invalidated: '+r.invalidation.reason); loadClips(); loadApprovals(); }
  catch(err){ $('approveMsg').textContent='Error: '+err.message; }
};

async function loadApprovals(){
  const rows = await api('/api/approvals');
  if(!rows.length){ $('approvalList').innerHTML='<div class="muted">No approval records yet.</div>'; return; }
  $('approvalList').innerHTML = `<table><thead><tr><th>ID</th><th>Clip</th><th>Video</th><th>Decision</th><th>Export</th><th>Note</th><th>When</th></tr></thead><tbody>
    ${rows.map(r=>`<tr><td>${r.id}</td><td>#${esc(r.clip_id)}</td><td>${esc(r.video_filename||r.video_id||'-')}</td><td>${badge(r.decision)}</td><td>${esc(r.export_id||'-')}</td><td class="small">${esc(r.note||'')}</td><td class="small">${esc(r.created_at||'-')}</td></tr>`).join('')}
  </tbody></table>`;
}

async function loadHistory(){
  const jobs = await api('/api/jobs');
  if(!jobs.length){ $('historyList').innerHTML='<div class="muted">No processing history yet.</div>'; return; }
  $('historyList').innerHTML = jobsTable(jobs);
}

async function loadSettings(){
  try{
    const health = await api('/api/system/health');
    const s = health.settings || {};
    $('settingsInfo').innerHTML = kv({
      'Storage root': s.storage_root,
      'DB path': s.db_path,
      'Whisper model': s.whisper_model,
      'Whisper device': s.whisper_device,
      'Compute type': s.whisper_compute_type,
      'Min free GB (real jobs)': s.min_free_gb_real ?? s.min_free_gb ?? '-',
      'Ollama URL': s.ollama_url || '-',
      'n8n URL': s.n8n_url || '-',
    });
  }catch(e){
    $('settingsInfo').innerHTML = '<div class="muted">Settings unavailable — local processing engine not connected.</div>';
  }
}

async function initDashboard(){
  // On static hosting with no configured backend, show disconnected state immediately.
  if (APP_CONFIG.DEPLOYMENT_MODE === 'static' && !API_BASE) {
    backendConnected = false;
    setDisconnectedUI();
    $('statCards').innerHTML = ['Videos','Jobs','Running','Queued','Clips','Approved'].map(l=>`<div class="card"><div class="label">${l}</div><div class="value">-</div></div>`).join('');
    $('storageInfo').innerHTML = '<div class="muted">Unavailable — local processing engine not connected.</div>';
    $('servicesInfo').innerHTML = '<div class="muted">Unavailable — local processing engine not connected.</div>';
    $('recentJobs').innerHTML = '<div class="muted">No data. Connect local backend to view real jobs.</div>';
    $('settingsInfo').innerHTML = '<div class="muted">Settings unavailable — local processing engine not connected.</div>';
    return;
  }
  await checkBackend();
  if(!backendConnected){
    // retry once (backend may be warming/restarting)
    try{ await new Promise(r=>setTimeout(r, 800)); }catch(_e){}
    await checkBackend();
  }
  if(!backendConnected){
    // don't hard-disable everything if backend is up but auth is required; check health again softly
    try{ const r=await fetch(apiUrl('/api/auth/status')); backendConnected = r.ok; }catch(e){ backendConnected=false; }
  }
  if(!backendConnected){
    setDisconnectedUI();
    return;
  }
  // backend reachable: clear stale disconnected banner
  const alert=$('storageAlert'); if(alert){ alert.style.display='none'; alert.innerHTML=''; }
  const sub=$('pageSub'); if(sub) sub.textContent='Local processing pipeline - CapCut finishing - approval-gated';
  await loadAuthMe();
  showTab('overview');
}

initDashboard();


async function loadAuthMe(){
  try{
    const s = await api('/api/auth/status');
    const me = s.user ? `${s.user.email} (${s.user.role})` : 'not signed in';
    $('authStatusBox').textContent = `Auth enabled: ${s.auth_enabled} | User: ${me}`;
    if(s.user && s.user.role==='admin') await loadUsers();
  }catch(e){ $('authStatusBox').textContent = 'Error: '+e.message; }
}
async function doLogin(){
  try{
    const fd=new FormData(); fd.append('email',$('loginEmail').value||''); fd.append('password',$('loginPass').value||'');
    await api('/api/auth/login',{method:'POST',body:fd});
    toast('Logged in'); await loadAuthMe(); await loadVideos(); await loadClips(); await loadJobs();
  }catch(e){ toast('Login failed: '+e.message); }
}
async function doLogout(){
  try{ await api('/api/auth/logout',{method:'POST'}); toast('Logged out'); await loadAuthMe(); }catch(e){ toast('Logout failed: '+e.message); }
}
async function loadUsers(){
  try{
    const users = await api('/api/auth/users');
    if(!users.length){ $('usersList').innerHTML='<div class="muted">No users.</div>'; return; }
    $('usersList').innerHTML = '<table><thead><tr><th>ID</th><th>Email</th><th>Role</th><th>Active</th><th></th></tr></thead><tbody>'+
      users.map(u=>`<tr><td>${u.id}</td><td>${esc(u.email)}</td><td>${esc(u.role)}</td><td>${u.is_active?'yes':'no'}</td><td>${u.is_active?`<button class="btn small-btn ghost" onclick="disableUser(${u.id})">Disable</button>`:`<button class="btn small-btn ghost" onclick="enableUser(${u.id})">Enable</button>`}</td></tr>`).join('')+
      '</tbody></table>';
  }catch(e){ $('usersList').textContent = 'Admin only / '+e.message; }
}
async function adminCreateUser(){
  try{
    const fd=new FormData(); fd.append('email',$('newUserEmail').value||''); fd.append('password',$('newUserPass').value||''); fd.append('role',$('newUserRole').value||'user');
    await api('/api/auth/users',{method:'POST',body:fd});
    toast('User created'); $('newUserPass').value=''; await loadUsers();
  }catch(e){ toast('Create user failed: '+e.message); }
}
async function disableUser(id){ try{ await api(`/api/auth/users/${id}/disable`,{method:'POST'}); toast('User disabled'); await loadUsers(); }catch(e){ toast('Error: '+e.message); } }
async function enableUser(id){ try{ await api(`/api/auth/users/${id}/enable`,{method:'POST'}); toast('User enabled'); await loadUsers(); }catch(e){ toast('Error: '+e.message); } }
