"""Local-only AI Director dashboard and JSON API.

Run with: python -m modules.production_manager.dashboard
The server binds to loopback only and exposes no publish/generation endpoints.
"""
from __future__ import annotations

import json
import mimetypes
import os
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from modules.production_manager.store import ProductionStore
from modules.production_manager.workflow import ReleaseWorkflow
from modules.production_manager.youtube_sync import YouTubeSyncStore
from modules.production_manager.media_library import MediaLibrary
from modules.production_manager.publishing_pack import build_publishing_pack
from modules.production_manager.release_advisor import build_release_calendar_advice
from modules.production_manager.creator_studio import CreatorStudioStore
from modules.production_manager.google_flow_credit_manager import read_live_credit_status


DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ஆதிரை · Creator Studio</title>
<style>
:root{color-scheme:dark;--bg:#0d111b;--panel:#171e2d;--line:#2b3548;--muted:#9aa8bd;--text:#edf2fa;--accent:#a78bfa;--good:#75d6ad;--warn:#f4c779}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 10% 0%,#252044 0,transparent 42%),var(--bg);color:var(--text);font:15px/1.5 Inter,Segoe UI,Arial,sans-serif}
main{max-width:1160px;margin:auto;padding:32px 22px 64px}.top{display:flex;justify-content:space-between;gap:16px;align-items:center;margin-bottom:28px}
.eyebrow{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}
h1{font-size:clamp(28px,5vw,42px);margin:4px 0}.sub{color:var(--muted);margin:0}
.pill{border:1px solid var(--line);border-radius:999px;padding:7px 12px;color:var(--good);font-size:12px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:20px 0}
.card{background:linear-gradient(145deg,#1b2435,#151b29);border:1px solid var(--line);border-radius:16px;padding:18px;min-width:0}
.metric{font-size:30px;font-weight:750;margin-top:5px}.muted{color:var(--muted)}.section{margin-top:22px}
h2{font-size:18px;margin:0 0 14px}.cols{display:grid;grid-template-columns:1.1fr .9fr;gap:14px}
label{display:block;color:var(--muted);font-size:13px;margin:10px 0 5px}
input,textarea,select{width:100%;background:#0e1420;border:1px solid var(--line);border-radius:9px;padding:11px;color:var(--text);font:inherit}
textarea{min-height:94px;resize:vertical}button{background:var(--accent);color:#171326;border:0;border-radius:9px;padding:11px 16px;font-weight:750;cursor:pointer;margin-top:14px}
button:disabled{opacity:.5;cursor:wait}.notice{margin-top:12px;color:var(--good);min-height:22px}
.event{padding:11px 0;border-bottom:1px solid var(--line)}.event:last-child{border:0}
.event strong{display:block}.event small{color:var(--muted)}.empty{color:var(--muted);padding:12px 0}.cols.section,#metadataDrafts,#creditAdvisor,#productionActivity{display:none}
footer{color:var(--muted);font-size:12px;margin-top:24px}
@media(max-width:760px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.cols{grid-template-columns:1fr}.top{align-items:flex-start;flex-direction:column}}
</style></head>
<body><main>
<div class="top"><div><div class="eyebrow">ஆதிரை · AI HORROR CHANNEL</div><h1>Creator Studio</h1><p class="sub">Your releases, final approvals, audience performance and what the Director plans next.</p></div><div class="pill">YOU HAVE THE FINAL SAY</div></div>
<div class="grid" id="metrics"><div class="card">Loading production data…</div></div>
<section class="card section"><h2>Google Flow · live credit monitor</h2><p class="muted">Read-only account check. This does not generate video or spend credits.</p><button type="button" id="refreshFlowCredits">Refresh live balance</button><div id="flowCreditStatus" class="muted">Not checked in this session.</div></section>
<section class="card section"><h2>Creator overview</h2><div id="creatorOverview" class="muted">Loading release decisions…</div></section><section class="card section"><h2>Finished videos · your final review</h2><p class="muted">Approve or reject completed videos here. Approval does not automatically publish anything.</p><div id="creatorReviews" class="muted">No videos waiting for review.</div></section>
<section class="card section" id="reworkQueue"><h2>Director rework queue</h2><p class="muted">Your rejection feedback is preserved here. Rework must produce a new complete video and return it to your review queue.</p><div id="reworkRequests" class="muted">No rework requests yet.</div></section>
<section class="card section"><h2>AI release roadmap · planned dates</h2><div id="schedule" class="muted">No releases planned yet.</div></section>
<div class="cols section">
<section class="card"><h2>Create a weekly release plan</h2>
<form id="releaseForm">
<label>Episode key</label><input name="episode_key" placeholder="aathirai-001" required>
<label>Episode title</label><input name="title" placeholder="ஆதிரை: அந்த வீடு விழித்தது" required>
<label>Week start date (Monday)</label><input name="week_start" type="date" required>
<label>Five connected weekday Short titles (one per line)</label><textarea name="short_titles" placeholder="A strange sound&#10;The first clue&#10;Footsteps upstairs&#10;A warning&#10;The reveal" required></textarea>
<label>Weekend compilation title (optional)</label><input name="compilation_title" placeholder="Leave blank to use episode title">
<label>Planned shots (one per line: shot-key | description | credits)</label><textarea name="shot_estimates" placeholder="shot-01 | Aathirai hears a sound | 30"></textarea>
<button type="submit">Save release plan</button><div class="notice" id="releaseNotice"></div>
</form></section>
<section class="card"><h2>Record verified Google Flow balance</h2>
<p class="muted">Enter only the balance currently shown in Google Flow. This is a manual record only; the dashboard never connects to Flow or spends credits.</p>
<form id="budgetForm">
<label>Month (YYYY-MM)</label><input name="month" type="month" required>
<label>Credits available</label><input name="credits_granted" type="number" min="0" step="1" required>
<label>Expiry date (optional)</label><input name="credits_expire_on" type="date">
<label>Reserve (%)</label><input name="reserve_percent" type="number" min="0" max="99.9" step=".1" value="15" required>
<label><input name="verified" type="checkbox" required style="width:auto"> I checked this balance in my provider account</label>
<button type="submit">Save verified balance</button><div class="notice" id="budgetNotice"></div>
</form></section></div>
<div class="cols section">
<section class="card"><h2>Register local footage / audio</h2>
<form id="assetForm">
<label>Episode</label><select name="episode_id" id="assetEpisode" required><option value="">Create an episode first</option></select>
<label>Asset key</label><input name="asset_key" placeholder="aathirai-shot-01" required>
<label>Local file path</label><input name="source_path" placeholder="C:\\path\\to\\scene.mp4" required>
<label>Rights status</label><select name="rights_status"><option value="unverified">Unverified</option><option value="needs_review">Needs review</option><option value="original">Original (self-declared)</option><option value="licensed">Licensed (self-declared)</option><option value="public_domain">Public domain (self-declared)</option><option value="permission_granted">Permission granted (self-declared)</option></select>
<label>Source / license notes</label><input name="source_notes" placeholder="Creator, source URL, license reference…">
<button type="submit">Register media file</button><div class="notice" id="assetNotice"></div>
</form></section>
<section class="card"><h2>Human approval queue</h2>
<form id="approvalForm"><label>Action</label><select name="action_type"><option value="generate">Generate shot (approval record only)</option><option value="youtube_upload">Upload approved YouTube video</option></select>
<label>Target shot key</label><input name="target_key" placeholder="aathirai-shot-01" required>
<label>Approval note</label><input name="note" placeholder="Reviewed prompt, budget and rights">
<button type="submit">Request approval</button><div class="notice" id="approvalNotice"></div></form>
<div id="approvalList" class="muted"></div>
</section></div>
<section class="card section"><h2>Submit finished video for your review</h2><form id="reviewForm"><label>Release key</label><input name="content_key" required placeholder="aathirai-001-short-01"><label>Video title</label><input name="title" required><label>Finished video path</label><input name="video_path" required placeholder="output\\final\\episode.mp4"><label>Thumbnail path (optional)</label><input name="thumbnail_path"><label>Description draft</label><textarea name="description"></textarea><label>Rights status</label><select name="rights_status"><option>unverified</option><option>needs_review</option><option>original</option><option>licensed</option><option>public_domain</option><option>permission_granted</option></select><label>AI checks (JSON)</label><textarea name="ai_checks" placeholder='{"visual_continuity":"pass","audio_quality":"pass","rights":"needs_human_review"}'></textarea><button type="submit">Add to review queue</button><span id="reviewNotice" class="notice"></span></form></section><section class="card section" id="metadataDrafts"><h2>YouTube publishing pack · draft only</h2>
<form id="publishingForm">
<label>Video title</label><input name="title" required placeholder="அந்த வீடு விழித்தது">
<label>Synopsis</label><textarea name="synopsis" required placeholder="A short accurate summary of this episode…"></textarea>
<label>Series name</label><input name="series_name" value="ஆதிரை" required>
<label>Format</label><select name="content_format"><option value="short">Short</option><option value="compilation">Weekend compilation</option></select>
<label>Relevant keywords (comma-separated)</label><input name="keywords" placeholder="Tamil horror, haunted house, suspense">
<label>Character names (comma-separated)</label><input name="character_names" value="ஆதிரை">
<label>Episode number (optional)</label><input name="episode_number" type="number" min="1">
<button type="submit">Create metadata draft</button><div class="notice" id="publishingNotice"></div>
</form><div id="publishingResult" class="muted"></div></section>
<section class="card section" id="creditAdvisor"><h2>Release calendar · credit advisor</h2>
<form id="advisorForm">
<label>Forecast start date</label><input name="start_date" type="date" required>
<label>Planning days</label><input name="days" type="number" min="1" max="31" value="28" required>
<label>Credits per Google Flow clip</label><input name="credits_per_generation" type="number" min="1" required placeholder="Use the current Flow quote">
<label>Unique source clips per week</label><input name="unique_clips_per_week" type="number" min="1" required>
<label>Expected attempts per clip</label><input name="attempts_per_clip" type="number" min="1" value="1" required>
<button type="submit">Check calendar against budget</button><div class="notice" id="advisorNotice"></div>
</form><div id="advisorResult" class="muted"></div></section>
<section class="card section"><h2>Audience performance · YouTube</h2><div id="youtubeSummary" class="muted">No channel sync yet. Run the read-only YouTube sync to populate this section.</div></section>
<section class="card section" id="productionActivity"><h2>Recent production activity</h2><div id="events" class="muted">Loading…</div></section>
<footer>Safety: this local dashboard cannot generate videos, spend credits, or upload from the dashboard. The separate YouTube publishing CLI requires an approved upload record; scheduling/public visibility is explicitly reviewed.</footer>
</main>
<script>
const el=(id)=>document.getElementById(id);
async function refresh(){const r=await fetch('/api/dashboard');if(!r.ok)throw new Error('Could not load dashboard');const d=await r.json();const c=d.counts;
el('metrics').innerHTML=[
['Published videos',d.youtube.videos_stored],['Awaiting your review',d.reviews.filter(x=>x.status==='pending').length],['Approved by you',d.reviews.filter(x=>x.status==='approved').length],['Rejected by you',d.reviews.filter(x=>x.status==='rejected').length]
].map(([k,v])=>'<div class="card"><div class="muted">'+k+'</div><div class="metric">'+v+'</div></div>').join('');
const decisions=d.reviews.filter(x=>x.status!=='pending');el('creatorOverview').innerHTML='<div>'+decisions.length+' decisions recorded · '+d.reviews.filter(x=>x.status==='approved').length+' approved · '+d.reviews.filter(x=>x.status==='rejected').length+' rejected.</div><small>Review history is stored locally. Published status comes from YouTube sync.</small>';
const reviews=d.reviews||[];el('creatorReviews').innerHTML=reviews.filter(x=>x.status==='pending').map(x=>'<div class="event"><strong>'+safe(x.title)+' · '+safe(x.status)+'</strong><small>'+safe(x.content_key)+' · '+safe(x.submitted_at)+'</small>'+(x.video_available?'<video controls preload="metadata" style="width:100%;max-height:440px;background:#05080e" src="/api/reviews/'+x.id+'/video"></video>':'<div class="muted">Video file unavailable.</div>')+(x.thumbnail_available?'<img alt="Thumbnail" style="max-width:180px" src="/api/reviews/'+x.id+'/thumbnail">':'')+'<div>Rights: '+safe(x.rights_status)+' · AI checks: '+safe(JSON.stringify(x.ai_checks))+'</div><label>Decision note</label><input id="review-note-'+x.id+'" placeholder="Approval note or required corrections"><button data-review-id="'+x.id+'" data-approved="true">Approve for publishing</button><button data-review-id="'+x.id+'" data-approved="false">Reject / send back</button></div>').join('')||'<div class="empty">No finished videos waiting for review.</div>';el('creatorReviews').innerHTML+=reviews.filter(x=>x.status!=='pending').map(x=>'<div class="event"><strong>'+safe(x.title)+' · '+safe(x.status)+'</strong><small>'+safe(x.decision_at)+' · '+safe(x.decision_note)+'</small></div>').join('');
el('reworkRequests').innerHTML=(d.rework_requests||[]).map(x=>'<div class="event"><strong>'+safe(x.title)+' · '+safe(x.status)+'</strong><small>Request #'+x.id+' · '+safe(x.created_at)+'</small><div><strong>Your feedback:</strong> '+safe(x.feedback)+'</div>'+(x.error?'<div class="muted">Worker error: '+safe(x.error)+'</div>':'')+(x.result_review_id?'<div class="muted">New review item: #'+x.result_review_id+'</div>':'')+'</div>').join('')||'<div class="empty">No rework requests yet.</div>';
const b=d.latest_budget; if(b){el('metrics').innerHTML+='<div class="card" style="grid-column:1/-1"><div class="muted">Latest manually verified Google Flow balance</div><div class="metric">'+b.credits_granted+' credits</div><div class="muted">'+b.month+' · expires '+(b.credits_expire_on||'not recorded')+' · reserve '+b.reserve_percent+'%</div></div>'}
el('schedule').innerHTML=d.content_schedule.length?d.content_schedule.map(item=>'<div class="event"><strong>'+safe(item.publish_date||'Date not set')+' · '+safe(item.content_type)+' · '+safe(item.title)+'</strong><small>'+safe(item.episode_key)+' · '+safe(item.status)+' · footage '+safe(item.source_footage_group)+'</small></div>').join(''):'<div class="empty">No releases planned yet.</div>';
el('assetEpisode').innerHTML=d.episodes.length?d.episodes.map(ep=>'<option value="'+ep.id+'">'+safe(ep.episode_key)+' · '+safe(ep.title)+'</option>').join(''):'<option value="">Create an episode first</option>';
el('approvalList').innerHTML=d.approvals.length?d.approvals.map(a=>'<div class="event"><strong>'+safe(a.action_type)+' · '+safe(a.target_key)+' · '+safe(a.status)+'</strong>'+(a.status==='pending'?'<button type="button" data-approval="approve" data-kind="'+safe(a.action_type)+'" data-target="'+safe(a.target_key)+'">Approve</button> <button type="button" data-approval="reject" data-kind="'+safe(a.action_type)+'" data-target="'+safe(a.target_key)+'">Reject</button>':'')+'</div>').join(''):'<div class="empty">No approval requests yet.</div>';
const y=d.youtube; const last=y.last_sync; const report=y.latest_report;
if(last){const rows=(report?.video_reports||[]).slice(0,5).map(v=>{const signals=(v.diagnosis?.diagnostics||[]).map(x=>x.signal).join('; ')||v.diagnosis?.status||'No diagnosis';return '<div class="event"><strong>'+safe(v.video?.title||v.video?.video_id)+'</strong><small>'+safe(signals)+' · '+safe(v.analytics?.views??v.public_statistics?.view_count??'views unavailable')+' views</small></div>'}).join('');const themeCounts={};Object.values(report?.comment_reports||{}).forEach(x=>Object.entries(x.theme_counts||{}).forEach(([k,v])=>themeCounts[k]=(themeCounts[k]||0)+v));const themes=Object.entries(themeCounts).sort((a,b)=>b[1]-a[1]).slice(0,4).map(([k,v])=>safe(k.replaceAll('_',' '))+': '+v).join(' · ');const actions=report?.action_plan?.actions||[];const actionHtml=actions.map(a=>'<div class="event"><strong>'+safe(a.title)+' · '+safe(a.confidence)+'</strong><small>'+safe(a.area)+' · '+safe(a.source)+'</small><div>'+safe(a.evidence)+'</div><div class="muted">Next experiment: '+safe(a.experiment)+'</div></div>').join('');el('youtubeSummary').innerHTML='<strong>'+y.videos_stored+' videos · '+y.comments_stored+' comments stored</strong><div class="muted">Last sync: '+safe(last.completed_at)+' · '+safe(last.channel_title)+'</div>'+(rows||'<div class="muted">No video analytics reports available yet.</div>')+(themes?'<div class="muted">Comment themes (heuristic): '+themes+'</div>':'')+(actionHtml?'<h3>Recommended experiments · evidence ranked</h3>'+actionHtml:'')+(report?.warnings?.length?'<div class="muted">Warnings: '+report.warnings.length+' · see latest-sync.json</div>':'')}else{el('youtubeSummary').textContent='No channel sync yet. Run the read-only YouTube sync to populate this section.'}
el('events').innerHTML=d.recent_events.length?d.recent_events.map(e=>'<div class="event"><strong>'+safe(e.event_type)+' · '+safe(e.entity_key)+'</strong><small>'+safe(e.created_at)+'</small></div>').join(''):'<div class="empty">No activity yet. Create your first release plan to get started.</div>';
}
el('refreshFlowCredits').addEventListener('click',async()=>{const box=el('flowCreditStatus');const btn=el('refreshFlowCredits');btn.disabled=true;box.textContent='Checking authenticated Google Flow profile…';try{const r=await fetch('/api/flow-credit-status');const d=await r.json();if(!r.ok)throw new Error(d.error||'Credit check failed');box.textContent=d.status==='available'?'Live balance: '+d.available_credits+' credits · checked '+d.checked_at+' · '+d.message:'Balance unavailable · '+d.message;}catch(err){box.textContent=err.message;}finally{btn.disabled=false;}});
function safe(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function submitForm(form,url,notice,transform){const btn=form.querySelector('button');btn.disabled=true;el(notice).textContent='Saving…';try{const data=transform(new FormData(form));const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await r.json();if(!r.ok)throw new Error(result.error||'Request failed');el(notice).textContent='Saved successfully.';form.reset();await refresh()}catch(e){el(notice).textContent=e.message}finally{btn.disabled=false}}
el('releaseForm').addEventListener('submit',e=>{e.preventDefault();submitForm(e.target,'/api/releases','releaseNotice',f=>({episode_key:f.get('episode_key'),title:f.get('title'),week_start:f.get('week_start'),short_titles:f.get('short_titles').split(/\r?\n/).map(x=>x.trim()).filter(Boolean),compilation_title:f.get('compilation_title')||null,shot_estimates:f.get('shot_estimates').split(/\r?\n/).map(x=>x.trim()).filter(Boolean).map(line=>{const p=line.split('|').map(x=>x.trim());return [p[0],p[1],Number(p[2])]} )}))});
el('assetForm').addEventListener('submit',e=>{e.preventDefault();submitForm(e.target,'/api/assets','assetNotice',f=>({episode_id:Number(f.get('episode_id')),asset_key:f.get('asset_key'),source_path:f.get('source_path'),rights_status:f.get('rights_status'),source_notes:f.get('source_notes')}))});
el('approvalForm').addEventListener('submit',e=>{e.preventDefault();submitForm(e.target,'/api/approvals','approvalNotice',f=>({action_type:f.get('action_type'),target_key:f.get('target_key'),note:f.get('note')}))});
el('approvalList').addEventListener('click',async e=>{const button=e.target.closest('button[data-approval]');if(!button)return;button.disabled=true;try{const r=await fetch('/api/approval-decision',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action_type:button.dataset.kind,target_key:button.dataset.target,approved:button.dataset.approval==='approve'})});const d=await r.json();if(!r.ok)throw new Error(d.error||'Approval update failed');await refresh()}catch(err){alert(err.message)}finally{button.disabled=false}});
el('creatorReviews').addEventListener('click',async e=>{const b=e.target.closest('button[data-review-id]');if(!b)return;b.disabled=true;try{const r=await fetch('/api/review-decision',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({review_id:Number(b.dataset.reviewId),approved:b.dataset.approved==='true',note:el('review-note-'+b.dataset.reviewId)?.value||''})});const d=await r.json();if(!r.ok)throw Error(d.error||'Decision failed');await refresh()}catch(err){alert(err.message);b.disabled=false}});el('reviewForm').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.target);let checks={};try{checks=f.get('ai_checks')?JSON.parse(f.get('ai_checks')):{}}catch{el('reviewNotice').textContent='AI checks must be valid JSON.';return}const r=await fetch('/api/reviews',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({content_key:f.get('content_key'),title:f.get('title'),video_path:f.get('video_path'),thumbnail_path:f.get('thumbnail_path'),description:f.get('description'),rights_status:f.get('rights_status'),ai_checks:checks})});const d=await r.json();if(!r.ok){el('reviewNotice').textContent=d.error||'Could not submit review';return}e.target.reset();el('reviewNotice').textContent='Added to review queue.';await refresh()});el('publishingForm').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.target);const payload={title:f.get('title'),synopsis:f.get('synopsis'),series_name:f.get('series_name'),content_format:f.get('content_format'),keywords:f.get('keywords').split(',').map(x=>x.trim()).filter(Boolean),character_names:f.get('character_names').split(',').map(x=>x.trim()).filter(Boolean),episode_number:f.get('episode_number')?Number(f.get('episode_number')):null};const n=el('publishingNotice');n.textContent='Creating draft…';try{const r=await fetch('/api/publishing-pack',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const d=await r.json();if(!r.ok)throw new Error(d.error||'Could not create draft');const p=d.pack;el('publishingResult').innerHTML='<div class="event"><strong>Title</strong><div>'+safe(p.title)+'</div></div><div class="event"><strong>Description</strong><div>'+safe(p.description).replace(/\n/g,'<br>')+'</div></div><div class="event"><strong>Tags</strong><div>'+safe(p.tags.join(', '))+'</div></div><div class="event"><strong>Thumbnail brief</strong><div>'+safe(p.thumbnail_brief)+'</div></div><div class="event"><strong>Pinned comment draft</strong><div>'+safe(p.pinned_comment_draft)+'</div></div><small>'+p.notes.map(safe).join(' · ')+'</small>';n.textContent='Draft ready. Review before publishing.'}catch(err){n.textContent=err.message}});
el('budgetForm').addEventListener('submit',e=>{e.preventDefault();submitForm(e.target,'/api/budget','budgetNotice',f=>({month:f.get('month'),credits_granted:Number(f.get('credits_granted')),credits_expire_on:f.get('credits_expire_on')||null,reserve_percent:Number(f.get('reserve_percent')),verified:f.get('verified')==='on'}))});
el('advisorForm').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.target);const q=new URLSearchParams(Object.fromEntries(f.entries()));const n=el('advisorNotice');n.textContent='Checking saved balance and release calendar…';try{const r=await fetch('/api/release-advice?'+q.toString());const d=await r.json();if(!r.ok)throw new Error(d.error||'Could not build advice');el('advisorResult').innerHTML='<div class="event"><strong>'+d.complete_weeks_funded+' complete weeks funded · '+d.credits_available+' credits · '+d.reserve_credits+' reserved</strong></div>'+d.weeks.map(w=>'<div class="event"><strong>Week '+w.week_number+' · '+safe(w.calendar_status.replaceAll('_',' '))+'</strong><small>'+safe(w.start_date)+' – '+safe(w.end_date)+' · '+w.shorts_planned+' Shorts · '+w.compilations_planned+' compilations · '+w.estimated_credits+' estimated credits</small><div>'+safe(w.recommendation)+'</div></div>').join('')+'<small>'+safe(d.safety)+'</small>';n.textContent='Advice ready. Review before approving production.'}catch(err){n.textContent=err.message}});

