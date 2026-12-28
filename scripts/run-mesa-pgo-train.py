#!/usr/bin/env python3
"""
Headless Raspberry Pi 5 (V3D 7.1 + V3DV 7.1) Mesa PGO Training & Smoke Harness.

Uses Mesa's built-in `libv3d_noop_drm_shim.so` with `V3D_GPU_ID=71` so 100% of
the REAL Raspberry Pi 5 Broadcom V3D 7.1 OpenGL/GLES3/EGL/GBM driver
(`mesa-libgallium`, `libEGL_mesa`, `libgbm`) AND V3DV 7.1 Vulkan 1.3 driver
(`libvulkan_broadcom`) execute on headless ARM64 CI runners without physical GPU
hardware!

Hard assertions:
  - GL_RENDERER MUST contain "V3D 7.1" (never silently trains llvmpipe!)
  - VkPhysicalDeviceProperties.deviceName MUST contain "V3D 7.1"
  - Zero LLVM Profile Errors and verified non-trivial merged.profdata coverage
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

V3D_GLES_TRAINER_C = r"""
#define _GNU_SOURCE
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl31.h>
#include <gbm.h>
#include <drm_fourcc.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static void die(const char *msg) {
    fprintf(stderr, "V3D_TRAINER FATAL: %s (glErr=0x%x, eglErr=0x%x)\n",
            msg, glGetError(), eglGetError());
    exit(1);
}

static GLuint compile_shader(GLenum type, const char *src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, NULL);
    glCompileShader(s);
    GLint ok = 0;
    glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[2048];
        glGetShaderInfoLog(s, sizeof(log), NULL, log);
        fprintf(stderr, "Shader compile failed:\n%s\nLog:\n%s\n", src, log);
        exit(2);
    }
    return s;
}

static GLuint link_program(const char *vs_src, const char *fs_src) {
    GLuint vs = compile_shader(GL_VERTEX_SHADER, vs_src);
    GLuint fs = compile_shader(GL_FRAGMENT_SHADER, fs_src);
    GLuint p = glCreateProgram();
    glAttachShader(p, vs);
    glAttachShader(p, fs);
    glLinkProgram(p);
    GLint ok = 0;
    glGetProgramiv(p, GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[2048];
        glGetProgramInfoLog(p, sizeof(log), NULL, log);
        fprintf(stderr, "Program link failed:\n%s\n", log);
        exit(3);
    }
    glDeleteShader(vs);
    glDeleteShader(fs);
    return p;
}

static GLuint link_compute(const char *cs_src) {
    GLuint cs = compile_shader(GL_COMPUTE_SHADER, cs_src);
    GLuint p = glCreateProgram();
    glAttachShader(p, cs);
    glLinkProgram(p);
    GLint ok = 0;
    glGetProgramiv(p, GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[2048];
        glGetProgramInfoLog(p, sizeof(log), NULL, log);
        fprintf(stderr, "Compute link failed:\n%s\n", log);
        exit(4);
    }
    glDeleteShader(cs);
    return p;
}

/* Archetype 1: WebRender / Cinnamon 2D compositor (rounded-rect SDF + blur + gradient) */
static const char *VS_2D =
    "#version 310 es\n"
    "layout(location=0) in vec2 aPos;\n"
    "layout(location=1) in vec2 aUv;\n"
    "layout(location=2) in vec4 aCol;\n"
    "layout(std140, binding=0) uniform U2D { mat4 uMvp; vec4 uRect; vec4 uParams; };\n"
    "out vec2 vUv; out vec4 vCol; out vec2 vLocal;\n"
    "void main() {\n"
    "  vUv = aUv; vCol = aCol; vLocal = aPos * uRect.zw;\n"
    "  gl_Position = uMvp * vec4(aPos, 0.0, 1.0);\n"
    "}\n";

/* Archetype 2: 3D PBR / Game vertex shader with instancing & TBN */
static const char *VS_3D =
    "#version 310 es\n"
    "layout(location=0) in vec3 aPos;\n"
    "layout(location=1) in vec3 aNorm;\n"
    "layout(location=2) in vec2 aUv;\n"
    "layout(location=3) in vec4 aTan;\n"
    "layout(std140, binding=0) uniform U3D { mat4 uViewProj; mat4 uModel; vec4 uCam; vec4 uLight[4]; };\n"
    "out vec3 vWorld; out vec3 vNorm; out vec2 vUv; out vec3 vTan; out vec3 vBitan;\n"
    "void main() {\n"
    "  float id = float(gl_InstanceID);\n"
    "  vec3 off = vec3(mod(id, 8.0) * 1.5, floor(id / 8.0) * 1.5, sin(id) * 0.5);\n"
    "  vec4 wp = uModel * vec4(aPos + off, 1.0);\n"
    "  vWorld = wp.xyz;\n"
    "  mat3 nm = mat3(uModel);\n"
    "  vNorm = normalize(nm * aNorm);\n"
    "  vTan = normalize(nm * aTan.xyz);\n"
    "  vBitan = cross(vNorm, vTan) * aTan.w;\n"
    "  vUv = aUv;\n"
    "  gl_Position = uViewProj * wp;\n"
    "}\n";

static void train_gbm(void) {
    int fd = open("/dev/dri/renderD128", O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        fprintf(stderr, "[V3D-GLES] Note: open(/dev/dri/renderD128) failed for GBM test, skipping GBM\n");
        return;
    }
    struct gbm_device *dev = gbm_create_device(fd);
    if (dev) {
        uint64_t mods[2] = { DRM_FORMAT_MOD_BROADCOM_UIF, DRM_FORMAT_MOD_LINEAR };
        for (int i = 0; i < 8; i++) {
            uint32_t w = (i & 1) ? 1920 : 1280;
            uint32_t h = (i & 1) ? 1080 : 720;
            struct gbm_bo *bo = gbm_bo_create_with_modifiers(dev, w, h, GBM_FORMAT_XRGB8888, mods, 2);
            if (!bo) bo = gbm_bo_create(dev, w, h, GBM_FORMAT_XRGB8888, GBM_BO_USE_RENDERING);
            if (bo) {
                volatile uint32_t s = gbm_bo_get_stride(bo);
                (void)s;
                gbm_bo_destroy(bo);
            }
        }
        gbm_device_destroy(dev);
    }
    close(fd);
}

