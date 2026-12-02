#!/usr/bin/env python3
"""
html_frame_inspector.py (V2) — Studio Interactif Frame-par-Frame Autonome (.html) :
  - Navigation clavier ← / → image par image
  - Superposition Grille des Tiers + Safe-Zones UI Instagram + Réticule Point Focal (⊕) dynamique
  - Affichage temps réel : Échelle de Plan, Règle de Composition, Optique/Bokeh, Palette locale, Synthèse Vision-Langage Qwen2.5-VL & Transcription cliquable.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def build_interactive_studio_html(
    analyses_clean: List[Dict[str, Any]],
    creators_dna: Dict[str, Dict[str, Any]],
    out_html: Path,
) -> Path:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    payload_json = json.dumps(
        {"videos": analyses_clean, "dna": creators_dna},
        ensure_ascii=False,
    ).replace("</script>", "<\\/script>")

    html_doc = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ReelForensics V2 Studio — Inspecteur Frame-par-Frame, Cinématographie & Vision IA</title>
<style>
  :root {{
    --bg: #090d18;
    --panel: #121a2d;
    --panel2: #19243e;
    --border: #2a3b5e;
    --text: #f8fafc;
    --muted: #94a3b8;
    --gold: #f59e0b;
    --cyan: #38bdf8;
    --green: #10b981;
    --purple: #a855f7;
    --red: #ef4444;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  body {{ background: var(--bg); color: var(--text); padding: 16px; line-height: 1.45; }}
  .topbar {{ display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 14px 18px; margin-bottom: 16px; }}
  .topbar h1 {{ font-size: 18px; font-weight: 700; }}
  .topbar .sub {{ font-size: 12.5px; color: var(--muted); }}
  select, button {{ background: var(--panel2); color: var(--text); border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; font-size: 13px; cursor: pointer; }}
  button:hover {{ border-color: var(--cyan); }}
  button.active {{ background: #1e3a5f; border-color: var(--cyan); color: var(--cyan); font-weight: 600; }}
  .layout {{ display: grid; grid-template-columns: 370px 1fr; gap: 16px; align-items: start; }}
  @media (max-width: 980px) {{ .layout {{ grid-template-columns: 1fr; }} }}
  .card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 14px; margin-bottom: 14px; }}
  .card h2 {{ font-size: 13px; text-transform: uppercase; letter-spacing: 0.5px; color: var(--cyan); margin-bottom: 10px; }}
  .viewer-wrap {{ position: relative; width: 100%; max-width: 330px; margin: 0 auto 12px auto; border-radius: 10px; overflow: hidden; border: 2px solid var(--border); background: #050811; aspect-ratio: 9/16; display: flex; align-items: center; justify-content: center; }}
  .viewer-wrap.hook-border {{ border-color: var(--gold); }}
  .viewer-wrap img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
  .grid-overlay {{ position: absolute; inset: 0; pointer-events: none; display: none; }}
  .grid-overlay.visible {{ display: block; }}
  .grid-line-v1 {{ position: absolute; top: 0; bottom: 0; left: 33.33%; width: 1px; background: rgba(255,255,255,0.3); }}
  .grid-line-v2 {{ position: absolute; top: 0; bottom: 0; left: 66.66%; width: 1px; background: rgba(255,255,255,0.3); }}
  .grid-line-h1 {{ position: absolute; left: 0; right: 0; top: 33.33%; height: 1px; background: rgba(255,255,255,0.3); }}
  .grid-line-h2 {{ position: absolute; left: 0; right: 0; top: 66.66%; height: 1px; background: rgba(255,255,255,0.3); }}
  .safe-bottom {{ position: absolute; left: 0; right: 0; bottom: 0; height: 22%; background: rgba(239,68,68,0.16); border-top: 1px dashed rgba(239,68,68,0.8); font-size: 10px; color: #fca5a5; padding: 4px 6px; }}
  .safe-right {{ position: absolute; right: 0; bottom: 22%; width: 15%; height: 34%; background: rgba(245,158,11,0.15); border-left: 1px dashed rgba(245,158,11,0.8); font-size: 9px; color: #fde68a; padding: 4px; writing-mode: vertical-rl; }}
  .focal-dot {{ position: absolute; width: 22px; height: 22px; margin-left: -11px; margin-top: -11px; border: 2px solid var(--gold); border-radius: 50%; pointer-events: none; box-shadow: 0 0 8px rgba(0,0,0,0.9); }}
  .focal-dot::after {{ content: ''; position: absolute; left: 8px; top: 8px; width: 2px; height: 2px; background: var(--gold); }}
  .hud-top {{ position: absolute; top: 8px; left: 8px; right: 8px; display: flex; justify-content: space-between; gap: 6px; pointer-events: none; }}
  .badge {{ background: rgba(9,13,24,0.86); border: 1px solid var(--border); padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }}
  .badge.hook {{ border-color: var(--gold); color: var(--gold); }}
  .sub-overlay {{ position: absolute; left: 10px; right: 10px; bottom: 12px; background: rgba(9,13,24,0.88); border: 1px solid var(--cyan); border-radius: 8px; padding: 6px 9px; font-size: 12px; text-align: center; color: #fff; font-weight: 600; }}
  .controls {{ display: flex; gap: 6px; justify-content: center; align-items: center; margin-bottom: 10px; flex-wrap: wrap; }}
  input[type="range"] {{ width: 100%; accent-color: var(--cyan); margin: 6px 0; }}
  .swatches {{ display: flex; gap: 8px; flex-wrap: wrap; margin-top: 6px; }}
  .swatch {{ display: flex; align-items: center; gap: 6px; background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; padding: 4px 8px; font-size: 12px; font-weight: 600; }}
  .swatch-box {{ width: 15px; height: 15px; border-radius: 4px; border: 1px solid rgba(255,255,255,0.55); }}
  .kv-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; margin-bottom: 12px; }}
  .kv {{ background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; padding: 9px 11px; }}
  .kv .k {{ font-size: 11px; color: var(--muted); text-transform: uppercase; }}
  .kv .v {{ font-size: 13px; font-weight: 600; margin-top: 3px; color: var(--text); }}
  .filmstrip {{ display: flex; gap: 8px; overflow-x: auto; padding-bottom: 8px; }}
  .thumb {{ flex: 0 0 76px; cursor: pointer; border-radius: 7px; overflow: hidden; border: 2px solid transparent; background: #000; position: relative; }}
  .thumb.active {{ border-color: var(--cyan); }}
  .thumb.is-hook {{ border-color: rgba(245,158,11,0.68); }}
  .thumb img {{ width: 76px; height: 132px; object-fit: cover; display: block; }}
  .thumb span {{ position: absolute; bottom: 0; left: 0; right: 0; background: rgba(0,0,0,0.78); font-size: 10px; text-align: center; padding: 2px 0; }}
  .shots-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px; }}
  .shot-pill {{ background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; padding: 9px 11px; cursor: pointer; font-size: 12.5px; }}
  .shot-pill:hover {{ border-color: var(--purple); }}
  .transcript-box {{ max-height: 200px; overflow-y: auto; background: var(--panel2); border-radius: 8px; padding: 10px; border: 1px solid var(--border); }}
  .seg {{ padding: 5px 8px; border-radius: 6px; cursor: pointer; margin-bottom: 4px; font-size: 13px; display: flex; gap: 8px; }}
  .seg:hover {{ background: rgba(56,189,248,0.14); }}
  .seg.active {{ background: rgba(56,189,248,0.24); border-left: 3px solid var(--cyan); }}
  .seg .ts {{ color: var(--gold); font-family: monospace; font-size: 12px; flex-shrink: 0; }}
</style>
</head>
<body>

<div class="topbar">
  <div>
    <h1>ReelForensics V2 Studio — Inspecteur Frame-par-Frame, Cinématographie & Vision IA</h1>
    <div class="sub">Flèches <b>←</b> / <b>→</b> image par image · Réticule doré <b>⊕</b> = Point Focal d'Attention · Cliquez sur un plan ou une phrase pour sauter au timecode</div>
  </div>
  <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
    <label for="vidSelect" style="font-size:12.5px; color:var(--muted);">Vidéo :</label>
    <select id="vidSelect"></select>
    <button id="btnGrid" class="active" onclick="toggleGrid()">Grille Tiers + Safe-Zones</button>
    <button id="btnPlay" onclick="togglePlay()">▶ Lecture Cadencée</button>
  </div>
</div>

<div class="layout">
  <div class="card">
    <h2>Visionneuse Frame-par-Frame</h2>
    <div class="viewer-wrap" id="viewerWrap">
      <img id="frameImg" src="" alt="Frame">
      <div class="focal-dot" id="focalDot"></div>
      <div class="hud-top">
        <span class="badge" id="hudTime">0.00s</span>
        <span class="badge" id="hudScale">Plan</span>
      </div>
      <div class="grid-overlay visible" id="gridOverlay">
        <div class="grid-line-v1"></div><div class="grid-line-v2"></div>
        <div class="grid-line-h1"></div><div class="grid-line-h2"></div>
        <div class="safe-right">Zone Icônes IG</div>
        <div class="safe-bottom">Zone Safe UI Instagram (Caption + Audio)</div>
      </div>
      <div class="sub-overlay" id="hudSub" style="display:none;"></div>
    </div>

    <input type="range" id="frameSlider" min="0" max="1" value="0" oninput="goFrame(parseInt(this.value))">
    <div class="controls">
      <button onclick="stepFrame(-5)">« -5</button>
      <button onclick="stepFrame(-1)">◀ Préc. (←)</button>
      <span id="frameCounter" style="font-size:12px; color:var(--muted); min-width:76px; text-align:center;">1 / 1</span>
      <button onclick="stepFrame(1)">Suiv. (→) ▶</button>
      <button onclick="stepFrame(5)">+5 »</button>
    </div>

    <div id="frameMetaBox" style="background:var(--panel2); border:1px solid var(--border); border-radius:8px; padding:8px 10px; font-size:12px; margin-bottom:8px;"></div>
    <div style="font-size:11px; color:var(--muted); text-transform:uppercase;">Couleurs locales de la frame :</div>
    <div class="swatches" id="frameSwatches"></div>
  </div>

  <div>
    <div class="card">
      <h2>Bande Pellicule Chronologique</h2>
      <div class="filmstrip" id="filmstrip"></div>
    </div>

    <div class="card">
      <h2>Diagnostic Vision-Langage (Qwen2.5-VL) : Hook, ADN, Univers, Fonts & Couleurs</h2>
      <div class="kv-grid" id="dnaGrid"></div>
      <div style="font-size:11.5px; color:var(--muted); text-transform:uppercase; margin-top:4px;">Palette Chromatique Dominante (HEX) :</div>
      <div class="swatches" id="globalSwatches"></div>
    </div>

    <div class="card">
      <h2>Décryptage Plan par Plan (8 Plans Clés Annotés — Cliquez pour inspecter)</h2>
      <div class="shots-grid" id="shotsGrid"></div>
    </div>

    <div class="card">
      <h2>Transcription Audio Horodatée & Recette Réplicable</h2>
      <div id="hookBanner" style="background:var(--panel2); border-left:3px solid var(--gold); padding:9px 12px; border-radius:6px; margin-bottom:10px; font-size:13px;"></div>
      <div class="transcript-box" id="transcriptBox"></div>
    </div>
  </div>
</div>

<script>
const STUDIO_DATA = {payload_json};
let currentVidIdx = 0;
let currentFrameIdx = 0;
let playTimer = null;

function init() {{
  const sel = document.getElementById('vidSelect');
  STUDIO_DATA.videos.forEach((v, idx) => {{
    const opt = document.createElement('option');
    opt.value = idx;
    opt.textContent = `@${{v.creator}} · #${{v.shortcode}} (${{v.like_count}} likes · ${{v.duration_s}}s)`;
    sel.appendChild(opt);
  }});
  sel.addEventListener('change', (e) => loadVideo(parseInt(e.target.value)));
  document.addEventListener('keydown', (e) => {{
    if (e.key === 'ArrowRight') stepFrame(1);
    if (e.key === 'ArrowLeft') stepFrame(-1);
  }});
  if (STUDIO_DATA.videos.length > 0) loadVideo(0);
}}

function toggleGrid() {{
  document.getElementById('gridOverlay').classList.toggle('visible');
  document.getElementById('btnGrid').classList.toggle('active');
}}

function togglePlay() {{
  const b = document.getElementById('btnPlay');
  if (playTimer) {{
    clearInterval(playTimer);
    playTimer = null;
    b.textContent = '▶ Lecture Cadencée';
    b.classList.remove('active');
  }} else {{
    b.textContent = '⏸ Pause';
    b.classList.add('active');
    playTimer = setInterval(() => {{
      const frames = STUDIO_DATA.videos[currentVidIdx].interactive_frames;
      goFrame((currentFrameIdx + 1) % frames.length);
    }}, 450);
  }}
}}

function loadVideo(vIdx) {{
  currentVidIdx = vIdx;
  currentFrameIdx = 0;
  const v = STUDIO_DATA.videos[vIdx];
  const dna = STUDIO_DATA.dna[v.creator] || {{}};
  const vlm = v.vlm_insights || {{}};
  const frames = v.interactive_frames || [];

  const slider = document.getElementById('frameSlider');
  slider.max = Math.max(0, frames.length - 1);
  slider.value = 0;

  const strip = document.getElementById('filmstrip');
  strip.innerHTML = '';
  frames.forEach((f, idx) => {{
    const d = document.createElement('div');
    d.className = 'thumb' + (f.time_s <= 3.0 ? ' is-hook' : '');
    d.id = 'thumb-' + idx;
    d.onclick = () => goFrame(idx);
    d.innerHTML = `<img src="${{f.data_uri}}" loading="lazy"><span>${{f.time_s.toFixed(1)}}s</span>`;
    strip.appendChild(d);
  }});

  const typo = v.visual_style.typography;
  const grad = v.visual_style.color_grading;
  const pac = v.pacing;
  const dnaItems = [
    ['ADN & Univers (Vision IA)', vlm.universe_and_adn || dna.universe_archetype || '—'],
    ['Hook Visuel (0-3s)', vlm.hook_visual_verdict || v.hook_analysis.visual_hook_0_3s || '—'],
    ['Style Graphique & Fonts', vlm.graphic_style_and_fonts || `${{typo.estimated_font_style}} (${{typo.effects}})`],
    ['Étalonnage & Harmonie', `${{grad.mood}} · ${{grad.temperature}} · ${{grad.color_harmony}}`],
    ['Rythme & Découpage', `${{pac.total_shots}} plans · ${{pac.cuts_per_min}} cuts/min (ASL ${{pac.avg_shot_length_s}}s)`],
    ['Recette Réplicable', vlm.replication_recipe || dna.replicable_blueprint || '—'],
  ];
  document.getElementById('dnaGrid').innerHTML = dnaItems.map(([k, val]) =>
    `<div class="kv"><div class="k">${{k}}</div><div class="v">${{val}}</div></div>`
  ).join('');

  document.getElementById('globalSwatches').innerHTML = (v.visual_style.palette || []).map(p =>
    `<div class="swatch"><span class="swatch-box" style="background:${{p.hex}}"></span>${{p.hex}} <span style="color:var(--muted);font-weight:400;">(${{p.share_pct}}%)</span></div>`
  ).join('');

  // 8 Key Shots VLM cards
  document.getElementById('shotsGrid').innerHTML = (v.key_shots || []).map(sh => {{
    const ocrStr = (sh.ocr_texts || []).map(o => `« ${{o.text}} »`).join(' / ');
    return `<div class="shot-pill" onclick="jumpTime(${{sh.timestamp_s}})">
      <div style="color:${{sh.is_hook_window ? 'var(--gold)' : 'var(--cyan)'}};font-weight:700;">Plan #${{sh.panel_rank}} [${{sh.start_s.toFixed(1)}}s-${{sh.end_s.toFixed(1)}}s] · ${{sh.shot_scale}}</div>
      <div style="color:var(--muted);font-size:11.5px;margin:2px 0;">${{sh.camera_motion}} · ${{sh.depth_of_field}}</div>
      <div style="margin-top:4px;">${{sh.vlm_visual_description || ''}}</div>
      ${{ocrStr ? `<div style="margin-top:4px;color:var(--gold);font-size:11.5px;">OCR : ${{ocrStr}}</div>` : ''}}
    </div>`;
  }}).join('');

  const hk = v.hook_analysis;
  document.getElementById('hookBanner').innerHTML =
    `<div><b style="color:var(--gold);">Archétype Hook :</b> ${{hk.hook_archetype}} | <b>Débit :</b> ${{v.script_and_caption.wpm}} mots/min</div>` +
    `<div style="margin-top:4px;color:var(--cyan);"><b>Premiers mots (0-3s) :</b> « ${{hk.verbal_hook_0_3s || '(Ouverture visuelle / musicale sans voix)'}} »</div>`;

  const segs = v.script_and_caption.segments || [];
  const tbox = document.getElementById('transcriptBox');
  if (!segs.length) {{
    tbox.innerHTML = `<div style="color:var(--muted);font-size:13px;">Aucune voix off détectée (Reel musical / visuel pur). Légende : ${{v.script_and_caption.caption_text || '—'}}</div>`;
  }} else {{
    tbox.innerHTML = segs.map((s, si) =>
      `<div class="seg" id="seg-${{si}}" onclick="jumpTime(${{s.start}})"><span class="ts">[${{s.start.toFixed(1)}}s-${{s.end.toFixed(1)}}s]</span><span>${{s.text}}</span></div>`
    ).join('');
  }}

  goFrame(0);
}}

function jumpTime(tSec) {{
  const frames = STUDIO_DATA.videos[currentVidIdx].interactive_frames || [];
  let best = 0, bestDiff = 9999;
  frames.forEach((f, idx) => {{
    const d = Math.abs(f.time_s - tSec);
    if (d < bestDiff) {{ bestDiff = d; best = idx; }}
  }});
  goFrame(best);
}}

function stepFrame(delta) {{
  const frames = STUDIO_DATA.videos[currentVidIdx].interactive_frames || [];
  if (!frames.length) return;
  goFrame(Math.max(0, Math.min(frames.length - 1, currentFrameIdx + delta)));
}}

function goFrame(fIdx) {{
  const v = STUDIO_DATA.videos[currentVidIdx];
  const frames = v.interactive_frames || [];
  if (!frames.length) return;
  currentFrameIdx = fIdx;
  const f = frames[fIdx];

  document.getElementById('frameSlider').value = fIdx;
  document.getElementById('frameImg').src = f.data_uri;
  document.getElementById('frameCounter').textContent = `${{fIdx + 1}} / ${{frames.length}}`;

  const fp = f.focal_point || [0.5, 0.5];
  const dot = document.getElementById('focalDot');
  dot.style.left = (fp[0] * 100).toFixed(1) + '%';
  dot.style.top = (fp[1] * 100).toFixed(1) + '%';

  const isHook = f.time_s <= 3.0;
  document.getElementById('viewerWrap').classList.toggle('hook-border', isHook);
  const hudTime = document.getElementById('hudTime');
  hudTime.className = 'badge' + (isHook ? ' hook' : '');
  hudTime.textContent = (isHook ? 'HOOK · ' : '') + f.time_s.toFixed(2) + 's';
  document.getElementById('hudScale').textContent = f.shot_scale;

  document.getElementById('frameMetaBox').innerHTML =
    `<div><b>Composition :</b> ${{f.composition || '—'}}</div>` +
    `<div><b>Optique / Bokeh :</b> ${{f.dof || '—'}} · <b>Point Focal :</b> (${{Math.round(fp[0]*100)}}%, ${{Math.round(fp[1]*100)}}%)</div>`;

  const subEl = document.getElementById('hudSub');
  if (f.subtitle) {{
    subEl.style.display = 'block';
    subEl.textContent = f.subtitle;
  }} else {{
    subEl.style.display = 'none';
  }}

  document.getElementById('frameSwatches').innerHTML = (f.palette_hex || []).map(hx =>
    `<div class="swatch"><span class="swatch-box" style="background:${{hx}}"></span>${{hx}}</div>`
  ).join('');

  document.querySelectorAll('.thumb').forEach((el, idx) => el.classList.toggle('active', idx === fIdx));
  const activeThumb = document.getElementById('thumb-' + fIdx);
  if (activeThumb) activeThumb.scrollIntoView({{ behavior: 'smooth', inline: 'center', block: 'nearest' }});

  const segs = v.script_and_caption.segments || [];
  segs.forEach((s, si) => {{
    const el = document.getElementById('seg-' + si);
    if (el) el.classList.toggle('active', f.time_s >= s.start - 0.2 && f.time_s <= s.end + 0.25);
  }});
}}

init();
</script>
</body>
</html>
"""
    out_html.write_text(html_doc, encoding="utf-8")
    return out_html
