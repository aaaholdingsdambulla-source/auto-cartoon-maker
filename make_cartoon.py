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

def draw_puppy_frame(t, duration, action):
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), (135, 206, 250))
    draw = ImageDraw.Draw(img)

    # Sun
    draw.ellipse([1080, 50, 1200, 170], fill=(255, 223, 0))

    if action == "run":
        speed, leg_freq, leg_amp = 320, 16, 28
    elif action == "walk":
        speed, leg_freq, leg_amp = 130, 8, 18
    elif action == "jump_catch":
        speed, leg_freq, leg_amp = 240, 14, 25
    else:
        speed, leg_freq, leg_amp = 0, 0, 0

    scroll = t * speed

    # Moving Clouds
    for i in range(4):
        cx = int((i * 380 - scroll * 0.25) % (W + 250)) - 120
        cy = 90 + (i % 2) * 45
        draw.ellipse([cx, cy, cx + 130, cy + 55], fill=(255, 255, 255))
        draw.ellipse([cx + 35, cy - 20, cx + 115, cy + 45], fill=(255, 255, 255))

    # Rolling Hills
    draw.ellipse([-200, 380, 750, 680], fill=(102, 187, 106))
    draw.ellipse([500, 360, 1500, 680], fill=(85, 170, 90))

    # Ground / Grass
    draw.rectangle([0, 510, W, H], fill=(67, 160, 71))
    draw.rectangle([0, 510, W, 525], fill=(129, 199, 132))

    # Scrolling Park Trees
    for i in range(5):
        tx = int((i * 320 - scroll * 0.8) % (W + 200)) - 100
        draw.rectangle([tx + 35, 380, tx + 65, 515], fill=(121, 85, 72))
        draw.ellipse([tx, 290, tx + 100, 410], fill=(46, 125, 50))
        draw.ellipse([tx + 15, 260, tx + 85, 350], fill=(56, 142, 60))

    # Puppy Jump & Bounce Physics
    jump_offset = 0
    progress = t / max(duration, 0.1)
    caught_ball = False

    if action == "jump_catch":
        if 0.25 <= progress <= 0.75:
            jump_phase = (progress - 0.25) / 0.50
            jump_offset = int(math.sin(jump_phase * math.pi) * 165)
        if progress >= 0.50:
            caught_ball = True
    elif action in ("walk", "run"):
        jump_offset = int(abs(math.sin(t * leg_freq)) * (14 if action == "run" else 6))
    elif action == "happy_wag":
        jump_offset = int(abs(math.sin(t * 7)) * 12)

    px = 460
    py = 455 - jump_offset

    fur_main = (235, 175, 75)
    fur_dark = (195, 130, 45)
    fur_light = (255, 224, 150)

    # Tail (wagging)
    wag = math.sin(t * (22 if action == "happy_wag" else 14)) * 22
    tail_points = [(px - 75, py - 10), (px - 125, py - 55 + wag), (px - 105, py - 65 + wag), (px - 65, py - 20)]
    draw.polygon(tail_points, fill=fur_dark)

    # Legs swing
    swing1 = math.sin(t * leg_freq) * leg_amp if leg_freq else 0
    swing2 = -swing1
    if action == "jump_catch" and jump_offset > 30:
        swing1, swing2 = -30, 35

    # Back Legs
    draw.rounded_rectangle([px - 65 + swing2, py + 15, px - 40 + swing2, py + 75], radius=10, fill=fur_dark)
    draw.rounded_rectangle([px + 35 + swing1, py + 15, px + 60 + swing1, py + 75], radius=10, fill=fur_dark)

    # Torso
    draw.rounded_rectangle([px - 80, py - 35, px + 80, py + 35], radius=35, fill=fur_main)
    draw.ellipse([px + 10, py - 20, px + 75, py + 30], fill=fur_light)

    # Front Legs
    draw.rounded_rectangle([px - 55 + swing1, py + 20, px - 28 + swing1, py + 80], radius=10, fill=fur_main)
    draw.rounded_rectangle([px + 45 + swing2, py + 20, px + 72 + swing2, py + 80], radius=10, fill=fur_main)

    # Collar
    draw.rounded_rectangle([px + 52, py - 42, px + 76, py + 8], radius=6, fill=(220, 40, 40))

    # Head
    hx, hy = px + 85, py - 45
    draw.ellipse([hx - 48, hy - 45, hx + 55, hy + 42], fill=fur_main)
    draw.ellipse([hx + 20, hy - 10, hx + 75, hy + 32], fill=fur_light)
    draw.ellipse([hx + 62, hy - 8, hx + 78, hy + 6], fill=(30, 30, 30))

    # Mouth
    if action == "jump_catch" and 0.35 <= progress <= 0.65:
        draw.chord([hx + 25, hy + 5, hx + 68, hy + 30], start=0, end=180, fill=(200, 60, 80))
    else:
        draw.arc([hx + 30, hy + 8, hx + 62, hy + 24], start=0, end=180, fill=(60, 30, 20), width=3)

    # Eye
    draw.ellipse([hx + 16, hy - 22, hx + 32, hy - 6], fill=(20, 20, 20))
    draw.ellipse([hx + 20, hy - 19, hx + 25, hy - 14], fill=(255, 255, 255))

    # Floppy Ear
    ear_bounce = int(jump_offset * 0.15)
    draw.rounded_rectangle([hx - 25, hy - 35 - ear_bounce, hx + 5, hy + 20 - ear_bounce], radius=14, fill=fur_dark)

    # Red Ball Animation
    if action == "jump_catch":
        if not caught_ball:
            ball_t = progress / 0.50
            bx = int(1150 - ball_t * (1150 - (hx + 72)))
            by = int(480 - math.sin(ball_t * math.pi) * 230)
        else:
            bx, by = hx + 72, hy + 14
        draw.ellipse([bx - 18, by - 18, bx + 18, by + 18], fill=(235, 35, 35))
        draw.ellipse([bx - 10, by - 10, bx - 3, by - 3], fill=(255, 160, 160))
    elif action == "happy_wag":
        bx, by = px + 180, 505
        draw.ellipse([bx - 18, by - 18, bx + 18, by + 18], fill=(235, 35, 35))

    return np.array(img)

clips = []
for idx, scene in enumerate(story_data["scenes"]):
    action = scene.get("action", "walk")
    print(f"Animating Scene {idx + 1}/{len(story_data['scenes'])} ({action})...")
    audio_path = f"assets/audio_{idx}.mp3"
    asyncio.run(generate_voice(scene["narration"], audio_path))

    audio_clip = AudioFileClip(audio_path)
    duration = audio_clip.duration + 0.5

    anim_clip = (
        VideoClip(lambda t, d=duration, a=action: draw_puppy_frame(t, d, a), duration=duration)
        .set_fps(24)
        .set_audio(audio_clip)
    )
    clips.append(anim_clip)

print("Rendering final 24fps cartoon video...")
final_video = concatenate_videoclips(clips, method="chain")
final_video.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac", preset="ultrafast")
print("Animation complete!")