int main(int argc, char **argv) {
    int smoke = (argc > 1 && strcmp(argv[1], "--smoke") == 0);
    int shader_variants = smoke ? 6 : 48;
    int draw_iters = smoke ? 400 : 28000;
    int video_frames = smoke ? 6 : 90;

    train_gbm();

    EGLDisplay dpy = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    if (dpy == EGL_NO_DISPLAY) die("eglGetDisplay failed");
    EGLint maj = 0, min = 0;
    if (!eglInitialize(dpy, &maj, &min)) die("eglInitialize failed");
    if (!eglBindAPI(EGL_OPENGL_ES_API)) die("eglBindAPI failed");

    const EGLint cfg_attr[] = {
        EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
        EGL_DEPTH_SIZE, 24,
        EGL_NONE
    };
    EGLConfig cfg;
    EGLint ncfg = 0;
    if (!eglChooseConfig(dpy, cfg_attr, &cfg, 1, &ncfg) || ncfg < 1) die("eglChooseConfig failed");

    const EGLint pb_attr[] = { EGL_WIDTH, 256, EGL_HEIGHT, 256, EGL_NONE };
    EGLSurface surf = eglCreatePbufferSurface(dpy, cfg, pb_attr);
    if (surf == EGL_NO_SURFACE) die("eglCreatePbufferSurface failed");

    const EGLint ctx_attr[] = { EGL_CONTEXT_MAJOR_VERSION, 3, EGL_CONTEXT_MINOR_VERSION, 1, EGL_NONE };
    EGLContext ctx = eglCreateContext(dpy, cfg, EGL_NO_CONTEXT, ctx_attr);
    if (ctx == EGL_NO_CONTEXT) die("eglCreateContext failed");
    if (!eglMakeCurrent(dpy, surf, surf, ctx)) die("eglMakeCurrent failed");

    const char *renderer = (const char *)glGetString(GL_RENDERER);
    const char *vendor = (const char *)glGetString(GL_VENDOR);
    const char *version = (const char *)glGetString(GL_VERSION);
    printf("[V3D-GLES] Vendor=%s | Renderer=%s | Version=%s\n",
           vendor ? vendor : "?", renderer ? renderer : "?", version ? version : "?");
    fflush(stdout);

    if (!renderer || strstr(renderer, "V3D 7.1") == NULL) {
        fprintf(stderr, "FATAL: Expected GL_RENDERER containing 'V3D 7.1', got '%s'!\n",
                renderer ? renderer : "<null>");
        return 10;
    }

    /* 1. Shader compilation + NIR + V3D 7.1 QPU register allocator stress */
    GLuint progs[64];
    int n_progs = 0;
    char fbuf[4096];

    for (int i = 0; i < shader_variants && n_progs < 64; i++) {
        int kind = i % 6;
        if (kind == 0) {
            /* WebRender rounded-rect SDF + separable Gaussian blur */
            int taps = 3 + (i % 5);
            snprintf(fbuf, sizeof(fbuf),
                "#version 310 es\nprecision highp float;\n"
                "layout(binding=0) uniform sampler2D uTex;\n"
                "layout(std140, binding=0) uniform U2D { mat4 uMvp; vec4 uRect; vec4 uParams; };\n"
                "in vec2 vUv; in vec4 vCol; in vec2 vLocal;\n"
                "layout(location=0) out vec4 oCol;\n"
                "void main() {\n"
                "  vec2 q = abs(vLocal - uRect.zw * 0.5) - (uRect.zw * 0.5 - vec2(uParams.x));\n"
                "  float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - uParams.x;\n"
                "  float aa = 1.0 - smoothstep(-0.5, 0.5, d);\n"
                "  vec4 acc = vec4(0.0); float wsum = 0.0;\n"
                "  for (int k = -%d; k <= %d; k++) {\n"
                "    float w = exp(-float(k*k) / (2.0 * float(%d)));\n"
                "    acc += texture(uTex, vUv + vec2(float(k) * uParams.y, float(k) * uParams.z)) * w;\n"
                "    wsum += w;\n"
                "  }\n"
                "  oCol = (acc / wsum) * vCol * aa;\n"
                "}\n", taps, taps, taps + 1);
            progs[n_progs++] = link_program(VS_2D, fbuf);
        } else if (kind == 1) {
            /* YUV420p -> RGB BT.709 / BT.2020 video shader (YouTube / Celluloid / WebRender) */
            float kr = (i & 1) ? 0.2126f : 0.2627f;
            float kb = (i & 1) ? 0.0722f : 0.0593f;
            snprintf(fbuf, sizeof(fbuf),
                "#version 310 es\nprecision highp float;\n"
                "layout(binding=0) uniform sampler2D uY;\n"
                "layout(binding=1) uniform sampler2D uU;\n"
                "layout(binding=2) uniform sampler2D uV;\n"
                "in vec2 vUv; in vec4 vCol;\n"
                "layout(location=0) out vec4 oCol;\n"
                "void main() {\n"
                "  float y = (texture(uY, vUv).r - 0.0625) * 1.164383;\n"
                "  float u = texture(uU, vUv).r - 0.5;\n"
                "  float v = texture(uV, vUv).r - 0.5;\n"
                "  float r = y + (2.0 - 2.0 * %.4f) * v;\n"
                "  float b = y + (2.0 - 2.0 * %.4f) * u;\n"
                "  float g = (y - %.4f * r - %.4f * b) / %.4f;\n"
                "  vec3 rgb = clamp(vec3(r, g, b), 0.0, 1.0);\n"
                "  oCol = vec4(pow(rgb, vec3(1.0 / 2.2)), 1.0) * vCol;\n"
                "}\n", kr, kb, kr, kb, 1.0f - kr - kb);
            progs[n_progs++] = link_program(VS_2D, fbuf);
        } else if (kind == 2) {
            /* 3D PBR Cook-Torrance multi-light + normal map (DXVK / Box64 / WebGL) */
            int lights = 2 + (i % 3);
            snprintf(fbuf, sizeof(fbuf),
                "#version 310 es\nprecision highp float;\n"
                "layout(binding=0) uniform sampler2D uAlbedo;\n"
                "layout(binding=1) uniform sampler2D uNormal;\n"
                "layout(binding=2) uniform sampler2D uRough;\n"
                "layout(std140, binding=0) uniform U3D { mat4 uViewProj; mat4 uModel; vec4 uCam; vec4 uLight[4]; };\n"
                "in vec3 vWorld; in vec3 vNorm; in vec2 vUv; in vec3 vTan; in vec3 vBitan;\n"
                "layout(location=0) out vec4 oCol;\n"
                "void main() {\n"
                "  vec3 albedo = texture(uAlbedo, vUv).rgb;\n"
                "  vec3 nm = texture(uNormal, vUv).xyz * 2.0 - 1.0;\n"
                "  vec3 N = normalize(vTan * nm.x + vBitan * nm.y + vNorm * nm.z);\n"
                "  vec3 V = normalize(uCam.xyz - vWorld);\n"
                "  float rough = clamp(texture(uRough, vUv).r, 0.05, 1.0);\n"
                "  float a = rough * rough; float a2 = a * a;\n"
                "  vec3 Lo = vec3(0.03) * albedo;\n"
                "  for (int l = 0; l < %d; l++) {\n"
                "    vec3 L = normalize(uLight[l].xyz - vWorld);\n"
                "    vec3 H = normalize(V + L);\n"
                "    float NdotL = max(dot(N, L), 0.0);\n"
                "    float NdotH = max(dot(N, H), 0.0);\n"
                "    float NdotV = max(dot(N, V), 0.001);\n"
                "    float denom = NdotH * NdotH * (a2 - 1.0) + 1.0;\n"
                "    float D = a2 / (3.14159265 * denom * denom + 0.0001);\n"
                "    float k = (rough + 1.0) * (rough + 1.0) * 0.125;\n"
                "    float G = (NdotV / (NdotV * (1.0 - k) + k)) * (NdotL / (NdotL * (1.0 - k) + k));\n"
                "    vec3 F = mix(vec3(0.04), albedo, 0.5) + (1.0 - mix(vec3(0.04), albedo, 0.5)) * pow(1.0 - max(dot(H, V), 0.0), 5.0);\n"
                "    Lo += ((1.0 - F) * albedo / 3.14159265 + (D * G * F) / (4.0 * NdotV * NdotL + 0.001)) * NdotL * uLight[l].w;\n"
                "  }\n"
                "  oCol = vec4(Lo / (Lo + vec3(1.0)), 1.0);\n"
                "}\n", lights);
            progs[n_progs++] = link_program(VS_3D, fbuf);
        } else if (kind == 3) {
            /* High-register-pressure procedural FBM / raymarch (stresses QPU regalloc + NIR loops) */
            int oct = 3 + (i % 4);
            snprintf(fbuf, sizeof(fbuf),
                "#version 310 es\nprecision highp float;\n"
                "in vec2 vUv; in vec4 vCol;\n"
                "layout(location=0) out vec4 oCol;\n"
                "float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }\n"
                "float noise(vec2 p){ vec2 i=floor(p), f=fract(p); vec2 u=f*f*(3.0-2.0*f);\n"
                "  return mix(mix(hash(i), hash(i+vec2(1,0)), u.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), u.x), u.y); }\n"
                "void main() {\n"
                "  vec2 p = vUv * float(%d);\n"
                "  float v = 0.0, a = 0.5;\n"
                "  mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);\n"
                "  for (int k = 0; k < %d; k++) { v += a * noise(p); p = rot * p * 2.02; a *= 0.5; }\n"
                "  vec2 g = vec2(dFdx(v), dFdy(v));\n"
                "  oCol = vec4(vec3(v, length(g) * 10.0, v * v), 1.0) * vCol;\n"
                "}\n", 4 + i, oct);
            progs[n_progs++] = link_program(VS_2D, fbuf);
        } else if (kind == 4) {
            /* Multi-render-target (MRT) G-Buffer shader */
            snprintf(fbuf, sizeof(fbuf),
                "#version 310 es\nprecision highp float;\n"
                "layout(binding=0) uniform sampler2D uTex;\n"
                "in vec3 vWorld; in vec3 vNorm; in vec2 vUv;\n"
                "layout(location=0) out vec4 oAlbedo;\n"
                "layout(location=1) out vec4 oNorm;\n"
                "void main() {\n"
                "  oAlbedo = texture(uTex, vUv) * vec4(1.0, 0.95, 0.9, 1.0);\n"
                "  oNorm = vec4(normalize(vNorm) * 0.5 + 0.5, fract(vWorld.z * 0.1 + float(%d) * 0.01));\n"
                "}\n", i);
            progs[n_progs++] = link_program(VS_3D, fbuf);
        } else {
            /* V3D 7.1 CSD Compute shader (SSBO + shared memory + barrier + atomics) */
            snprintf(fbuf, sizeof(fbuf),
                "#version 310 es\n"
                "layout(local_size_x = 16, local_size_y = 4) in;\n"
                "layout(std430, binding=0) buffer BufA { vec4 a[]; };\n"
                "layout(std430, binding=1) buffer BufB { uint count; vec4 b[]; };\n"
                "shared vec4 tile[64];\n"
                "void main() {\n"
                "  uint lid = gl_LocalInvocationIndex;\n"
                "  uint gid = gl_GlobalInvocationID.y * 256u + gl_GlobalInvocationID.x;\n"
                "  vec4 v = a[gid & 1023u];\n"
                "  tile[lid] = v * vec4(1.0 + float(%d) * 0.01) + vec4(sin(v.x), cos(v.y), v.z, 1.0);\n"
                "  barrier();\n"
                "  vec4 sum = tile[lid] + tile[(lid + 17u) & 63u];\n"
                "  b[gid & 1023u] = sum;\n"
                "  if (lid == 0u) atomicAdd(count, 1u);\n"
                "}\n", i);
            progs[n_progs++] = link_compute(fbuf);
        }
    }
    printf("[V3D-GLES] Compiled & linked %d diverse V3D 7.1 shaders (2D/YUV/PBR/FBM/MRT/Compute)\n", n_progs);
    fflush(stdout);

    /* 2. Create FBOs, Textures, VAOs, VBOs, IBOs, UBOs, SSBOs */
    GLuint fbo[2], rt[3], depth_rb;
    glGenFramebuffers(2, fbo);
    glGenTextures(3, rt);
    glGenRenderbuffers(1, &depth_rb);
    for (int i = 0; i < 3; i++) {
        glBindTexture(GL_TEXTURE_2D, rt[i]);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 512, 512, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    }
    glBindRenderbuffer(GL_RENDERBUFFER, depth_rb);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, 512, 512);

    glBindFramebuffer(GL_FRAMEBUFFER, fbo[0]);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, rt[0], 0);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT1, GL_TEXTURE_2D, rt[1], 0);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, depth_rb);

    glBindFramebuffer(GL_FRAMEBUFFER, fbo[1]);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, rt[2], 0);

    GLuint vao, vbo, ibo, ubo, ssbo[2];
    glGenVertexArrays(1, &vao);
    glGenBuffers(1, &vbo);
    glGenBuffers(1, &ibo);
    glGenBuffers(1, &ubo);
    glGenBuffers(2, ssbo);

    float verts[4 * 12];
    for (int i = 0; i < 48; i++) verts[i] = sinf((float)i * 0.37f);
    uint16_t idx[6] = { 0, 1, 2, 0, 2, 3 };
    float udata[64];
    for (int i = 0; i < 64; i++) udata[i] = (i % 5 == 0) ? 1.0f : 0.25f;

    glBindVertexArray(vao);
    glBindBuffer(GL_ARRAY_BUFFER, vbo);
    glBufferData(GL_ARRAY_BUFFER, sizeof(verts), verts, GL_DYNAMIC_DRAW);
    glEnableVertexAttribArray(0); glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 48, (void*)0);
    glEnableVertexAttribArray(1); glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, 48, (void*)12);
    glEnableVertexAttribArray(2); glVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, 48, (void*)24);
    glEnableVertexAttribArray(3); glVertexAttribPointer(3, 4, GL_FLOAT, GL_FALSE, 48, (void*)32);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ibo);
    glBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof(idx), idx, GL_STATIC_DRAW);

    glBindBuffer(GL_UNIFORM_BUFFER, ubo);
    glBufferData(GL_UNIFORM_BUFFER, sizeof(udata), udata, GL_DYNAMIC_DRAW);
    glBindBufferBase(GL_UNIFORM_BUFFER, 0, ubo);

    for (int i = 0; i < 2; i++) {
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, ssbo[i]);
        glBufferData(GL_SHADER_STORAGE_BUFFER, 1024 * 16 + 16, NULL, GL_DYNAMIC_COPY);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, i, ssbo[i]);
    }

    /* 3. High-frequency draw-call & state-tracking stress (v3d_draw / v3d_emit / mesa_st) */
    glViewport(0, 0, 512, 512);
    GLenum bufs2[2] = { GL_COLOR_ATTACHMENT0, GL_COLOR_ATTACHMENT1 };
    GLenum bufs1[1] = { GL_COLOR_ATTACHMENT0 };
    for (int d = 0; d < draw_iters; d++) {
        int pi = d % n_progs;
        int kind = pi % 6;
        glUseProgram(progs[pi]);
        if (kind == 5) {
            if ((d & 7) == 0) {
                glDispatchCompute(8, 8, 1);
                glMemoryBarrier(GL_SHADER_STORAGE_BARRIER_BIT);
            }
            continue;
        }
        if ((d & 31) == 0) {
            glBindFramebuffer(GL_FRAMEBUFFER, fbo[(d >> 5) & 1]);
            if (((d >> 5) & 1) == 0 && kind == 4) glDrawBuffers(2, bufs2);
            else glDrawBuffers(1, bufs1);
            glClearColor(0.1f, 0.2f, 0.3f, 1.0f);
            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        }
        if (d & 1) { glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA); }
        else       { glDisable(GL_BLEND); }
        if (d & 2) { glEnable(GL_DEPTH_TEST); glDepthFunc(GL_LEQUAL); }
        else       { glDisable(GL_DEPTH_TEST); }
        if (d & 4) { glEnable(GL_SCISSOR_TEST); glScissor((d * 7) & 63, (d * 11) & 63, 400, 400); }
        else       { glDisable(GL_SCISSOR_TEST); }
        if ((d & 15) == 0) {
            udata[0] = (float)(d & 255) * 0.01f;
            glBufferSubData(GL_UNIFORM_BUFFER, 0, 64, udata);
        }
        glActiveTexture(GL_TEXTURE0); glBindTexture(GL_TEXTURE_2D, rt[0]);
        glActiveTexture(GL_TEXTURE1); glBindTexture(GL_TEXTURE_2D, rt[1]);
        glActiveTexture(GL_TEXTURE2); glBindTexture(GL_TEXTURE_2D, rt[2]);
        if (kind == 2) glDrawElementsInstanced(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, 0, 4);
        else           glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, 0);
        if ((d & 127) == 127) glFlush();
    }
    glDisable(GL_SCISSOR_TEST);
    glBindTexture(GL_TEXTURE_2D, rt[0]);
    glGenerateMipmap(GL_TEXTURE_2D);
    printf("[V3D-GLES] Completed %d draws + compute + mipmap pass\n", draw_iters);
    fflush(stdout);

    /* 4. 1080p YUV420p + RGBA tiled texture upload stress (trains v3d_store_tiled_image + staging cache!) */
    GLuint ytex, utex, vtex, rgbtex;
    glGenTextures(1, &ytex); glGenTextures(1, &utex);
    glGenTextures(1, &vtex); glGenTextures(1, &rgbtex);

    uint8_t *ybuf = malloc(1920 * 1080);
    uint8_t *ubuf = malloc(960 * 540);
    uint8_t *vbuf = malloc(960 * 540);
    uint8_t *rgbbuf = malloc(1280 * 720 * 4);
    if (!ybuf || !ubuf || !vbuf || !rgbbuf) die("OOM allocating video upload buffers");
    memset(ybuf, 0x7a, 1920 * 1080);
    memset(ubuf, 0x80, 960 * 540);
    memset(vbuf, 0x80, 960 * 540);
    memset(rgbbuf, 0x55, 1280 * 720 * 4);

    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glBindTexture(GL_TEXTURE_2D, ytex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_R8, 1920, 1080, 0, GL_RED, GL_UNSIGNED_BYTE, ybuf);
    glBindTexture(GL_TEXTURE_2D, utex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_R8, 960, 540, 0, GL_RED, GL_UNSIGNED_BYTE, ubuf);
    glBindTexture(GL_TEXTURE_2D, vtex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_R8, 960, 540, 0, GL_RED, GL_UNSIGNED_BYTE, vbuf);
    glBindTexture(GL_TEXTURE_2D, rgbtex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 1280, 720, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgbbuf);

    for (int f = 0; f < video_frames; f++) {
        ybuf[f * 131] = (uint8_t)f;
        glBindTexture(GL_TEXTURE_2D, ytex);
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1920, 1080, GL_RED, GL_UNSIGNED_BYTE, ybuf);
        glBindTexture(GL_TEXTURE_2D, utex);
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 960, 540, GL_RED, GL_UNSIGNED_BYTE, ubuf);
        glBindTexture(GL_TEXTURE_2D, vtex);
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 960, 540, GL_RED, GL_UNSIGNED_BYTE, vbuf);
        if ((f & 3) == 0) {
            glBindTexture(GL_TEXTURE_2D, rgbtex);
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1280, 720, GL_RGBA, GL_UNSIGNED_BYTE, rgbbuf);
        }
        /* Composite YUV frame into FBO & blit */
        glBindFramebuffer(GL_FRAMEBUFFER, fbo[0]);
        glUseProgram(progs[1 % n_progs]);
        glActiveTexture(GL_TEXTURE0); glBindTexture(GL_TEXTURE_2D, ytex);
        glActiveTexture(GL_TEXTURE1); glBindTexture(GL_TEXTURE_2D, utex);
        glActiveTexture(GL_TEXTURE2); glBindTexture(GL_TEXTURE_2D, vtex);
        glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, 0);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo[0]);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fbo[1]);
        glBlitFramebuffer(0, 0, 512, 512, 0, 0, 512, 512, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    }

    /* 5. 720p RGBA glReadPixels (trains V3D tiled transfer staging cache + v3d_load_tiled_image!) */
    GLuint rb_fbo, rb_tex;
    glGenFramebuffers(1, &rb_fbo);
    glGenTextures(1, &rb_tex);
    glBindTexture(GL_TEXTURE_2D, rb_tex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 1280, 720, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    glBindFramebuffer(GL_FRAMEBUFFER, rb_fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, rb_tex, 0);
    glClearColor(0.2f, 0.4f, 0.6f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT);
    uint8_t *readback720 = malloc(1280 * 720 * 4);
    if (!readback720) die("OOM allocating 720p readback buffer");
    int rb_iters = smoke ? 2 : 24;
    for (int r = 0; r < rb_iters; r++) {
        glReadPixels(0, 0, 1280, 720, GL_RGBA, GL_UNSIGNED_BYTE, readback720);
    }

    /* 6. 1080p YUV Padded-Stride upload (GL_UNPACK_ROW_LENGTH=2048 -> real FFmpeg/dav1d stride!) */
    uint8_t *ypad = malloc(2048 * 1080);
    if (!ypad) die("OOM allocating padded YUV buffer");
    memset(ypad, 0x6b, 2048 * 1080);
    glPixelStorei(GL_UNPACK_ROW_LENGTH, 2048);
    glBindTexture(GL_TEXTURE_2D, ytex);
    int pad_iters = smoke ? 3 : 45;
    for (int p = 0; p < pad_iters; p++) {
        ypad[p * 173] = (uint8_t)p;
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1920, 1080, GL_RED, GL_UNSIGNED_BYTE, ypad);
    }
    glPixelStorei(GL_UNPACK_ROW_LENGTH, 0);

    uint8_t readback[64 * 64 * 4];
    glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo[1]);
    glReadPixels(0, 0, 64, 64, GL_RGBA, GL_UNSIGNED_BYTE, readback);
    glFinish();

    free(readback720); free(ypad);
    glDeleteTextures(1, &rb_tex);
    glDeleteFramebuffers(1, &rb_fbo);
    free(ybuf); free(ubuf); free(vbuf); free(rgbbuf);
    for (int i = 0; i < n_progs; i++) glDeleteProgram(progs[i]);
    glDeleteTextures(1, &ytex); glDeleteTextures(1, &utex);
    glDeleteTextures(1, &vtex); glDeleteTextures(1, &rgbtex);
    glDeleteTextures(3, rt);
    glDeleteRenderbuffers(1, &depth_rb);
    glDeleteFramebuffers(2, fbo);
    glDeleteBuffers(1, &vbo); glDeleteBuffers(1, &ibo);
    glDeleteBuffers(1, &ubo); glDeleteBuffers(2, ssbo);
    glDeleteVertexArrays(1, &vao);

    eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroyContext(dpy, ctx);
    eglDestroySurface(dpy, surf);

    /* 7. Desktop OpenGL 3.1 Core pass (trains Cinnamon/Muffin/Firefox desktop GL state-tracker!) */
    if (eglBindAPI(EGL_OPENGL_API)) {
        const EGLint gl_cfg_attr[] = {
            EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
            EGL_RENDERABLE_TYPE, EGL_OPENGL_BIT,
            EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
            EGL_NONE
        };
        EGLConfig gl_cfg;
        EGLint gl_ncfg = 0;
        if (eglChooseConfig(dpy, gl_cfg_attr, &gl_cfg, 1, &gl_ncfg) && gl_ncfg >= 1) {
            EGLSurface gl_surf = eglCreatePbufferSurface(dpy, gl_cfg, pb_attr);
            const EGLint gl_ctx_attr[] = {
                EGL_CONTEXT_MAJOR_VERSION, 3,
                EGL_CONTEXT_MINOR_VERSION, 1,
                EGL_NONE
            };
            EGLContext gl_ctx = eglCreateContext(dpy, gl_cfg, EGL_NO_CONTEXT, gl_ctx_attr);
            if (gl_surf != EGL_NO_SURFACE && gl_ctx != EGL_NO_CONTEXT &&
                eglMakeCurrent(dpy, gl_surf, gl_surf, gl_ctx)) {
                const char *gl_vs =
                    "#version 140\n"
                    "in vec2 aPos;\n"
                    "out vec2 vUv;\n"
                    "void main() { vUv = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }\n";
                const char *gl_fs =
                    "#version 140\n"
                    "in vec2 vUv;\n"
                    "out vec4 oCol;\n"
                    "void main() { oCol = vec4(vUv, sin(vUv.x * 6.28), 1.0); }\n";
                GLuint gp = link_program(gl_vs, gl_fs);
                GLuint gvao, gvbo;
                glGenVertexArrays(1, &gvao);
                glGenBuffers(1, &gvbo);
                float tri[6] = { -1.0f, -1.0f, 3.0f, -1.0f, -1.0f, 3.0f };
                glBindVertexArray(gvao);
                glBindBuffer(GL_ARRAY_BUFFER, gvbo);
                glBufferData(GL_ARRAY_BUFFER, sizeof(tri), tri, GL_STATIC_DRAW);
                glEnableVertexAttribArray(0);
                glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, 0);
                glUseProgram(gp);
                int gl_draws = smoke ? 100 : 4000;
                for (int k = 0; k < gl_draws; k++) {
                    if (k & 1) glEnable(GL_BLEND); else glDisable(GL_BLEND);
                    glDrawArrays(GL_TRIANGLES, 0, 3);
                }
                glFinish();
                glDeleteProgram(gp);
                glDeleteBuffers(1, &gvbo);
                glDeleteVertexArrays(1, &gvao);
                eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
                printf("[V3D-GL31] Desktop OpenGL 3.1 pass completed cleanly (draws=%d)\n", gl_draws);
                fflush(stdout);
            }
            if (gl_ctx != EGL_NO_CONTEXT) eglDestroyContext(dpy, gl_ctx);
            if (gl_surf != EGL_NO_SURFACE) eglDestroySurface(dpy, gl_surf);
        }
    }

    eglTerminate(dpy);
    printf("[V3D-GLES] Completed cleanly (draws=%d, video_frames=%d, readbacks=%d, padded=%d)\n",
           draw_iters, video_frames, rb_iters, pad_iters);
    fflush(stdout);
    return 0;
}
"""

V3DV_VULKAN_TRAINER_C = r"""
#define _GNU_SOURCE
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void vk_check(VkResult r, const char *what) {
    if (r != VK_SUCCESS) {
        fprintf(stderr, "V3DV_TRAINER FATAL: %s failed (VkResult=%d)\n", what, (int)r);
        exit(1);
    }
}

