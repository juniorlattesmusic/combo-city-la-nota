#!/usr/bin/env python3
"""
YO TENGO UN COMBO: COMBO CITY
Plataformas arcade en un solo archivo. Requisito:  pip install pygame

  python combo_city_la_nota.py
  python combo_city_la_nota.py --musica "C:/ruta/LA NOTA.mp3" --bpm 96 --offset 0.25

--bpm    pulsos por minuto de la canción (o pulsa T al ritmo durante el juego)
--offset segundos hasta el primer golpe de la canción
"""
import argparse
import array
import math
import os
import random
import sys
import unicodedata
from pathlib import Path

import pygame

# ======================================================================
#  CONFIGURACIÓN
# ======================================================================
WIDTH, HEIGHT, FPS = 1024, 600, 60
GROUND_Y = 520
DEFAULT_BPM = 100
MAX_LIVES = 5
MAX_MULT = 32
AUDIO_EXT = (".ogg", ".mp3", ".wav", ".flac")

WHITE, BLACK = (255, 255, 255), (10, 8, 25)
CYAN, MAGENTA, YELLOW = (0, 235, 255), (255, 40, 170), (255, 230, 40)
GREEN, PURPLE, RED = (110, 240, 60), (150, 60, 230), (240, 30, 60)
CANDY = [RED, YELLOW, CYAN, MAGENTA, GREEN, PURPLE]
LOGO_BLUE = (42, 147, 192)

# Personajes: añade aquí estadísticas nuevas
HEROES = [
    dict(name="Junior", color=(0, 200, 255), skin=(166, 108, 70), hair=(20, 12, 8),
         speed=6.4, jump=-13.8, gravity=0.72, cooldown=14,
         info="Ágil · ráfaga de combo (J) · sprint rítmico (K)"),
    dict(name="Cremita", color=(255, 60, 160), skin=(242, 200, 170), hair=(120, 75, 35),
         speed=5.4, jump=-14.6, gravity=0.78, cooldown=34,
         info="Potente · onda de fiesta (J) · embestida (K)"),
    dict(name="Jhonja", color=(255, 215, 30), skin=(190, 130, 85), hair=(35, 18, 10),
         speed=5.8, jump=-13.4, gravity=0.62, cooldown=24,
         info="Flota (mantén salto) · pulso (J) · impulso vertical (K)"),
]

# FASES: para crear una nueva basta con añadir otro diccionario
#   length = largo en píxeles · danger = frecuencia de enemigos
#   pits = probabilidad de hueco · boss = jefe al final
PHASES = [
    dict(name="CALLE NEÓN", length=9000, danger=0.45, pits=0.10, seed=11,
         sky=((24, 40, 120), (42, 147, 192)), boss=False),
    dict(name="AZOTEAS DE COMBO CITY", length=11000, danger=0.65, pits=0.28, seed=23,
         sky=((18, 10, 60), (110, 45, 160)), boss=False),
    dict(name="LA NOTA: EL GRAN BAJÓN", length=9500, danger=0.75, pits=0.20, seed=37,
         sky=((8, 14, 55), (25, 100, 170)), boss=True),
]


# ======================================================================
#  AUDIO Y RITMO
# ======================================================================
def normalize(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join("".join(c if c.isalnum() else " " for c in text.lower()).split())


def documents_dirs():
    home = Path.home()
    bases = [home] + [p for p in home.glob("OneDrive*") if p.is_dir()]
    found = [b / n for b in bases for n in ("Documents", "Documentos")]
    if os.name == "nt":  # carpeta real aunque Windows la haya movido
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)
            found.insert(0, Path(buf.value))
        except (OSError, AttributeError):
            pass
    found += [home / "Music", home / "Música"]
    return found


def find_song():
    """Busca 'LA NOTA' junto al script y en Documentos (hasta 4 niveles)."""
    candidates = []
    roots = [Path(__file__).resolve().parent] + documents_dirs()
    seen = set()
    for order, root in enumerate(roots):
        if not root.is_dir() or root.resolve() in seen:
            continue
        seen.add(root.resolve())
        for folder, subdirs, files in os.walk(root):
            depth = len(Path(folder).relative_to(root).parts)
            if depth >= 4:
                subdirs[:] = []
            subdirs[:] = [d for d in subdirs if not d.startswith(".")]
            for f in files:
                stem, ext = os.path.splitext(f)
                name = normalize(stem)
                if ext.lower() not in AUDIO_EXT or " la nota " not in f" {name} ":
                    continue
                score = (name != "la nota",          # nombre exacto primero
                         "oculta" in name,           # no confundir con el otro juego
                         "documentos" not in normalize(folder), order, len(name))
                candidates.append((score, os.path.join(folder, f)))
    return [path for _, path in sorted(candidates)]


