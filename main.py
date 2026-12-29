import os
import math
import time
import random
import subprocess
import threading
import pygame
import pymunk
import pytchat
from flask import Flask

os.environ["SDL_VIDEODRIVER"] = "dummy"

WIDTH, HEIGHT = 1280, 720
FPS = 24
MAX_MARBLES = 320
STREAM_URL = os.environ.get("STREAM_URL", "").strip()
YT_VIDEO_ID = os.environ.get("YT_VIDEO_ID", "").strip()

COUNTRIES = [
    ("USA", [(178, 34, 52), (255, 255, 255), (60, 59, 110)]),
    ("BRA", [(0, 156, 59), (255, 223, 0), (0, 39, 118)]),
    ("JPN", [(255, 255, 255), (188, 0, 45)]),
    ("GER", [(20, 20, 20), (221, 0, 0), (255, 206, 0)]),
    ("FRA", [(0, 35, 149), (255, 255, 255), (237, 41, 57)]),
    ("MEX", [(0, 104, 71), (255, 255, 255), (206, 17, 38)]),
    ("UK", [(1, 33, 105), (255, 255, 255), (200, 16, 46)]),
    ("IND", [(255, 153, 51), (255, 255, 255), (19, 136, 8)]),
    ("CAN", [(255, 0, 0), (255, 255, 255), (255, 0, 0)]),
    ("KOR", [(255, 255, 255), (205, 46, 58), (0, 71, 160)]),
    ("ARG", [(116, 172, 223), (255, 255, 255), (116, 172, 223)]),
    ("ITA", [(0, 146, 70), (255, 255, 255), (206, 43, 55)]),
]

app = Flask(__name__)

@app.route("/")
def health():
    return "24/7 Lag Country Marble Race Live!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

chat_boost_queue = []
lock = threading.Lock()

def youtube_chat_listener():
    while True:
        if not YT_VIDEO_ID:
            time.sleep(10)
            continue
        try:
            chat = pytchat.create(video_id=YT_VIDEO_ID)
            while chat.is_alive():
                for c in chat.get().sync_items():
                    msg = c.message.strip().upper().lstrip("!")
                    if not msg:
                        continue
                    token = msg.split()[0]
                    with lock:
                        if token in [x[0] for x in COUNTRIES] or token in ("CLONE", "NUKE"):
                            chat_boost_queue.append(token)
                time.sleep(1)
        except Exception:
            time.sleep(5)