static VkShaderModule load_spv(VkDevice dev, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) { fprintf(stderr, "Cannot open SPIR-V %s\n", path); exit(2); }
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint32_t *code = malloc((size_t)sz);
    if (!code || fread(code, 1, (size_t)sz, f) != (size_t)sz) { exit(3); }
    fclose(f);
    VkShaderModuleCreateInfo ci = {
        .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = (size_t)sz,
        .pCode = code,
    };
    VkShaderModule mod = VK_NULL_HANDLE;
    vk_check(vkCreateShaderModule(dev, &ci, NULL, &mod), "vkCreateShaderModule");
    free(code);
    return mod;
}

static uint32_t find_mem_type(const VkPhysicalDeviceMemoryProperties *mp, uint32_t bits, VkMemoryPropertyFlags flags) {
    for (uint32_t i = 0; i < mp->memoryTypeCount; i++) {
        if ((bits & (1u << i)) && (mp->memoryTypes[i].propertyFlags & flags) == flags)
            return i;
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "Usage: %s <spv_dir> <num_gfx_variants> <num_comp_variants> [--smoke]\n", argv[0]);
        return 2;
    }
    const char *spv_dir = argv[1];
    int n_gfx = atoi(argv[2]);
    int n_comp = atoi(argv[3]);
    int smoke = (argc > 4 && strcmp(argv[4], "--smoke") == 0);
    int cmd_iters = smoke ? 100 : 8000;

    VkApplicationInfo app = {
        .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "lmde-v3dv-pgo",
        .apiVersion = VK_API_VERSION_1_3,
    };
    VkInstanceCreateInfo ici = {
        .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &app,
    };
    VkInstance inst = VK_NULL_HANDLE;
    vk_check(vkCreateInstance(&ici, NULL, &inst), "vkCreateInstance");

    uint32_t pd_cnt = 0;
    vk_check(vkEnumeratePhysicalDevices(inst, &pd_cnt, NULL), "vkEnumeratePhysicalDevices(count)");
    if (pd_cnt == 0) { fprintf(stderr, "FATAL: 0 Vulkan physical devices found!\n"); return 10; }
    VkPhysicalDevice pds[8];
    if (pd_cnt > 8) pd_cnt = 8;
    vk_check(vkEnumeratePhysicalDevices(inst, &pd_cnt, pds), "vkEnumeratePhysicalDevices");

    VkPhysicalDevice pd = VK_NULL_HANDLE;
    VkPhysicalDeviceProperties props;
    for (uint32_t i = 0; i < pd_cnt; i++) {
        vkGetPhysicalDeviceProperties(pds[i], &props);
        printf("[V3DV-VK] Device[%u]: %s (api=%u.%u.%u)\n", i, props.deviceName,
               VK_API_VERSION_MAJOR(props.apiVersion),
               VK_API_VERSION_MINOR(props.apiVersion),
               VK_API_VERSION_PATCH(props.apiVersion));
        if (strstr(props.deviceName, "V3D 7.1") != NULL) {
            pd = pds[i];
            break;
        }
    }
    fflush(stdout);
    if (pd == VK_NULL_HANDLE) {
        fprintf(stderr, "FATAL: No Vulkan physical device matching 'V3D 7.1' found!\n");
        return 11;
    }

    VkPhysicalDeviceMemoryProperties mem_props;
    vkGetPhysicalDeviceMemoryProperties(pd, &mem_props);

    float qprio = 1.0f;
    VkDeviceQueueCreateInfo qci = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = 0,
        .queueCount = 1,
        .pQueuePriorities = &qprio,
    };
    VkDeviceCreateInfo dci = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount = 1,
        .pQueueCreateInfos = &qci,
    };
    VkDevice dev = VK_NULL_HANDLE;
    vk_check(vkCreateDevice(pd, &dci, NULL, &dev), "vkCreateDevice");
    VkQueue queue = VK_NULL_HANDLE;
    vkGetDeviceQueue(dev, 0, 0, &queue);

    /* Render pass + offscreen image + framebuffer */
    VkAttachmentDescription att = {
        .format = VK_FORMAT_R8G8B8A8_UNORM,
        .samples = VK_SAMPLE_COUNT_1_BIT,
        .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR,
        .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
        .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
        .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE,
        .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED,
        .finalLayout = VK_IMAGE_LAYOUT_GENERAL,
    };
    VkAttachmentReference cref = { .attachment = 0, .layout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    VkSubpassDescription subp = {
        .pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS,
        .colorAttachmentCount = 1,
        .pColorAttachments = &cref,
    };
    VkRenderPassCreateInfo rpci = {
        .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO,
        .attachmentCount = 1,
        .pAttachments = &att,
        .subpassCount = 1,
        .pSubpasses = &subp,
    };
    VkRenderPass rp = VK_NULL_HANDLE;
    vk_check(vkCreateRenderPass(dev, &rpci, NULL, &rp), "vkCreateRenderPass");

    VkImageCreateInfo imgci = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
        .imageType = VK_IMAGE_TYPE_2D,
        .format = VK_FORMAT_R8G8B8A8_UNORM,
        .extent = { 256, 256, 1 },
        .mipLevels = 1,
        .arrayLayers = 1,
        .samples = VK_SAMPLE_COUNT_1_BIT,
        .tiling = VK_IMAGE_TILING_OPTIMAL,
        .usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
        .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED,
    };
    VkImage img = VK_NULL_HANDLE;
    vk_check(vkCreateImage(dev, &imgci, NULL, &img), "vkCreateImage");
    VkMemoryRequirements ireq;
    vkGetImageMemoryRequirements(dev, img, &ireq);
    VkMemoryAllocateInfo imai = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = ireq.size,
        .memoryTypeIndex = find_mem_type(&mem_props, ireq.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT),
    };
    VkDeviceMemory imem = VK_NULL_HANDLE;
    vk_check(vkAllocateMemory(dev, &imai, NULL, &imem), "vkAllocateMemory(img)");
    vk_check(vkBindImageMemory(dev, img, imem, 0), "vkBindImageMemory");

    VkImageViewCreateInfo ivci = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
        .image = img,
        .viewType = VK_IMAGE_VIEW_TYPE_2D,
        .format = VK_FORMAT_R8G8B8A8_UNORM,
        .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 },
    };
    VkImageView iv = VK_NULL_HANDLE;
    vk_check(vkCreateImageView(dev, &ivci, NULL, &iv), "vkCreateImageView");

    VkFramebufferCreateInfo fbci = {
        .sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO,
        .renderPass = rp,
        .attachmentCount = 1,
        .pAttachments = &iv,
        .width = 256,
        .height = 256,
        .layers = 1,
    };
    VkFramebuffer fb = VK_NULL_HANDLE;
    vk_check(vkCreateFramebuffer(dev, &fbci, NULL, &fb), "vkCreateFramebuffer");

    /* Buffer for UBO/SSBO + staging */
    VkBufferCreateInfo bci = {
        .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size = 256 * 256 * 4,
        .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT | VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT |
                 VK_BUFFER_USAGE_TRANSFER_SRC_BIT | VK_BUFFER_USAGE_VERTEX_BUFFER_BIT,
    };
    VkBuffer buf = VK_NULL_HANDLE;
    vk_check(vkCreateBuffer(dev, &bci, NULL, &buf), "vkCreateBuffer");
    VkMemoryRequirements breq;
    vkGetBufferMemoryRequirements(dev, buf, &breq);
    VkMemoryAllocateInfo bmai = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = breq.size,
        .memoryTypeIndex = find_mem_type(&mem_props, breq.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT),
    };
    VkDeviceMemory bmem = VK_NULL_HANDLE;
    vk_check(vkAllocateMemory(dev, &bmai, NULL, &bmem), "vkAllocateMemory(buf)");
    vk_check(vkBindBufferMemory(dev, buf, bmem, 0), "vkBindBufferMemory");

    /* Descriptor layout & set (binding 0 = UBO, binding 1 = SSBO) */
    VkDescriptorSetLayoutBinding dslb[2] = {
        { .binding = 0, .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, .descriptorCount = 1,
          .stageFlags = VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT },
        { .binding = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .descriptorCount = 1,
          .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT | VK_SHADER_STAGE_FRAGMENT_BIT },
    };
    VkDescriptorSetLayoutCreateInfo dslci = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 2,
        .pBindings = dslb,
    };
    VkDescriptorSetLayout dsl = VK_NULL_HANDLE;
    vk_check(vkCreateDescriptorSetLayout(dev, &dslci, NULL, &dsl), "vkCreateDescriptorSetLayout");

    VkDescriptorPoolSize dps[2] = {
        { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 4 },
        { VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 4 },
    };
    VkDescriptorPoolCreateInfo dpci = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = 4,
        .poolSizeCount = 2,
        .pPoolSizes = dps,
    };
    VkDescriptorPool dp = VK_NULL_HANDLE;
    vk_check(vkCreateDescriptorPool(dev, &dpci, NULL, &dp), "vkCreateDescriptorPool");

    VkDescriptorSetAllocateInfo dsai = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool = dp,
        .descriptorSetCount = 1,
        .pSetLayouts = &dsl,
    };
    VkDescriptorSet dset = VK_NULL_HANDLE;
    vk_check(vkAllocateDescriptorSets(dev, &dsai, &dset), "vkAllocateDescriptorSets");

    VkDescriptorBufferInfo dbi0 = { .buffer = buf, .offset = 0, .range = 4096 };
    VkDescriptorBufferInfo dbi1 = { .buffer = buf, .offset = 4096, .range = 65536 };
    VkWriteDescriptorSet wds[2] = {
        { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = dset, .dstBinding = 0,
          .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, .pBufferInfo = &dbi0 },
        { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = dset, .dstBinding = 1,
          .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo = &dbi1 },
    };
    vkUpdateDescriptorSets(dev, 2, wds, 0, NULL);

    VkPushConstantRange pcr = {
        .stageFlags = VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT | VK_SHADER_STAGE_COMPUTE_BIT,
        .offset = 0,
        .size = 16,
    };
    VkPipelineLayoutCreateInfo plci = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1,
        .pSetLayouts = &dsl,
        .pushConstantRangeCount = 1,
        .pPushConstantRanges = &pcr,
    };
    VkPipelineLayout playout = VK_NULL_HANDLE;
    vk_check(vkCreatePipelineLayout(dev, &plci, NULL, &playout), "vkCreatePipelineLayout");

    /* Compile Graphics Pipelines (SPIR-V -> NIR -> V3D 7.1 QPU!) */
    VkPipeline gfx_pipes[32];
    int built_gfx = 0;
    char ppath[512];
    snprintf(ppath, sizeof(ppath), "%s/gfx.vert.spv", spv_dir);
    VkShaderModule vmod = load_spv(dev, ppath);

    for (int i = 0; i < n_gfx && built_gfx < 32; i++) {
        snprintf(ppath, sizeof(ppath), "%s/gfx_%d.frag.spv", spv_dir, i);
        VkShaderModule fmod = load_spv(dev, ppath);
        VkPipelineShaderStageCreateInfo stages[2] = {
            { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
              .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = vmod, .pName = "main" },
            { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
              .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = fmod, .pName = "main" },
        };
        VkPipelineVertexInputStateCreateInfo vi = { .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO };
        VkPipelineInputAssemblyStateCreateInfo ia = {
            .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
            .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST,
        };
        VkViewport vp = { 0, 0, 256, 256, 0.0f, 1.0f };
        VkRect2D sc = { {0, 0}, {256, 256} };
        VkPipelineViewportStateCreateInfo vps = {
            .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,
            .viewportCount = 1, .pViewports = &vp, .scissorCount = 1, .pScissors = &sc,
        };
        VkPipelineRasterizationStateCreateInfo rs = {
            .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO,
            .polygonMode = VK_POLYGON_MODE_FILL, .cullMode = (i & 1) ? VK_CULL_MODE_BACK_BIT : VK_CULL_MODE_NONE,
            .frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE, .lineWidth = 1.0f,
        };
        VkPipelineMultisampleStateCreateInfo ms = {
            .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
            .rasterizationSamples = VK_SAMPLE_COUNT_1_BIT,
        };
        VkPipelineColorBlendAttachmentState cba = {
            .blendEnable = (i & 2) ? VK_TRUE : VK_FALSE,
            .srcColorBlendFactor = VK_BLEND_FACTOR_SRC_ALPHA,
            .dstColorBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,
            .colorBlendOp = VK_BLEND_OP_ADD,
            .srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE,
            .dstAlphaBlendFactor = VK_BLEND_FACTOR_ZERO,
            .alphaBlendOp = VK_BLEND_OP_ADD,
            .colorWriteMask = 0xF,
        };
        VkPipelineColorBlendStateCreateInfo cb = {
            .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,
            .attachmentCount = 1, .pAttachments = &cba,
        };
        VkGraphicsPipelineCreateInfo gpci = {
            .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
            .stageCount = 2, .pStages = stages,
            .pVertexInputState = &vi, .pInputAssemblyState = &ia,
            .pViewportState = &vps, .pRasterizationState = &rs,
            .pMultisampleState = &ms, .pColorBlendState = &cb,
            .layout = playout, .renderPass = rp, .subpass = 0,
        };
        vk_check(vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1, &gpci, NULL, &gfx_pipes[built_gfx++]),
                 "vkCreateGraphicsPipelines");
        vkDestroyShaderModule(dev, fmod, NULL);
    }
    vkDestroyShaderModule(dev, vmod, NULL);

    /* Compile Compute Pipelines */
    VkPipeline comp_pipes[16];
    int built_comp = 0;
    for (int i = 0; i < n_comp && built_comp < 16; i++) {
        snprintf(ppath, sizeof(ppath), "%s/comp_%d.comp.spv", spv_dir, i);
        VkShaderModule cmod = load_spv(dev, ppath);
        VkComputePipelineCreateInfo cpci = {
            .sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
            .stage = { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                       .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = cmod, .pName = "main" },
            .layout = playout,
        };
        vk_check(vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &cpci, NULL, &comp_pipes[built_comp++]),
                 "vkCreateComputePipelines");
        vkDestroyShaderModule(dev, cmod, NULL);
    }
    printf("[V3DV-VK] Built %d graphics + %d compute V3DV 7.1 pipelines!\n", built_gfx, built_comp);
    fflush(stdout);

    /* Command buffer recording & submission stress (DXVK / Zink hot path!) */
    VkCommandPoolCreateInfo cmdpci = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT,
        .queueFamilyIndex = 0,
    };
    VkCommandPool cmdp = VK_NULL_HANDLE;
    vk_check(vkCreateCommandPool(dev, &cmdpci, NULL, &cmdp), "vkCreateCommandPool");

    VkCommandBufferAllocateInfo cbai = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool = cmdp,
        .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY,
        .commandBufferCount = 1,
    };
    VkCommandBuffer cmd = VK_NULL_HANDLE;
    vk_check(vkAllocateCommandBuffers(dev, &cbai, &cmd), "vkAllocateCommandBuffers");

    int batches = smoke ? 2 : 24;
    int per_batch = cmd_iters / batches;
    for (int b = 0; b < batches; b++) {
        vk_check(vkResetCommandBuffer(cmd, 0), "vkResetCommandBuffer");
        VkCommandBufferBeginInfo cbbi = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO };
        vk_check(vkBeginCommandBuffer(cmd, &cbbi), "vkBeginCommandBuffer");

        VkClearValue cv = { .color = { .float32 = { 0.1f, 0.2f, 0.3f, 1.0f } } };
        VkRenderPassBeginInfo rpbi = {
            .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO,
            .renderPass = rp, .framebuffer = fb,
            .renderArea = { {0, 0}, {256, 256} },
            .clearValueCount = 1, .pClearValues = &cv,
        };
        vkCmdBeginRenderPass(cmd, &rpbi, VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, playout, 0, 1, &dset, 0, NULL);
        for (int k = 0; k < per_batch; k++) {
            float pc[4] = { (float)k * 0.01f, (float)b, 0.5f, 1.0f };
            vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, gfx_pipes[k % built_gfx]);
            vkCmdPushConstants(cmd, playout,
                VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT | VK_SHADER_STAGE_COMPUTE_BIT,
                0, 16, pc);
            vkCmdDraw(cmd, 3, 1 + (k & 3), 0, 0);
        }
        vkCmdEndRenderPass(cmd);
        vk_check(vkEndCommandBuffer(cmd), "vkEndCommandBuffer(gfx)");
        VkSubmitInfo si = {
            .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
            .commandBufferCount = 1, .pCommandBuffers = &cmd,
        };
        vk_check(vkQueueSubmit(queue, 1, &si, VK_NULL_HANDLE), "vkQueueSubmit(gfx)");

        if (built_comp > 0) {
            vk_check(vkQueueWaitIdle(queue), "vkQueueWaitIdle(gfx)");
            vk_check(vkResetCommandBuffer(cmd, 0), "vkResetCommandBuffer(comp)");
            vk_check(vkBeginCommandBuffer(cmd, &cbbi), "vkBeginCommandBuffer(comp)");
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, playout, 0, 1, &dset, 0, NULL);
            for (int c = 0; c < built_comp; c++) {
                vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, comp_pipes[c]);
                vkCmdDispatch(cmd, 8, 4, 1);
            }
            vk_check(vkEndCommandBuffer(cmd), "vkEndCommandBuffer(comp)");
            vk_check(vkQueueSubmit(queue, 1, &si, VK_NULL_HANDLE), "vkQueueSubmit(comp)");
        }
    }
    vk_check(vkQueueWaitIdle(queue), "vkQueueWaitIdle");

    vkDestroyCommandPool(dev, cmdp, NULL);
    for (int i = 0; i < built_gfx; i++) vkDestroyPipeline(dev, gfx_pipes[i], NULL);
    for (int i = 0; i < built_comp; i++) vkDestroyPipeline(dev, comp_pipes[i], NULL);
    vkDestroyPipelineLayout(dev, playout, NULL);
    vkDestroyDescriptorPool(dev, dp, NULL);
    vkDestroyDescriptorSetLayout(dev, dsl, NULL);
    vkDestroyBuffer(dev, buf, NULL);
    vkFreeMemory(dev, bmem, NULL);
    vkDestroyFramebuffer(dev, fb, NULL);
    vkDestroyImageView(dev, iv, NULL);
    vkDestroyImage(dev, img, NULL);
    vkFreeMemory(dev, imem, NULL);
    vkDestroyRenderPass(dev, rp, NULL);
    vkDestroyDevice(dev, NULL);
    vkDestroyInstance(inst, NULL);
    printf("[V3DV-VK] Completed cleanly (batches=%d, draws=%d)\n", batches, batches * per_batch);
    fflush(stdout);
    return 0;
}
"""

# Mesa's libv3d_noop_drm_shim.so stubs DRM_IOCTL_SYNCOBJ_HANDLE_TO_FD as a pure
# no-op that returns 0 without setting args.fd, leaving fd == -1. Under heavy
# texture upload throttling (util_throttle_memory_usage), v3d_pipe_flush() then
# returns *fence = NULL and v3d_fence_wait(NULL) segfaults! Returning a benign
# /dev/null fd in this test-only LD_PRELOAD helper keeps V3D and V3DV fence
# creation/wait/close paths 100% functional without modifying shipped Mesa code.
SYNCOBJ_SHIM_FIX_C = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <linux/sync_file.h>
#include <stdarg.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <unistd.h>

static int (*next_ioctl_ptr)(int, unsigned long, ...) = NULL;

int drmSyncobjExportSyncFile(int fd, uint32_t handle, int *sync_file_fd) {
    (void)fd;
    (void)handle;
    if (sync_file_fd) {
        *sync_file_fd = open("/dev/null", O_RDONLY | O_CLOEXEC);
    }
    return 0;
}

int drmSyncobjSignal(int fd, uint32_t *handles, uint32_t handle_count) {
    (void)fd;
    (void)handles;
    (void)handle_count;
    return 0;
}

int ioctl(int fd, unsigned long request, ...) {
    va_list ap;
    va_start(ap, request);
    void *arg = va_arg(ap, void *);
    va_end(ap);

    if (request == SYNC_IOC_MERGE && arg) {
        struct sync_merge_data *data = (struct sync_merge_data *)arg;
        data->fence = open("/dev/null", O_RDONLY | O_CLOEXEC);
        return 0;
    }
    if (request == SYNC_IOC_FILE_INFO && arg) {
        struct sync_file_info *info = (struct sync_file_info *)arg;
        info->status = 1;
        info->num_fences = 0;
        return 0;
    }
    if (request == SYNC_IOC_SET_DEADLINE) {
        return 0;
    }

    int (*fn)(int, unsigned long, ...) = __atomic_load_n(&next_ioctl_ptr, __ATOMIC_ACQUIRE);
    if (!fn) {
        fn = (int (*)(int, unsigned long, ...))dlsym(RTLD_NEXT, "ioctl");
        __atomic_store_n(&next_ioctl_ptr, fn, __ATOMIC_RELEASE);
    }
    return fn(fd, request, arg);
}
"""


