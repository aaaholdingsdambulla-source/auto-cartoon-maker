import os
import json
import time
import asyncio
import requests
import edge_tts
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
os.makedirs("assets", exist_ok=True)

HORDE_BASE = "https://aihorde.net" + "/api/v2/generate"

prompt = """
Write a fun, engaging 2-minute children's cartoon story broken into 8 scenes.
Return ONLY valid JSON in this exact format, with no markdown formatting:
{
  "title": "Story Title",
  "scenes": [
    {
      "narration": "Engaging storytelling narration or character dialogue for this scene (around 25-30 words).",
      "image_prompt": "3D Pixar animation style, cute vibrant cartoon scene, [describe visual action and characters clearly], cinematic lighting, colorful, masterpiece"
    }
  ]
}
"""

def generate_story():
    models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]
    for attempt in range(6):
        model_name = models_to_try[attempt % len(models_to_try)]
        try:
            print(f"Generating story script with {model_name} (attempt {attempt + 1})...")
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            raw_text = response.text.strip().removeprefix("```json").removesuffix("```").strip()
            return json.loads(raw_text)
        except Exception as e:
            print(f"Server busy ({e}), retrying in 15 seconds...")
            time.sleep(15)
    raise RuntimeError("Gemini servers are currently overloaded. Try again in a few minutes.")

def generate_horde_image(image_prompt, img_path):
    headers = {
        "apikey": "0000000000",
        "Client-Agent": "auto-cartoon-maker:1.0:github",
        "Content-Type": "application/json",
    }
    payload = {
        "prompt": f"{image_prompt} ### blurry, ugly, distorted, text, watermark, bad anatomy",
        "params": {
            "width": 768,
            "height": 512,
            "steps": 20,
            "n": 1,
        },
        "nsfw": False,
        "censor_nsfw": True,
        "r2": True,
    }
    res = requests.post(f"{HORDE_BASE}/async", headers=headers, json=payload, timeout=30)
    res.raise_for_status()
    job_id = res.json()["id"]

    for _ in range(72):  # Wait up to 6 minutes in the free queue
        time.sleep(5)
        check = requests.get(f"{HORDE_BASE}/status/{job_id}", headers=headers, timeout=30).json()
        if check.get("done") and check.get("generations"):
            img_url = check["generations"][0]["img"]
            img_bytes = requests.get(img_url, timeout=30).content
            with open(img_path, "wb") as f:
                f.write(img_bytes)
            return True
    raise RuntimeError("AI Horde queue timed out for this scene.")

story_data = generate_story()
print(f"Story Title: {story_data['title']}")

async def generate_voice(text, filename):
    communicate = edge_tts.Communicate(text, "en-US-AnaNeural")
    await communicate.save(filename)

clips = []
for idx, scene in enumerate(story_data["scenes"]):
    print(f"Processing Scene {idx + 1}/{len(story_data['scenes'])} (waiting in free AI Horde queue)...")
    audio_path = f"assets/audio_{idx}.mp3"
    img_path = f"assets/img_{idx}.webp"

    asyncio.run(generate_voice(scene["narration"], audio_path))
    generate_horde_image(scene["image_prompt"], img_path)

    audio_clip = AudioFileClip(audio_path)
    duration = audio_clip.duration + 0.5
    img_clip = (
        ImageClip(img_path)
        .set_duration(duration)
        .resize(lambda t: 1 + 0.04 * t)
        .set_position("center")
        .set_audio(audio_clip)
    )
    clips.append(img_clip)

print("Rendering final cartoon video...")
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac")
print("Cartoon creation complete!")
