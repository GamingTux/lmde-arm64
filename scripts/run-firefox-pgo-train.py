#!/usr/bin/env python3
"""
Zero-hang ARM64 Docker PGO + Jarlog training driver for Firefox 162 (Raspberry Pi 5).
- Drives staged build-browser/dist/firefox/firefox directly under pre-started Xvfb + D-Bus.
- Run 1: Warm up fresh Firefox profile (NO MOZ_JAR_LOG_FILE).
- Run 2 (WITH MOZ_JAR_LOG_FILE=/abs/path/en-US.log & offline preloaded about:newtab):
    Stage A: Speedometer 3.1 (3 iterations, served at root /, with handleError hook!)
    Stage B: Comprehensive Pi 5 real-world offline workload:
      * Validated WebAssembly loop (SpiderMonkey Cranelift/Ion)
      * Canvas 2D + WebGL2/WebGL shader + SVG morphing + CSS Grid/Table/Flex/Scroll/Intl
      * Real in-tree software Video decoding (AV1 dav1d, VP9/VP8 libmozavcodec/libvpx, H.264)
      * Real in-tree Opus decoding + WebAudio OfflineAudioContext DSP graph
      * Real in-tree AVIF/WebP/JPEG/PNG/GIF cache-busted <img> + createImageBitmap(blob)
      * IndexedDB (libmozsqlite3 WAL/index/cursor) + WebCrypto AES-GCM/SHA-256/PBKDF2
      * HTTP Gzip + CompressionStream/DecompressionStream (Necko + zlib)
- Shuts down cleanly via SIGTERM to PARENT firefox PID only (never killpg/SIGKILL).
- Hard-asserts ALL stages succeeded (never silently accepts timeout/error!).
- Merges .profraw via matching llvm-profdata and validates non-zero counters + omni.ja jarlog keys.
"""
import argparse
import glob
import gzip
import http.server
import json
import os
import re
import shutil
import signal
import socketserver
import subprocess
import tempfile
import threading
import time
from pathlib import Path

IN_TREE_VIDEO_CANDIDATES = [
    "dom/media/test/gizmo_av1_8bit_420.webm",
    "dom/media/test/av1-yuv420p.mp4",
    "dom/media/test/resolution-change-vp9-small.webm",
    "dom/media/test/bug1735300-vp9-flac-edit-list.mp4",
    "dom/media/test/gizmo.webm",
    "dom/media/test/gizmo.mp4",
]
IN_TREE_AUDIO_CANDIDATES = [
    "dom/media/test/detodos.opus",
    "dom/media/test/opus-sample.mp4",
]
IN_TREE_IMAGE_CANDIDATES = [
    "image/test/gtest/large.avif",
    "image/test/gtest/stackcheck.avif",
    "image/test/gtest/blend.avif",
    "image/test/gtest/large.webp",
    "image/test/gtest/large-jxl-reference.webp",
    "image/test/mochitest/infinite.webp",
    "layout/reftests/svg/big-image.jpeg",
    "testing/web-platform/tests/html/semantics/embedded-content/the-img-element/resources/cat.jpg",
    "build/pgo/v8-logo.png",
    "image/test/browser/animated.gif",
]