class Audio:
    def __init__(self, song=None, bpm=DEFAULT_BPM, offset=0.0):
        self.bpm, self.offset = bpm, offset
        self.ok = pygame.mixer.get_init() is not None
        self.muted = False
        self.using_file = False
        self.song_name = "sin audio"
        self.ticks = 0.0
        self.taps = []
        self.sfx = {}
        self.loop = None
        if not self.ok:
            return
        pygame.mixer.set_num_channels(16)
        pygame.mixer.set_reserved(1)
        for path in ([song] if song else find_song()):
            try:
                pygame.mixer.music.load(path)
                self.using_file = True
                self.song_name = os.path.basename(path)
                break
            except pygame.error as err:
                print(f"No se pudo cargar {path}: {err}")
        if not self.using_file:
            self.song_name = "sintetizador (no encuentro LA NOTA)"
            self.loop = self._make_loop()
        print("Música:", self.song_name)
        self._make_sfx()

    # ---------- síntesis ----------
    def _sound(self, samples):
        _, _, channels = pygame.mixer.get_init()
        buf = array.array("h")
        for s in samples:
            v = int(max(-1.0, min(1.0, s)) * 32000)
            for _ in range(channels):
                buf.append(v)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def _tone(self, f0, f1, dur, vol, square=False, noise=0.0):
        rate = pygame.mixer.get_init()[0]
        n, phase = int(rate * dur), 0.0
        for i in range(n):
            k = i / n
            phase += 2 * math.pi * (f0 + (f1 - f0) * k) / rate
            s = math.sin(phase)
            if square:
                s = 0.6 if s > 0 else -0.6
            s = s * (1 - noise) + random.uniform(-1, 1) * noise
            yield s * vol * (1 - k) * min(1.0, i / 60)

    def _make_sfx(self):
        specs = {
            "candy": (880, 1320, .09, .25, False, 0.0),
            "mega": (440, 1760, .35, .35, True, 0.0),
            "jump": (220, 440, .10, .18, False, 0.0),
            "shot": (900, 300, .08, .15, True, 0.1),
            "wave": (160, 40, .30, .50, False, 0.35),
            "kill": (600, 90, .15, .30, False, 0.25),
            "hurt": (200, 60, .35, .40, True, 0.1),
            "win": (523, 1047, .60, .35, True, 0.0),
        }
        for key, spec in specs.items():
            self.sfx[key] = self._sound(self._tone(*spec))

    def _make_loop(self):
        """Base rítmica original de 4 compases, por si falta el archivo."""
        rate = pygame.mixer.get_init()[0]
        step = int(rate * 60 / self.bpm / 2)  # corcheas
        mix = [0.0] * (step * 32)

        def add(pos, gen, gain=1.0):
            for i, s in enumerate(gen):
                mix[(pos + i) % len(mix)] += s * gain

        bass = [55.0, 43.65, 65.41, 49.0]               # La, Fa, Do, Sol
        chords = [(440, 523, 659), (349, 440, 523), (523, 659, 784), (392, 494, 587)]
        for i in range(32):
            bar, pos = i // 8, i * step
            if i % 2 == 0:
                add(pos, self._tone(150, 40, .14, .55))              # bombo
                if i % 4 == 2:
                    add(pos, self._tone(200, 180, .10, .22, noise=.9))  # caja
            else:
                add(pos, self._tone(8000, 8000, .03, .10, noise=1.0))   # charles
            if i % 8 in (0, 3, 5, 6):
                add(pos, self._tone(bass[bar] * 2, bass[bar] * 2, .22, .28, True))
            note = chords[bar][(i * 2) % 3]
            add(pos, self._tone(note, note, .16, .12))
        return self._sound(mix)

    # ---------- control ----------
    def play(self, name):
        if self.ok and not self.muted and name in self.sfx:
            self.sfx[name].play()

    def start(self):
        self.ticks = 0.0
        if not self.ok:
            return
        if self.using_file:
            pygame.mixer.music.play(-1)
            pygame.mixer.music.set_volume(0 if self.muted else 0.85)
        else:
            ch = pygame.mixer.Channel(0)
            ch.play(self.loop, loops=-1)
            ch.set_volume(0 if self.muted else 0.7)

    def pause(self, state):
        if self.ok:
            if state:
                pygame.mixer.pause()
                pygame.mixer.music.pause()
            else:
                pygame.mixer.unpause()
                pygame.mixer.music.unpause()

    def toggle_mute(self):
        self.muted = not self.muted
        if self.ok:
            pygame.mixer.music.set_volume(0 if self.muted else 0.85)
            pygame.mixer.Channel(0).set_volume(0 if self.muted else 0.7)

    def tap(self):
        """Calibra BPM y primer golpe pulsando T al ritmo (4 veces o más)."""
        now = self.time()
        if self.taps and now - self.taps[-1] > 2.0:
            self.taps = []
        self.taps = (self.taps + [now])[-8:]
        if len(self.taps) >= 4:
            period = (self.taps[-1] - self.taps[0]) / (len(self.taps) - 1)
            if 0.25 < period < 1.5:
                self.bpm = 60 / period
                self.offset = self.taps[-1] % period
                print(f"Ritmo calibrado: --bpm {self.bpm:.1f} --offset {self.offset:.2f}")

    def update(self):
        self.ticks += 1 / FPS

    def time(self):
        if self.ok and self.using_file:
            pos = pygame.mixer.music.get_pos()
            if pos >= 0:
                return pos / 1000
        return self.ticks

    def beat(self):
        """(número de pulso, intensidad 1→0 dentro del pulso)."""
        b = max(0.0, self.time() - self.offset) * self.bpm / 60
        return int(b), (1 - (b % 1)) ** 3

    def on_beat(self):
        b = max(0.0, self.time() - self.offset) * self.bpm / 60
        return min(b % 1, 1 - b % 1) < 0.18


# ======================================================================
#  GRÁFICOS
# ======================================================================
_fonts, _texts, _pops, _glows = {}, {}, {}, {}


def font(size):
    if size not in _fonts:
        _fonts[size] = pygame.font.Font(None, size)
    return _fonts[size]


def text(surf, msg, size, color, pos, center=False, shadow=True):
    key = (msg, size, color, shadow)
    img = _texts.get(key)
    if img is None:
        if len(_texts) > 400:
            _texts.clear()
        front = font(size).render(msg, True, color)
        img = pygame.Surface((front.get_width() + 3, front.get_height() + 3), pygame.SRCALPHA)
        if shadow:
            img.blit(font(size).render(msg, True, BLACK), (3, 3))
        img.blit(front, (0, 0))
        _texts[key] = img
    surf.blit(img, img.get_rect(center=pos) if center else pos)


def rainbow_text(surf, msg, size, center, t):
    f = font(size)
    x = center[0] - f.size(msg)[0] // 2
    for i, ch in enumerate(msg):
        y = center[1] - f.get_height() // 2 + int(math.sin(t * 5 + i * 0.6) * 5)
        outline = f.render(ch, True, BLACK)
        for dx, dy in ((-4, 0), (4, 0), (0, -4), (0, 4), (4, 4), (-3, -3), (3, -3), (-3, 3)):
            surf.blit(outline, (x + dx, y + dy))
        surf.blit(f.render(ch, True, CANDY[(i + int(t * 4)) % len(CANDY)]), (x, y))
        x += f.size(ch)[0]


def glow(color, radius):
    key = (color, radius)
    if key not in _glows:
        s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        for r in range(radius, 0, -3):
            pygame.draw.circle(s, (*color, int(90 * (1 - r / radius)) + 4), (radius, radius), r)
        _glows[key] = s
    return _glows[key]


