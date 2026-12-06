import os
import json
import time
import base64
import asyncio
from io import BytesIO
import requests
import edge_tts
from PIL import Image
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
CF_ACCOUNT_ID = os.environ["CLOUDFLARE_ACCOUNT_ID"].strip()
CF_API_TOKEN = os.environ["CLOUDFLARE_API_TOKEN"].strip()
os.makedirs("assets", exist_ok=True)

CF_BASE = "https://api." + "cloudflare.com" + "/client/v4/accounts/"

prompt = """
Write a fun, engaging 2-minute children's cartoon story broken into 8 scenes.
Return ONLY valid JSON in this exact format, with no markdown formatting:
{
  "title": "Story Title",
  "scenes": [
    {
      "narration": "Engaging storytelling narration or character dialogue for this scene (around 25-30 words).",
      "image_prompt": "3D Pixar animation style movie still, cute vibrant cartoon scene, [describe visual action and characters clearly], cinematic lighting, 8k, detailed, no text"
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

def generate_cartoon_image(image_prompt, img_path):
    url = f"{CF_BASE}{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    headers = {"Authorization": f"Bearer {CF_API_TOKEN}"}
    payload = {"prompt": image_prompt, "steps": 4}

    for attempt in range(4):
        res = requests.post(url, headers=headers, json=payload, timeout=60)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and "image" in data.get("result", {}):
                img_bytes = base64.b64decode(data["result"]["image"])
                image = Image.open(BytesIO(img_bytes))
                image.convert("RGB").save(img_path)
                return True
        print(f"Cloudflare retry ({attempt + 1}): {res.status_code} - {res.text[:150]}")
        time.sleep(5)
    raise RuntimeError(f"Failed to generate image via Cloudflare: {res.status_code} - {res.text[:200]}")

story_data = generate_story()
print(f"Story Title: {story_data['title']}")

async def generate_voice(text, filename):
    communicate = edge_tts.Communicate(text, "en-US-AnaNeural")
    await communicate.save(filename)

clips = []
for idx, scene in enumerate(story_data["scenes"]):
    print(f"Processing Scene {idx + 1}/{len(story_data['scenes'])}...")
    audio_path = f"assets/audio_{idx}.mp3"
    img_path = f"assets/img_{idx}.jpg"

    asyncio.run(generate_voice(scene["narration"], audio_path))
    generate_cartoon_image(scene["image_prompt"], img_path)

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
    time.sleep(1)

print("Rendering final cartoon video...")
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac")
print("Cartoon creation complete!")
