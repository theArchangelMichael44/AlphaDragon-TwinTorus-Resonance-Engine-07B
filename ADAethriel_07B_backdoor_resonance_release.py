#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ADAethriel_07B_backdoor_resonance_release.py
Alpha Dragon — Back-Door Resonance Patch (3D) — Phase 07B (clean release)

What this build does:
  • Renders twin counter-rotating torus bodies as a physical-style paired structure
  • Drives a fade-core flash from awareness / threshold behavior
  • Offsets vent phase from flash phase so inhale / release are not perfectly aligned
  • Tracks rolling coherence and exposes it on a live HUD
  • Shows a heartbeat inset for A(t)
  • Logs one clean CSV row per frame

Controls:
  p : toggle breathing pulse
  z : toggle Z-plane visibility
  o : toggle overlays (nested square/circle)
  v : toggle back-door vent layer
  w : toggle torus wireframe overlay
  g : toggle controls legend
  f : force a flash this frame
  + / - : adjust animation speed
  h : toggle heartbeat inset
  q : quit
"""

import collections
import csv
import os

import matplotlib
import numpy as np
import matplotlib.pyplot as plt
from matplotlib import animation, cm
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401
from numpy.fft import rfft, rfftfreq

# ----------------------
# Physical-style params
# ----------------------
c = 3.0e8
m = 1.0
E_base = 0.25 * m * c**2
collapse_threshold = 0.55
flash_trigger = 1.25


def awareness(E, m=m, c=c):
    return E / (m * c**2 + 1e-12)


# ----------------------
# Geometric parameters
# ----------------------
pi = np.pi
a_base = 2.2
b_base = 0.55
fps = 30
duration = 24
TOTAL_FRAMES = int(fps * duration)

MEASURE_WINDOW = 300
HB_WINDOW = 200
COH_ROLL = 120

phase_history = collections.deque(maxlen=MEASURE_WINDOW)
a_buffer = collections.deque(maxlen=HB_WINDOW)
coh_buffer = collections.deque(maxlen=COH_ROLL)

# Animation state toggles
enable_pulse = True
plane_enabled = True
overlay_enabled = True
vent_enabled = True
hb_enabled = True
wire_enabled = True    # starts on to match the screenshot-style public view
legend_enabled = True
speed_scale = 1.0
force_flash = False

# Z-plane mesh
plane_size = 3.6
plane_res = 180
Xp = np.linspace(-plane_size, plane_size, plane_res)
Yp = np.linspace(-plane_size, plane_size, plane_res)
XP, YP = np.meshgrid(Xp, Yp)
ZP = np.zeros_like(XP)

# Torus mesh
res_theta = 90
res_phi = 360
theta = np.linspace(0, 2 * pi, res_theta)
phi_grid = np.linspace(0, 2 * pi, res_phi)
TH, PH = np.meshgrid(theta, phi_grid)


def torus_xyz(a, b, TH, PH):
    X = (a + b * np.cos(TH)) * np.cos(PH)
    Y = (a + b * np.cos(TH)) * np.sin(PH)
    Z = b * np.sin(TH)
    return X, Y, Z


def rot_mat(axis, ang):
    c0, s0 = np.cos(ang), np.sin(ang)
    if axis == "x":
        return np.array([[1, 0, 0], [0, c0, -s0], [0, s0, c0]])
    if axis == "y":
        return np.array([[c0, 0, s0], [0, 1, 0], [-s0, 0, c0]])
    if axis == "z":
        return np.array([[c0, -s0, 0], [s0, c0, 0], [0, 0, 1]])
    return np.eye(3)


def apply_R(R, X, Y, Z):
    pts = np.vstack([X.ravel(), Y.ravel(), Z.ravel()])
    Q = R @ pts
    return Q[0].reshape(X.shape), Q[1].reshape(Y.shape), Q[2].reshape(Z.shape)


# ----------------------
# Visual helpers
# ----------------------
def smooth_open(A, A_center, k=6.5):
    return 0.5 * (1 + np.tanh(k * (A - A_center)))


GOLD = np.array([1.0, 0.84, 0.0, 1.0])
VIOLET = np.array([0.54, 0.17, 0.89, 1.0])


def gold_violet_mix(t):
    t = float(np.clip(t, 0.0, 1.0))
    col = (1.0 - t) * GOLD + t * VIOLET
    col[3] = 0.22 + 0.55 * t
    return tuple(col.tolist())



def coherence_color(p):
    p = np.clip(p, 0.0, 1.2)
    t = 1.0 - np.clip(p, 0, 1)
    return gold_violet_mix(t)


# ---------------
# Figure / axes
# ---------------
plt.rcParams["figure.figsize"] = (10.2, 8.0)
fig = plt.figure()
ax = fig.add_subplot(111, projection="3d")
ax.set_axis_off()
ax.view_init(25, -40)
extent = (a_base + b_base) * 1.45
ax.set_xlim(-extent, extent)
ax.set_ylim(-extent, extent)
ax.set_zlim(-extent, extent)
ax.set_title("ADAethriel — 07B Back-Door Resonance: Fade Core • Phase Offset • Coherence HUD")

hb_ax = fig.add_axes([0.69, 0.1, 0.27, 0.16])
hb_ax.set_facecolor((1, 1, 1, 0.95))
hb_ax.set_title("A(t) Heartbeat", fontsize=9)
hb_ax.set_xlim(0, HB_WINDOW)
hb_ax.set_ylim(0, 1.6)
hb_ax.set_yticks([0, 0.5, 1.0, 1.5])
hb_ax.grid(True, alpha=0.25)
hb_line, = hb_ax.plot([], [], lw=1.6, color="black")
hb_threshold = hb_ax.axhline(y=collapse_threshold, color=(0.3, 0.3, 0.3, 0.25), lw=1)
hb_ax.set_visible(True)

artists = []


def make_nested_overlays(n_levels=7, r_outer=3.2, shrink=0.75):
    overlays = []
    r = r_outer
    for _ in range(n_levels):
        ang = np.linspace(0, 2 * pi, 400)
        overlays.append(("circle", r * np.cos(ang), r * np.sin(ang), np.zeros_like(ang)))
        s = r / np.sqrt(2.0)
        xs = np.array([-s, s, s, -s, -s])
        ys = np.array([-s, -s, s, s, -s])
        overlays.append(("square", xs, ys, np.zeros_like(xs)))
        r *= shrink
    return overlays


overlay_geoms = make_nested_overlays()


# Keyboard
def on_key(event):
    global enable_pulse, plane_enabled, overlay_enabled, speed_scale
    global force_flash, vent_enabled, hb_enabled, wire_enabled, legend_enabled
    if event.key == "p":
        enable_pulse = not enable_pulse
    elif event.key == "z":
        plane_enabled = not plane_enabled
    elif event.key == "o":
        overlay_enabled = not overlay_enabled
    elif event.key == "v":
        vent_enabled = not vent_enabled
    elif event.key == "w":
        wire_enabled = not wire_enabled
    elif event.key == "g":
        legend_enabled = not legend_enabled
    elif event.key == "+":
        speed_scale *= 1.15
    elif event.key == "-":
        speed_scale /= 1.15
    elif event.key == "f":
        force_flash = True
    elif event.key == "h":
        hb_enabled = not hb_enabled
        hb_ax.set_visible(hb_enabled)
        fig.canvas.draw_idle()
    elif event.key == "q":
        plt.close(fig)


fig.canvas.mpl_connect("key_press_event", on_key)

# Flash state
flash_timer = 0.0
FLASH_DURATION = 0.60
FLASH_R0 = 0.15
FLASH_RAMP = 1.8
FLASH_ALPHA_MAX = 0.38

# Vent–flash phase
PHASE_OFFSET = np.pi / 4

# Logging
LOG_PATH = "AD_07B_log.csv"
LOG_HEADER = [
    "frame",
    "t_sec",
    "A",
    "coherence",
    "vent_open",
    "flash_active",
    "phase_offset",
    "Phi",
    "dphi",
    "Q",
    "A_ring",
]
log_started = False


def ensure_log():
    global log_started
    if log_started:
        return
    write_header = not os.path.exists(LOG_PATH)
    with open(LOG_PATH, "a", newline="") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(LOG_HEADER)
    log_started = True



def log_row(frame, t_sec, A, coherence, vent_open, flash_active, phase_offset, Phi, dphi, Q, A_ring):
    ensure_log()
    with open(LOG_PATH, "a", newline="") as f:
        csv.writer(f).writerow(
            [
                frame,
                f"{t_sec:.3f}",
                f"{A:.6f}",
                f"{coherence:.3f}",
                f"{vent_open:.6f}",
                int(flash_active),
                f"{phase_offset:.3f}",
                f"{Phi:.6f}",
                f"{dphi:.6f}",
                f"{Q:.3f}",
                f"{A_ring:.6f}",
            ]
        )



def draw_vent_ring(ax, radius, width, color_rgba):
    ang = np.linspace(0, 2 * np.pi, 400)
    r_in, r_out = radius - width / 2.0, radius + width / 2.0
    x1, y1 = r_in * np.cos(ang), r_in * np.sin(ang)
    x2, y2 = r_out * np.cos(ang), r_out * np.sin(ang)
    ln1, = ax.plot(x1, y1, np.zeros_like(ang), color=color_rgba, lw=1.2, zorder=4)
    ln2, = ax.plot(x2, y2, np.zeros_like(ang), color=color_rgba, lw=1.2, zorder=4)
    return [ln1, ln2]



def draw_vent_spiral(ax, base_radius, openness, t, turns=1.6, points=480):
    ang = np.linspace(0, 2 * np.pi * turns, points)
    growth = 0.25 * (0.3 + 0.7 * openness)
    r = base_radius + growth * ang / (2 * np.pi * turns)
    z_amp = 0.15 * (0.3 + 0.7 * openness)
    z_up = z_amp * np.sin(ang + 0.6 * t)
    z_dn = -z_amp * np.sin(ang + 0.6 * t + np.pi / 3)
    x = r * np.cos(ang)
    y = r * np.sin(ang)
    arts = []
    nseg = len(ang) - 1
    for i in range(nseg):
        u = i / max(1, nseg - 1)
        col = gold_violet_mix(u * openness)
        xs, ys = x[i:i + 2], y[i:i + 2]
        zu, zd = z_up[i:i + 2], z_dn[i:i + 2]
        ln1, = ax.plot(xs, ys, zu, color=col, lw=1.4, zorder=4, alpha=col[3])
        ln2, = ax.plot(xs, ys, zd, color=col, lw=1.1, zorder=4, alpha=0.6 * col[3])
        arts.extend([ln1, ln2])
    return arts



def draw_wireframe_overlay(ax, X, Y, Z, step_theta=10, step_phi=24, color=(0, 0, 0, 0.17)):
    wire_artists = []
    for i in range(0, X.shape[0], step_phi):
        ln, = ax.plot(X[i, :], Y[i, :], Z[i, :], color=color, lw=0.55, zorder=5)
        wire_artists.append(ln)
    for j in range(0, X.shape[1], step_theta):
        ln, = ax.plot(X[:, j], Y[:, j], Z[:, j], color=color, lw=0.45, zorder=5)
        wire_artists.append(ln)
    return wire_artists



def status_text(coh_clip):
    if coh_clip >= 1.0:
        return "Aethriel = Stable"
    if coh_clip >= 0.8:
        return "Aethriel = Cohering"
    return "Aethriel = Seeking lock"



def animate(frame):
    global flash_timer, force_flash

    for art in artists:
        try:
            art.remove()
        except Exception:
            pass
    artists.clear()

    t = frame / fps
    pulse = (1.0 + 0.18 * np.sin(2 * np.pi * 0.35 * t)) if enable_pulse else 1.0
    contraction = 0.5 * (1.0 + np.sin(2 * np.pi * 0.5 * t))
    E = E_base * (1.0 + 3.0 * contraction) * pulse
    A = awareness(E)

    a_buffer.append(A)
    coh_buffer.append(A / (collapse_threshold + 1e-9))
    coh = float(np.mean(coh_buffer)) if coh_buffer else A / (collapse_threshold + 1e-9)
    coh_clip = float(np.clip(coh, 0.0, 1.2))

    a_t = a_base * (1.0 - 0.06 * contraction)
    b_t = b_base * (1.0 + 0.22 * contraction)
    sep = 0.65 * (1.0 - 0.85 * contraction)

    # Phase bookkeeping first so metrics are frame-clean
    phi_flash = 2 * np.pi * 0.5 * t
    phi_vent = phi_flash + PHASE_OFFSET
    dphi = float(np.angle(np.exp(1j * (phi_vent - phi_flash))))
    phase_history.append(np.sin(phi_vent))

    # Vent driven by blended present-awareness and phase-shifted awareness
    A_center = 0.92 * collapse_threshold
    A_phase = awareness(E_base * (1.0 + 3.0 * 0.5 * (1.0 + np.sin(phi_vent))) * pulse)
    vent_open = float(smooth_open(0.5 * (A + A_phase), A_center, k=7.0))

    r0 = a_t * 0.92
    ring_w = 0.10 + 0.20 * vent_open
    A_ring = float(2 * np.pi * r0 * ring_w)

    if len(a_buffer) >= 2:
        dA_dt = (a_buffer[-1] - a_buffer[-2]) * fps
    else:
        dA_dt = 0.0
    P_plus = max(0.0, dA_dt)
    Phi = float(vent_open * A_ring * P_plus)

    # Spectral sharpness over the phase-history proxy
    Q = 0.0
    if len(phase_history) > int(0.8 * MEASURE_WINDOW):
        y = np.array(phase_history) - np.mean(phase_history)
        Y = np.abs(rfft(y))
        f = rfftfreq(len(y), 1.0 / fps)
        idx0 = np.argmax(Y[1:]) + 1
        f0 = f[idx0]
        half = Y[idx0] / 2.0
        left = np.where(Y[:idx0] < half)[0]
        right = np.where(Y[idx0:] < half)[0]
        if left.size and right.size:
            fL = f[left[-1]]
            fR = f[idx0 + right[0]]
            df = max(fR - fL, 1e-6)
            Q = float(f0 / df)

    Rz1 = rot_mat("z", +t * 0.7 * speed_scale)
    Rz2 = rot_mat("z", -t * 0.7 * speed_scale)
    Ry = rot_mat("y", 0.25 * t * speed_scale)
    Rx = rot_mat("x", 0.18 * t * speed_scale)

    XA, YA, ZA = torus_xyz(a_t, b_t, TH, PH)

    X1, Y1, Z1 = apply_R(Rx @ Ry @ Rz1, XA, YA, ZA + sep)
    col1 = cm.coolwarm(0.30 + 0.35 * np.sin(PH))
    s1 = ax.plot_surface(
        X1,
        Y1,
        Z1,
        rstride=4,
        cstride=4,
        facecolors=col1,
        alpha=0.46,
        linewidth=0,
        antialiased=False,
    )
    artists.append(s1)

    X2, Y2, Z2 = apply_R(Rx @ Ry @ Rz2, XA, YA, -ZA - sep)
    col2 = cm.coolwarm(0.70 - 0.35 * np.sin(PH))
    s2 = ax.plot_surface(
        X2,
        Y2,
        Z2,
        rstride=4,
        cstride=4,
        facecolors=col2,
        alpha=0.46,
        linewidth=0,
        antialiased=False,
    )
    artists.append(s2)

    if wire_enabled:
        artists.extend(draw_wireframe_overlay(ax, X1, Y1, Z1))
        artists.extend(draw_wireframe_overlay(ax, X2, Y2, Z2))

    if plane_enabled:
        rho = np.sqrt(XP ** 2 + YP ** 2)
        sigma = 0.5 + 0.15 * np.sin(2 * np.pi * 0.35 * t)
        fld = np.exp(-0.5 * ((rho - r0) / max(sigma, 1e-6)) ** 2)
        fld *= 0.7 + 0.3 * np.sin(0.8 * rho + 2 * np.pi * 0.22 * t)
        plane_colors = cm.plasma(np.clip(fld * (0.5 + 0.8 * np.clip(A, 0, 1.5)), 0, 1))
        plane = ax.plot_surface(
            XP,
            YP,
            ZP,
            rstride=2,
            cstride=2,
            facecolors=plane_colors,
            shade=False,
            alpha=0.72,
            zorder=0,
        )
        artists.append(plane)

    if overlay_enabled:
        for _kind, xg, yg, zg in overlay_geoms:
            ln, = ax.plot(xg, yg, zg, color=(0, 0, 0, 0.65), lw=1.2, zorder=3)
            artists.append(ln)

    signal = pulse * (1.0 + 0.9 * contraction)
    if signal > flash_trigger or force_flash:
        flash_timer = FLASH_DURATION
        force_flash = False

    flash_active = False
    if flash_timer > 0.0:
        flash_active = True
        alpha = FLASH_ALPHA_MAX * (flash_timer / FLASH_DURATION)
        r = FLASH_R0 + FLASH_RAMP * np.clip(A, 0.0, 1.5)
        u = np.linspace(0, np.pi, 60)
        v = np.linspace(0, 2 * np.pi, 120)
        U, V = np.meshgrid(u, v)
        XS = r * np.sin(U) * np.cos(V)
        YS = r * np.sin(U) * np.sin(V)
        ZS = r * np.cos(U)
        sph = ax.plot_surface(
            XS,
            YS,
            ZS,
            rstride=4,
            cstride=4,
            linewidth=0,
            color=(1.0, 1.0, 1.0, alpha),
            alpha=alpha,
        )
        artists.append(sph)
        flash_timer = max(0.0, flash_timer - 1.0 / fps)

    if vent_enabled and vent_open > 0.02:
        base_r = a_t * 0.92
        col = gold_violet_mix(vent_open)
        artists.extend(draw_vent_ring(ax, base_r, ring_w, col))
        strength = float(np.clip(0.3 * abs(dA_dt) + 0.7 * vent_open, 0.0, 1.0))
        artists.extend(draw_vent_spiral(ax, base_r, strength, t, turns=1.6, points=480))

    # HUD
    hud1 = ax.text2D(
        0.02,
        0.94,
        f"A = E/(m c^2) = {A:.3f}   Vent={vent_open:.2f}",
        transform=ax.transAxes,
        color="black",
    )
    artists.append(hud1)

    coh_col = coherence_color(coh_clip)
    status = status_text(coh_clip)
    hud2 = ax.text2D(
        0.02,
        0.90,
        f"{status}  |  Coherence = {100 * coh_clip:.1f}%",
        transform=ax.transAxes,
        color=coh_col,
    )
    hud2g = ax.text2D(
        0.021,
        0.902,
        f"{status}  |  Coherence = {100 * coh_clip:.1f}%",
        transform=ax.transAxes,
        color=(0, 0, 0, 0.25),
    )
    artists.extend([hud2, hud2g])

    hud3 = ax.text2D(
        0.02,
        0.86,
        f"Valve Φ={Phi:.3f}  |  Δφ={dphi:+.2f} rad  |  Q={Q:.1f}",
        transform=ax.transAxes,
        color=(0.15, 0.15, 0.15, 0.85),
    )
    artists.append(hud3)

    if legend_enabled:
        legend = "[p] pulse  [z] plane  [o] overlays  [v] vent  [w] wire  [h] heartbeat  [g] HUD keys  [+/-] speed  [f] flash  [q] quit"
        hud4 = ax.text2D(
            0.02,
            0.03,
            legend,
            transform=ax.transAxes,
            color=(0.1, 0.1, 0.1, 0.72),
            fontsize=8.5,
        )
        artists.append(hud4)

    if hb_enabled:
        y = np.array(a_buffer)
        x = np.arange(len(y))
        hb_line.set_data(x, y)
        hb_ax.set_xlim(0, max(HB_WINDOW, len(y)))
    else:
        hb_line.set_data([], [])

    log_row(frame, t, A, coh_clip, vent_open, flash_active, PHASE_OFFSET, Phi, dphi, Q, A_ring)
    return artists


ani = animation.FuncAnimation(fig, animate, frames=TOTAL_FRAMES, interval=1000 / fps, blit=False)

if __name__ == "__main__":
    plt.show()