def swirl(surf, center, radius, colors, angle=0.0):
    """Disco de caramelo en espiral."""
    cx, cy = center
    pygame.draw.circle(surf, BLACK, center, radius + 3)
    arms = len(colors)
    wedge = 2 * math.pi / arms

    def point(th, k):
        return (cx + math.cos(th) * radius * k, cy + math.sin(th) * radius * k)

    for a, color in enumerate(colors):
        start = angle + a * wedge
        pts = [point(start + k / 16 * 4.2, k / 16) for k in range(17)]
        pts += [point(start + 4.2 + wedge * j / 5, 1) for j in range(1, 6)]   # borde
        pts += [point(start + wedge + k / 16 * 4.2, k / 16) for k in range(15, -1, -1)]
        pygame.draw.polygon(surf, color, pts)
    pygame.draw.circle(surf, WHITE, (cx - radius // 3, cy - radius // 3), max(2, radius // 6))


def lollipop_frames(kind):
    """12 fotogramas giratorios por tipo, generados una sola vez."""
    if kind not in _pops:
        radius, colors = {
            "normal": (15, [RED, WHITE, YELLOW, CYAN, MAGENTA, GREEN]),
            "acid": (19, [GREEN, BLACK, CYAN, YELLOW, GREEN, CYAN]),
            "mega": (25, [MAGENTA, YELLOW, CYAN, RED, PURPLE, WHITE]),
        }[kind]
        frames = []
        for i in range(12):
            s = pygame.Surface((radius * 2 + 8, radius * 2 + 30), pygame.SRCALPHA)
            cx = radius + 4
            pygame.draw.line(s, BLACK, (cx, cx), (cx - 7, radius * 2 + 28), 7)
            pygame.draw.line(s, WHITE, (cx, cx), (cx - 7, radius * 2 + 27), 3)
            swirl(s, (cx, cx), radius, colors, i * math.pi / 18)
            frames.append(s)
        _pops[kind] = frames
    return _pops[kind]


def smooth(points, steps=8):
    """Curva cerrada Catmull-Rom; las comisuras (y == 0) quedan en pico."""
    out, n = [], len(points)
    for i in range(n):
        p0, p1, p2, p3 = (points[(i + j - 1) % n] for j in range(4))
        if p1[1] == 0:
            p0 = p1
        if p2[1] == 0:
            p3 = p2
        for s in range(steps):
            u = s / steps
            out.append(tuple(
                0.5 * (2 * p1[k] + (p2[k] - p0[k]) * u
                       + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * u * u
                       + (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * u ** 3)
                for k in (0, 1)))
    return out


def draw_logo(surf, t):
    """Labios, piruleta y título, inspirados en la portada."""
    cx, cy = WIDTH // 2, 150
    lip, dark = (125, 45, 75), (45, 12, 35)
    upper = [(-190, 0), (-130, -55), (-60, -100), (0, -72), (60, -100), (130, -55),
             (190, 0), (100, -25), (0, -18), (-100, -25)]
    lower = [(-190, 0), (-100, 30), (0, 40), (100, 30), (190, 0), (135, 75),
             (60, 112), (-40, 112), (-135, 70)]
    mouth = [(-170, 0), (-90, -30), (0, -20), (90, -30), (170, 0), (90, 36), (-90, 36)]
    pygame.draw.polygon(surf, dark, [(cx + x, cy + y) for x, y in smooth(mouth)])
    for i in range(-3, 3):
        pygame.draw.rect(surf, (245, 242, 232), (cx + i * 40 + 2, cy - 26, 37, 30), border_radius=8)
    pygame.draw.ellipse(surf, (215, 85, 90), (cx + 35, cy - 35, 100, 55))
    pygame.draw.ellipse(surf, dark, (cx + 35, cy - 35, 100, 55), 4)
    for shape in (upper, lower):
        pts = [(cx + x, cy + y) for x, y in smooth(shape)]
        pygame.draw.polygon(surf, lip, pts)
        pygame.draw.polygon(surf, dark, pts, 6)
    pygame.draw.arc(surf, (200, 130, 160), (cx - 80, cy + 30, 170, 65), 3.8, 5.6, 7)
    lx, ly = cx - 105, cy + 22
    pygame.draw.line(surf, BLACK, (lx, ly), (lx - 120, ly + 260), 14)
    pygame.draw.line(surf, WHITE, (lx, ly), (lx - 120, ly + 260), 7)
    swirl(surf, (lx, ly), 72, [RED, YELLOW, CYAN, MAGENTA, GREEN, WHITE], t * 1.5)
    rainbow_text(surf, "YO TENGO UN", 78, (cx, 280), t)
    rainbow_text(surf, "COMBO", 170, (cx, 362), t + 0.7)


def draw_hero(surf, x, bottom, idx, facing, crouch, t, moving):
    """Avatar de 34x70 (42 agachado) apoyado en (x centro, bottom)."""
    h = HEROES[idx]
    top = bottom - (42 if crouch else 70)
    head_y = top + 14
    step = int(math.sin(t * 16) * 7) if moving else 0
    pants = [(35, 40, 80), (35, 35, 40), (30, 60, 110)][idx]
    leg_top = bottom - (10 if crouch else 24)
    for side, swing in ((-1, step), (1, -step)):
        pygame.draw.line(surf, pants, (x + side * 6, leg_top), (x + side * 7 + swing, bottom - 4), 8)
        pygame.draw.ellipse(surf, WHITE, (x + side * 7 + swing - 7, bottom - 8, 15, 8))
    body = pygame.Rect(x - 14, head_y + 9, 28, max(12, leg_top - head_y - 7))
    pygame.draw.rect(surf, h["color"], body, border_radius=8)
    pygame.draw.rect(surf, BLACK, body, 2, border_radius=8)
    pygame.draw.line(surf, h["skin"], (x, body.y + 6), (x + facing * 21, body.y + 13 - step // 2), 6)
    pygame.draw.circle(surf, BLACK, (x, head_y), 15)
    pygame.draw.circle(surf, h["skin"], (x, head_y), 13)
    if idx == 0:      # Junior: rizos cortos y cadena
        for dx in (-9, -3, 3, 9):
            pygame.draw.circle(surf, h["hair"], (x + dx, head_y - 11), 5)
        pygame.draw.arc(surf, YELLOW, (x - 8, body.y - 5, 16, 14), 3.14, 6.28, 2)
    elif idx == 1:    # Cremita: tupé y gafas
        pygame.draw.ellipse(surf, h["hair"], (x - 13, head_y - 18, 27, 12))
        pygame.draw.circle(surf, h["hair"], (x + facing * 8, head_y - 14), 7)
        pygame.draw.rect(surf, BLACK, (x - 10, head_y - 4, 21, 6), border_radius=3)
    else:             # Jhonja: gorra
        pygame.draw.ellipse(surf, MAGENTA, (x - 14, head_y - 18, 28, 15))
        pygame.draw.rect(surf, MAGENTA, (x + (2 if facing > 0 else -20), head_y - 11, 18, 5))
    if idx != 1:
        for dx in (-5, 5):
            pygame.draw.circle(surf, BLACK, (x + dx + facing * 2, head_y - 1), 2)
    pygame.draw.arc(surf, BLACK, (x - 6 + facing * 2, head_y, 12, 9), 3.5, 5.9, 2)


class City:
    """Fondo pre-renderizado con parallax; las luces laten con la música."""

    def __init__(self, phase):
        rng = random.Random(phase["seed"])
        top, bottom = phase["sky"]
        self.sky = pygame.Surface((WIDTH, HEIGHT))
        for y in range(HEIGHT):
            k = y / HEIGHT
            self.sky.fill([int(a + (b - a) * k) for a, b in zip(top, bottom)], (0, y, WIDTH, 1))
        for _ in range(80):
            self.sky.fill(WHITE, (rng.randrange(WIDTH), rng.randrange(220), 2, 2))
        swirl(self.sky, (860, 105), 46, [(255, 250, 200), (255, 190, 220), (190, 240, 255)])
        self.layers, self.lights = [], []
        for factor, shade, low, high in ((0.15, (28, 30, 85), 150, 330), (0.4, (16, 14, 48), 90, 250)):
            layer = pygame.Surface((WIDTH * 2, HEIGHT), pygame.SRCALPHA)
            lights, x = [], 0
            while x < WIDTH * 2:
                w = min(rng.randint(70, 140), WIDTH * 2 - x)
                h = rng.randint(low, high)
                y = GROUND_Y - h
                neon = rng.choice((CYAN, MAGENTA, YELLOW))
                layer.fill(shade, (x, y, w - 6, h))
                layer.fill(neon, (x, y, w - 6, 3))
                for wy in range(y + 14, GROUND_Y - 20, 24):
                    for wx in range(x + 9, x + w - 22, 20):
                        r = rng.random()
                        if r < 0.28:
                            layer.fill((255, 222, 130) if r < 0.2 else neon, (wx, wy, 9, 12))
                        elif r < 0.31:
                            lights.append((wx, wy, neon))
                x += w
            self.layers.append((factor, layer))
            self.lights.append(lights)

    def draw(self, surf, cam, pulse, beat):
        surf.blit(self.sky, (0, 0))
        for i, (factor, layer) in enumerate(self.layers):
            shift = int(cam * factor) % (WIDTH * 2)
            surf.blit(layer, (-shift, 0))
            surf.blit(layer, (WIDTH * 2 - shift, 0))
            for n, (x, y, color) in enumerate(self.lights[i]):
                sx = (x - shift) % (WIDTH * 2)
                if sx < WIDTH and (n + beat) % 3:
                    grow = int(pulse * 4)
                    surf.fill(color, (sx - grow // 2, y - grow // 2, 9 + grow, 12 + grow))
        # rótulo de neón
        sx = 700 - (cam * 0.4) % (WIDTH + 500)
        if sx > -260:
            color = (CYAN, MAGENTA, YELLOW)[beat % 3]
            pygame.draw.rect(surf, BLACK, (sx, 190, 230, 46), border_radius=10)
            pygame.draw.rect(surf, color, (sx, 190, 230, 46), 2 + int(pulse * 3), border_radius=10)
            text(surf, "COMBO CITY", 44, color, (sx + 115, 214), center=True)


# ======================================================================
#  MUNDO
# ======================================================================
class Lollipop:
    def __init__(self, x, y, kind="normal"):
        self.x, self.y, self.kind = x, y, kind

    @property
    def rect(self):
        r = {"normal": 17, "acid": 21, "mega": 27}[self.kind]
        return pygame.Rect(self.x - r, self.y - r, r * 2, r * 2)


class Enemy:
    """kind: bajon (pisar), dron (agacharse), sombra (salta), jefe."""
    SIZE = {"bajon": (42, 34), "dron": (46, 24), "sombra": (36, 50), "jefe": (150, 150)}

    def __init__(self, kind, x, y, speed=1.4):
        w, h = self.SIZE[kind]
        self.kind, self.speed = kind, speed
        self.x, self.base, self.y = float(x), y, float(y)
        self.w, self.h = w, h
        self.hp = self.max_hp = {"jefe": 60, "sombra": 2}.get(kind, 1)
        self.t = random.random() * 6
        self.vy = 0.0
        self.home = x
        self.hit_flash = 0

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.w / 2), int(self.y - self.h), self.w, self.h)

    def update(self):
        self.t += 1 / FPS
        self.hit_flash = max(0, self.hit_flash - 1)
        if self.kind == "jefe":
            self.x = self.home + math.sin(self.t * 0.8) * 110
            self.y = self.base - 40 - abs(math.sin(self.t * 1.7)) * 90
            return
        self.x -= self.speed
        if self.kind == "dron":
            self.y = self.base + math.sin(self.t * 4) * 3
        elif self.kind == "sombra":
            self.vy += 0.5
            self.y += self.vy
            if self.y >= self.base:
                self.y = self.base
                self.vy = -9 if int(self.t * 60) % 90 < 2 else 0

    def draw(self, surf, cam, pulse):
        r = self.rect.move(-cam, 0)
        flash = self.hit_flash > 0
        if self.kind == "dron":
            body = WHITE if flash else (90, 95, 130)
            pygame.draw.ellipse(surf, body, r)
            pygame.draw.ellipse(surf, BLACK, r, 3)
            for px in (r.left, r.right):
                half = 6 + int(abs(math.sin(self.t * 30)) * 12)
                pygame.draw.line(surf, CYAN, (px - half, r.top - 2), (px + half, r.top - 2), 3)
            pygame.draw.circle(surf, RED, r.center, 6 + int(pulse * 2))
            return
        color = {"bajon": (105, 60, 150), "sombra": (30, 20, 55), "jefe": (70, 25, 100)}[self.kind]
        if flash:
            color = WHITE
        if self.kind == "jefe":
            surf.blit(glow(PURPLE, 130), (r.centerx - 130, r.centery - 130))
            for i in range(8):
                a = i * math.pi / 4 + self.t
                end = (r.centerx + math.cos(a) * (95 + pulse * 20),
                       r.centery + math.sin(a) * (95 + pulse * 20))
                pygame.draw.line(surf, color, r.center, end, 14)
        pygame.draw.ellipse(surf, color, r)
        pygame.draw.ellipse(surf, BLACK, r, 3)
        eye = max(4, r.w // 10)
        for side in (-1, 1):
            ex, ey = r.centerx + side * r.w // 5, r.y + r.h // 3
            pygame.draw.circle(surf, YELLOW if self.kind != "bajon" else WHITE, (ex, ey), eye)
            pygame.draw.circle(surf, BLACK, (ex - 2, ey + 1), eye // 2)
            pygame.draw.line(surf, BLACK, (ex - side * eye, ey - eye - 3),
                             (ex + side * eye, ey - eye + 2), 3)
        pygame.draw.arc(surf, BLACK, (r.centerx - r.w // 5, r.y + r.h * 0.62, r.w * 0.4, r.h * 0.3),
                        0.3, 2.8, 3)


class Shot:
    def __init__(self, x, y, vx, vy, radius, color, pierce=False, life=70, hostile=False):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.radius, self.color, self.pierce = radius, color, pierce
        self.life, self.hostile = life, hostile
        self.hits = set()

    @property
    def rect(self):
        r = int(self.radius)
        return pygame.Rect(int(self.x) - r, int(self.y) - r, r * 2, r * 2)

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.life -= 1
        if self.pierce and not self.hostile:
            self.radius = min(30, self.radius + 0.35)

    def draw(self, surf, cam):
        pos = (int(self.x - cam), int(self.y))
        if self.hostile:
            pygame.draw.circle(surf, PURPLE, pos, int(self.radius))
            pygame.draw.circle(surf, BLACK, pos, int(self.radius) // 2)
        elif self.pierce:
            pygame.draw.circle(surf, self.color, pos, int(self.radius), 4)
            pygame.draw.circle(surf, WHITE, pos, int(self.radius * 0.5), 2)
        else:   # nota musical
            pygame.draw.ellipse(surf, self.color, (pos[0] - 7, pos[1] - 3, 13, 10))
            pygame.draw.line(surf, self.color, (pos[0] + 4, pos[1]), (pos[0] + 4, pos[1] - 18), 3)
            pygame.draw.line(surf, self.color, (pos[0] + 4, pos[1] - 18), (pos[0] + 11, pos[1] - 11), 3)


class Level:
    """Genera la fase por tramos. La semilla la hace igual en cada partida."""

    def __init__(self, phase):
        self.phase = phase
        rng = random.Random(phase["seed"])
        self.length = phase["length"]
        self.grounds, self.platforms, self.crates, self.bars = [], [], [], []
        self.pops, self.enemies = [], []
        start, x = 0, 700
        end = self.length - 900
        n = 0
        while x < end:
            roll = rng.random()
            if rng.random() < phase["pits"] and n > 0:
                gap = rng.randint(90, 140)
                self.grounds.append((start, x))
                self._arc(x, gap)
                start = x + gap
                x = start + 180
            if roll < 0.40:
                self._stairs(rng, x)
                width = 620
            elif roll < 0.55:
                crate = pygame.Rect(x + 220, GROUND_Y - rng.choice((60, 90)), 52, 0)
                crate.height = GROUND_Y - crate.y
                self.crates.append([crate, 5])
                self._row(x + 40, GROUND_Y - 40, 3)
                self.pops.append(Lollipop(crate.centerx, crate.y - 70))
                width = 420
            elif roll < 0.70:
                self.bars.append(pygame.Rect(x + 180, GROUND_Y - 250, 120, 198))
                self._row(x + 190, GROUND_Y - 20, 3)
                width = 450
            else:
                self._row(x + 60, GROUND_Y - rng.choice((45, 110)), 6)
                width = 400
            if rng.random() < phase["danger"]:
                kind = rng.choice(("bajon", "bajon", "dron", "sombra"))
                y = GROUND_Y - 50 if kind == "dron" else GROUND_Y
                self.enemies.append(Enemy(kind, x + width, y, rng.uniform(1.0, 2.0)))
            x += width
            n += 1
            if n % 4 == 2:
                self.pops.append(Lollipop(x - 40, GROUND_Y - 130, "acid"))
            if n % 7 == 5:
                self.pops.append(Lollipop(x - 60, GROUND_Y - 210, "mega"))
        self.grounds.append((start, self.length + WIDTH))
        self.boss = None
        if phase["boss"]:
            self.boss = Enemy("jefe", self.length - 380, GROUND_Y)
            self.enemies.append(self.boss)
        self.goal = pygame.Rect(self.length - 120, GROUND_Y - 150, 80, 150)

    def _row(self, x, y, count):
        self.pops += [Lollipop(x + i * 48, y) for i in range(count)]

    def _arc(self, x, gap):
        for i in range(3):
            self.pops.append(Lollipop(x + gap * (i + 0.5) / 3, GROUND_Y - (90, 130, 90)[i]))

    def _stairs(self, rng, x):
        heights = [105, 205, rng.choice((290, 110))]
        for i, h in enumerate(heights):
            plat = pygame.Rect(x + i * 190, GROUND_Y - h, 140, 18)
            self.platforms.append(plat)
            self._row(plat.x + 22, plat.y - 30, 3)

    def over_ground(self, left, right):
        return any(right > a and left < b for a, b in self.grounds)

    def draw(self, surf, cam, pulse):
        view = pygame.Rect(cam - 80, -200, WIDTH + 160, HEIGHT + 400)
        for x in range(cam // 420 * 420, cam + WIDTH + 420, 420):   # farolas
            sx = x - cam + 130
            pygame.draw.line(surf, (35, 35, 65), (sx, GROUND_Y), (sx, GROUND_Y - 190), 6)
            surf.blit(glow(YELLOW, 45), (sx - 45, GROUND_Y - 235))
            pygame.draw.circle(surf, YELLOW, (sx, GROUND_Y - 190), 8 + int(pulse * 3))
        for a, b in self.grounds:
            if b < view.left or a > view.right:
                continue
            r = pygame.Rect(a - cam, GROUND_Y, b - a, HEIGHT - GROUND_Y)
            surf.fill((30, 26, 50), r)
            surf.fill(CYAN, (r.x, r.y, r.w, 4 + int(pulse * 4)))
            for x in range(max(a, cam - cam % 90), min(b - 40, cam + WIDTH + 90), 90):
                surf.fill(YELLOW, (x - cam, GROUND_Y + 40, 45, 6))
        for p in self.platforms:
            if view.colliderect(p):
                r = p.move(-cam, 0)
                for leg in (r.x + 14, r.right - 18):
                    surf.fill((40, 30, 75), (leg, r.bottom, 4, 14))
                pygame.draw.rect(surf, (55, 35, 100), r, border_radius=6)
                pygame.draw.rect(surf, MAGENTA, r, 2 + int(pulse * 2), border_radius=6)
        for crate, hp in self.crates:
            if view.colliderect(crate):
                r = crate.move(-cam, 0)
                pygame.draw.rect(surf, (45, 45, 60), r, border_radius=5)
                pygame.draw.rect(surf, RED, r, 3, border_radius=5)
                pygame.draw.line(surf, RED, r.topleft, r.bottomright, 3)
                text(surf, "MUTE", 22, WHITE, (r.centerx, r.y + 14), center=True)
                for i in range(hp):
                    surf.fill(YELLOW, (r.x + 5 + i * 9, r.bottom - 9, 6, 4))
        for bar in self.bars:
            if view.colliderect(bar):
                r = bar.move(-cam, 0)
                pygame.draw.line(surf, (60, 60, 90), (r.x + 8, 0), (r.x + 8, r.y), 3)
                pygame.draw.line(surf, (60, 60, 90), (r.right - 8, 0), (r.right - 8, r.y), 3)
                pygame.draw.rect(surf, BLACK, r, border_radius=8)
                pygame.draw.rect(surf, RED, r, 3 + int(pulse * 3), border_radius=8)
                text(surf, "BAJÓN", 36, RED, (r.centerx, r.centery), center=True)
                text(surf, "- agáchate -", 22, WHITE, (r.centerx, r.bottom - 20), center=True)


# ======================================================================
#  JUGADOR
# ======================================================================
class Player:
    def __init__(self):
        self.hero = 0
        self.x, self.y = 120.0, float(GROUND_Y)   # centro y pies
        self.vx_extra, self.vy = 0.0, 0.0
        self.facing, self.jumps = 1, 0
        self.crouch, self.on_ground, self.moving = False, True, False
        self.cooldown = self.special_cd = self.dash = 0
        self.invuln, self.drop = 60, 0
        self.safe_x = self.x

    @property
    def stats(self):
        return HEROES[self.hero]

    @property
    def rect(self):
        h = 42 if self.crouch else 70
        return pygame.Rect(int(self.x) - 17, int(self.y) - h, 34, h)

    def jump(self, audio):
        if self.jumps < 2:
            self.vy = self.stats["jump"] * (1.0 if self.jumps == 0 else 0.88)
            self.jumps += 1
            self.on_ground = False
            audio.play("jump")

    def update(self, keys, level, fever):
        for name in ("cooldown", "special_cd", "dash", "invuln", "drop"):
            setattr(self, name, max(0, getattr(self, name) - 1))
        left = keys[pygame.K_a] or keys[pygame.K_LEFT]
        right = keys[pygame.K_d] or keys[pygame.K_RIGHT]
        down = keys[pygame.K_s] or keys[pygame.K_DOWN]
        up = keys[pygame.K_SPACE] or keys[pygame.K_w] or keys[pygame.K_UP]

        was_crouching = self.crouch
        self.crouch = bool(down) and self.on_ground
        if was_crouching and not self.crouch and self.on_ground:
            standing = pygame.Rect(int(self.x) - 17, int(self.y) - 70, 34, 70)
            if standing.collidelist(level.bars) >= 0:
                self.crouch = True          # no te levantes bajo un cartel

        speed = self.stats["speed"] * (1.35 if fever else 1) * (0.5 if self.crouch else 1)
        move = (1 if right else 0) - (1 if left else 0)
        if move:
            self.facing = move
        self.moving = move != 0
        dx = move * speed + (self.facing * 11 if self.dash else 0)
        self.x = max(17.0, min(level.length - 20.0, self.x + dx))

        for crate, _ in level.crates:       # las cajas son sólidas
            if self.rect.colliderect(crate) and self.y > crate.top + 16:
                self.x = crate.left - 17 if self.x < crate.centerx else crate.right + 17

        self.vy = min(15.0, self.vy + self.stats["gravity"])
        if self.hero == 2 and up and self.vy > 2.2:
            self.vy = 2.2                   # planeo de Jhonja
        prev = self.y
        self.y += self.vy
        self.on_ground = False
        if self.vy >= 0:
            surfaces = [c for c, _ in level.crates]
            if not self.drop:
                surfaces += level.platforms
            for s in surfaces:
                if self.x + 14 > s.left and self.x - 14 < s.right and prev <= s.top + 1 <= self.y + 1:
                    self.y, self.vy, self.on_ground = float(s.top), 0.0, True
                    break
            if prev <= GROUND_Y + 1 and self.y >= GROUND_Y and level.over_ground(self.x - 10, self.x + 10):
                self.y, self.vy, self.on_ground = float(GROUND_Y), 0.0, True
                if level.over_ground(self.x - 70, self.x - 50) and level.over_ground(self.x + 50, self.x + 70):
                    self.safe_x = self.x
        if self.on_ground:
            self.jumps = 0

    def respawn(self):
        self.x, self.y, self.vy = self.safe_x, float(GROUND_Y), 0.0
        self.jumps, self.dash, self.invuln = 0, 0, 100

    def draw(self, surf, cam, t, fever):
        if self.invuln and (self.invuln // 5) % 2:
            return
        x, y = int(self.x) - cam, int(self.y)
        if fever:
            surf.blit(glow(CANDY[int(t * 12) % 6], 60), (x - 60, y - 95))
        if self.dash:
            for i in range(1, 4):
                surf.blit(glow(self.stats["color"], 24), (x - self.facing * i * 26 - 24, y - 60))
        draw_hero(surf, x, y, self.hero, self.facing, self.crouch, t, self.moving and self.on_ground)


# ======================================================================
#  PARTIDA
# ======================================================================
class Game:
    def __init__(self, screen, audio):
        self.screen, self.audio = screen, audio
        self.state = "title"
        self.t = 0.0
        self.paused = False
        self.city = City(PHASES[0])
        self.reset()

    def reset(self):
        """Nueva partida desde la fase 1."""
        self.score = self.eaten = 0
        self.lives = MAX_LIVES
        self.paused = False
        self.load_phase(0)

    def load_phase(self, index):
        self.index = index
        self.level = Level(PHASES[index])
        self.city = City(PHASES[index])
        hero = self.player.hero if hasattr(self, "player") else 0
        self.player = Player()
        self.player.hero = hero
        self.shots, self.particles, self.messages, self.waves = [], [], [], []
        self.mult, self.meter, self.combo_time, self.fever = 1, 0.0, 0, 0
        self.cam, self.shake, self.last_beat = 0, 0, -1
        self.say(f"FASE {index + 1}: {PHASES[index]['name']}", YELLOW, 150)

    # ---------- utilidades ----------
    def say(self, msg, color, frames=70):
        self.messages = (self.messages + [[msg, color, frames]])[-3:]

    def burst(self, x, y, count=14, color=None):
        for _ in range(count):
            a, v = random.uniform(0, 6.28), random.uniform(1.5, 7)
            self.particles.append([x, y, math.cos(a) * v, math.sin(a) * v - 2,
                                   random.randint(18, 40), color or random.choice(CANDY)])
        del self.particles[:-350]

    def add_combo(self, amount):
        self.combo_time = 5 * FPS
        self.meter += amount
        while self.meter >= 1:
            self.meter -= 1
            self.mult = min(MAX_MULT, self.mult + 1)

    def eat(self, pop):
        self.eaten += 1
        if pop.kind == "normal":
            self.score += 100 * self.mult
            self.add_combo(0.2)
            self.burst(pop.x, pop.y, 7)
            self.audio.play("candy")
            return
        self.burst(pop.x, pop.y, 45)
        self.shake = 12
        self.audio.play("mega")
        self.score += 500 * self.mult
        self.add_combo(1.0)
        if pop.kind == "acid":
            self.fever = 8 * FPS
            self.say("¡MODO FIEBRE!", GREEN)
        else:
            self.mult = min(MAX_MULT, self.mult * 2)
            self.fever = max(self.fever, 3 * FPS)
            self.clear_screen()
            self.say(f"¡MEGA COMBO x{self.mult}!", MAGENTA)

    def clear_screen(self):
        self.shots = [s for s in self.shots if not s.hostile]
        view = pygame.Rect(self.cam - 40, -300, WIDTH + 80, HEIGHT + 600)
        for e in list(self.level.enemies):
            if view.colliderect(e.rect):
                self.damage(e, 8 if e.kind == "jefe" else 99)

    def damage(self, enemy, amount):
        if enemy not in self.level.enemies:
            return
        enemy.hp -= amount
        enemy.hit_flash = 6
        if enemy.hp <= 0:
            self.level.enemies.remove(enemy)
            self.burst(enemy.x, enemy.y - enemy.h / 2, 80 if enemy.kind == "jefe" else 16)
            self.score += (5000 if enemy.kind == "jefe" else 200) * self.mult
            self.add_combo(0.34)
            self.audio.play("kill")
            if enemy.kind == "jefe":
                self.level.boss = None
                self.shake = 30
                self.say("¡BAJÓN DERROTADO! Ve a la meta", YELLOW, 160)

    def break_crate(self, crate, amount):
        crate[1] -= amount
        if crate[1] <= 0 and crate in self.level.crates:
            self.level.crates.remove(crate)
            self.burst(crate[0].centerx, crate[0].centery, 24)
            self.score += 150 * self.mult
            self.audio.play("kill")

    def hurt(self, fell=False):
        p = self.player
        if p.invuln and not fell:
            return
        self.lives -= 1
        self.mult, self.meter, self.fever = 1, 0.0, 0
        self.shake = 14
        self.audio.play("hurt")
        if fell:
            p.respawn()
        else:
            p.invuln = 100
        if self.lives <= 0:
            self.state = "gameover"

    # ---------- acciones ----------
    def attack(self):
        p = self.player
        if p.cooldown:
            return
        perfect = self.audio.on_beat()
        if perfect:
            self.say("¡A RITMO!", CYAN, 30)
            self.score += 50 * self.mult
        boost = perfect or self.fever > 0
        p.cooldown = p.stats["cooldown"]
        x, y = p.x + p.facing * 24, p.rect.centery - 6
        color = p.stats["color"]
        if p.hero == 0:
            angles = (-0.16, 0, 0.16) if boost else (0,)
            for a in angles:
                for k in range(2):
                    self.shots.append(Shot(x - p.facing * k * 28, y, p.facing * 13 * math.cos(a),
                                           13 * math.sin(a), 9, color, life=45))
            self.audio.play("shot")
        elif p.hero == 1:
            radius = 230 if boost else 165
            self.waves.append([p.x, p.rect.centery, 20, radius, color])
            self.shake = 8
            self.audio.play("wave")
            for e in list(self.level.enemies):
                if math.hypot(e.x - p.x, e.rect.centery - p.rect.centery) < radius + e.w / 2:
                    self.damage(e, 4)
            for c in list(self.level.crates):
                if abs(c[0].centerx - p.x) < radius:
                    self.break_crate(c, 9)
            self.shots = [s for s in self.shots
                          if not (s.hostile and math.hypot(s.x - p.x, s.y - y) < radius)]
        else:
            for vy in ((0, -5.5) if boost else (0,)):
                self.shots.append(Shot(x, y, p.facing * 9, vy, 12, color, pierce=True, life=60))
            self.audio.play("shot")

    def special(self):
        p = self.player
        if p.special_cd:
            return
        if p.hero == 0:
            p.dash, p.special_cd, p.invuln = 10, 45, max(p.invuln, 14)
        elif p.hero == 1:
            p.dash, p.special_cd, p.invuln = 22, 75, max(p.invuln, 30)
            self.shake = 8
        else:
            p.vy, p.special_cd, p.jumps = -17, 90, 1
            self.waves.append([p.x, p.y, 10, 90, p.stats["color"]])
        self.audio.play("jump")

    def switch(self, hero):
        p = self.player
        if hero != p.hero:
            p.hero, p.cooldown, p.special_cd, p.dash = hero, 8, 0, 0
            self.burst(p.x, p.y - 35, 18, HEROES[hero]["color"])
            self.say(HEROES[hero]["name"].upper(), HEROES[hero]["color"], 45)

    # ---------- entrada ----------
    def handle(self, event):
        """Devuelve False para cerrar el juego."""
        if event.type == pygame.QUIT:
            return False
        if event.type != pygame.KEYDOWN:
            return True
        k = event.key
        if k == pygame.K_ESCAPE:
            return False
        if k == pygame.K_m:
            self.audio.toggle_mute()
        elif k == pygame.K_t:
            self.audio.tap()
        elif k == pygame.K_r and self.state != "title":
            self.reset()
            self.state = "play"
            self.audio.pause(False)
            self.audio.start()
        elif self.state == "title":
            if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                self.state = "play"
                self.reset()
                self.audio.start()
        elif self.state == "play":
            if k == pygame.K_p:
                self.paused = not self.paused
                self.audio.pause(self.paused)
            elif not self.paused:
                if k in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
                    p = self.player
                    if p.crouch and p.y < GROUND_Y - 5:
                        p.drop, p.on_ground = 14, False     # bajar de la plataforma
                    elif not p.crouch:
                        p.jump(self.audio)
                elif k in (pygame.K_j, pygame.K_z):
                    self.attack()
                elif k in (pygame.K_k, pygame.K_x):
                    self.special()
                elif k == pygame.K_TAB:
                    self.switch((self.player.hero + 1) % 3)
                elif k in (pygame.K_1, pygame.K_2, pygame.K_3):
                    self.switch(k - pygame.K_1)
        return True

    # ---------- lógica ----------
    def update(self, keys):
        self.t += 1 / FPS
        if self.state != "play" or self.paused:
            return
        self.audio.update()
        beat, _ = self.audio.beat()
        p, level = self.player, self.level
        fever = self.fever > 0
        p.update(keys, level, fever)
        self.cam = int(max(0, min(level.length - WIDTH, p.x - WIDTH * 0.35)))
        self.fever = max(0, self.fever - 1)
        self.shake = max(0, self.shake - 1)
        self.combo_time = max(0, self.combo_time - 1)
        if not self.combo_time:
            self.mult, self.meter = 1, 0.0

        if beat != self.last_beat:
            self.last_beat = beat
            self.on_new_beat(beat)

        if p.y > HEIGHT + 90:
            self.hurt(fell=True)
            return

        body = p.rect
        for pop in list(level.pops):
            if pop.kind != "normal" or fever:     # imán en fiebre
                dx, dy = p.x - pop.x, body.centery - pop.y
                dist = math.hypot(dx, dy)
                if fever and 1 < dist < 190:
                    pop.x += dx / dist * 11
                    pop.y += dy / dist * 11
            if body.colliderect(pop.rect):
                level.pops.remove(pop)
                self.eat(pop)

        for e in list(level.enemies):
            if e.x > self.cam + WIDTH + 150:
                continue                          # dormido hasta acercarse
            e.update()
            if e.x < self.cam - 200:
                level.enemies.remove(e)
            elif e in level.enemies and body.colliderect(e.rect):
                stomp = p.vy > 1 and body.bottom - e.rect.top < 26
                if stomp:
                    p.vy, p.jumps = -11, 1
                    self.damage(e, 3 if e.kind == "jefe" else 9)
                elif p.dash and e.kind != "jefe":
                    self.damage(e, 9)
                else:
                    self.hurt()

        for c in list(level.crates):
            if p.dash and p.hero == 1 and body.inflate(24, -4).colliderect(c[0]):
                self.break_crate(c, 9)
        if body.collidelist(level.bars) >= 0:
            self.hurt()

        for s in list(self.shots):
            s.update()
            dead = s.life <= 0 or s.x < self.cam - 60 or s.x > self.cam + WIDTH + 60
            if s.hostile:
                if body.colliderect(s.rect):
                    self.hurt()
                    dead = True
            else:
                for e in list(level.enemies):
                    if id(e) not in s.hits and s.rect.colliderect(e.rect):
                        s.hits.add(id(e))
                        self.damage(e, 2 if s.pierce else 1)
                        dead = dead or not s.pierce
                for c in list(level.crates):
                    if id(c) not in s.hits and s.rect.colliderect(c[0]):
                        s.hits.add(id(c))
                        self.break_crate(c, 1)
                        dead = dead or not s.pierce
            if dead:
                self.shots.remove(s)

        for part in self.particles:
            part[0] += part[2]
            part[1] += part[3]
            part[3] += 0.25
            part[4] -= 1
        self.particles = [q for q in self.particles if q[4] > 0]
        for w in self.waves:
            w[2] += 14
        self.waves = [w for w in self.waves if w[2] < w[3]]
        for m in self.messages:
            m[2] -= 1
        self.messages = [m for m in self.messages if m[2] > 0]

        if self.state == "play" and level.boss is None and body.colliderect(level.goal):
            self.audio.play("win")
            self.score += self.lives * 1000
            if self.index + 1 < len(PHASES):
                self.load_phase(self.index + 1)
            else:
                self.state = "victory"

    def on_new_beat(self, beat):
        """Todo lo que ocurre al compás de la canción."""
        p, level = self.player, self.level
        boss = level.boss
        near_boss = boss is not None and boss.x - p.x < 700
        if near_boss:
            if beat % 2 == 0:
                d = math.hypot(p.x - boss.x, p.rect.centery - boss.rect.centery) or 1
                self.shots.append(Shot(boss.x, boss.rect.centery, (p.x - boss.x) / d * 5,
                                       (p.rect.centery - boss.rect.centery) / d * 5,
                                       13, PURPLE, life=200, hostile=True))
            if beat % 8 == 0:
                level.pops.append(Lollipop(boss.home - random.randint(150, 420),
                                           GROUND_Y - random.choice((40, 130)),
                                           "mega" if beat % 32 == 0 else "normal"))
        elif beat % 8 == 0 and p.x < level.length - 1200:    # oleada de piruletas
            x = self.cam + WIDTH + 60
            for i in range(5):
                y = GROUND_Y - 150 - int(math.sin(i / 4 * math.pi) * 90)
                level.pops.append(Lollipop(x + i * 52, y))
        if beat % 4 == 0:
            for e in level.enemies:
                if e.kind == "dron" and 180 < e.x - p.x < 600 and random.random() < 0.25:
                    self.shots.append(Shot(e.x, e.y - 10, -5.5, 0, 8, PURPLE,
                                           life=150, hostile=True))
        level.pops = [q for q in level.pops if q.x > self.cam - 200]

    # ---------- dibujo ----------
    def draw(self):
        screen = self.screen
        beat, pulse = self.audio.beat() if self.state != "title" else (int(self.t * 2), 0)
        if self.state == "title":
            self.draw_title()
            return
        cam = self.cam
        if self.shake and not self.paused:
            cam += random.randint(-self.shake, self.shake) // 2
        self.city.draw(screen, cam, pulse, beat)
        level = self.level
        level.draw(screen, cam, pulse)

        goal = level.goal.move(-cam, 0)
        if goal.x < WIDTH + 80:
            locked = level.boss is not None
            pygame.draw.rect(screen, BLACK, goal, border_radius=30)
            pygame.draw.rect(screen, RED if locked else GREEN, goal, 6, border_radius=30)
            swirl(screen, goal.center, 28, [MAGENTA, CYAN, YELLOW], self.t * 4)
            text(screen, "CERRADO" if locked else "META", 26, WHITE, (goal.centerx, goal.y - 14), center=True)

        for pop in level.pops:
            sx = int(pop.x - cam)
            if -40 < sx < WIDTH + 40:
                frames = lollipop_frames(pop.kind)
                img = frames[int(self.t * 14 + pop.x * 0.05) % len(frames)]
                r = img.get_width() // 2
                bob = int(math.sin(self.t * 3 + pop.x) * 3 - pulse * 5)
                if pop.kind != "normal":
                    halo = GREEN if pop.kind == "acid" else MAGENTA
                    screen.blit(glow(halo, 48), (sx - 48, pop.y - 48 + bob))
                screen.blit(img, (sx - r, pop.y - r + bob))
        for e in level.enemies:
            if -200 < e.x - cam < WIDTH + 200:
                e.draw(screen, cam, pulse)
        for s in self.shots:
            s.draw(screen, cam)
        for x, y, r, _, color in self.waves:
            pygame.draw.circle(screen, color, (int(x - cam), int(y)), int(r), 7)
            pygame.draw.circle(screen, WHITE, (int(x - cam), int(y)), int(r * 0.8), 2)
        self.player.draw(screen, cam, self.t, self.fever > 0)
        for x, y, _, _, life, color in self.particles:
            pygame.draw.circle(screen, color, (int(x - cam), int(y)), max(1, life // 7))
        self.draw_hud(pulse)

    def draw_hud(self, pulse):
        screen, p = self.screen, self.player
        bar = pygame.Surface((WIDTH, 64), pygame.SRCALPHA)
        bar.fill((8, 6, 24, 190))
        screen.blit(bar, (0, 0))
        text(screen, f"PUNTOS {self.score:07d}", 32, WHITE, (16, 8))
        text(screen, f"PIRULETAS {self.eaten}", 26, YELLOW, (16, 38))
        for i in range(MAX_LIVES):
            c = (250, 40, 90) if i < self.lives else (70, 60, 90)
            x = 240 + i * 28
            pygame.draw.circle(screen, c, (x, 18), 7)
            pygame.draw.circle(screen, c, (x + 11, 18), 7)
            pygame.draw.polygon(screen, c, [(x - 7, 20), (x + 18, 20), (x + 5, 34)])
        text(screen, f"x{self.mult}", 46 + int(pulse * 8), CANDY[self.mult % 6], (430, 32), center=True)
        pygame.draw.rect(screen, (60, 50, 90), (466, 14, 150, 14), border_radius=7)
        pygame.draw.rect(screen, MAGENTA, (466, 14, int(150 * self.meter), 14), border_radius=7)
        pygame.draw.rect(screen, CYAN, (466, 34, int(150 * self.combo_time / (5 * FPS)), 5))
        if self.fever:
            text(screen, f"FIEBRE {self.fever // FPS + 1}s", 24, GREEN, (466, 42))
        for i, h in enumerate(HEROES):
            x = 660 + i * 112
            active = i == p.hero
            pygame.draw.rect(screen, h["color"] if active else (55, 50, 80), (x, 8, 104, 48), 0 if active else 2, border_radius=10)
            text(screen, f"{i + 1} {h['name']}", 26, BLACK if active else WHITE,
                 (x + 52, 32), center=True, shadow=not active)
        # progreso y ritmo
        pygame.draw.rect(screen, (60, 50, 90), (16, 68, 300, 6))
        pygame.draw.rect(screen, YELLOW, (16, 68, int(300 * min(1, p.x / self.level.goal.x)), 6))
        pygame.draw.circle(screen, CYAN, (WIDTH - 26, 90), 6 + int(pulse * 9))
        boss = self.level.boss
        if boss and boss.x - p.x < 800:
            pygame.draw.rect(screen, BLACK, (262, 84, 500, 18), border_radius=9)
            pygame.draw.rect(screen, PURPLE, (262, 84, int(500 * boss.hp / boss.max_hp), 18), border_radius=9)
            text(screen, "EL GRAN BAJÓN", 24, WHITE, (512, 93), center=True)
        for i, (msg, color, _) in enumerate(self.messages):
            text(screen, msg, 46, color, (WIDTH // 2, 135 + i * 40), center=True)
        text(screen, p.stats["info"], 22, WHITE, (16, HEIGHT - 24))
        text(screen, f"Música: {self.audio.song_name} · {self.audio.bpm:.0f} BPM", 20, CYAN,
             (WIDTH - 420, HEIGHT - 24))
        if self.paused:
            self.overlay("PAUSA", "P para continuar · R reiniciar · ESC salir")
        elif self.state == "gameover":
            self.overlay("SE CORTÓ EL RITMO", f"Puntos {self.score} · R para reintentar · ESC salir")
        elif self.state == "victory":
            self.overlay("¡COMBO CITY ES TUYA!", f"Puntos {self.score} · Piruletas {self.eaten} · R otra vez")

    def overlay(self, title, sub):
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((5, 3, 20, 190))
        self.screen.blit(shade, (0, 0))
        rainbow_text(self.screen, title, 84, (WIDTH // 2, HEIGHT // 2 - 40), self.t)
        text(self.screen, sub, 32, WHITE, (WIDTH // 2, HEIGHT // 2 + 40), center=True)

    def draw_title(self):
        screen = self.screen
        screen.fill(LOGO_BLUE)
        draw_logo(screen, self.t)
        for i, h in enumerate(HEROES):
            x = 800
            y = 120 + i * 100
            draw_hero(screen, x, y + 35, i, -1, False, self.t, True)
            text(screen, h["name"], 36, h["color"], (x + 34, y - 8))
        text(screen, "COMBO CITY", 54, YELLOW, (WIDTH // 2, 455), center=True)
        if int(self.t * 2) % 2 == 0:
            text(screen, "PULSA ENTER PARA JUGAR", 40, WHITE, (WIDTH // 2, 500), center=True)
        text(screen, "A/D mover · ESPACIO doble salto · S agacharse · J/Z acción · K/X especial", 26,
             WHITE, (WIDTH // 2, 540), center=True)
        text(screen, "TAB o 1-2-3 personaje · P pausa · R reinicio · M silencio · T marcar ritmo", 26,
             WHITE, (WIDTH // 2, 566), center=True)


# ======================================================================
def main():
    parser = argparse.ArgumentParser(description="Yo Tengo un Combo: Combo City")
    parser.add_argument("--musica", help="ruta del archivo de audio")
    parser.add_argument("--bpm", type=float, default=DEFAULT_BPM)
    parser.add_argument("--offset", type=float, default=0.0)
    args = parser.parse_args()

    pygame.mixer.pre_init(44100, -16, 2, 512)
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED)
    pygame.display.set_caption("YO TENGO UN COMBO: COMBO CITY")
    screen.fill(LOGO_BLUE)
    text(screen, "Cargando COMBO CITY...", 48, WHITE, (WIDTH // 2, HEIGHT // 2), center=True)
    pygame.display.flip()

    game = Game(screen, Audio(args.musica, max(40.0, min(220.0, args.bpm)), args.offset))
    clock = pygame.time.Clock()
    running = True
    while running:
        for event in pygame.event.get():
            running = game.handle(event) and running
        game.update(pygame.key.get_pressed())
        game.draw()
        pygame.display.flip()
        clock.tick(FPS)
    pygame.quit()


if __name__ == "__main__":
    main()
    sys.exit()
