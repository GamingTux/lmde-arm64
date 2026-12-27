#!/usr/bin/env python3
"""
Zero-hang ARM64 Docker PGO + Jarlog training driver for Firefox 162.
- Drives staged build-browser/dist/firefox/firefox directly under pre-started Xvfb + D-Bus.
- Run 1: Warm up fresh Firefox profile (NO MOZ_JAR_LOG_FILE).
- Run 2: Speedometer 3.1 (3 iterations, served at root /) + Canvas2D/WebGL/CSS/SVG/WASM/Image stress
         WITH MOZ_JAR_LOG_FILE=/abs/path/en-US.log.
- Shuts down cleanly via SIGTERM to PARENT firefox PID only (never killpg/SIGKILL) so every child
  process runs XRE_ShutdownChildProcess() -> exit(0) -> atexit(__llvm_profile_write_file).
- Merges .profraw via matching llvm-profdata and validates non-zero counters + omni.ja jarlog keys.
"""
import argparse
import glob
import http.server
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

EXTRA_WORKLOAD_HTML = r"""<!doctype html>
<html><head><meta charset="utf-8"><title>LMPE PGO Graphics/CSS/SVG/WASM Stress</title>
<style>
  body { margin: 0; font-family: sans-serif; background: #111; color: #eee; overflow: hidden; }
  #grid { display: grid; grid-template-columns: repeat(24, 1fr); gap: 2px; width: 100vw; }
  .cell { height: 14px; border-radius: 3px; transition: transform 0.1s; will-change: transform, opacity;
          background: linear-gradient(135deg, #2a6, #26a); box-shadow: 0 1px 2px rgba(0,0,0,.4); }
  #overlay { position: fixed; top: 10px; right: 10px; padding: 12px; backdrop-filter: blur(8px);
             background: rgba(255,255,255,0.12); border-radius: 10px; }
</style></head>
<body>
<canvas id="c2d" width="960" height="360"></canvas>
<canvas id="cgl" width="480" height="360"></canvas>
<svg id="svg" width="480" height="240" viewBox="0 0 480 240"></svg>
<div id="grid"></div>
<div id="overlay">PGO Extra Workload</div>
<script>
(async () => {
  const c2d = document.getElementById('c2d').getContext('2d');
  const svg = document.getElementById('svg');
  const grid = document.getElementById('grid');

  const frag = document.createDocumentFragment();
  const cells = [];
  for (let i = 0; i < 600; i++) {
    const d = document.createElement('div');
    d.className = 'cell';
    d.textContent = (i % 97).toString(36);
    frag.appendChild(d);
    cells.push(d);
  }
  grid.appendChild(frag);

  const svgNS = 'http://www.w3.org/2000/svg';
  const paths = [];
  for (let i = 0; i < 60; i++) {
    const p = document.createElementNS(svgNS, 'path');
    p.setAttribute('fill', 'none');
    p.setAttribute('stroke', `hsl(${i*6},80%,60%)`);
    p.setAttribute('stroke-width', '2');
    svg.appendChild(p);
    paths.push(p);
  }

  const gl = document.getElementById('cgl').getContext('webgl2') ||
             document.getElementById('cgl').getContext('webgl');
  let prog = null, uTime = null;
  if (gl) {
    const vs = gl.createShader(gl.VERTEX_SHADER);
    gl.shaderSource(vs, 'attribute vec2 p; varying vec2 v; void main(){v=p;gl_Position=vec4(p,0.,1.);}');
    gl.compileShader(vs);
    const fs = gl.createShader(gl.FRAGMENT_SHADER);
    gl.shaderSource(fs, 'precision mediump float; varying vec2 v; uniform float t; void main(){' +
      'float r=0.5+0.5*sin(v.x*8.+t); float g=0.5+0.5*cos(v.y*8.-t); gl_FragColor=vec4(r,g,0.5,1.);}');
    gl.compileShader(fs);
    prog = gl.createProgram();
    gl.attachShader(prog, vs); gl.attachShader(prog, fs); gl.linkProgram(prog);
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1, 1,-1, -1,1, 1,1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, 'p');
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    uTime = gl.getUniformLocation(prog, 't');
  }

  const wasmBytes = new Uint8Array([
    0x00,0x61,0x73,0x6d,0x01,0x00,0x00,0x00,0x01,0x06,0x01,0x60,0x01,0x7f,0x01,0x7f,
    0x03,0x02,0x01,0x00,0x07,0x08,0x01,0x04,0x77,0x6f,0x72,0x6b,0x00,0x00,0x0a,0x1d,
    0x01,0x1b,0x01,0x02,0x7f,0x03,0x40,0x20,0x00,0x41,0x00,0x4c,0x04,0x40,0x0c,0x02,
    0x0b,0x20,0x01,0x20,0x00,0x6a,0x21,0x01,0x20,0x00,0x41,0x01,0x6b,0x21,0x00,0x0c,
    0x00,0x0b,0x20,0x01,0x0b
  ]);
  const wasmInst = (await WebAssembly.instantiate(wasmBytes)).instance;

  const imgUrls = [];
  const off = document.createElement('canvas'); off.width = 256; off.height = 256;
  const octx = off.getContext('2d');
  const grad = octx.createRadialGradient(128,128,10,128,128,128);
  grad.addColorStop(0,'#ff6'); grad.addColorStop(0.5,'#f36'); grad.addColorStop(1,'#24c');
  octx.fillStyle = grad; octx.fillRect(0,0,256,256);
  for (const mime of ['image/png', 'image/jpeg', 'image/webp']) {
    imgUrls.push(off.toDataURL(mime, 0.85));
  }

  let frame = 0;
  const maxFrames = 240;
  async function step() {
    const t = frame * 0.08;
    c2d.fillStyle = '#181c24';
    c2d.fillRect(0, 0, 960, 360);
    for (let i = 0; i < 80; i++) {
      c2d.fillStyle = `hsla(${(i*9+frame*3)%360},75%,55%,0.65)`;
      c2d.beginPath();
      c2d.arc(480 + Math.cos(t + i*0.2)*380, 180 + Math.sin(t*1.3 + i*0.17)*140, 18, 0, 6.283);
      c2d.fill();
    }
    c2d.fillStyle = '#fff'; c2d.font = 'bold 20px sans-serif';
    c2d.fillText(`Frame ${frame} wasm=${wasmInst.exports.work(2000)}`, 20, 34);

    if (gl && prog) { gl.uniform1f(uTime, t); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }

    for (let i = 0; i < paths.length; i++) {
      const y = 120 + Math.sin(t + i * 0.25) * 90;
      paths[i].setAttribute('d', `M 0 ${i*4} Q 240 ${y} 480 ${240 - i*4}`);
    }

    for (let i = 0; i < 120; i++) {
      const idx = (frame * 7 + i) % cells.length;
      cells[idx].style.transform = `translateY(${Math.sin(t+i)*4}px) scale(${0.9 + (i%5)*0.04})`;
    }

    if (frame % 15 === 0) {
      const arr = Array.from({length: 400}, (_, k) => ({id: k, s: `item-${k}-${frame}`, v: Math.sin(k+t)}));
      const parsed = JSON.parse(JSON.stringify(arr));
      parsed.filter(x => /^item-[13579]\d*-/.test(x.s)).sort((a,b) => b.v - a.v);
      for (const u of imgUrls) {
        const img = new Image(); img.src = u;
        try { await img.decode(); c2d.drawImage(img, (frame*5)%700, 50, 128, 128); } catch (_) {}
      }
    }

    frame++;
    if (frame < maxFrames) {
      requestAnimationFrame(step);
    } else {
      navigator.sendBeacon('/__pgo_done?stage=extra', JSON.stringify({frames: frame}));
    }
  }
  requestAnimationFrame(step);
})();
</script></body></html>
"""