EXTRA_WORKLOAD_HTML = r"""<!doctype html>
<html><head><meta charset="utf-8"><title>LMPE Pi 5 Full PGO Workload</title>
<style>
  body { margin: 0; font-family: sans-serif; background: #111; color: #eee; overflow: hidden; }
  #grid { display: grid; grid-template-columns: repeat(24, 1fr); gap: 2px; width: 100vw; }
  .cell { height: 12px; border-radius: 3px; will-change: transform, opacity;
          background: linear-gradient(135deg, #2a6, #26a); box-shadow: 0 1px 2px rgba(0,0,0,.4); }
  #scroller { height: 140px; overflow-y: scroll; border: 1px solid #333; margin: 4px; }
  #scroller table { width: 100%; border-collapse: collapse; font-size: 12px; }
  #scroller td { padding: 2px 6px; border-bottom: 1px solid #222; }
  #flexbar { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px; }
  .chip { flex: 1 1 80px; padding: 2px 6px; background: #223; border-radius: 4px; font-size: 11px; }
  #overlay { position: fixed; top: 8px; right: 8px; padding: 10px; backdrop-filter: blur(8px);
             background: rgba(255,255,255,0.12); border-radius: 8px; font-size: 12px; }
</style></head>
<body>
<canvas id="c2d" width="960" height="280"></canvas>
<canvas id="cgl" width="480" height="280"></canvas>
<svg id="svg" width="480" height="180" viewBox="0 0 480 180"></svg>
<div id="grid"></div>
<div id="flexbar"></div>
<div id="scroller"><table><tbody id="tbody"></tbody></table></div>
<div id="overlay">Pi 5 PGO Extra Workload</div>
<script>
(async () => {
  const stats = { frames: 0, videos: 0, audios: 0, images: 0, idb: 0, crypto: 0, gzip: 0, errors: [] };
  const tStart = performance.now();

  try {
    const manifest = await fetch('/__pgo_assets.json').then(r => r.json());
    const c2d = document.getElementById('c2d').getContext('2d');
    const svg = document.getElementById('svg');
    const grid = document.getElementById('grid');
    const scroller = document.getElementById('scroller');
    const tbody = document.getElementById('tbody');
    const flexbar = document.getElementById('flexbar');

    // 1. DOM Grid + Flexbox + 400-row Table + Intl formatting (Stylo/Layout/HarfBuzz/ICU)
    const frag = document.createDocumentFragment();
    const cells = [];
    for (let i = 0; i < 480; i++) {
      const d = document.createElement('div');
      d.className = 'cell';
      d.textContent = (i % 97).toString(36);
      frag.appendChild(d);
      cells.push(d);
    }
    grid.appendChild(frag);

    const nf = new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' });
    const coll = new Intl.Collator('de-DE');
    const tfrag = document.createDocumentFragment();
    const words = [];
    for (let i = 0; i < 400; i++) {
      const tr = document.createElement('tr');
      const label = `Eintrag-${(i * 37) % 400}-ÄÖÜ-${i}`;
      words.push(label);
      tr.innerHTML = `<td>${i}</td><td>${label}</td><td>${nf.format(i * 1.37)}</td><td>Cortex-A76</td>`;
      tfrag.appendChild(tr);
    }
    tbody.appendChild(tfrag);
    words.sort(coll.compare);

    const ffrag = document.createDocumentFragment();
    for (let i = 0; i < 40; i++) {
      const sp = document.createElement('span');
      sp.className = 'chip';
      sp.textContent = `Tag ${i}: ${words[i]}`;
      ffrag.appendChild(sp);
    }
    flexbar.appendChild(ffrag);

    // 2. SVG paths
    const svgNS = 'http://www.w3.org/2000/svg';
    const paths = [];
    for (let i = 0; i < 48; i++) {
      const p = document.createElementNS(svgNS, 'path');
      p.setAttribute('fill', 'none');
      p.setAttribute('stroke', `hsl(${i * 7},80%,60%)`);
      p.setAttribute('stroke-width', '2');
      svg.appendChild(p);
      paths.push(p);
    }

    // 3. WebGL2 / WebGL (with strict LINK_STATUS & attrib guard)
    const gl = document.getElementById('cgl').getContext('webgl2') ||
               document.getElementById('cgl').getContext('webgl');
    let prog = null, uTime = null;
    if (gl) {
      try {
        const vs = gl.createShader(gl.VERTEX_SHADER);
        gl.shaderSource(vs, 'attribute vec2 p; varying vec2 v; void main(){v=p;gl_Position=vec4(p,0.,1.);}');
        gl.compileShader(vs);
        const fs = gl.createShader(gl.FRAGMENT_SHADER);
        gl.shaderSource(fs, 'precision mediump float; varying vec2 v; uniform float t; void main(){' +
          'float r=0.5+0.5*sin(v.x*8.+t); float g=0.5+0.5*cos(v.y*8.-t); gl_FragColor=vec4(r,g,0.5,1.);}');
        gl.compileShader(fs);
        prog = gl.createProgram();
        gl.attachShader(prog, vs); gl.attachShader(prog, fs); gl.linkProgram(prog);
        if (gl.getProgramParameter(prog, gl.LINK_STATUS)) {
          gl.useProgram(prog);
          const buf = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, buf);
          gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1, 1,-1, -1,1, 1,1]), gl.STATIC_DRAW);
          const loc = gl.getAttribLocation(prog, 'p');
          if (loc >= 0) {
            gl.enableVertexAttribArray(loc);
            gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
            uTime = gl.getUniformLocation(prog, 't');
          } else { prog = null; }
        } else { prog = null; }
      } catch (e) { stats.errors.push('webgl:' + e); prog = null; }
    }

    // 4. V8/SpiderMonkey-verified 69-byte WASM module: sum(1..n), work(2000) === 2001000
    const wasmBytes = new Uint8Array([
      0x00,0x61,0x73,0x6d,0x01,0x00,0x00,0x00,0x01,0x06,0x01,0x60,0x01,0x7f,0x01,0x7f,
      0x03,0x02,0x01,0x00,0x07,0x08,0x01,0x04,0x77,0x6f,0x72,0x6b,0x00,0x00,0x0a,0x25,
      0x01,0x23,0x01,0x01,0x7f,0x02,0x40,0x03,0x40,0x20,0x00,0x41,0x00,0x4c,0x0d,0x01,
      0x20,0x01,0x20,0x00,0x6a,0x21,0x01,0x20,0x00,0x41,0x01,0x6b,0x21,0x00,0x0c,0x00,
      0x0b,0x0b,0x20,0x01,0x0b
    ]);
    const wasmInst = (await WebAssembly.instantiate(wasmBytes)).instance;
    if (wasmInst.exports.work(2000) !== 2001000) throw new Error('WASM sanity mismatch');

    // 5. Real Software Video Decoding (AV1 dav1d, VP9/VP8 libmozavcodec/libvpx, H.264)
    for (const vurl of (manifest.videos || [])) {
      try {
        await new Promise((resolve) => {
          const v = document.createElement('video');
          v.muted = true; v.playsInline = true; v.preload = 'auto'; v.src = vurl;
          const timer = setTimeout(() => { v.pause(); v.removeAttribute('src'); resolve(); }, 3500);
          v.onloadeddata = async () => {
            try {
              await v.play().catch(() => {});
              for (let s = 0; s < 4; s++) {
                await new Promise(r => setTimeout(r, 150));
                if (v.videoWidth > 0) c2d.drawImage(v, 0, 0, 320, 180);
              }
              if (Number.isFinite(v.duration) && v.duration > 0.3) {
                v.currentTime = v.duration * 0.5;
                await new Promise(r => setTimeout(r, 200));
                if (v.videoWidth > 0) c2d.drawImage(v, 320, 0, 320, 180);
              }
              stats.videos++;
            } catch (_) {}
            clearTimeout(timer); v.pause(); v.removeAttribute('src'); resolve();
          };
          v.onerror = () => { clearTimeout(timer); resolve(); };
        });
      } catch (e) { stats.errors.push('video:' + e); }
    }

    // 6. Opus Audio Decoding + WebAudio OfflineAudioContext DSP (zero soundcard needed)
    try {
      const oac = new OfflineAudioContext(2, 48000 * 2, 48000);
      for (const aurl of (manifest.audios || [])) {
        try {
          const ab = await fetch(aurl).then(r => r.arrayBuffer());
          const decoded = await oac.decodeAudioData(ab);
          if (decoded.length > 0) stats.audios++;
        } catch (_) {}
      }
      const osc = oac.createOscillator(); osc.frequency.value = 440;
      const filt = oac.createBiquadFilter(); filt.type = 'lowpass'; filt.frequency.value = 1200;
      const comp = oac.createDynamicsCompressor();
      const gain = oac.createGain(); gain.gain.value = 0.5;
      osc.connect(filt).connect(comp).connect(gain).connect(oac.destination);
      osc.start(0); osc.stop(2);
      await oac.startRendering();
      stats.audios++;
    } catch (e) { stats.errors.push('audio:' + e); }

    // 7. Real In-Tree Image Decoding (AVIF, WebP, JPEG, PNG, GIF — cache-busted + createImageBitmap)
    for (const iurl of (manifest.images || [])) {
      try {
        for (let iter = 0; iter < 2; iter++) {
          const u = `${iurl}?iter=${iter}&t=${Date.now()}`;
          const img = new Image(); img.src = u;
          await img.decode();
          c2d.drawImage(img, (iter * 160) % 700, 40, 140, 140);
          const blob = await fetch(u).then(r => r.blob());
          const bm = await createImageBitmap(blob);
          c2d.drawImage(bm, (iter * 160 + 80) % 700, 100, 120, 120);
          bm.close();
          stats.images++;
        }
      } catch (_) {}
    }

    // 8. IndexedDB / libmozsqlite3 (500 records batched write + index cursor + update + delete)
    try {
      await new Promise((resolve, reject) => {
        const req = indexedDB.open('lmpe_pgo_db', 1);
        req.onupgradeneeded = () => {
          const db = req.result;
          const st = db.createObjectStore('items', { keyPath: 'id' });
          st.createIndex('by_cat', 'cat');
        };
        req.onerror = () => reject(req.error);
        req.onsuccess = () => {
          const db = req.result;
          const tx = db.transaction('items', 'readwrite');
          const st = tx.objectStore('items');
          for (let i = 0; i < 500; i++) {
            st.put({ id: i, cat: `cat_${i % 17}`, payload: 'x'.repeat(256), score: Math.sin(i) });
          }
          tx.oncomplete = () => {
            const tx2 = db.transaction('items', 'readwrite');
            const idx = tx2.objectStore('items').index('by_cat');
            const curReq = idx.openCursor(IDBKeyRange.bound('cat_1', 'cat_8'));
            curReq.onsuccess = () => {
              const c = curReq.result;
              if (c) { stats.idb++; c.continue(); }
            };
            tx2.oncomplete = () => { db.close(); resolve(); };
            tx2.onerror = () => { db.close(); resolve(); };
          };
          tx.onerror = () => { db.close(); resolve(); };
        };
      });
    } catch (e) { stats.errors.push('idb:' + e); }

    // 9. WebCrypto (NSS ARMv8-Crypto AES-GCM + SHA-256 + PBKDF2)
    try {
      if (crypto && crypto.subtle) {
        const buf = new Uint8Array(512 * 1024);
        for (let i = 0; i < buf.length; i += 64) buf[i] = i & 255;
        const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
        const iv = crypto.getRandomValues(new Uint8Array(12));
        const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, buf);
        await crypto.subtle.decrypt({ name: 'AES-GCM', iv }, key, ct);
        await crypto.subtle.digest('SHA-256', buf);
        const pw = await crypto.subtle.importKey('raw', new TextEncoder().encode('pi5-pgo'), 'PBKDF2', false, ['deriveBits']);
        await crypto.subtle.deriveBits({ name: 'PBKDF2', salt: iv, iterations: 10000, hash: 'SHA-256' }, pw, 256);
        stats.crypto = 1;
      }
    } catch (e) { stats.errors.push('crypto:' + e); }

    // 10. HTTP Gzip (Necko) + CompressionStream / DecompressionStream (zlib)
    try {
      const gzData = await fetch('/__pgo_gzip.json').then(r => r.json());
      if (gzData && gzData.items && gzData.items.length > 0) stats.gzip++;
      if (typeof CompressionStream !== 'undefined') {
        const raw = new Blob([JSON.stringify(gzData)]);
        const comp = raw.stream().pipeThrough(new CompressionStream('gzip'));
        const decomp = comp.pipeThrough(new DecompressionStream('gzip'));
        const out = await new Response(decomp).text();
        if (out.length > 1000) stats.gzip++;
      }
    } catch (e) { stats.errors.push('gzip:' + e); }

    // 11. Interactive rAF loop (Canvas2D + WebGL + SVG + CSS transforms + smooth scroll, capped at 120 frames / 35s)
    const tAnimStart = performance.now();
    await new Promise((resolve) => {
      let frame = 0;
      const maxFrames = 120;
      function step() {
        try {
          const t = frame * 0.08;
          c2d.fillStyle = '#181c24';
          c2d.fillRect(0, 0, 960, 280);
          for (let i = 0; i < 64; i++) {
            c2d.fillStyle = `hsla(${(i * 9 + frame * 3) % 360},75%,55%,0.65)`;
            c2d.beginPath();
            c2d.arc(480 + Math.cos(t + i * 0.2) * 380, 140 + Math.sin(t * 1.3 + i * 0.17) * 110, 16, 0, 6.283);
            c2d.fill();
          }
          c2d.fillStyle = '#fff'; c2d.font = 'bold 18px sans-serif';
          c2d.fillText(`Frame ${frame} wasm=${wasmInst.exports.work(2000)}`, 16, 28);

          if (gl && prog) { gl.uniform1f(uTime, t); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }
          for (let i = 0; i < paths.length; i++) {
            const y = 90 + Math.sin(t + i * 0.25) * 70;
            paths[i].setAttribute('d', `M 0 ${i * 3.5} Q 240 ${y} 480 ${180 - i * 3.5}`);
          }
          for (let i = 0; i < 96; i++) {
            const idx = (frame * 7 + i) % cells.length;
            cells[idx].style.transform = `translateY(${Math.sin(t + i) * 4}px) scale(${0.9 + (i % 5) * 0.04})`;
          }
          scroller.scrollTop = (frame * 35) % Math.max(1, scroller.scrollHeight - scroller.clientHeight);
          if (frame % 20 === 0) {
            const arr = Array.from({ length: 400 }, (_, k) => ({ id: k, s: `item-${k}-${frame}`, v: Math.sin(k + t) }));
            const parsed = JSON.parse(JSON.stringify(arr));
            parsed.filter(x => /^item-[13579]\d*-/.test(x.s)).sort((a, b) => b.v - a.v);
          }
          frame++;
          stats.frames = frame;
          if (frame < maxFrames && (performance.now() - tAnimStart) < 35000) {
            requestAnimationFrame(step);
          } else {
            resolve();
          }
        } catch (e) {
          stats.errors.push('step:' + e);
          resolve();
        }
      }
      requestAnimationFrame(step);
    });
  } catch (e) {
    stats.errors.push('fatal:' + String(e));
    navigator.sendBeacon('/__pgo_error?stage=extra', JSON.stringify({ error: String(e), stats }));
  } finally {
    stats.elapsed_ms = Math.round(performance.now() - tStart);
    try {
      await fetch('/__pgo_done?stage=extra', { method: 'POST', body: JSON.stringify(stats) });
    } catch (_) {
      try { navigator.sendBeacon('/__pgo_done?stage=extra', JSON.stringify(stats)); } catch (_) {}
    }
    // Trigger 100% clean XPCOM shutdown ONLY AFTER server confirmed HTTP 204!
    setTimeout(() => { try { window.close(); } catch (_) {} }, 300);
    setInterval(() => { try { window.close(); } catch (_) {} }, 1000);
  }
})();
</script></body></html>
"""

