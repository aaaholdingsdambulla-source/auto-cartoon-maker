import os
import json
import math
import time
import asyncio
import numpy as np
import edge_tts
from PIL import Image, ImageDraw
from google import genai
from moviepy.editor import VideoClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
os.makedirs("assets", exist_ok=True)

prompt = """
Write a fun, engaging 1-to-2 minute children's cartoon story about a cute golden puppy named Max.
Break the story into 8 short scenes. For each scene, choose ONE action from: "walk", "run", "jump_catch", "happy_wag".
Return ONLY valid JSON in this exact format, with no markdown formatting:
{
  "title": "Max the Playful Puppy",
  "scenes": [
    {
      "narration": "One sunny morning, Max the little golden puppy went for a happy walk in the green park.",
      "action": "walk"
    }
  ]
}
"""

def generate_story():
    models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]
    for attempt in range(4):
        model_name = models_to_try[attempt % len(models_to_try)]
        try:
            print(f"Generating puppy story with {model_name}...")
            response = client.models.generate_content(model=model_name, contents=prompt)
            raw_text = response.text.strip().removeprefix("```json").removesuffix("```").strip()
            data = json.loads(raw_text)
            if isinstance(data, dict) and data.get("scenes"):
                return data
        except Exception as e:
            print(f"Retrying story generation: {e}")
            time.sleep(5)
    return {
        "title": "Max and the Red Ball",
        "scenes": [
            {"narration": "One sunny morning, Max the little puppy went for a cheerful walk in the park.", "action": "walk"},
            {"narration": "Suddenly, Max spotted a bright red ball bouncing across the grass and started running fast!", "action": "run"},
            {"narration": "With a giant leap into the air, Max jumped high and caught the red ball in his mouth!", "action": "jump_catch"},
            {"narration": "Max was so proud of his big catch that he wagged his tail happily all afternoon.", "action": "happy_wag"}
        ]
    }

story_data = generate_story()
print(f"Story Title: {story_data.get('title', 'Max the Puppy')}")

async def generate_voice(text, filename):
    communicate = edge_tts.Communicate(text, "en-US-AnaNeural")
    await communicate.save(filename)

def rot_pt(origin, length, angle_deg):
    rad = math.radians(angle_deg)
    return (
        origin[0] + length * math.cos(rad),
        origin[1] + length * math.sin(rad)
    )

def draw_capsule(draw, p1, p2, r1, r2, color):
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    draw.ellipse([x1 - r1, y1 - r1, x1 + r1, y1 + r1], fill=color)
    draw.ellipse([x2 - r2, y2 - r2, x2 + r2, y2 + r2], fill=color)
    if dist > 0.1:
        nx, ny = -dy / dist, dx / dist
        pts = [
            (x1 + nx * r1, y1 + ny * r1),
            (x2 + nx * r2, y2 + ny * r2),
            (x2 - nx * r2, y2 - ny * r2),
            (x1 - nx * r1, y1 - ny * r1),
        ]
        draw.polygon(pts, fill=color)

def draw_articulated_leg(draw, socket, upper_len, lower_len, upper_deg, knee_bend_deg, color, paw_color):
    knee = rot_pt(socket, upper_len, upper_deg)
    paw = rot_pt(knee, lower_len, upper_deg + knee_bend_deg)
    draw_capsule(draw, socket, knee, 13, 10, color)
    draw_capsule(draw, knee, paw, 10, 9, color)
    # Paw pad facing forward
    draw.ellipse([paw[0] - 8, paw[1] - 7, paw[0] + 15, paw[1] + 9], fill=paw_color)