INIT_HTML = """<!doctype html><html><body>Init OK<script>
window.addEventListener('load', () => {
  setTimeout(() => navigator.sendBeacon('/__pgo_done?stage=init', 'ok'), 1500);
});
</script></body></html>"""


def write_user_js(profile_dir: Path):
    prefs = """
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.startup.page", 0);
user_pref("browser.tabs.warnOnClose", false);
user_pref("browser.warnOnQuit", false);
user_pref("browser.warnOnQuitShortcut", false);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.newtabpage.enabled", false);
user_pref("browser.newtabpage.activity-stream.feeds.telemetry", false);
user_pref("browser.newtabpage.activity-stream.telemetry", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("datareporting.policy.dataSubmissionBypassNotification", true);
user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);
user_pref("app.update.enabled", false);
user_pref("app.update.auto", false);
user_pref("app.update.disabledForTesting", true);
user_pref("app.normandy.enabled", false);
user_pref("extensions.getAddons.cache.enabled", false);
user_pref("extensions.blocklist.enabled", false);
user_pref("browser.safebrowsing.malware.enabled", false);
user_pref("browser.safebrowsing.phishing.enabled", false);
user_pref("dom.timeout.enable_budget_timer_throttling", false);
user_pref("dom.disable_open_during_load", false);
user_pref("dom.max_script_run_time", 0);
user_pref("toolkit.shutdown.fastShutdownStage", 0);
user_pref("gfx.webrender.all", true);
user_pref("webgl.force-enabled", true);
user_pref("media.autoplay.default", 0);
user_pref("network.captive-portal-service.enabled", false);
user_pref("network.connectivity-service.enabled", false);
user_pref("browser.search.update", false);
"""
    (profile_dir / "user.js").write_text(prefs.strip() + "\n", encoding="utf-8")


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_sp3_server(sp3_dir: Path, events: dict):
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
    patched_main = raw_main.replace(anchor, hook, 1).encode("utf-8")

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(sp3_dir), **kwargs)

        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            path_only = self.path.split("?", 1)[0]
            if path_only == "/resources/main.mjs":
                self.send_response(200)
                self.send_header("Content-Type", "application/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(patched_main)))
                self.end_headers()
                self.wfile.write(patched_main)
                return
            if path_only == "/__pgo_init.html":
                body = INIT_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path_only == "/__pgo_extra.html":
                body = EXTRA_WORKLOAD_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length else ""
            if "stage=init" in self.path:
                print(f"[PGO] Init beacon received: {body}", flush=True)
                events["init"].set()
            elif "stage=sp3" in self.path:
                print(f"[PGO] Speedometer 3.1 finished: {body}", flush=True)
                events["sp3"].set()
            elif "stage=extra" in self.path:
                print(f"[PGO] Extra graphics/DOM/WASM workload finished: {body}", flush=True)
                events["extra"].set()
            self.send_response(204)
            self.end_headers()

    httpd = ReusableTCPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def run_firefox_stage(firefox_bin: Path, profile_dir: Path, url: str, env: dict,
                      done_event: threading.Event, timeout_s: int, log_path: Path, stage_name: str):
    cmd = [
        str(firefox_bin),
        "--no-remote",
        "-profile", str(profile_dir),
        url,
    ]
    print(f"[PGO] Launching {stage_name}: {' '.join(cmd)}", flush=True)
    with open(log_path, "wb") as logf:
        proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=logf,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        )
        t0 = time.monotonic()
        finished = False
        while time.monotonic() - t0 < timeout_s:
            if proc.poll() is not None:
                raise RuntimeError(f"Firefox exited prematurely during {stage_name} with rc={proc.returncode}")
            if done_event.wait(timeout=1.0):
                finished = True
                break

        if not finished:
            print(f"[PGO] WARN: {stage_name} timed out after {timeout_s}s; requesting graceful SIGTERM", flush=True)

        # CRITICAL: SIGTERM ONLY parent firefox PID (never killpg!) so nsAppShell::TermSignalHandler
        # triggers clean XPCOM shutdown & child processes flush .profraw via atexit!
        time.sleep(1.0)
        if proc.poll() is None:
            print(f"[PGO] Sending SIGTERM to parent firefox PID {proc.pid}...", flush=True)
            os.kill(proc.pid, signal.SIGTERM)
            try:
                rc = proc.wait(timeout=90)
            except subprocess.TimeoutExpired:
                os.kill(proc.pid, signal.SIGKILL)
                proc.wait(timeout=10)
                raise RuntimeError(f"Firefox hung on shutdown during {stage_name} (required SIGKILL; profraw lost!)")
        else:
            rc = proc.returncode

        if rc != 0:
            raise RuntimeError(f"Firefox exited non-zero (rc={rc}) during {stage_name}")
        time.sleep(2.0)
        print(f"[PGO] {stage_name} exited cleanly in {time.monotonic() - t0:.1f}s (rc={rc})", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--firefox", required=True, help="Path to STAGED dist/firefox/firefox binary")
    ap.add_argument("--sp3-dir", required=True, help="Path to Speedometer 3.1 root directory")
    ap.add_argument("--llvm-profdata", required=True, help="Matching llvm-profdata binary (e.g. llvm-profdata-22)")
    ap.add_argument("--output-dir", required=True, help="Directory for merged.profdata and en-US.log")
    ap.add_argument("--sp3-iterations", type=int, default=3, help="Speedometer 3.1 iterations (default: 3)")
    ap.add_argument("--timeout", type=int, default=480, help="Max training seconds for Run 2 (default: 480)")
    args = ap.parse_args()

    firefox_bin = Path(args.firefox).resolve()
    sp3_dir = Path(args.sp3_dir).resolve()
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
            # Disable all Linux sandboxes inside Docker so every child process flushes .profraw cleanly
            "MOZ_FAKE_NO_SANDBOX": "1",
            "MOZ_DISABLE_CONTENT_SANDBOX": "1",
            "MOZ_DISABLE_RDD_SANDBOX": "1",
            "MOZ_DISABLE_GMP_SANDBOX": "1",
            "MOZ_DISABLE_UTILITY_SANDBOX": "1",
            "MOZ_DISABLE_GPU_SANDBOX": "1",
            "LLVM_PROFILE_FILE": str(profraw_dir / "prof_%p_%m.profraw"),
        })

        events = {"init": threading.Event(), "sp3": threading.Event(), "extra": threading.Event()}
        httpd, port = start_sp3_server(sp3_dir, events)
        try:
            run1_log = out_dir / "pgo-run1.log"
            run_firefox_stage(
                firefox_bin, profile_dir, f"http://127.0.0.1:{port}/__pgo_init.html",
                base_env, events["init"], timeout_s=90, log_path=run1_log, stage_name="profile-init",
            )

            run2_env = base_env.copy()
            run2_env["MOZ_JAR_LOG_FILE"] = str(jarlog_path)
            run2_log = out_dir / "pgo-run2.log"
            sp3_url = (
                f"http://127.0.0.1:{port}/"
                f"?startAutomatically=true&iterationCount={args.sp3_iterations}"
            )
            run_firefox_stage(
                firefox_bin, profile_dir, sp3_url,
                run2_env, events["extra"], timeout_s=args.timeout, log_path=run2_log, stage_name="sp3+extra",
            )
        finally:
            httpd.shutdown()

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

    merge_cmd = [args.llvm_profdata, "merge", f"-j={os.cpu_count() or 4}", "-o", str(merged_path), *nonempty]
    print(f"[PGO] Merging {len(nonempty)} .profraw files with {args.llvm_profdata}...", flush=True)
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
        raise SystemExit("FATAL: merged.profdata counter sanity check failed!")

    if not jarlog_path.is_file() or jarlog_path.stat().st_size == 0:
        raise SystemExit("FATAL: en-US.log jarlog missing or empty!")
    jl_lines = jarlog_path.read_text(encoding="utf-8", errors="replace").splitlines()
    has_root_omni = any(l.startswith("omni.ja ") for l in jl_lines)
    has_browser_omni = any(l.startswith("browser/omni.ja ") for l in jl_lines)
    print(f"[PGO] en-US.log lines={len(jl_lines)}, omni.ja={has_root_omni}, browser/omni.ja={has_browser_omni}", flush=True)
    if not (has_root_omni and has_browser_omni):
        raise SystemExit("FATAL: en-US.log missing omni.ja or browser/omni.ja entries -> Job 2 packager.py would fail!")


if __name__ == "__main__":
    main()