refresh().catch(e=>{el('metrics').textContent=e.message});
</script></body></html>"""


def build_dashboard_payload(store: ProductionStore) -> dict[str, Any]:
    payload = store.dashboard_snapshot()
    payload['youtube'] = YouTubeSyncStore(store.database).dashboard_summary()
    payload['reviews'] = CreatorStudioStore(store.database).list_reviews()
    payload['rework_requests'] = CreatorStudioStore(store.database).list_rework_requests()
    return payload


class DashboardHandler(BaseHTTPRequestHandler):
    """HTTP handler factory configured with an injected local production store."""

    store: ProductionStore

    def _send(self, status: int, payload: Any, content_type: str = "application/json; charset=utf-8") -> None:
        body = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(
            payload, ensure_ascii=False
        ).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/":
            self._send(200, DASHBOARD_HTML, "text/html; charset=utf-8")
        elif path == "/api/health":
            self._send(200, {"status": "ok", "mode": "local-read-plan-only"})
        elif path == "/api/dashboard":
            self._send(200, build_dashboard_payload(self.store))
        elif path == "/api/flow-credit-status":
            profile = os.getenv("TAMIL_HORROR_FLOW_PROFILE", "flow-test")
            self._send(200, read_live_credit_status(profile).to_dict())
        elif path.startswith("/api/reviews/") and (path.endswith("/video") or path.endswith("/thumbnail")):
            try:
                parts = path.strip("/").split("/")
                if len(parts) != 4: raise ValueError("Invalid review media path.")
                thumbnail = parts[3] == "thumbnail"
                media = CreatorStudioStore(self.store.database).media_path(int(parts[2]), thumbnail=thumbnail)
                body = media.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mimetypes.guess_type(media.name)[0] or "application/octet-stream")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            except (ValueError, FileNotFoundError, OSError):
                self._send(404, {"error": "Review media not found."})
        elif path == "/api/release-advice":
            try:
                query = parse_qs(parsed.query)
                def one(name: str, default: str | None = None) -> str:
                    values = query.get(name)
                    if values and values[0].strip():
                        return values[0]
                    if default is not None:
                        return default
                    raise ValueError(f"Missing required query parameter: {name}")
                start = date.fromisoformat(one("start_date"))
                advice = build_release_calendar_advice(
                    self.store,
                    start_date=start,
                    planning_days=int(one("days", "28")),
                    credits_per_generation=int(one("credits_per_generation")),
                    unique_clips_per_week=int(one("unique_clips_per_week")),
                    expected_attempts_per_clip=int(one("attempts_per_clip", "1")),
                )
                self._send(200, advice)
            except (ValueError, TypeError) as exc:
                self._send(400, {"error": str(exc)})
        else:
            self._send(404, {"error": "Not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path not in {"/api/releases", "/api/budget", "/api/assets", "/api/approvals", "/api/approval-decision", "/api/publishing-pack", "/api/reviews", "/api/review-decision", "/api/rework-requests"}:
            self._send(404, {"error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 2 or length > 64_000:
                raise ValueError("Request body must be between 2 and 64000 bytes.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object.")
            if path == "/api/reviews":
                review_id = CreatorStudioStore(self.store.database).submit(
                    content_key=str(data.get("content_key", "")), title=str(data.get("title", "")),
                    video_path=str(data.get("video_path", "")), thumbnail_path=str(data.get("thumbnail_path", "")),
                    description=str(data.get("description", "")), rights_status=str(data.get("rights_status", "unverified")),
                    ai_checks=data.get("ai_checks", {}),
                )
                self._send(201, {"review_id": review_id, "status": "pending"})
            elif path == "/api/review-decision":
                if not isinstance(data.get("approved"), bool):
                    raise ValueError("approved must be true or false.")
                review_store = CreatorStudioStore(self.store.database)
                note = str(data.get("note", "")).strip()
                if not data["approved"] and not note:
                    raise ValueError("Please describe what needs to be corrected before rejecting.")
                review_id = int(data.get("review_id", 0))
                review_store.decide(review_id, approved=data["approved"], note=note)
                rework_id = None
                if not data["approved"]:
                    rework_id = review_store.request_rework(review_id, feedback=note)
                self._send(200, {
                    "status": "approved" if data["approved"] else "rejected",
                    "rework_request_id": rework_id,
                    "rework_status": "queued" if rework_id else None,
                })
            elif path == "/api/rework-requests":
                self._send(200, {
                    "rework_requests": CreatorStudioStore(self.store.database).list_rework_requests()
                })
            elif path == "/api/publishing-pack":
                pack = build_publishing_pack(
                    title=str(data.get("title", "")), synopsis=str(data.get("synopsis", "")),
                    series_name=str(data.get("series_name", "")),
                    content_format=str(data.get("content_format", "")),
                    keywords=data.get("keywords", []), character_names=data.get("character_names", []),
                    episode_number=data.get("episode_number"),
                )
                self._send(200, {"pack": pack.to_dict()})
            elif path == "/api/releases":
                release = ReleaseWorkflow(self.store).create_week(
                    episode_key=str(data.get("episode_key", "")),
                    title=str(data.get("title", "")),
                    week_start=date.fromisoformat(str(data.get("week_start", ""))),
                    short_titles=data.get("short_titles", []),
                    compilation_title=data.get("compilation_title"),
                    shot_estimates=data.get("shot_estimates", []),
                )
                self._send(201, {"release": release.to_dict()})
            elif path == "/api/assets":
                result = MediaLibrary(self.store).register(
                    episode_id=int(data.get("episode_id", 0)),
                    asset_key=str(data.get("asset_key", "")),
                    source_path=str(data.get("source_path", "")),
                    rights_status=str(data.get("rights_status", "unverified")),
                    source_notes=str(data.get("source_notes", "")),
                )
                self._send(201, result)
            elif path == "/api/approvals":
                approval_id = self.store.request_approval(
                    str(data.get("action_type", "")), str(data.get("target_key", "")),
                    str(data.get("note", "")),
                )
                self._send(201, {"approval_id": approval_id, "status": "pending"})
            elif path == "/api/approval-decision":
                if not isinstance(data.get("approved"), bool):
                    raise ValueError("approved must be true or false.")
                self.store.decide_approval(
                    str(data.get("action_type", "")), str(data.get("target_key", "")),
                    approved=data["approved"], note=str(data.get("note", "")),
                )
                self._send(200, {"status": "approved" if data["approved"] else "rejected"})
            else:
                if data.get("verified") is not True:
                    raise ValueError("Confirm that you checked the live provider balance.")
                budget_id = self.store.record_budget(
                    str(data.get("month", "")), int(data.get("credits_granted", -1)),
                    credits_expire_on=data.get("credits_expire_on") or None,
                    reserve_percent=float(data.get("reserve_percent", 15)),
                    verified=True, notes="Entered manually in local dashboard",
                )
                self._send(201, {"budget_id": budget_id})
        except (ValueError, TypeError, KeyError, FileNotFoundError) as exc:
            self._send(400, {"error": str(exc)})
        except Exception as exc:
            self._send(500, {"error": f"Unable to save record: {exc}"})

    def log_message(self, format: str, *args: Any) -> None:
        # Keep local console output concise and avoid logging request payloads.
        print(f"[AI Director dashboard] {self.address_string()} {format % args}")


def create_handler(store: ProductionStore) -> type[DashboardHandler]:
    return type("ConfiguredDashboardHandler", (DashboardHandler,), {"store": store})


def run_dashboard(
    database: str | Path = "data/production.db", host: str = "127.0.0.1", port: int = 8765
) -> None:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Dashboard is local-only and must bind to loopback.")
    store = ProductionStore(database)
    server = ThreadingHTTPServer((host, port), create_handler(store))
    print(f"AI Director dashboard: http://{host}:{port}")
    print("Local-only mode. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard…")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_dashboard()

# creator studio integration follows