def draw_puppy_frame(t, duration, action):
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), (135, 206, 250))
    draw = ImageDraw.Draw(img)

    # Sun
    draw.ellipse([1080, 50, 1200, 170], fill=(255, 223, 0))

    progress = t / max(duration, 0.1)

    if action == "run":
        speed, cycle_freq = 360, 14.0
    elif action == "walk":
        speed, cycle_freq = 140, 7.0
    elif action == "jump_catch":
        speed, cycle_freq = 260, 12.0
    else:
        speed, cycle_freq = 0, 0.0

    scroll = t * speed

    # Clouds
    for i in range(4):
        cx = int((i * 380 - scroll * 0.25) % (W + 250)) - 120
        cy = 90 + (i % 2) * 45
        draw.ellipse([cx, cy, cx + 130, cy + 55], fill=(255, 255, 255))
        draw.ellipse([cx + 35, cy - 20, cx + 115, cy + 45], fill=(255, 255, 255))

    # Rolling Hills & Grass
    draw.ellipse([-200, 380, 750, 680], fill=(102, 187, 106))
    draw.ellipse([500, 360, 1500, 680], fill=(85, 170, 90))
    draw.rectangle([0, 515, W, H], fill=(67, 160, 71))
    draw.rectangle([0, 515, W, 530], fill=(129, 199, 132))

    # Park Trees
    for i in range(5):
        tx = int((i * 320 - scroll * 0.85) % (W + 200)) - 100
        draw.rectangle([tx + 35, 380, tx + 65, 520], fill=(121, 85, 72))
        draw.ellipse([tx, 290, tx + 100, 410], fill=(46, 125, 50))
        draw.ellipse([tx + 15, 260, tx + 85, 350], fill=(56, 142, 60))

    # --- SKELETAL KINEMATICS FOR PUPPY ---
    jump_y = 0
    body_pitch = 0.0
    caught_ball = False
    is_airborne = False

    if action == "jump_catch":
        if 0.25 <= progress <= 0.75:
            is_airborne = True
            jp = (progress - 0.25) / 0.50
            jump_y = math.sin(jp * math.pi) * 165
            # Pitch up on takeoff, pitch down on landing
            body_pitch = -math.cos(jp * math.pi) * 28
        if progress >= 0.50:
            caught_ball = True
    elif action == "run":
        jump_y = abs(math.sin(t * cycle_freq)) * 18
        body_pitch = math.sin(t * cycle_freq) * 8 - 4
    elif action == "walk":
        jump_y = abs(math.sin(t * cycle_freq)) * 6
        body_pitch = math.sin(t * cycle_freq) * 3
    elif action == "happy_wag":
        jump_y = abs(math.sin(t * 7.5)) * 14
        body_pitch = -6

    # Ground shadow (shrinks as puppy jumps higher)
    shadow_scale = max(0.35, 1.0 - (jump_y / 240.0))
    sh_w = int(105 * shadow_scale)
    sh_h = int(16 * shadow_scale)
    draw.ellipse([480 - sh_w, 525 - sh_h, 480 + sh_w, 525 + sh_h], fill=(45, 115, 50))

    # Root Center of Torso
    root = (480, 445 - jump_y)
    # Spine endpoints locked to root & body_pitch
    hip = rot_pt(root, 62, 180 + body_pitch)
    shoulder = rot_pt(root, 62, body_pitch)

    fur_main = (238, 178, 72)
    fur_dark = (192, 125, 42)
    fur_light = (255, 226, 155)

    # Joint Angles for Legs
    if is_airborne:
        # Stretched out mid-air jump pose!
        fl_up, fl_kn = 35, -25
        fr_up, fr_kn = 20, -15
        bl_up, bl_kn = 145, 25
        br_up, br_kn = 160, 15
    elif action == "run":
        p1 = math.sin(t * cycle_freq)
        p2 = math.sin(t * cycle_freq + math.pi)
        fl_up, fl_kn = 90 - p1 * 42, max(0, -p1 * 45)
        fr_up, fr_kn = 90 - p2 * 42, max(0, -p2 * 45)
        bl_up, bl_kn = 90 + p1 * 42, max(0, p1 * 40)
        br_up, br_kn = 90 + p2 * 42, max(0, p2 * 40)
    elif action == "walk":
        p1 = math.sin(t * cycle_freq)
        p2 = math.sin(t * cycle_freq + math.pi)
        fl_up, fl_kn = 90 - p1 * 24, max(0, -p1 * 22)
        fr_up, fr_kn = 90 - p2 * 24, max(0, -p2 * 22)
        bl_up, bl_kn = 90 - p2 * 24, max(0, -p2 * 22)
        br_up, br_kn = 90 - p1 * 24, max(0, -p1 * 22)
    else:  # happy_wag standing pose
        fl_up, fl_kn = 82, 8
        fr_up, fr_kn = 95, 5
        bl_up, bl_kn = 98, 10
        br_up, br_kn = 85, 12

    # 1. Far-side Legs (drawn behind torso)
    draw_articulated_leg(draw, hip, 36, 36, bl_up, bl_kn, fur_dark, fur_dark)
    draw_articulated_leg(draw, shoulder, 36, 36, fl_up, fl_kn, fur_dark, fur_dark)

    # 2. Tail (pivots directly from hip joint)
    wag_speed = 24 if action == "happy_wag" else 14
    tail_angle = -135 + body_pitch + math.sin(t * wag_speed) * 28
    tail_mid = rot_pt(hip, 32, tail_angle)
    tail_tip = rot_pt(tail_mid, 28, tail_angle - 15)
    draw_capsule(draw, hip, tail_mid, 11, 8, fur_dark)
    draw_capsule(draw, tail_mid, tail_tip, 8, 4, fur_dark)

    # 3. Torso (smooth capsule connecting hip and shoulder)
    draw_capsule(draw, hip, shoulder, 34, 38, fur_main)
    # Chest highlight attached to shoulder
    chest_pt = rot_pt(shoulder, 12, 45 + body_pitch)
    draw.ellipse([chest_pt[0] - 26, chest_pt[1] - 24, chest_pt[0] + 26, chest_pt[1] + 24], fill=fur_light)

    # 4. Near-side Legs (drawn in front of torso)
    draw_articulated_leg(draw, hip, 36, 36, br_up, br_kn, fur_main, fur_light)
    draw_articulated_leg(draw, shoulder, 36, 36, fr_up, fr_kn, fur_main, fur_light)

    # 5. Neck & Collar (pivots from shoulder)
    neck_top = rot_pt(shoulder, 36, -62 + body_pitch * 0.6)
    draw_capsule(draw, shoulder, neck_top, 24, 20, fur_main)
    collar_p1 = rot_pt(shoulder, 14, -145 + body_pitch)
    collar_p2 = rot_pt(shoulder, 22, 25 + body_pitch)
    draw_capsule(draw, collar_p1, collar_p2, 7, 7, (220, 40, 40))

    # 6. Head (locked to neck_top)
    head_tilt = body_pitch * 0.5
    head_center = rot_pt(neck_top, 14, -20 + head_tilt)
    hx, hy = head_center
    draw.ellipse([hx - 44, hy - 42, hx + 46, hy + 40], fill=fur_main)

    # Snout (locked to head_center & head_tilt)
    snout_center = rot_pt(head_center, 42, 12 + head_tilt)
    sx, sy = snout_center
    draw.ellipse([sx - 26, sy - 19, sx + 28, sy + 20], fill=fur_light)

    # Nose
    nose_pt = rot_pt(snout_center, 22, -12 + head_tilt)
    draw.ellipse([nose_pt[0] - 8, nose_pt[1] - 6, nose_pt[0] + 8, nose_pt[1] + 6], fill=(30, 30, 30))

    # Mouth
    mouth_pt = rot_pt(snout_center, 8, 65 + head_tilt)
    if action == "jump_catch" and 0.35 <= progress <= 0.65:
        draw.chord([mouth_pt[0] - 18, mouth_pt[1] - 12, mouth_pt[0] + 18, mouth_pt[1] + 14], start=0, end=180, fill=(205, 65, 85))
    else:
        draw.arc([mouth_pt[0] - 14, mouth_pt[1] - 8, mouth_pt[0] + 14, mouth_pt[1] + 8], start=0, end=180, fill=(60, 30, 20), width=3)

    # Eye
    eye_pt = rot_pt(head_center, 22, -32 + head_tilt)
