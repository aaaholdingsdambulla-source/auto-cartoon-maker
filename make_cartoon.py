import os, json, math, time, asyncio, edge_tts
import numpy as np
from PIL import Image, ImageDraw
from google import genai
from moviepy.editor import VideoClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
os.makedirs("assets", exist_ok=True)

prompt = 'Write a 1-minute kids cartoon story about a golden puppy named Max in 6 scenes. Choose action from: "walk", "run", "jump_catch", "happy_wag". Return ONLY valid JSON: {"title": "Max", "scenes": [{"narration": "text", "action": "walk"}]}'

def generate_story():
    for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]:
        try:
            res = client.models.generate_content(model=m, contents=prompt)
            txt = res.text.strip().strip("`").removeprefix("json").strip()
            data = json.loads(txt)
            if data.get("scenes"):
                return data
        except Exception:
            time.sleep(3)
    return {"title": "Max", "scenes": [
        {"narration": "One sunny morning, Max went for a happy walk in the park.", "action": "walk"},
        {"narration": "Max saw a red ball bouncing and started running fast!", "action": "run"},
        {"narration": "Max jumped high into the air and caught the red ball!", "action": "jump_catch"},
        {"narration": "Max wagged his tail happily with his favorite ball.", "action": "happy_wag"}
    ]}

story_data = generate_story()

async def generate_voice(text, filename):
    await edge_tts.Communicate(text, "en-US-AnaNeural").save(filename)

def rot(o, l, deg):
    r = math.radians(deg)
    return (o[0] + l * math.cos(r), o[1] + l * math.sin(r))

def cap(d, p1, p2, r1, r2, col):
    x1, y1, x2, y2 = p1[0], p1[1], p2[0], p2[1]
    dist = math.hypot(x2 - x1, y2 - y1)
    d.ellipse([x1 - r1, y1 - r1, x1 + r1, y1 + r1], fill=col)
    d.ellipse([x2 - r2, y2 - r2, x2 + r2, y2 + r2], fill=col)
    if dist > 0.1:
        nx, ny = -(y2 - y1) / dist, (x2 - x1) / dist
        d.polygon([(x1+nx*r1, y1+ny*r1), (x2+nx*r2, y2+ny*r2), (x2-nx*r2, y2-ny*r2), (x1-nx*r1, y1-ny*r1)], fill=col)

def leg(d, sock, u_deg, k_deg, col, p_col):
    kn = rot(sock, 36, u_deg)
    pw = rot(kn, 36, u_deg + k_deg)
    cap(d, sock, kn, 13, 10, col)
    cap(d, kn, pw, 10, 9, col)
    d.ellipse([pw[0] - 8, pw[1] - 7, pw[0] + 15, pw[1] + 9], fill=p_col)