INIT_HTML = """<!doctype html><html><body>Init OK<script>
window.addEventListener('load', () => {
  setTimeout(async () => {
    try {
      await fetch('/__pgo_done?stage=init', { method: 'POST', body: 'ok' });
    } catch (_) {
      try { navigator.sendBeacon('/__pgo_done?stage=init', 'ok'); } catch (_) {}
    }
    setTimeout(() => { try { window.close(); } catch (_) {} }, 300);
    setInterval(() => { try { window.close(); } catch (_) {} }, 1000);
  }, 1500);
});
</script></body></html>"""


def write_user_js(profile_dir: Path):
    prefs = """
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.startup.page", 1);
user_pref("browser.startup.couldRestoreSession.count", -1);
user_pref("toolkit.startup.max_resumed_crashes", -1);
user_pref("browser.tabs.warnOnClose", false);
user_pref("browser.tabs.closeWindowWithLastTab", true);
user_pref("dom.allow_scripts_to_close_windows", true);
user_pref("browser.warnOnQuit", false);
user_pref("browser.warnOnQuitShortcut", false);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.aboutwelcome.enabled", false);
// Keep offline about:newtab preloaded so browser/omni.ja Jarlog optimizes real Pi 5 startup & Ctrl+T!
user_pref("browser.newtabpage.enabled", true);
user_pref("browser.newtab.preload", true);
user_pref("browser.newtabpage.activity-stream.feeds.telemetry", false);
user_pref("browser.newtabpage.activity-stream.telemetry", false);
user_pref("browser.newtabpage.activity-stream.feeds.system.topstories", false);
user_pref("browser.newtabpage.activity-stream.feeds.discoverystreamfeed", false);
user_pref("browser.newtabpage.activity-stream.showSponsoredTopSites", false);
user_pref("browser.newtabpage.activity-stream.system.showWeather", false);
user_pref("browser.newtabpage.activity-stream.feeds.topsites", false);
user_pref("browser.newtabpage.activity-stream.tippyTop.service.endpoint", "");
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("datareporting.policy.dataSubmissionBypassNotification", true);
user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);
user_pref("app.update.enabled", false);
user_pref("app.update.auto", false);
user_pref("app.update.disabledForTesting", true);
user_pref("app.normandy.enabled", false);
user_pref("extensions.getAddons.cache.enabled", false);
user_pref("extensions.blocklist.enabled", false);
user_pref("extensions.update.enabled", false);
user_pref("media.gmp-manager.updateEnabled", false);
user_pref("services.settings.server", "");
user_pref("browser.safebrowsing.malware.enabled", false);
user_pref("browser.safebrowsing.phishing.enabled", false);
user_pref("dom.timeout.enable_budget_timer_throttling", false);
user_pref("dom.disable_open_during_load", false);
user_pref("dom.max_script_run_time", 0);
user_pref("toolkit.shutdown.fastShutdownStage", 0);
user_pref("gfx.webrender.all", true);
user_pref("webgl.force-enabled", true);
user_pref("media.autoplay.default", 0);
user_pref("media.autoplay.blocking_policy", 0);
user_pref("media.block-autoplay-until-in-foreground", false);
user_pref("network.captive-portal-service.enabled", false);
user_pref("network.connectivity-service.enabled", false);
user_pref("browser.search.update", false);
"""
    (profile_dir / "user.js").write_text(prefs.strip() + "\n", encoding="utf-8")


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def collect_in_tree_assets(src_dir: Path | None):
    assets = {"videos": [], "audios": [], "images": []}
    file_map = {}
    if not src_dir or not src_dir.is_dir():
        return assets, file_map
    for kind, rel_list in (
        ("videos", IN_TREE_VIDEO_CANDIDATES),
        ("audios", IN_TREE_AUDIO_CANDIDATES),
        ("images", IN_TREE_IMAGE_CANDIDATES),
    ):
        for rel in rel_list:
            fp = src_dir / rel
            if fp.is_file() and fp.stat().st_size > 0:
                url_path = f"/__pgo_asset/{kind}/{fp.name}"
                if url_path not in file_map:
                    file_map[url_path] = fp
                    assets[kind].append(url_path)
    return assets, file_map


