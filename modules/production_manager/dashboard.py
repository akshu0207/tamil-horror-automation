"""Local-only AI Director dashboard and JSON API.

Run with: python -m modules.production_manager.dashboard
The server binds to loopback only and exposes no publish/generation endpoints.
"""
from __future__ import annotations

import json
import mimetypes
import os
import threading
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
<title>Kadhoviyam · Creator Studio</title>
<style>
:root{color-scheme:dark;--bg:#090a12;--surface:#121421;--surface2:#191b2b;--line:#29283d;--muted:#a5a3b8;--text:#f4f0fa;--accent:#b69cff;--accent2:#e2b7dc;--good:#83d9b2;--warn:#f3c879;--bad:#f08e9a}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:radial-gradient(ellipse at 78% -12%,#39244b 0,transparent 35%),radial-gradient(ellipse at 0% 35%,#211d3c 0,transparent 32%),var(--bg);color:var(--text);font:14px/1.6 Inter,Segoe UI,Arial,sans-serif}
main{max-width:1320px;margin:auto;padding:28px 26px 64px}.top{display:flex;justify-content:space-between;gap:20px;align-items:center;padding:24px 26px;margin-bottom:22px;border:1px solid #38304c;border-radius:22px;background:linear-gradient(115deg,rgba(41,31,61,.94),rgba(19,20,34,.94) 58%,rgba(32,24,44,.92));box-shadow:0 18px 60px #0005}
.brand{display:flex;align-items:center;gap:15px}.brand-mark{width:48px;height:48px;border-radius:15px;display:grid;place-items:center;background:linear-gradient(145deg,#c4a8ff,#6e4c91);color:#171020;font-size:24px;font-weight:900}.eyebrow{color:var(--accent2);font-size:11px;letter-spacing:.2em;text-transform:uppercase;font-weight:750}
h1{font-size:clamp(27px,4vw,39px);line-height:1.15;margin:3px 0 7px;letter-spacing:-.035em}.sub{color:var(--muted);margin:0;max-width:650px}.pill{border:1px solid #66517d;background:#332644;border-radius:999px;padding:8px 13px;color:#e8d8ff;font-size:11px;letter-spacing:.08em;font-weight:750;white-space:nowrap}
.nav{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 20px}.nav a{color:#c9c4d7;text-decoration:none;padding:8px 13px;border:1px solid var(--line);border-radius:999px;background:#121321}.nav a:hover{border-color:var(--accent);color:white}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;margin:0 0 17px}.card{background:linear-gradient(150deg,rgba(25,26,43,.97),rgba(17,18,31,.98));border:1px solid var(--line);border-radius:17px;padding:18px;min-width:0;box-shadow:0 10px 30px #0002}.metric{font-size:32px;font-weight:780;letter-spacing:-.04em;margin-top:5px}.muted{color:var(--muted)}.section{margin-top:17px;scroll-margin-top:18px}.section-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:13px}h2{font-size:17px;line-height:1.3;margin:0 0 5px;letter-spacing:-.015em}.section-kicker{font-size:10px;text-transform:uppercase;letter-spacing:.16em;color:var(--accent2);font-weight:750}.cols{display:grid;grid-template-columns:1.1fr .9fr;gap:14px}
label{display:block;color:var(--muted);font-size:12px;margin:10px 0 5px}input,textarea,select{width:100%;background:#0b0c17;border:1px solid #343148;border-radius:9px;padding:10px 12px;color:var(--text);font:inherit}textarea{min-height:90px;resize:vertical}button{background:linear-gradient(135deg,#c4a8ff,#a77ac8);color:#171020;border:0;border-radius:9px;padding:10px 15px;font-weight:760;cursor:pointer;margin:8px 7px 0 0}button:hover{filter:brightness(1.08)}button:disabled{opacity:.5;cursor:wait}.notice{margin-top:10px;color:var(--good);min-height:20px}
.event{padding:12px 0;border-bottom:1px solid var(--line)}.event:last-child{border:0}.event strong{display:block}.event small{display:block;color:var(--muted);margin-top:3px}.empty{color:var(--muted);padding:12px 0}.flow-card{display:flex;align-items:center;justify-content:space-between;gap:18px}.flow-balance{font-size:22px;font-weight:750}.status-chip{display:inline-flex;align-items:center;gap:6px;border:1px solid #3b5b50;background:#14271f;color:var(--good);border-radius:999px;padding:5px 10px;font-size:11px;font-weight:700}.split{display:grid;grid-template-columns:1fr 1fr;gap:14px}.review video{width:100%;max-height:480px;background:#05050b;border-radius:12px;margin:12px 0}.review{padding:14px 0;border-bottom:1px solid var(--line)}.review:last-child{border:0}.review-actions{display:flex;gap:8px;flex-wrap:wrap}.review-actions button[data-approved="false"]{background:#39202b;color:#ffd5dd;border:1px solid #784454}.review-actions button[data-approved="true"]{background:#244334;color:#d6ffe9;border:1px solid #3f7858}
#metadataDrafts,#creditAdvisor,#productionActivity{display:none}
details.ops{margin-top:18px;border:1px solid var(--line);border-radius:16px;background:#10111d;overflow:hidden}details.ops summary{cursor:pointer;padding:16px 18px;color:#d8cce9;font-weight:700;list-style:none}details.ops summary::-webkit-details-marker{display:none}details.ops summary:after{content:'＋';float:right;color:var(--accent)}details.ops[open] summary:after{content:'−'}details.ops .ops-body{padding:0 18px 18px}details.ops .cols{margin-top:14px}
footer{color:#89869c;font-size:11px;margin-top:24px;padding-top:16px;border-top:1px solid var(--line)}
.email-modal-backdrop{display:none;position:fixed;inset:0;z-index:1000;background:#05050bdc;place-items:center;padding:20px}.email-modal-backdrop.open{display:grid}.email-modal{width:min(100%,520px);background:#191b2b;border:1px solid #6b557e;border-radius:18px;padding:24px;box-shadow:0 24px 90px #000b}.email-modal h2{font-size:20px;margin:0 0 10px}.email-modal p{color:#c2bdcf}.email-modal .modal-actions{display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap}.email-modal .secondary{background:#29283d;color:#eee}
@media(max-width:850px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.split,.cols{grid-template-columns:1fr}.top{align-items:flex-start;flex-direction:column}}@media(max-width:520px){main{padding:14px 12px 42px}.top{padding:18px}.grid{gap:9px}.card{padding:14px}.metric{font-size:27px}.flow-card{align-items:flex-start;flex-direction:column}}
</style></head>
<body><main>
<header class="top"><div class="brand"><div class="brand-mark">க</div><div><div class="eyebrow">KADHOVIYAM · TAMIL STORY STUDIO</div><h1>Creator Studio</h1><p class="sub">One place to review finished stories across genres, follow channel growth and see what your AI Director is preparing next.</p></div></div><div class="pill">YOUR FINAL REVIEW · DIRECTOR RUNS PRODUCTION</div></header>
<nav class="nav"><a href="#overview">Overview</a><a href="#flow">Flow budget</a><a href="#review">Your review desk</a><a href="#roadmap">Release roadmap</a><a href="#audience">Channel intelligence</a></nav>
<section id="overview"><div class="section-head"><div><div class="section-kicker">At a glance</div><h2>Channel overview</h2></div><span class="muted" id="lastUpdated">Live local production data</span></div><div class="grid" id="metrics"><div class="card">Loading production data…</div></div></section>
<section class="card section flow-card" id="flow"><div><div class="section-kicker">Production resources</div><h2>Google Flow credit balance</h2><div class="flow-balance" id="flowCreditStatus">Not checked yet</div><p class="muted">Authenticated read-only balance check. No video generation or credit spending occurs here.</p></div><div><span class="status-chip">● Live account check</span><br><button type="button" id="refreshFlowCredits">Refresh live balance</button></div></section>
<section class="card section" id="notifications"><div class="section-head"><div><div class="section-kicker">Important alerts only</div><h2>Email notification centre</h2><p class="muted">Review-ready videos, production blockers, low Flow balance and YouTube upload outcomes. Routine progress and test messages are excluded.</p></div><div><span id="notificationStatus" class="muted">Checking notification queue…</span><br><button type="button" id="retryNotifications">Retry pending email alerts</button></div></div></section>
<section class="card section" id="review"><div class="section-head"><div><div class="section-kicker">Only human checkpoint</div><h2>Your finished-video review desk</h2><p class="muted">Watch the complete video, inspect its quality report, then approve or send it back with feedback.</p></div></div><div id="creatorReviews" class="muted">Loading review queue…</div></section>
<section class="card section"><div class="section-head"><div><div class="section-kicker">Revision tracking</div><h2>Director rework queue</h2><p class="muted">Your rejection feedback and revision status stay visible here.</p></div></div><div id="reworkRequests" class="muted">No rework requests yet.</div></section>
<section class="card section" id="roadmap"><div class="section-head"><div><div class="section-kicker">What happens next</div><h2>AI Director release roadmap</h2><p class="muted">Planned release dates and the current state of each planned item.</p></div></div><div id="schedule" class="muted">Loading release roadmap…</div></section>
<section class="card section" id="audience"><div class="section-head"><div><div class="section-kicker">Learn and improve</div><h2>Channel intelligence</h2><p class="muted">Real YouTube sync data, audience signals and evidence-backed experiments. Unavailable metrics are labelled rather than estimated.</p></div></div><div id="youtubeSummary" class="muted">No channel sync yet.</div></section>
<section class="card section"><div class="section-head"><div><div class="section-kicker">Accountability</div><h2>Decision history</h2></div></div><div id="creatorOverview" class="muted">Loading review history…</div></section>
<details class="ops"><summary>Director operations · advanced tools</summary><div class="ops-body"><p class="muted">Internal planning and maintenance tools. These are not part of your normal review workflow; the Director automation still needs to be connected to several of these operations.</p>
<div class="cols section"><section class="card"><h2>Create a weekly release plan</h2><form id="releaseForm"><label>Episode key</label><input name="episode_key" placeholder="aathirai-001" required><label>Episode title</label><input name="title" required><label>Week start date (Monday)</label><input name="week_start" type="date" required><label>Five connected weekday Short titles (one per line)</label><textarea name="short_titles" required></textarea><label>Weekend compilation title (optional)</label><input name="compilation_title"><label>Planned shots (one per line: shot-key | description | credits)</label><textarea name="shot_estimates"></textarea><button type="submit">Save release plan</button><div class="notice" id="releaseNotice"></div></form></section>
<section class="card"><h2>Manual budget record · fallback only</h2><p class="muted">Prefer the live balance above. This records a historical/manual budget snapshot only.</p><form id="budgetForm"><label>Month</label><input name="month" type="month" required><label>Credits available</label><input name="credits_granted" type="number" min="0" required><label>Expiry date</label><input name="credits_expire_on" type="date"><label>Reserve (%)</label><input name="reserve_percent" type="number" min="0" max="99.9" value="15" required><label><input name="verified" type="checkbox" required style="width:auto"> I checked this balance</label><button type="submit">Save manual snapshot</button><div class="notice" id="budgetNotice"></div></form></section></div>
<div class="cols section"><section class="card"><h2>Register local footage / audio</h2><form id="assetForm"><label>Episode</label><select name="episode_id" id="assetEpisode" required><option value="">Create an episode first</option></select><label>Asset key</label><input name="asset_key" required><label>Local file path</label><input name="source_path" required><label>Rights status</label><select name="rights_status"><option value="unverified">Unverified</option><option value="needs_review">Needs review</option><option value="original">Original (self-declared)</option><option value="licensed">Licensed (self-declared)</option><option value="public_domain">Public domain (self-declared)</option><option value="permission_granted">Permission granted (self-declared)</option></select><label>Source / license notes</label><input name="source_notes"><button type="submit">Register media file</button><div class="notice" id="assetNotice"></div></form></section>
<section class="card"><h2>Internal approval records</h2><p class="muted">Not required for normal creative decisions; final-video review remains your only intended human checkpoint.</p><form id="approvalForm"><label>Action</label><select name="action_type"><option value="generate">Generate shot (record only)</option><option value="youtube_upload">Upload approved YouTube video</option></select><label>Target key</label><input name="target_key" required><label>Note</label><input name="note"><button type="submit">Create record</button><div class="notice" id="approvalNotice"></div></form><div id="approvalList" class="muted"></div></section></div>
<section class="card section"><h2>Manual finished-video intake · fallback</h2><form id="reviewForm"><label>Release key</label><input name="content_key" required><label>Video title</label><input name="title" required><label>Finished video path</label><input name="video_path" required><label>Thumbnail path</label><input name="thumbnail_path"><label>Description draft</label><textarea name="description"></textarea><label>Rights status</label><select name="rights_status"><option>unverified</option><option>needs_review</option><option>original</option><option>licensed</option><option>public_domain</option><option>permission_granted</option></select><label>AI checks (JSON)</label><textarea name="ai_checks"></textarea><button type="submit">Add to review queue</button><span id="reviewNotice" class="notice"></span></form></section>
<section class="card section" id="metadataDrafts"><h2>YouTube publishing pack · draft only</h2><form id="publishingForm"><label>Video title</label><input name="title" required><label>Synopsis</label><textarea name="synopsis" required></textarea><label>Series name</label><input name="series_name" value="Kadhoviyam Originals" required><label>Format</label><select name="content_format"><option value="short">Short</option><option value="compilation">Weekend compilation</option></select><label>Keywords</label><input name="keywords"><label>Character names</label><input name="character_names" value="ஆதிரை"><label>Episode number</label><input name="episode_number" type="number" min="1"><button type="submit">Create metadata draft</button><div class="notice" id="publishingNotice"></div></form><div id="publishingResult"></div></section>
<section class="card section" id="creditAdvisor"><h2>Release calendar · credit advisor</h2><form id="advisorForm"><label>Forecast start date</label><input name="start_date" type="date" required><label>Planning days</label><input name="days" type="number" min="1" max="31" value="28" required><label>Credits per clip</label><input name="credits_per_generation" type="number" min="1" required><label>Unique source clips per week</label><input name="unique_clips_per_week" type="number" min="1" required><label>Expected attempts per clip</label><input name="attempts_per_clip" type="number" min="1" value="1" required><button type="submit">Check budget forecast</button><div class="notice" id="advisorNotice"></div></form><div id="advisorResult"></div></section><section class="card section" id="productionActivity"><h2>Recent production activity</h2><div id="events"></div></section></div></details>
<footer>Local-only dashboard. Your final approval starts an upload-only workflow; uploads remain private. OAuth setup and YouTube disclosure settings may still require your action. Rework execution remains a separate integration.</footer>
<div id="emailSetupModal" class="email-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="emailSetupTitle"><div class="email-modal"><div class="section-kicker">EMAIL DELIVERY PAUSED</div><h2 id="emailSetupTitle">Kadhoviyam email notifications need setup</h2><p>Your current Gmail password is kept as-is, but Gmail does not allow regular account passwords for SMTP. Email alerts will remain safely queued and the dashboard will continue working.</p><p>To enable email later, use a Google App Password or Gmail OAuth. You can dismiss this message and continue working; pending alerts can be retried after email is configured.</p><div class="modal-actions"><button type="button" class="secondary" id="emailSetupHelp">Gmail setup help</button><button type="button" id="dismissEmailSetup">Continue without email</button></div></div></div>
</main>
<script>
const el=(id)=>document.getElementById(id);
async function refresh(){const r=await fetch('/api/dashboard');if(!r.ok)throw new Error('Could not load dashboard');const d=await r.json();const c=d.counts;
el('metrics').innerHTML=[
['Published videos',d.youtube.videos_stored],['Awaiting your review',d.reviews.filter(x=>x.status==='pending').length],['Approved by you',d.reviews.filter(x=>x.status==='approved').length],['Rejected by you',d.reviews.filter(x=>x.status==='rejected').length]
].map(([k,v])=>'<div class="card"><div class="muted">'+k+'</div><div class="metric">'+v+'</div></div>').join('');
const decisions=d.reviews.filter(x=>x.status!=='pending');el('creatorOverview').innerHTML='<div>'+decisions.length+' decisions recorded · '+d.reviews.filter(x=>x.status==='approved').length+' approved · '+d.reviews.filter(x=>x.status==='rejected').length+' rejected.</div><small>Review history is stored locally. Published status comes from YouTube sync.</small>';
const reviews=d.reviews||[];el('creatorReviews').innerHTML=reviews.filter(x=>x.status==='pending').map(x=>'<div class="event"><strong>'+safe(x.title)+' · '+safe(x.status)+'</strong><small>'+safe(x.content_key)+' · '+safe(x.submitted_at)+'</small>'+(x.video_available?'<video controls preload="metadata" style="width:100%;max-height:440px;background:#05080e" src="/api/reviews/'+x.id+'/video"></video>':'<div class="muted">Video file unavailable.</div>')+(x.thumbnail_available?'<img alt="Thumbnail" style="max-width:180px" src="/api/reviews/'+x.id+'/thumbnail">':'')+'<div>Current rights status: '+safe(x.rights_status)+' · Technical checks: '+safe(JSON.stringify(x.ai_checks?.technical_qc||{}))+'</div><label>Rights classification after checking the source policy and evidence</label><select id="rights-'+x.id+'"><option value="">Select rights basis</option><option value="original">Original / self-created</option><option value="licensed">Commercial licence verified</option><option value="public_domain">Public domain verified</option><option value="permission_granted">Written permission verified</option></select><label>Rights evidence reviewed (source, licence or permission details)</label><input id="rights-evidence-'+x.id+'" placeholder="e.g. Original assets; provider terms checked for commercial YouTube use"><label>Community Guidelines</label><select id="community-'+x.id+'"><option value="reviewed_clear">Reviewed — no violation identified</option></select><label>Advertiser suitability</label><select id="ads-'+x.id+'"><option value="suitable">Suitable</option><option value="limited_ads_expected">Limited ads may apply</option><option value="not_suitable">Not advertiser-suitable</option></select><label>Realistic altered or synthetic content disclosure</label><select id="ai-disclosure-'+x.id+'"><option value="required">Disclosure required</option><option value="not_required">Disclosure not required</option></select><label>Made for Kids</label><select id="kids-'+x.id+'"><option value="">Choose after review</option><option value="false">No</option><option value="true">Yes</option></select><label>Decision note</label><input id="review-note-'+x.id+'" placeholder="Approval note or required corrections"><button data-review-id="'+x.id+'" data-approved="true">Approve for publishing · upload privately</button><button data-review-id="'+x.id+'" data-approved="false">Reject / send back</button></div>').join('')||'<div class="empty">No finished videos waiting for review.</div>';el('creatorReviews').innerHTML+=reviews.filter(x=>x.status!=='pending').map(x=>'<div class="event"><strong>'+safe(x.title)+' · '+safe(x.status)+'</strong><small>'+safe(x.decision_at)+' · '+safe(x.decision_note)+'</small><div>Upload status: '+safe(x.publish_status||'not_queued')+(x.publish_error?' · '+safe(x.publish_error):'')+'</div>'+(x.youtube_watch_url?'<a href="'+safe(x.youtube_watch_url)+'" target="_blank" rel="noopener">Open private YouTube video</a>':'')+(x.publish_status==='awaiting_setup'?'<button type="button" data-retry-review-id="'+x.id+'">Retry private upload</button>':'')+'</div>').join('');
el('reworkRequests').innerHTML=(d.rework_requests||[]).map(x=>'<div class="event"><strong>'+safe(x.title)+' · '+safe(x.status)+'</strong><small>Request #'+x.id+' · '+safe(x.created_at)+'</small><div><strong>Your feedback:</strong> '+safe(x.feedback)+'</div>'+(x.error?'<div class="muted">Worker error: '+safe(x.error)+'</div>':'')+(x.result_review_id?'<div class="muted">New review item: #'+x.result_review_id+'</div>':'')+'</div>').join('')||'<div class="empty">No rework requests yet.</div>';
const b=d.latest_budget; if(b){el('metrics').innerHTML+='<div class="card" style="grid-column:1/-1"><div class="muted">Latest manually verified Google Flow balance</div><div class="metric">'+b.credits_granted+' credits</div><div class="muted">'+b.month+' · expires '+(b.credits_expire_on||'not recorded')+' · reserve '+b.reserve_percent+'%</div></div>'}
el('schedule').innerHTML=d.content_schedule.length?d.content_schedule.map(item=>'<div class="event"><strong>'+safe(item.publish_date||'Date not set')+' · '+safe(item.content_type)+' · '+safe(item.title)+'</strong><small>'+safe(item.episode_key)+' · '+safe(item.status)+' · footage '+safe(item.source_footage_group)+'</small></div>').join(''):'<div class="empty">No releases planned yet.</div>';
el('assetEpisode').innerHTML=d.episodes.length?d.episodes.map(ep=>'<option value="'+ep.id+'">'+safe(ep.episode_key)+' · '+safe(ep.title)+'</option>').join(''):'<option value="">Create an episode first</option>';
el('approvalList').innerHTML=d.approvals.length?d.approvals.map(a=>'<div class="event"><strong>'+safe(a.action_type)+' · '+safe(a.target_key)+' · '+safe(a.status)+'</strong>'+(a.status==='pending'?'<button type="button" data-approval="approve" data-kind="'+safe(a.action_type)+'" data-target="'+safe(a.target_key)+'">Approve</button> <button type="button" data-approval="reject" data-kind="'+safe(a.action_type)+'" data-target="'+safe(a.target_key)+'">Reject</button>':'')+'</div>').join(''):'<div class="empty">No approval requests yet.</div>';
const y=d.youtube; const last=y.last_sync; const report=y.latest_report;
if(last){const rows=(report?.video_reports||[]).slice(0,5).map(v=>{const signals=(v.diagnosis?.diagnostics||[]).map(x=>x.signal).join('; ')||v.diagnosis?.status||'No diagnosis';return '<div class="event"><strong>'+safe(v.video?.title||v.video?.video_id)+'</strong><small>'+safe(signals)+' · '+safe(v.analytics?.views??v.public_statistics?.view_count??'views unavailable')+' views</small></div>'}).join('');const themeCounts={};Object.values(report?.comment_reports||{}).forEach(x=>Object.entries(x.theme_counts||{}).forEach(([k,v])=>themeCounts[k]=(themeCounts[k]||0)+v));const themes=Object.entries(themeCounts).sort((a,b)=>b[1]-a[1]).slice(0,4).map(([k,v])=>safe(k.replaceAll('_',' '))+': '+v).join(' · ');const actions=report?.action_plan?.actions||[];const actionHtml=actions.map(a=>'<div class="event"><strong>'+safe(a.title)+' · '+safe(a.confidence)+'</strong><small>'+safe(a.area)+' · '+safe(a.source)+'</small><div>'+safe(a.evidence)+'</div><div class="muted">Next experiment: '+safe(a.experiment)+'</div></div>').join('');el('youtubeSummary').innerHTML='<strong>'+y.videos_stored+' videos · '+y.comments_stored+' comments stored</strong><div class="muted">Last sync: '+safe(last.completed_at)+' · '+safe(last.channel_title)+'</div>'+(rows||'<div class="muted">No video analytics reports available yet.</div>')+(themes?'<div class="muted">Comment themes (heuristic): '+themes+'</div>':'')+(actionHtml?'<h3>Recommended experiments · evidence ranked</h3>'+actionHtml:'')+(report?.warnings?.length?'<div class="muted">Warnings: '+report.warnings.length+' · see latest-sync.json</div>':'')}else{el('youtubeSummary').textContent='No channel sync yet. Run the read-only YouTube sync to populate this section.'}
el('events').innerHTML=d.recent_events.length?d.recent_events.map(e=>'<div class="event"><strong>'+safe(e.event_type)+' · '+safe(e.entity_key)+'</strong><small>'+safe(e.created_at)+'</small></div>').join(''):'<div class="empty">No activity yet. Create your first release plan to get started.</div>';
}
function showEmailSetupModal(){el('emailSetupModal').classList.add('open')}function hideEmailSetupModal(){el('emailSetupModal').classList.remove('open')}el('dismissEmailSetup').addEventListener('click',hideEmailSetupModal);el('emailSetupHelp').addEventListener('click',()=>window.open('https://support.google.com/accounts/answer/185833','_blank','noopener'));async function refreshNotifications(){try{const r=await fetch('/api/notifications');const d=await r.json();if(!r.ok)throw new Error(d.error||'Could not load email queue');const latest=d.notifications?.[0];el('notificationStatus').textContent=d.pending+' pending · '+(latest?('latest: '+latest.event.replaceAll('_',' ')+' ('+latest.status+')'):'no alerts yet');if(latest?.last_error && d.pending>0)showEmailSetupModal();}catch(err){el('notificationStatus').textContent=err.message}}
el('retryNotifications').addEventListener('click',async()=>{const b=el('retryNotifications');b.disabled=true;try{const r=await fetch('/api/retry-notifications',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});const d=await r.json();if(!r.ok)throw new Error(d.error||'Could not retry notifications');el('notificationStatus').textContent=d.sent+' sent · '+d.pending+' still pending'+(d.setup_required?' · setup needed':'');await refreshNotifications();}catch(err){el('notificationStatus').textContent=err.message;}finally{b.disabled=false;}});
refreshNotifications();
el('refreshFlowCredits').addEventListener('click',async()=>{const box=el('flowCreditStatus');const btn=el('refreshFlowCredits');btn.disabled=true;box.textContent='Checking authenticated Google Flow profile…';try{const r=await fetch('/api/flow-credit-status');const d=await r.json();if(!r.ok)throw new Error(d.error||'Credit check failed');box.textContent=d.status==='available'?'Live balance: '+d.available_credits+' credits · checked '+d.checked_at+' · '+d.message:'Balance unavailable · '+d.message;}catch(err){box.textContent=err.message;}finally{btn.disabled=false;}});\nrefreshFlowCredits.click();
function safe(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function submitForm(form,url,notice,transform){const btn=form.querySelector('button');btn.disabled=true;el(notice).textContent='Saving…';try{const data=transform(new FormData(form));const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await r.json();if(!r.ok)throw new Error(result.error||'Request failed');el(notice).textContent='Saved successfully.';form.reset();await refresh()}catch(e){el(notice).textContent=e.message}finally{btn.disabled=false}}
el('releaseForm').addEventListener('submit',e=>{e.preventDefault();submitForm(e.target,'/api/releases','releaseNotice',f=>({episode_key:f.get('episode_key'),title:f.get('title'),week_start:f.get('week_start'),short_titles:f.get('short_titles').split(/\r?\n/).map(x=>x.trim()).filter(Boolean),compilation_title:f.get('compilation_title')||null,shot_estimates:f.get('shot_estimates').split(/\r?\n/).map(x=>x.trim()).filter(Boolean).map(line=>{const p=line.split('|').map(x=>x.trim());return [p[0],p[1],Number(p[2])]} )}))});
el('assetForm').addEventListener('submit',e=>{e.preventDefault();submitForm(e.target,'/api/assets','assetNotice',f=>({episode_id:Number(f.get('episode_id')),asset_key:f.get('asset_key'),source_path:f.get('source_path'),rights_status:f.get('rights_status'),source_notes:f.get('source_notes')}))});
el('approvalForm').addEventListener('submit',e=>{e.preventDefault();submitForm(e.target,'/api/approvals','approvalNotice',f=>({action_type:f.get('action_type'),target_key:f.get('target_key'),note:f.get('note')}))});
el('approvalList').addEventListener('click',async e=>{const button=e.target.closest('button[data-approval]');if(!button)return;button.disabled=true;try{const r=await fetch('/api/approval-decision',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action_type:button.dataset.kind,target_key:button.dataset.target,approved:button.dataset.approval==='approve'})});const d=await r.json();if(!r.ok)throw new Error(d.error||'Approval update failed');await refresh()}catch(err){alert(err.message)}finally{button.disabled=false}});
el('creatorReviews').addEventListener('click',async e=>{const retry=e.target.closest('button[data-retry-review-id]');if(!retry)return;retry.disabled=true;try{const r=await fetch('/api/retry-upload',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({review_id:Number(retry.dataset.retryReviewId)})});const d=await r.json();if(!r.ok)throw Error(d.error||'Retry could not be queued');await refresh()}catch(err){alert(err.message);retry.disabled=false}});
el('creatorReviews').addEventListener('click',async e=>{const b=e.target.closest('button[data-review-id]');if(!b)return;b.disabled=true;try{const id=Number(b.dataset.reviewId),approved=b.dataset.approved==='true';const payload={review_id:id,approved,note:el('review-note-'+id)?.value||''};if(approved){const evidence=el('rights-evidence-'+id)?.value.trim()||'';const checks={rights_review:'verified',community_guidelines:el('community-'+id).value,advertiser_suitability:el('ads-'+id).value,ai_disclosure:el('ai-disclosure-'+id).value,made_for_kids:el('kids-'+id).value==='true'};if(!el('rights-'+id).value||evidence.length<12||!el('kids-'+id).value){throw Error('Complete rights evidence and Made for Kids classification before approval.')}payload.rights_status=el('rights-'+id).value;payload.rights_evidence_note=evidence;payload.policy_review={status:'approved',checks,rights_evidence_note:evidence,reviewed_at:new Date().toISOString()};}const r=await fetch('/api/review-decision',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const d=await r.json();if(!r.ok)throw Error(d.error||'Decision failed');await refresh()}catch(err){alert(err.message);b.disabled=false}});el('reviewForm').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.target);let checks={};try{checks=f.get('ai_checks')?JSON.parse(f.get('ai_checks')):{}}catch{el('reviewNotice').textContent='AI checks must be valid JSON.';return}const r=await fetch('/api/reviews',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({content_key:f.get('content_key'),title:f.get('title'),video_path:f.get('video_path'),thumbnail_path:f.get('thumbnail_path'),description:f.get('description'),rights_status:f.get('rights_status'),ai_checks:checks})});const d=await r.json();if(!r.ok){el('reviewNotice').textContent=d.error||'Could not submit review';return}e.target.reset();el('reviewNotice').textContent='Added to review queue.';await refresh()});el('publishingForm').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.target);const payload={title:f.get('title'),synopsis:f.get('synopsis'),series_name:f.get('series_name'),content_format:f.get('content_format'),keywords:f.get('keywords').split(',').map(x=>x.trim()).filter(Boolean),character_names:f.get('character_names').split(',').map(x=>x.trim()).filter(Boolean),episode_number:f.get('episode_number')?Number(f.get('episode_number')):null};const n=el('publishingNotice');n.textContent='Creating draft…';try{const r=await fetch('/api/publishing-pack',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const d=await r.json();if(!r.ok)throw new Error(d.error||'Could not create draft');const p=d.pack;el('publishingResult').innerHTML='<div class="event"><strong>Title</strong><div>'+safe(p.title)+'</div></div><div class="event"><strong>Description</strong><div>'+safe(p.description).replace(/\n/g,'<br>')+'</div></div><div class="event"><strong>Tags</strong><div>'+safe(p.tags.join(', '))+'</div></div><div class="event"><strong>Thumbnail brief</strong><div>'+safe(p.thumbnail_brief)+'</div></div><div class="event"><strong>Pinned comment draft</strong><div>'+safe(p.pinned_comment_draft)+'</div></div><small>'+p.notes.map(safe).join(' · ')+'</small>';n.textContent='Draft ready. Review before publishing.'}catch(err){n.textContent=err.message}});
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
            credit_status = read_live_credit_status(profile)
            try:
                threshold = max(0, int(os.getenv("KADHOVIYAM_FLOW_LOW_CREDITS_THRESHOLD", "12")))
            except ValueError:
                threshold = 12
            from modules.production_manager.notification_outbox import notify_low_flow_credits
            notify_low_flow_credits(credit_status, threshold=threshold, database=self.store.database)
            self._send(200, credit_status.to_dict())
        elif path == "/api/notifications":
            from modules.production_manager.notification_outbox import NotificationOutbox
            outbox = NotificationOutbox(self.store.database)
            self._send(200, {"pending": outbox.pending_count(), "notifications": outbox.list_notifications()})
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
        if path not in {"/api/releases", "/api/budget", "/api/assets", "/api/approvals", "/api/approval-decision", "/api/publishing-pack", "/api/reviews", "/api/review-decision", "/api/rework-requests", "/api/retry-upload", "/api/retry-notifications"}:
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
                review_store = CreatorStudioStore(self.store.database)
                video_path = str(data.get("video_path", ""))
                thumbnail_path = str(data.get("thumbnail_path", ""))
                title = str(data.get("title", ""))
                review_id = review_store.submit(
                    content_key=str(data.get("content_key", "")), title=title,
                    video_path=video_path, thumbnail_path=thumbnail_path,
                    description=str(data.get("description", "")), rights_status=str(data.get("rights_status", "unverified")),
                    ai_checks=data.get("ai_checks", {}),
                )
                email_status = "not_configured"
                try:
                    from modules.production_manager.gmail_notifications import send_review_preview_notification
                    send_review_preview_notification(
                        review_id=review_id, title=title, video_path=video_path,
                        thumbnail_path=thumbnail_path,
                    )
                    email_status = "sent"
                except Exception as email_error:
                    email_status = f"pending_setup: {email_error}"
                    print(f"[Kadhoviyam email] Review {review_id} queued; preview email not sent: {email_error}")
                self._send(201, {"review_id": review_id, "status": "pending", "email_status": email_status})
            elif path == "/api/review-decision":
                if not isinstance(data.get("approved"), bool):
                    raise ValueError("approved must be true or false.")
                review_store = CreatorStudioStore(self.store.database)
                note = str(data.get("note", "")).strip()
                if not data["approved"] and not note:
                    raise ValueError("Please describe what needs to be corrected before rejecting.")
                review_id = int(data.get("review_id", 0))
                review_id = int(data.get("review_id", 0))
                review_store.decide(
                    review_id, approved=data["approved"], note=note,
                    policy_review=data.get("policy_review"),
                    rights_status=data.get("rights_status"),
                    rights_evidence_note=str(data.get("rights_evidence_note", "")),
                )
                rework_id = None
                if not data["approved"]:
                    rework_id = review_store.request_rework(review_id, feedback=note)
                publish_status = None
                if data["approved"]:
                    def publish_in_background() -> None:
                        try:
                            from modules.production_manager.review_publisher import publish_approved_review
                            publish_approved_review(review_id, database=self.store.database)
                        except Exception as publish_error:
                            print(f"[Kadhoviyam upload] Review {review_id} failed: {publish_error}")
                    threading.Thread(target=publish_in_background, daemon=True).start()
                    publish_status = "queued"
                self._send(200, {
                    "status": "approved" if data["approved"] else "rejected",
                    "publish_status": publish_status,
                    "rework_request_id": rework_id,
                    "rework_status": "queued" if rework_id else None,
                })
            elif path == "/api/retry-upload":
                review_id = int(data.get("review_id", 0))
                review_store = CreatorStudioStore(self.store.database)
                review = review_store.get_review(review_id)
                if review["status"] != "approved":
                    raise ValueError("Only approved reviews can retry upload.")
                if review["publish_status"] not in {"awaiting_setup"}:
                    raise ValueError("Only reviews awaiting OAuth setup can be retried safely.")
                review_store.set_publish_status(review_id, status="queued", error="")
                def retry_upload_in_background() -> None:
                    try:
                        from modules.production_manager.review_publisher import publish_approved_review
                        publish_approved_review(review_id, database=self.store.database)
                    except Exception as publish_error:
                        print(f"[Kadhoviyam upload] Retry for review {review_id} failed: {publish_error}")
                threading.Thread(target=retry_upload_in_background, daemon=True).start()
                self._send(202, {"review_id": review_id, "publish_status": "queued"})
            elif path == "/api/retry-notifications":
                from modules.production_manager.notification_outbox import NotificationOutbox
                result = NotificationOutbox(self.store.database).flush()
                self._send(200, result)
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