def generate_spirv_corpus(spv_dir: Path, n_gfx: int, n_comp: int):
    glslang = shutil.which("glslangValidator") or shutil.which("glslang")
    if not glslang:
        raise RuntimeError("glslangValidator (glslang-tools) not found — required for V3DV SPIR-V training!")

    vert_src = """#version 450
layout(push_constant) uniform PC { vec4 uPc; };
layout(set=0, binding=0) uniform UBO { mat4 m; vec4 col; vec4 lights[4]; };
layout(location=0) out vec2 vUv;
layout(location=1) out vec3 vNorm;
void main() {
    vec2 pos[3] = vec2[](vec2(-1.0, -1.0), vec2(3.0, -1.0), vec2(-1.0, 3.0));
    vUv = pos[gl_VertexIndex % 3] * 0.5 + 0.5;
    vNorm = normalize(vec3(vUv, 1.0) + uPc.xyz * 0.01);
    gl_Position = m * vec4(pos[gl_VertexIndex % 3], 0.0, 1.0);
}
"""
    vf = spv_dir / "gfx.vert"
    vf.write_text(vert_src, encoding="utf-8")
    subprocess.run([glslang, "-V", str(vf), "-o", str(spv_dir / "gfx.vert.spv")], check=True, stdout=subprocess.DEVNULL)

    for i in range(n_gfx):
        iters = 3 + (i % 6)
        frag_src = f"""#version 450
layout(push_constant) uniform PC {{ vec4 uPc; }};
layout(set=0, binding=0) uniform UBO {{ mat4 m; vec4 col; vec4 lights[4]; }};
layout(set=0, binding=1) readonly buffer SSBO {{ vec4 data[]; }};
layout(location=0) in vec2 vUv;
layout(location=1) in vec3 vNorm;
layout(location=0) out vec4 oCol;
void main() {{
    vec3 N = normalize(vNorm);
    vec3 acc = col.rgb * 0.05;
    vec2 p = vUv * float({4 + i});
    for (int k = 0; k < {iters}; k++) {{
        vec3 L = normalize(lights[k & 3].xyz - vec3(p, 0.2));
        float ndl = max(dot(N, L), 0.0);
        float spec = pow(max(dot(N, normalize(L + vec3(0.0, 0.0, 1.0))), 0.0), float({8 + (i % 4) * 8}));
        acc += (data[(k + {i}) & 63].rgb * ndl + vec3(spec)) * uPc.z;
        p = vec2(p.x * 1.15 - p.y * 0.25, p.x * 0.25 + p.y * 1.15);
    }}
    oCol = vec4(acc / (acc + vec3(1.0)), 1.0);
}}
"""
        ff = spv_dir / f"gfx_{i}.frag"
        ff.write_text(frag_src, encoding="utf-8")
        subprocess.run([glslang, "-V", str(ff), "-o", str(spv_dir / f"gfx_{i}.frag.spv")], check=True, stdout=subprocess.DEVNULL)

    for i in range(n_comp):
        comp_src = f"""#version 450
layout(local_size_x = 16, local_size_y = 4) in;
layout(push_constant) uniform PC {{ vec4 uPc; }};
layout(set=0, binding=1) buffer SSBO {{ vec4 data[]; }};
shared vec4 tile[64];
void main() {{
    uint lid = gl_LocalInvocationIndex;
    uint gid = gl_GlobalInvocationID.y * 128u + gl_GlobalInvocationID.x;
    vec4 v = data[gid & 1023u];
    tile[lid] = v * vec4(1.0 + float({i}) * 0.02) + uPc;
    barrier();
    vec4 r = tile[lid] + tile[(lid + {3 + i}u) & 63u];
    data[gid & 1023u] = vec4(sin(r.x), cos(r.y), r.z * 0.5, 1.0);
}}
"""
        cf = spv_dir / f"comp_{i}.comp"
        cf.write_text(comp_src, encoding="utf-8")
        subprocess.run([glslang, "-V", str(cf), "-o", str(spv_dir / f"comp_{i}.comp.spv")], check=True, stdout=subprocess.DEVNULL)