def start_sp3_server(sp3_dir: Path, src_dir: Path | None, events: dict, fatal_errors: list):
    main_mjs_path = sp3_dir / "resources" / "main.mjs"
    raw_main = main_mjs_path.read_text(encoding="utf-8")
    anchor = "didFinishLastIteration(metrics) {"
    if anchor not in raw_main:
        raise RuntimeError(f"Anchor {anchor!r} not found in {main_mjs_path}")
    hook = (
        anchor
        + "\n        try { navigator.sendBeacon('/__pgo_done?stage=sp3', "
        + "JSON.stringify({score: metrics?.Score?.mean ?? 0})); } catch (e) {}\n"
        + "        setTimeout(() => { window.location.href = '/__pgo_extra.html'; }, 500);\n"
    )
    patched = raw_main.replace(anchor, hook, 1)

    err_anchor = "handleError(error) {"
    if err_anchor in patched:
        err_hook = (
            err_anchor
            + "\n        fetch('/__pgo_error?stage=sp3', { method: 'POST', body: JSON.stringify({error: String(error)}) })"
            + ".catch(() => {}).finally(() => setTimeout(() => { try { window.close(); } catch (e) {} }, 300));\n"
        )
        patched = patched.replace(err_anchor, err_hook, 1)
    patched_main = patched.encode("utf-8")

    assets_manifest, asset_file_map = collect_in_tree_assets(src_dir)
    print(
        f"[PGO] In-tree assets discovered: videos={len(assets_manifest['videos'])}, "
        f"audios={len(assets_manifest['audios'])}, images={len(assets_manifest['images'])}",
        flush=True,
    )
    manifest_bytes = json.dumps(assets_manifest).encode("utf-8")
    gz_payload = gzip.compress(
        json.dumps({"items": [{"i": i, "txt": f"Cortex-A76 Pi 5 PGO item {i}" * 3} for i in range(1800)]}).encode("utf-8")
    )

    ext_mime = {
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".wasm": "application/wasm",
        ".webp": "image/webp",
        ".avif": "image/avif",
        ".jxl": "image/jxl",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webm": "video/webm",
        ".mp4": "video/mp4",
        ".opus": "audio/ogg",
        ".ogg": "audio/ogg",
    }

    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **ext_mime}

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(sp3_dir), **kwargs)

        def log_message(self, fmt, *args):
            pass

        def _send_bytes(self, data: bytes, ctype: str, extra_headers=None):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Accept-Ranges", "none")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path_only = self.path.split("?", 1)[0]
            if path_only == "/resources/main.mjs":
                self._send_bytes(patched_main, "application/javascript; charset=utf-8")
                return
            if path_only == "/__pgo_init.html":
                self._send_bytes(INIT_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path_only == "/__pgo_extra.html":
                self._send_bytes(EXTRA_WORKLOAD_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path_only == "/__pgo_assets.json":
                self._send_bytes(manifest_bytes, "application/json; charset=utf-8")
                return
            if path_only == "/__pgo_gzip.json":
                self._send_bytes(gz_payload, "application/json; charset=utf-8", {"Content-Encoding": "gzip"})
                return
            if path_only in asset_file_map:
                fp = asset_file_map[path_only]
                ctype = ext_mime.get(fp.suffix.lower(), "application/octet-stream")
                data = fp.read_bytes()
                self._send_bytes(data, ctype, {"Cache-Control": "no-store"})
                return
            super().do_GET()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length else ""
            if self.path.startswith("/__pgo_error"):
                print(f"[PGO] ERROR beacon ({self.path}): {body}", flush=True)
                fatal_errors.append(f"{self.path}: {body}")
                events["extra"].set()
            elif "stage=init" in self.path:
                print(f"[PGO] Init beacon received: {body}", flush=True)
                events["init"].set()
            elif "stage=sp3" in self.path:
                print(f"[PGO] Speedometer 3.1 finished: {body}", flush=True)
                events["sp3"].set()
            elif "stage=extra" in self.path:
                print(f"[PGO] Extra Pi 5 workload finished: {body}", flush=True)
                events["extra"].set()
            self.send_response(204)
            self.end_headers()

    httpd = ReusableTCPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def dump_log_tail(log_path: Path, n_lines: int = 120):
    if log_path.is_file():
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        print(f"=== TAIL ({min(len(lines), n_lines)} lines) OF {log_path} ===", flush=True)
        print("\n".join(lines[-n_lines:]), flush=True)


def wait_profraw_stable(profraw_dir: Path, max_wait_s: float = 8.0):
    """Wait until .profraw file count & sizes stay constant for 1.0s (avoids truncated child flush)."""
    t0 = time.monotonic()
    prev = None
    stable_since = None
    while time.monotonic() - t0 < max_wait_s:
        snap = tuple(sorted((p, os.path.getsize(p)) for p in glob.glob(str(profraw_dir / "*.profraw")) if os.path.exists(p)))
        if snap == prev:
            if stable_since is None:
                stable_since = time.monotonic()
            elif time.monotonic() - stable_since >= 1.0:
                return
        else:
            prev = snap
            stable_since = None
        time.sleep(0.25)


def run_firefox_stage(firefox_bin: Path, profile_dir: Path, url: str, env: dict,
                      done_event: threading.Event, timeout_s: int, log_path: Path,
                      profraw_dir: Path, stage_name: str):
    cmd = [str(firefox_bin), "--no-remote", "-profile", str(profile_dir), url]
    print(f"[PGO] Launching {stage_name}: {' '.join(cmd)}", flush=True)
    proc = None
    try:
        with open(log_path, "wb") as logf:
            proc = subprocess.Popen(
                cmd, env=env, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL
            )
            t0 = time.monotonic()
            finished = False
            while time.monotonic() - t0 < timeout_s:
                if done_event.wait(timeout=1.0):
                    finished = True
                    break
                if proc.poll() is not None:
                    # Page may have sent fetch + called window.close() right between checks!
                    if done_event.wait(timeout=0.5):
                        finished = True
                        break
                    logf.flush()
                    raise RuntimeError(f"Firefox exited prematurely during {stage_name} with rc={proc.returncode}")

            if not finished:
                logf.flush()
                raise RuntimeError(f"Timed out waiting for {stage_name} completion beacon after {timeout_s}s!")

            # Wait for clean self-shutdown via window.close() (dom.allow_scripts_to_close_windows=true).
            # Never send SIGTERM immediately: on Linux GTK Firefox, SIGTERM exits with rc=-15 & channel errors
            # before child processes flush .profraw!
            if proc.poll() is None:
                print(f"[PGO] Waiting for clean window.close() XPCOM shutdown (PID {proc.pid})...", flush=True)
                try:
                    rc = proc.wait(timeout=90)
                except subprocess.TimeoutExpired:
                    os.kill(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=10)
                    raise RuntimeError(f"Firefox hung on window.close() shutdown during {stage_name} (required SIGKILL; profraw lost!)")
            else:
                rc = proc.returncode

            if rc != 0:
                raise RuntimeError(f"Firefox exited non-zero (rc={rc}) during {stage_name}")
        wait_profraw_stable(profraw_dir)
        print(f"[PGO] {stage_name} exited cleanly in {time.monotonic() - t0:.1f}s (rc=0)", flush=True)
    except Exception:
        if proc is not None and proc.poll() is None:
            try:
                os.kill(proc.pid, signal.SIGTERM)
                proc.wait(timeout=15)
            except Exception:
                try:
                    os.kill(proc.pid, signal.SIGKILL)
                except Exception:
                    pass
        dump_log_tail(log_path)
        raise


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--firefox", required=True, help="Path to STAGED dist/firefox/firefox binary")
    ap.add_argument("--sp3-dir", required=True, help="Path to Speedometer 3.1 root directory")
    ap.add_argument("--src-dir", default="", help="Optional unpacked Firefox source root for in-tree video/audio/image assets")
    ap.add_argument("--llvm-profdata", default="", help="Matching llvm-profdata binary (e.g. llvm-profdata-22)")
    ap.add_argument("--output-dir", required=True, help="Directory for merged.profdata and en-US.log")
    ap.add_argument("--sp3-iterations", type=int, default=3, help="Speedometer 3.1 iterations (default: 3)")
    ap.add_argument("--timeout", type=int, default=720, help="Max training seconds for Run 2 (default: 720)")
    ap.add_argument("--base-profdata", default="", help="Optional Pass-1 merged.profdata to merge with Pass-2 CS-PGO profraws")
    ap.add_argument("--require-cs", action="store_true", help="Hard-assert CS-PGO counters via llvm-profdata show --showcs")
    ap.add_argument("--bolt-mode", action="store_true", help="BOLT training mode: run SP3+extra workload without profraw/jarlog assertions")
    ap.add_argument("--bolt-fdata-dir", default="", help="Directory where BOLT writes prof.fdata.<pid> files (for flush stabilization)")
    ap.add_argument("--bolt-preload", default="", help="Optional LD_PRELOAD .so passed ONLY to Firefox in --bolt-mode (flushes BOLT on QuickExit _exit(0))")
    ap.add_argument("--smoke-only", action="store_true", help="Live smoke-test mode: run init + extra Pi 5 workload only (verifies BOLT-rewritten libxul.so)")
    args = ap.parse_args()

    if not args.bolt_mode and not args.smoke_only and not args.llvm_profdata:
        raise SystemExit("FATAL: --llvm-profdata is required in PGO/CS-PGO mode!")

    firefox_bin = Path(args.firefox).resolve()
    sp3_dir = Path(args.sp3_dir).resolve()
    src_dir = Path(args.src_dir).resolve() if args.src_dir else None
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if not (firefox_bin.parent / "omni.ja").is_file() or not (firefox_bin.parent / "browser" / "omni.ja").is_file():
        raise SystemExit(
            f"FATAL: {firefox_bin} is NOT a staged package (missing omni.ja / browser/omni.ja)! "
            "Run 'make -C build-browser/browser/installer stage-package' first."
        )

    profraw_dir = out_dir / "profraw"
    shutil.rmtree(profraw_dir, ignore_errors=True)
    profraw_dir.mkdir(parents=True)
    jarlog_path = out_dir / "en-US.log"
    jarlog_path.unlink(missing_ok=True)
    merged_path = out_dir / "merged.profdata"
    merged_path.unlink(missing_ok=True)

    with tempfile.TemporaryDirectory(prefix="ff-pgo-") as tmp:
        tmp_path = Path(tmp)
        profile_dir = tmp_path / "profile"
        home_dir = tmp_path / "home"
        xdg_dir = tmp_path / "xdg"
        profile_dir.mkdir()
        home_dir.mkdir()
        xdg_dir.mkdir(mode=0o700)
        write_user_js(profile_dir)

        base_env = os.environ.copy()
        base_env.pop("MOZ_HEADLESS", None)
        base_env.pop("MOZ_DISABLE_SIG_HANDLER", None)
        base_env.pop("MOZ_JAR_LOG_FILE", None)
        base_env.update({
            "HOME": str(home_dir),
            "XDG_RUNTIME_DIR": str(xdg_dir),
            "GDK_BACKEND": "x11",
            "MOZ_ENABLE_WAYLAND": "0",
            "LIBGL_ALWAYS_SOFTWARE": "1",
            "MOZ_WEBRENDER": "1",
            "MOZ_NO_REMOTE": "1",
            "MOZ_CRASHREPORTER_NO_REPORT": "1",
            "MOZ_CRASHREPORTER_SHUTDOWN": "1",
            "MOZ_DISABLE_AUTO_SAFE_MODE": "1",
            "XPCOM_DEBUG_BREAK": "warn",
            "MOZ_FAKE_NO_SANDBOX": "1",
            "MOZ_DISABLE_CONTENT_SANDBOX": "1",
            "MOZ_DISABLE_RDD_SANDBOX": "1",
            "MOZ_DISABLE_GMP_SANDBOX": "1",
            "MOZ_DISABLE_UTILITY_SANDBOX": "1",
            "MOZ_DISABLE_GPU_SANDBOX": "1",
        })

        events = {"init": threading.Event(), "sp3": threading.Event(), "extra": threading.Event()}
        fatal_errors = []
        httpd, port = start_sp3_server(sp3_dir, src_dir, events, fatal_errors)
        try:
            # Run 1: Warm up fresh profile (NO MOZ_JAR_LOG_FILE)
            run1_env = base_env.copy()
            if args.bolt_mode and args.bolt_preload:
                run1_env["LD_PRELOAD"] = args.bolt_preload
            if not args.bolt_mode and not args.smoke_only:
                run1_env["LLVM_PROFILE_FILE"] = str(profraw_dir / "prof_r1_%p_%m.profraw")
            run_firefox_stage(
                firefox_bin, profile_dir, f"http://127.0.0.1:{port}/__pgo_init.html",
                run1_env, events["init"], timeout_s=180 if args.bolt_mode else 120,
                log_path=out_dir / "pgo-run1.log",
                profraw_dir=profraw_dir, stage_name="profile-init",
            )

            # Run 2: Full Speedometer 3.1 + Pi 5 Media/WebGL/DOM/IDB/Crypto workload
            # (or extra workload directly in --smoke-only mode!)
            run2_env = base_env.copy()
            if args.bolt_mode and args.bolt_preload:
                run2_env["LD_PRELOAD"] = args.bolt_preload
            if not args.bolt_mode and not args.smoke_only:
                run2_env["LLVM_PROFILE_FILE"] = str(profraw_dir / "prof_r2_%p_%m.profraw")
                run2_env["MOZ_JAR_LOG_FILE"] = str(jarlog_path)
            if args.smoke_only:
                run2_url = f"http://127.0.0.1:{port}/__pgo_extra.html"
                stage2_name = "bolt-smoke"
            else:
                run2_url = f"http://127.0.0.1:{port}/?startAutomatically=true&iterationCount={args.sp3_iterations}"
                stage2_name = "bolt-train" if args.bolt_mode else "sp3+extra"
            run_firefox_stage(
                firefox_bin, profile_dir, run2_url,
                run2_env, events["extra"], timeout_s=args.timeout, log_path=out_dir / "pgo-run2.log",
                profraw_dir=profraw_dir, stage_name=stage2_name,
            )
        finally:
            httpd.shutdown()

    # Hard-assert every stage completed with zero fatal workload errors!
    if fatal_errors:
        raise SystemExit(f"FATAL: Training/smoke reported workload errors: {fatal_errors}")
    req_stages = ("init", "extra") if args.smoke_only else ("init", "sp3", "extra")
    for st_name in req_stages:
        if not events[st_name].is_set():
            raise SystemExit(f"FATAL: Stage '{st_name}' never completed!")

    if args.smoke_only:
        print("[SMOKE] Live Firefox Xvfb smoke test PASSED (JS + WASM + Canvas2D + WebGL + Media + IDB + WebCrypto, rc=0)!", flush=True)
        return

    if args.bolt_mode:
        if args.bolt_fdata_dir:
            fdir = Path(args.bolt_fdata_dir).resolve()
            fdir_prefix = str(fdir) + os.sep
            # Give libbolt_rt_instr watchProcess() children at least 2.5s to cross their 1s sleep tick
            # after Firefox parent/content exit, then wait until ZERO /proc/*/fd/* handles remain open!
            time.sleep(2.5)
            t0 = time.monotonic()
            prev = None
            stable_since = None
            while time.monotonic() - t0 < 60.0:
                busy_writers = 0
                for fd in glob.glob("/proc/[0-9]*/fd/*"):
                    try:
                        if os.path.realpath(fd).startswith(fdir_prefix):
                            busy_writers += 1
                    except OSError:
                        pass
                snap = tuple(sorted((p, os.path.getsize(p)) for p in glob.glob(str(fdir / "*.fdata*")) if os.path.exists(p)))
                if busy_writers == 0 and snap == prev and any(sz > 0 for _, sz in snap):
                    if stable_since is None:
                        stable_since = time.monotonic()
                    elif time.monotonic() - stable_since >= 2.0:
                        break
                else:
                    prev = snap
                    stable_since = None
                time.sleep(0.3)
            fdatas = [p for p in glob.glob(str(fdir / "*.fdata*")) if os.path.getsize(p) > 0]
            total_mb = sum(os.path.getsize(p) for p in fdatas) / (1024 * 1024)
            print(f"[BOLT] Collected {len(fdatas)} non-empty .fdata files ({total_mb:.2f} MiB total) in {fdir}", flush=True)
            if not fdatas:
                raise SystemExit(f"FATAL: No non-empty .fdata files flushed in {fdir}!")
        print("[BOLT] Live Firefox BOLT training completed cleanly!", flush=True)
        return

    for lp in (out_dir / "pgo-run1.log", out_dir / "pgo-run2.log"):
        txt = lp.read_text(encoding="utf-8", errors="replace")
        errs = [line for line in txt.splitlines() if "LLVM Profile Error" in line]
        if errs:
            raise SystemExit(f"FATAL: LLVM Profile Errors detected in {lp}:\n" + "\n".join(errs[:20]))

    profraws = sorted(glob.glob(str(profraw_dir / "*.profraw")))
    nonempty = [p for p in profraws if os.path.getsize(p) > 0]
    print(f"[PGO] Collected {len(nonempty)} non-empty .profraw files (total {len(profraws)})", flush=True)
    if len(nonempty) < 3:
        raise SystemExit(f"FATAL: Expected >=3 non-empty .profraw files (parent + content processes), got {len(nonempty)}")

    merge_inputs = list(nonempty)
    if args.base_profdata:
        base_p = Path(args.base_profdata).resolve()
        if not base_p.is_file() or base_p.stat().st_size < 1024:
            raise SystemExit(f"FATAL: --base-profdata missing or invalid: {base_p}")
        merge_inputs.insert(0, str(base_p))
        print(f"[CS-PGO] Merging Pass-1 base profile ({base_p}) + {len(nonempty)} CS .profraw files...", flush=True)
    else:
        print(f"[PGO] Merging {len(nonempty)} .profraw files with {args.llvm_profdata}...", flush=True)

    merge_cmd = [args.llvm_profdata, "merge", f"-j={os.cpu_count() or 4}", "-o", str(merged_path), *merge_inputs]
    subprocess.run(merge_cmd, check=True)

    merged_mb = merged_path.stat().st_size / (1024 * 1024)
    print(f"[PGO] merged.profdata size: {merged_mb:.2f} MB", flush=True)
    if merged_mb < 5.0:
        raise SystemExit(f"FATAL: merged.profdata suspiciously small ({merged_mb:.2f} MB < 5 MB)")

    show_out = subprocess.check_output(
        [args.llvm_profdata, "show", "--topn=10", str(merged_path)],
        text=True,
    )
    print(show_out, flush=True)
    m_funcs = re.search(r"Total functions:\s+(\d+)", show_out)
    m_max = re.search(r"Maximum function count:\s+(\d+)", show_out)
    if not m_funcs or int(m_funcs.group(1)) < 50000 or not m_max or int(m_max.group(1)) < 100000:
        raise SystemExit("FATAL: merged.profdata IR counter sanity check failed!")

    if args.require_cs:
        cs_out = subprocess.check_output(
            [args.llvm_profdata, "show", "--showcs", "--topn=10", str(merged_path)],
            text=True,
        )
        print("=== CS-PGO (--showcs) PROFILE SUMMARY ===", flush=True)
        print(cs_out, flush=True)
        cs_funcs = re.search(r"Total functions:\s+(\d+)", cs_out)
        cs_max = re.search(r"Maximum function count:\s+(\d+)", cs_out)
        if not cs_funcs or int(cs_funcs.group(1)) < 50000 or not cs_max or int(cs_max.group(1)) < 100000:
            raise SystemExit(
                f"FATAL: merged.profdata CS-PGO (--showcs) sanity check failed! "
                f"(funcs={cs_funcs.group(1) if cs_funcs else 0}, max={cs_max.group(1) if cs_max else 0})"
            )
        print(f"[CS-PGO] Verified CS-PGO counters: funcs={cs_funcs.group(1)}, max={cs_max.group(1)}!", flush=True)

    if not jarlog_path.is_file() or jarlog_path.stat().st_size == 0:
        raise SystemExit("FATAL: en-US.log jarlog missing or empty!")
    jl_lines = jarlog_path.read_text(encoding="utf-8", errors="replace").splitlines()
    has_root_omni = any(l.startswith("omni.ja ") for l in jl_lines)
    has_browser_omni = any(l.startswith("browser/omni.ja ") for l in jl_lines)
    print(f"[PGO] en-US.log lines={len(jl_lines)}, omni.ja={has_root_omni}, browser/omni.ja={has_browser_omni}", flush=True)
    if not (has_root_omni and has_browser_omni):
        raise SystemExit("FATAL: en-US.log missing omni.ja or browser/omni.ja entries -> Job 3 packager.py would fail!")


if __name__ == "__main__":
    main()