def draw_frame(t, dur, act):
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), (135, 206, 250))
    d = ImageDraw.Draw(img)
    d.ellipse([1080, 50, 1200, 170], fill=(255, 223, 0))
    prog = t / max(dur, 0.1)

    spd, freq = (360, 14.0) if act == "run" else (140, 7.0) if act == "walk" else (260, 12.0) if act == "jump_catch" else (0, 0.0)
    scr = t * spd

    for i in range(4):
        cx = int((i * 380 - scr * 0.25) % (W + 250)) - 120
        d.ellipse([cx, 90 + (i % 2) * 45, cx + 130, 145 + (i % 2) * 45], fill=(255, 255, 255))

    d.ellipse([-200, 380, 750, 680], fill=(102, 187, 106))
    d.ellipse([500, 360, 1500, 680], fill=(85, 170, 90))
    d.rectangle([0, 515, W, H], fill=(67, 160, 71))

    for i in range(5):
        tx = int((i * 320 - scr * 0.85) % (W + 200)) - 100
        d.rectangle([tx + 35, 380, tx + 65, 520], fill=(121, 85, 72))
        d.ellipse([tx, 290, tx + 100, 410], fill=(46, 125, 50))

    jy, pitch, caught, air = 0, 0.0, False, False
    if act == "jump_catch":
        if 0.25 <= prog <= 0.75:
            air = True
            jp = (prog - 0.25) / 0.50
            jy, pitch = math.sin(jp * math.pi) * 165, -math.cos(jp * math.pi) * 28
        caught = prog >= 0.50
    elif act == "run":
        jy, pitch = abs(math.sin(t * freq)) * 18, math.sin(t * freq) * 8 - 4
    elif act == "walk":
        jy, pitch = abs(math.sin(t * freq)) * 6, math.sin(t * freq) * 3
    else:
        jy, pitch = abs(math.sin(t * 7.5)) * 14, -6

    root = (480, 445 - jy)
    hip, sh = rot(root, 62, 180 + pitch), rot(root, 62, pitch)
    c_main, c_dark, c_light = (238, 178, 72), (192, 125, 42), (255, 226, 155)

    if air:
        fl, fk, fr, rk, bl, bk, br, ek = 35, -25, 20, -15, 145, 25, 160, 15
    elif act in ("run", "walk"):
        amp = 42 if act == "run" else 24
        p1, p2 = math.sin(t * freq), math.sin(t * freq + math.pi)
        fl, fk = 90 - p1 * amp, max(0, -p1 * amp)
        fr, rk = 90 - p2 * amp, max(0, -p2 * amp)
        bl, bk = 90 + (p1 if act == "run" else -p2) * amp, max(0, (p1 if act == "run" else -p2) * amp)
        br, ek = 90 + (p2 if act == "run" else -p1) * amp, max(0, (p2 if act == "run" else -p1) * amp)
    else:
        fl, fk, fr, rk, bl, bk, br, ek = 82, 8, 95, 5, 98, 10, 85, 12

    leg(d, hip, bl, bk, c_dark, c_dark)
    leg(d, sh, fl, fk, c_dark, c_dark)

    t_ang = -135 + pitch + math.sin(t * (24 if act == "happy_wag" else 14)) * 28
    t_mid = rot(hip, 32, t_ang)
    cap(d, hip, t_mid, 11, 8, c_dark)
    cap(d, t_mid, rot(t_mid, 28, t_ang - 15), 8, 4, c_dark)

    cap(d, hip, sh, 34, 38, c_main)
    leg(d, hip, br, ek, c_main, c_light)
    leg(d, sh, fr, rk, c_main, c_light)

    nk = rot(sh, 36, -62 + pitch * 0.6)
    cap(d, sh, nk, 24, 20, c_main)
    cap(d, rot(sh, 14, -145 + pitch), rot(sh, 22, 25 + pitch), 7, 7, (220, 40, 40))

    ht = pitch * 0.5
    hc = rot(nk, 14, -20 + ht)
    d.ellipse([hc[0] - 44, hc[1] - 42, hc[0] + 46, hc[1] + 40], fill=c_main)
    sc = rot(hc, 42, 12 + ht)
    d.ellipse([sc[0] - 26, sc[1] - 19, sc[0] + 28, sc[1] + 20], fill=c_light)
    ns = rot(sc, 22, -12 + ht)
    d.ellipse([ns[0] - 8, ns[1] - 6, ns[0] + 8, ns[1] + 6], fill=(30, 30, 30))
    ey = rot(hc, 22, -32 + ht)
    d.ellipse([ey[0] - 8, ey[1] - 8, ey[0] + 8, ey[1] + 8], fill=(20, 20, 20))
    ep = rot(hc, 24, -135 + ht)
    cap(d, ep, rot(ep, 44, 95 + ht + jy * 0.25), 13, 11, c_dark)

    grip = rot(sc, 24, 22 + ht)
    if act == "jump_catch":
        bt = prog / 0.50
        bx, by = (1150 - bt * (1150 - grip[0]), 495 - math.sin(bt * math.pi) * 235) if not caught else grip
        d.ellipse([bx - 18, by - 18, bx + 18, by + 18], fill=(235, 35, 35))
    elif act == "happy_wag":
        d.ellipse([642, 494, 678, 530], fill=(235, 35, 35))

    return np.array(img)

clips = []
for idx, scene in enumerate(story_data["scenes"]):
    act = scene.get("action", "walk")
    ap = f"assets/audio_{idx}.mp3"
    asyncio.run(generate_voice(scene["narration"], ap))
    ac = AudioFileClip(ap)
    dur = ac.duration + 0.5
    clips.append(VideoClip(lambda t, d=dur, a=act: draw_frame(t, d, a), duration=dur).set_fps(24).set_audio(ac))

final = concatenate_videoclips(clips, method="chain")
final.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac", preset="ultrafast")
