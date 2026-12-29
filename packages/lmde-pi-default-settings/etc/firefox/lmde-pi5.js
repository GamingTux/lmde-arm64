// LMDE 7 ARM64 (Raspberry Pi 5 / VideoCore VII V3D 7.1) Firefox X11 graphics fix:
// On Pi 5 X11-EGL, Firefox blocklists DMABUF_SURFACE_EXPORT (FEATURE_FAILURE_BROKEN_DRIVER),
// causing Accelerated Canvas2D (DrawTargetWebgl) to stall on synchronous GPU->CPU readbacks.
// Keeping Hardware WebRender + Hardware WebGL2 active while running 2D <canvas> on
// NEON-optimized Cortex-A76 Skia doubles MotionMark 1.3.1 (99.8 -> 196.6, +97%:
// Canvas Arcs 8x, Canvas Lines 3.7x, Paths 2.9x) with zero WebGL2 regression.
pref("gfx.canvas.accelerated", false);

// Enable PipeWire camera portal for WebRTC (replaces rpi-firefox-mods without Pi OS branding)
pref("media.webrtc.camera.allow-pipewire", true);

// Gracefully unload idle background tabs under critical memory pressure (protects 4 GB Pi 5)
pref("browser.tabs.unloadOnLowMemory", true);

// Automatically follow the system locale chosen in first-boot (matches pre-installed firefox-l10n-* packs)
pref("intl.locale.requested", "");