def find_first(root: Path, pattern: str) -> Path | None:
    matches = sorted(root.rglob(pattern))
    for m in matches:
        if m.is_file():
            return m
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesa-root", required=True, help="Staged Mesa root (e.g. debian/tmp or /usr)")
    ap.add_argument("--output-dir", required=True, help="Output dir for merged.profdata and logs")
    ap.add_argument("--llvm-profdata", default="", help="Matching llvm-profdata binary (required unless --smoke-only)")
    ap.add_argument("--cc", default="gcc", help="Host C compiler for building the tiny trainer binaries")
    ap.add_argument("--smoke-only", action="store_true", help="Fast headless V3D 7.1 + V3DV 7.1 verification gate")
    ap.add_argument("--bolt-mode", action="store_true", help="Full workload run for BOLT-22 .fdata collection (skips LLVM profdata merge)")
    ap.add_argument("--base-profdata", default="", help="Optional Pass-1 IR-PGO merged.profdata to merge with Pass-2 CS-PGO .profraw files")
    ap.add_argument("--skip-vulkan", action="store_true", help="Skip V3DV Vulkan pass (GLES/GBM only)")
    args = ap.parse_args()

    if not args.smoke_only and not args.bolt_mode and not args.llvm_profdata:
        raise SystemExit("FATAL: --llvm-profdata is required in PGO training mode!")

    mesa_root = Path(args.mesa_root).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    shim_so = find_first(mesa_root, "libv3d_noop_drm_shim.so")
    if not shim_so:
        raise SystemExit(f"FATAL: libv3d_noop_drm_shim.so not found under {mesa_root}!")
    lib_dir = shim_so.parent
    dri_dir = lib_dir / "dri"
    v3dv_so = find_first(mesa_root, "libvulkan_broadcom.so")
    print(f"[MESA-PGO] Staged lib_dir={lib_dir}, shim={shim_so.name}, v3dv={v3dv_so}", flush=True)

    profraw_dir = out_dir / "profraw"
    shutil.rmtree(profraw_dir, ignore_errors=True)
    profraw_dir.mkdir(parents=True)

    with tempfile.TemporaryDirectory(prefix="mesa-pgo-") as tmp:
        tmp_p = Path(tmp)

        # Build test-only drmSyncobjExportSyncFile fix (prevents NULL fence crash under drm-shim)
        syncobj_c = tmp_p / "drm_shim_syncobj_fix.c"
        syncobj_so = tmp_p / "libdrm_shim_syncobj_fix.so"
        syncobj_c.write_text(SYNCOBJ_SHIM_FIX_C, encoding="utf-8")
        subprocess.run([
            args.cc, "-O2", "-shared", "-fPIC", "-Wall", "-Wextra",
            str(syncobj_c), "-o", str(syncobj_so), "-ldl",
        ], check=True)

        # Build GLES3 + GBM V3D trainer
        gles_c = tmp_p / "v3d_gles_trainer.c"
        gles_bin = tmp_p / "v3d_gles_trainer"
        gles_c.write_text(V3D_GLES_TRAINER_C, encoding="utf-8")
        subprocess.run([
            args.cc, "-O2", "-Wall", "-Wextra", str(gles_c), "-o", str(gles_bin),
            "-I/usr/include/libdrm", "-lEGL", "-lGLESv2", "-lgbm", "-lm",
        ], check=True)

        # Build runtime env using ONLY the staged Mesa libraries + V3D 7.1 drm-shim!
        base_env = os.environ.copy()
        ld_paths = [str(lib_dir)]
        if base_env.get("LD_LIBRARY_PATH"):
            ld_paths.append(base_env["LD_LIBRARY_PATH"])
        base_env["LD_LIBRARY_PATH"] = ":".join(ld_paths)
        if dri_dir.is_dir():
            base_env["LIBGL_DRIVERS_PATH"] = str(dri_dir)
            base_env["GBM_BACKENDS_PATH"] = str(lib_dir / "gbm")
        base_env["LD_PRELOAD"] = f"{syncobj_so}:{shim_so}"
        base_env["V3D_GPU_ID"] = "71"
        base_env["MESA_LOADER_DRIVER_OVERRIDE"] = "v3d"
        base_env["EGL_PLATFORM"] = "surfaceless"
        base_env["MESA_SHADER_CACHE_DISABLE"] = "true"  # Force real NIR->V3D-7.1-QPU compilation!
        if not args.smoke_only and not args.bolt_mode:
            pfx = "mesa_cs_gles" if args.base_profdata else "mesa_gles"
            base_env["LLVM_PROFILE_FILE"] = str(profraw_dir / f"{pfx}_%p_%m.profraw")

        t0 = time.monotonic()
        gles_cmd = [str(gles_bin)] + (["--smoke"] if args.smoke_only else [])
        print(f"[MESA-PGO] Running V3D 7.1 OpenGL ES 3.1 + GBM trainer...", flush=True)
        res = subprocess.run(gles_cmd, env=base_env, text=True, capture_output=True, timeout=600)
        print(res.stdout, end="", flush=True)
        if res.stderr:
            print(res.stderr, end="", file=sys.stderr, flush=True)
        if res.returncode != 0:
            raise SystemExit(f"FATAL: V3D GLES trainer failed with rc={res.returncode}!")
        if "LLVM Profile Error" in (res.stdout + res.stderr):
            raise SystemExit("FATAL: LLVM Profile Error detected during V3D GLES training!")
        print(f"[MESA-PGO] V3D 7.1 GLES+GBM pass finished in {time.monotonic() - t0:.1f}s!", flush=True)

        # Build & run V3DV 7.1 Vulkan trainer
        if not args.skip_vulkan:
            if not v3dv_so:
                raise SystemExit(f"FATAL: libvulkan_broadcom.so not found under {mesa_root}!")
            icd_json = tmp_p / "broadcom_icd.json"
            icd_json.write_text(json.dumps({
                "file_format_version": "1.0.0",
                "ICD": {
                    "library_path": str(v3dv_so),
                    "api_version": "1.3.305",
                },
            }), encoding="utf-8")

            n_gfx = 4 if args.smoke_only else 18
            n_comp = 2 if args.smoke_only else 8
            spv_dir = tmp_p / "spv"
            spv_dir.mkdir()
            generate_spirv_corpus(spv_dir, n_gfx, n_comp)

            vk_c = tmp_p / "v3dv_vulkan_trainer.c"
            vk_bin = tmp_p / "v3dv_vulkan_trainer"
            vk_c.write_text(V3DV_VULKAN_TRAINER_C, encoding="utf-8")
            subprocess.run([
                args.cc, "-O2", "-Wall", "-Wextra", str(vk_c), "-o", str(vk_bin), "-lvulkan",
            ], check=True)

            vk_env = base_env.copy()
            vk_env["VK_ICD_FILENAMES"] = str(icd_json)
            vk_env["VK_DRIVER_FILES"] = str(icd_json)
            if not args.smoke_only and not args.bolt_mode:
                pfx = "mesa_cs_vk" if args.base_profdata else "mesa_vk"
                vk_env["LLVM_PROFILE_FILE"] = str(profraw_dir / f"{pfx}_%p_%m.profraw")

            t1 = time.monotonic()
            vk_cmd = [str(vk_bin), str(spv_dir), str(n_gfx), str(n_comp)] + (["--smoke"] if args.smoke_only else [])
            print(f"[MESA-PGO] Running V3DV 7.1 Vulkan 1.3 trainer ({n_gfx} gfx + {n_comp} compute SPIR-V pipelines)...", flush=True)
            res_vk = subprocess.run(vk_cmd, env=vk_env, text=True, capture_output=True, timeout=600)
            print(res_vk.stdout, end="", flush=True)
            if res_vk.stderr:
                print(res_vk.stderr, end="", file=sys.stderr, flush=True)
            if res_vk.returncode != 0:
                raise SystemExit(f"FATAL: V3DV Vulkan trainer failed with rc={res_vk.returncode}!")
            if "LLVM Profile Error" in (res_vk.stdout + res_vk.stderr):
                raise SystemExit("FATAL: LLVM Profile Error detected during V3DV Vulkan training!")
            print(f"[MESA-PGO] V3DV 7.1 Vulkan pass finished in {time.monotonic() - t1:.1f}s!", flush=True)

    if args.smoke_only:
        print("[MESA-SMOKE] Headless V3D 7.1 OpenGL ES 3.1 + Desktop GL 3.1 + V3DV 7.1 Vulkan 1.3 smoke gate PASSED!", flush=True)
        return

    if args.bolt_mode:
        print("[MESA-BOLT] Headless V3D 7.1 + V3DV 7.1 BOLT-22 instrumentation training PASSED!", flush=True)
        return

    profraws = sorted(p for p in glob.glob(str(profraw_dir / "*.profraw")) if os.path.getsize(p) > 0)
    print(f"[MESA-PGO] Collected {len(profraws)} non-empty .profraw files", flush=True)
    if len(profraws) < 1:
        raise SystemExit("FATAL: Zero non-empty .profraw files produced during Mesa PGO training!")

    merged = out_dir / "merged.profdata"
    merge_inputs = list(profraws)
    if args.base_profdata:
        base_p = Path(args.base_profdata).resolve()
        if not base_p.is_file() or base_p.stat().st_size == 0:
            raise SystemExit(f"FATAL: --base-profdata missing or empty: {base_p}")
        # Verify CS-PGO pass actually recorded non-empty counters before merging into Pass-1 base
        cs_only = out_dir / "cs_only.profdata"
        subprocess.run(
            [args.llvm_profdata, "merge", f"-j={os.cpu_count() or 4}", "-o", str(cs_only), *profraws],
            check=True,
        )
        cs_show = subprocess.check_output([args.llvm_profdata, "show", "--showcs", str(cs_only)], text=True)
        print("[MESA-CSPGO] CS-PGO raw summary:\n" + cs_show.strip(), flush=True)
        m_cs = re.search(r"Total functions:\s+(\d+)", cs_show)
        if not m_cs or int(m_cs.group(1)) < 500:
            raise SystemExit(f"FATAL: CS-PGO recorded too few functions ({m_cs.group(1) if m_cs else 0})!")
        merge_inputs = [str(base_p), str(cs_only)]

    subprocess.run(
        [args.llvm_profdata, "merge", f"-j={os.cpu_count() or 4}", "-o", str(merged), *merge_inputs],
        check=True,
    )
    merged_mb = merged.stat().st_size / (1024 * 1024)
    print(f"[MESA-PGO] merged.profdata size: {merged_mb:.2f} MiB", flush=True)
    if merged_mb < 0.5:
        raise SystemExit(f"FATAL: merged.profdata suspiciously small ({merged_mb:.2f} MiB < 0.5 MiB)!")

    show_out = subprocess.check_output(
        [args.llvm_profdata, "show", "--topn=10", str(merged)],
        text=True,
    )
    print(show_out, flush=True)
    m_funcs = re.search(r"Total functions:\s+(\d+)", show_out)
    m_max = re.search(r"Maximum function count:\s+(\d+)", show_out)
    if not m_funcs or int(m_funcs.group(1)) < 1500 or not m_max or int(m_max.group(1)) < 10000:
        raise SystemExit(
            f"FATAL: Mesa PGO profile sanity check failed "
            f"(funcs={m_funcs.group(1) if m_funcs else 0}, max={m_max.group(1) if m_max else 0})!"
        )
    print(f"[MESA-PGO] Verified V3D+V3DV PGO profile: funcs={m_funcs.group(1)}, max={m_max.group(1)}!", flush=True)


if __name__ == "__main__":
    main()
