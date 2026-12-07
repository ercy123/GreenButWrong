'use strict';
const $ = (id) => document.getElementById(id);
let settings, selected, currentRun, working = false;
const names = {business_date:'Wrong business date',replay_duplicates:'Retry-created duplicates',late_arrival:'Late-arriving source'};
const descriptions = {business_date:'The SQL succeeds. A timezone boundary selects the wrong orders.',replay_duplicates:'A retry succeeds. Orders are counted more than once.',late_arrival:'The report is published. New source rows arrive afterwards.'};
const labels = {business_date:'Temporal correctness',replay_duplicates:'Idempotent recovery',late_arrival:'Freshness & watermarks'};
function node(tag, text, className) { const result=document.createElement(tag); if(text!==undefined) result.textContent=text; if(className) result.className=className; return result; }
function display(value) { return typeof value==='object' ? JSON.stringify(value) : String(value ?? '—'); }
function money(cents) { return Number.isFinite(cents) ? (cents/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}) : '—'; }
function note(message,good=false) { $('notice').textContent=message; $('notice').className=good?'notice good':'notice'; $('notice').hidden=false; }
async function api(path, body) {
  const options=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-GBW-Token':settings.csrf_token},body:JSON.stringify(body)};
  const response=await fetch(path,options); const data=await response.json();
  if(!response.ok) throw new Error(data.error || `HTTP ${response.status}`); return data;
}
function setBusy(value,label) { working=value; $('busy').hidden=!value; $('busy-title').textContent=label||'Inspecting the pipeline'; for(const id of ['investigate','approve','reject','block','mode']) $(id).disabled=value; if(!value&&currentRun) approvalState(); }
async function job(path,body,label) {
  if(working) return null; setBusy(true,label); $('notice').hidden=true; const start=Date.now();
  try {
    const submitted=await api(path,body);
    while(Date.now()-start<900000) {
      $('elapsed').textContent=Math.round((Date.now()-start)/1000)+'s';
      const state=await api('/api/jobs/'+submitted.job_id);
      if(state.status!=='running') return state.result;
      await new Promise(resolve=>setTimeout(resolve,900));
    }
    throw new Error('This investigation is still running. Use Refresh to inspect the saved state; do not start a duplicate repair.');
  } catch(error) { note(error.message); return null; }
  finally { setBusy(false); await history(); }
}
function renderCases() {
  $('cases').replaceChildren();
  settings.cases.forEach((entry,index)=>{
    const card=node('button',undefined,'case-card'+(entry.id===selected?' selected':''));card.type='button';card.setAttribute('aria-pressed',String(entry.id===selected));
    const indexLine=node('span',undefined,'case-index');indexLine.append(node('span','0'+(index+1)),node('span',undefined,'radio'));
    card.append(indexLine,node('h3',names[entry.id]||entry.title),node('p',descriptions[entry.id]||entry.description),node('span',labels[entry.id]||'Controlled experiment','case-footer'));
    card.onclick=()=>{if(!working){selected=entry.id;renderCases();}};$('cases').append(card);
  });
}
function approvalState() { const enabled=currentRun?.status==='awaiting_approval'&&!working; $('approve').disabled=!enabled; $('reject').disabled=!enabled; $('block').disabled=working||!currentRun?.id; }
function renderEvidence(items) {
  $('selected-evidence').replaceChildren();$('evidence-count').textContent=items.length+' SOURCES';
  for(const item of items) {
    const element=node('div',undefined,'evidence-item');element.append(node('b',item.title||item.id),node('small',item.id));
    const details=node('details');details.append(node('summary','Inspect observed evidence'),node('pre',JSON.stringify(item.data??item,null,2)));element.append(details);$('selected-evidence').append(element);
  }
  if(!items.length) $('selected-evidence').append(node('p','No retrieved evidence yet.'));
}
function renderChecks(before,after) {
  $('checks').replaceChildren();const earlier=new Map((before?.checks||[]).map(c=>[c.id,c]));const later=new Map((after?.checks||[]).map(c=>[c.id,c]));
  for(const id of new Set([...earlier.keys(),...later.keys()])) {
    const prior=earlier.get(id),next=later.get(id),data=next||prior;const row=node('tr');row.append(node('td',data.label||id));
    for(const check of [prior,next]) row.append(node('td',check?(check.passed?'✓ Pass':'! Mismatch'):'—',check?(check.passed?'pass':'fail'):'muted'));
    const last=node('td');const details=node('details');details.append(node('summary','Show expected / actual'),node('pre',JSON.stringify({expected:data.expected,actual:data.actual},null,2)));last.append(details);row.append(last);$('checks').append(row);
  }
}
function render(run) {
  currentRun=run;$('run-section').hidden=false;$('run-title').textContent=names[run.case_id]||'Investigation';
  $('run-mode').textContent=run.mode==='live'?'LIVE SIE':'DETERMINISTIC REHEARSAL';$('run-status').textContent=(run.status||'unknown').replaceAll('_',' ').toUpperCase();
  const baseline=run.baseline||{},execution=baseline.execution||{},before=baseline.verification||{},after=run.verification||{};
  $('scheduler-state').textContent=execution.returncode===0?'Success':execution.returncode!==undefined?'Failed':'—';
  $('scheduler-detail').textContent=execution.executor==='airflow'?`Airflow DAG ${execution.dag_state||'completed'}`:execution.returncode!==undefined?'Actual Python worker process completed.':'No execution evidence yet.';
  $('task-pills').replaceChildren();for(const [id,state] of Object.entries(execution.task_states||{})) $('task-pills').append(node('span',id+' / '+state));
  $('quality-state').textContent=before.passed===false?'Wrong':before.passed===true?'Correct':'—';
  $('quality-detail').textContent=before.actual_rows!==undefined?`${before.actual_rows} / ${before.expected_rows} expected rows · ${money(before.actual_total_cents)} / ${money(before.expected_total_cents)} expected total`:'Independent checks have not finished.';
  $('proof-state').textContent=after.passed===true?'Verified':after.passed===false?'Needs review':'Awaiting repair';
  $('proof-state').parentElement.classList.toggle('passed',after.passed===true);
  $('proof-detail').textContent=after.passed===true?`${after.actual_rows} exact rows · ${after.replay?.idempotent?'Replay unchanged':'Inspect replay evidence'} · ${Math.round(run.elapsed_ms||0)} ms active time`:'Correctness must pass after the approved repair.';
  const proposal=run.proposal||{};$('reason').textContent=proposal.reason||'The agent has not proposed a repair.';$('changes').replaceChildren();
  for(const [key,value] of Object.entries(proposal.changes||{})){const row=node('div',undefined,'change-row');row.append(node('span',key),node('b','→ '+display(value)));$('changes').append(row);}
  if(proposal.reason&&!Object.keys(proposal.changes||{}).length){const row=node('div',undefined,'change-row');row.append(node('span','Scoped refresh'),node('b','Latest source → target partition'));$('changes').append(row);}
  $('scope').textContent=proposal.scope?`Scope: ${proposal.scope.business_date||'target business date'} / ${proposal.scope.operation||'approved operation'}`:'No approved scope yet.';
  renderEvidence(run.evidence||[]);renderChecks(before,after);
  $('trace').replaceChildren();for(const event of run.trace||[]){const li=node('li');li.append(node('strong',event.tool||event.action||'event'),node('small',typeof event.summary==='string'?event.summary:display(event.summary)));if(event.elapsed_ms!==undefined)li.append(node('small',`${Math.round(event.elapsed_ms)} ms / ${event.status||'observed'}`));$('trace').append(li);}
  $('export').href='/api/runs/'+run.id+'/export';const clean=structuredClone(run);delete clean.approval_token;$('raw').textContent=JSON.stringify(clean,null,2);approvalState();
  if(run.error){const error=run.error;note(typeof error==='string'?error:(error.message||error.code||display(error)));}
}
async function history(){try{const data=await api('/api/runs');$('history-list').replaceChildren();for(const run of data.runs){const row=node('button',undefined,'history-row');row.append(node('span',names[run.case_id]||run.case_id,'history-case'),node('small',run.mode==='live'?'Live SIE':'Rehearsal'),node('span',run.status,(run.status==='verified'?'pass':'muted')),node('small',run.created_at?new Date(run.created_at).toLocaleString():'Recorded'));row.onclick=async()=>{if(!working){render(await api('/api/runs/'+run.id));$('run-section').scrollIntoView({behavior:'smooth',block:'start'});}};$('history-list').append(row);}if(!data.runs.length)$('history-list').append(node('p','No recorded investigations yet.'));}catch(error){note(error.message);}}
$('mode').onchange=()=>{$('mode-note').textContent=$('mode').value==='live'?(settings.sie_configured?'SIE reranking + tool-calling planner.':'Add SIE_API_KEY to the local .env, then restart.'):'Local logic. No AI inference.';};
$('investigate').onclick=async()=>{if($('mode').value==='live'&&!settings.sie_configured){note('Live SIE needs SIE_API_KEY in the local .env file. Restart the application after adding it.');return;}const run=await job('/api/runs',{case_id:selected,mode:$('mode').value},'Running the pipeline and investigating the evidence');if(run){render(run);$('run-section').scrollIntoView({behavior:'smooth'});}};
$('approve').onclick=async()=>{const run=await job('/api/runs/'+currentRun.id+'/approve',{approval_token:currentRun.approval_token},'Applying the approved repair and verifying two real executions');if(run)render(run);};
$('reject').onclick=async()=>{const run=await job('/api/runs/'+currentRun.id+'/reject',{},'Recording rejection without applying the repair');if(run)render(run);};
$('block').onclick=async()=>{const result=await job('/api/runs/'+currentRun.id+'/block',{},'Checking the destructive-action boundary');if(result){$('block-result').hidden=false;$('block-result').textContent=JSON.stringify(result,null,2);render(await api('/api/runs/'+currentRun.id));}};
$('refresh').onclick=history;
(async()=>{try{settings=await api('/api/status');selected=settings.cases[0]?.id;$('infrastructure').textContent=(settings.executor==='airflow'?'Airflow':'Python')+' + '+settings.warehouse;if(settings.executor==='airflow')$('airflow-link').href=settings.airflow_url;else $('airflow-link').hidden=true;renderCases();await history();}catch(error){note('Cannot connect to the local laboratory: '+error.message);$('investigate').disabled=true;}})();