def create_3d_marble(radius, colors):
    surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    stripe_h = (radius * 2) / len(colors)
    for y in range(radius * 2):
        for x in range(radius * 2):
            dx = x - radius
            dy = y - radius
            dist = math.hypot(dx, dy)
            if dist <= radius:
                nx, ny = dx / radius, dy / radius
                nz = math.sqrt(max(0, 1 - nx*nx - ny*ny))
                light = max(0.25, nx * -0.4 + ny * -0.5 + nz * 0.85)
                spec = pow(max(0, nx * -0.5 + ny * -0.6 + nz * 0.7), 16) * 180
                base_col = colors[min(len(colors) - 1, int(y // stripe_h))]
                r = min(255, int(base_col[0] * light + spec))
                g = min(255, int(base_col[1] * light + spec))
                b = min(255, int(base_col[2] * light + spec))
                surf.set_at((x, y), (r, g, b, 255))
    return surf
def run_stream():
    pygame.init()
    screen = pygame.Surface((WIDTH, HEIGHT))
    font_lg = pygame.font.SysFont("Arial", 28, bold=True)
    font_sm = pygame.font.SysFont("Arial", 17, bold=True)

    marble_sprites = {c[0]: create_3d_marble(13, c[1]) for c in COUNTRIES}
    wins = {c[0]: 0 for c in COUNTRIES}

    ffmpeg_proc = None
    if STREAM_URL:
        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
            "-i", "-",
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
            "-b:v", "2500k", "-maxrate", "2500k", "-bufsize", "5000k",
            "-pix_fmt", "yuv420p", "-g", str(FPS * 2),
            "-c:a", "aac", "-b:a", "128k",
            "-f", "flv", STREAM_URL
        ]
        ffmpeg_proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    clock = pygame.time.Clock()

    while True:
        space = pymunk.Space()
        space.gravity = (0, 580)

        walls = [
            ((80, 40), (80, 610)),
            ((860, 40), (860, 610)),
            ((80, 610), (410, 685)),
            ((860, 610), (530, 685)),
        ]
        for p1, p2 in walls:
            seg = pymunk.Segment(space.static_body, p1, p2, 8)
            seg.elasticity = 0.85
            seg.friction = 0.05
            space.add(seg)

        # Bumper Pegs that clone marbles on hit!
        pegs = []
        for row in range(5):
            y = 165 + row * 92
            cols = 6 if row % 2 == 0 else 5
            offset = 165 if row % 2 == 0 else 225
            for col in range(cols):
                x = offset + col * 118 + random.randint(-12, 12)
                peg = pymunk.Circle(space.static_body, 11, (x, y))
                peg.elasticity = 0.95
                space.add(peg)
                pegs.append((x, y))

        marbles = []

        def spawn_marble(code, pos=None):
            if len(marbles) >= MAX_MARBLES:
                return
            mass = 1
            radius = 13
            moment = pymunk.moment_for_circle(mass, 0, radius)
            body = pymunk.Body(mass, moment)
            body.position = pos if pos else (random.randint(150, 790), random.randint(55, 110))
            body.velocity = (random.randint(-120, 120), random.randint(10, 80))
            shape = pymunk.Circle(body, radius)
            shape.elasticity = 0.85
            shape.friction = 0.02
            space.add(body, shape)
            marbles.append([code, body, shape, 0])

        for code, _ in COUNTRIES:
            spawn_marble(code)

        winner = None
        race_frames = 0

        while not winner and race_frames < FPS * 50:
            # Intentional dramatic lag slowdown when marble count spikes!
            sim_speed = 0.45 if len(marbles) > 180 else (0.7 if len(marbles) > 90 else 1.0)
            space.step((1.0 / FPS) * sim_speed)
            race_frames += 1

            # Handle chat commands (!USA, !CLONE, !NUKE)
            with lock:
                while chat_boost_queue:
                    cmd_tok = chat_boost_queue.pop(0)
                    if cmd_tok == "CLONE":
                        for c_code, _ in COUNTRIES:
                            spawn_marble(c_code)
                    elif cmd_tok == "NUKE":
                        for _, b, _, _ in marbles:
                            b.velocity = (random.randint(-450, 450), random.randint(-500, -150))
                    else:
                        for _ in range(6):
                            spawn_marble(cmd_tok)

            screen.fill((16, 20, 30))
            pygame.draw.rect(screen, (26, 32, 48), (80, 40, 780, 645), border_radius=12)

            for p1, p2 in walls:
                pygame.draw.line(screen, (90, 180, 255), p1, p2, 9)
            pygame.draw.line(screen, (0, 255, 130), (410, 685), (530, 685), 8)

            for px, py in pegs:
                pygame.draw.circle(screen, (255, 90, 140), (px, py), 11)
                pygame.draw.circle(screen, (255, 220, 235), (px - 3, py - 3), 4)

            new_clones = []
            counts = {c[0]: 0 for c in COUNTRIES}

            for m in marbles:
                code, body, shape, cd = m
                counts[code] += 1
                if cd > 0:
                    m[3] -= 1

                bx, by = int(body.position.x), int(body.position.y)
                screen.blit(marble_sprites[code], (bx - 13, by - 13))

                # Duplicate when hitting bumpers!
                if cd == 0 and len(marbles) + len(new_clones) < MAX_MARBLES:
                    for px, py in pegs:
                        if math.hypot(bx - px, by - py) < 26:
                            m[3] = 28
                            new_clones.append((code, (bx + random.randint(-15, 15), by - 10)))
                            break

                if by >= 676 and not winner:
                    winner = code
                    wins[code] += 1

            for c_code, c_pos in new_clones:
                spawn_marble(c_code, c_pos)

            # Right Sidebar
            pygame.draw.rect(screen, (24, 28, 42), (885, 40, 365, 645), border_radius=12)
            t1 = font_lg.render("LAG MARBLE RACE", True, (255, 80, 120))
            screen.blit(t1, (925, 58))

            lag_pct = min(99, int((len(marbles) / MAX_MARBLES) * 100))
            stat = font_sm.render(f"BALLS: {len(marbles)}/{MAX_MARBLES}  |  LAG: {lag_pct}%", True, (0, 255, 160))
            screen.blit(stat, (915, 100))

            hint = font_sm.render("Chat: !USA !BRA !CLONE !NUKE", True, (160, 175, 205))
            screen.blit(hint, (915, 128))

            sorted_wins = sorted(wins.items(), key=lambda x: x[1], reverse=True)
            for idx, (c_code, w_cnt) in enumerate(sorted_wins):
                ry = 168 + idx * 40
                row = font_sm.render(f"#{idx+1} {c_code} ({counts[c_code]} balls) - {w_cnt}W", True, (235, 240, 255))
                screen.blit(row, (915, ry))

            if winner:
                win_txt = font_lg.render(f"WINNER: {winner}!", True, (0, 255, 130))
                screen.blit(win_txt, (365, 320))

            if ffmpeg_proc and ffmpeg_proc.stdin:
                try:
                    ffmpeg_proc.stdin.write(pygame.image.tostring(screen, "RGB"))
                except BrokenPipeError:
                    break

            clock.tick(FPS)

        for _ in range(FPS * 3):
            if ffmpeg_proc and ffmpeg_proc.stdin:
                try:
                    ffmpeg_proc.stdin.write(pygame.image.tostring(screen, "RGB"))
                except BrokenPipeError:
                    break
            clock.tick(FPS)

if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    threading.Thread(target=youtube_chat_listener, daemon=True).start()
    run_stream()
