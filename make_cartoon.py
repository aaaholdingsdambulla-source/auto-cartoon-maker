import os
import json
import time
import asyncio
import textwrap
import requests
import edge_tts
from PIL import Image, ImageDraw
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
os.makedirs("assets", exist_ok=True)

prompt = """
Write a fun, engaging 3-to-5 minute children's cartoon story broken into 15 scenes.
Return ONLY valid JSON in this exact format, with no markdown formatting:
{
  "title": "Story Title",
  "scenes": [
    {
      "narration": "Engaging storytelling narration or character dialogue for this scene (around 30-40 words).",
      "image_prompt": "3D Pixar animation style, cute vibrant cartoon scene, [describe visual action and characters clearly], cinematic lighting, 16:9 aspect ratio"
    }
  ]
}
"""

print("Generating story script...")
response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=prompt,
)

raw_text = response.text.strip().removeprefix("```json").removesuffix("```").strip()
story_data = json.loads(raw_text)
print(f"Story Title: {story_data['title']}")

async def generate_voice(text, filename):
    communicate = edge_tts.Communicate(text, "en-US-AnaNeural")
    await communicate.save(filename)

def download_cartoon_image(image_prompt, img_path, seed):
    encoded_prompt = requests.utils.quote(image_prompt)
    urls = [
        f"https://pollinations.ai{encoded_prompt}?width=1280&height=720&nologo=true&seed={seed}",
        f"https://pollinations.ai{encoded_prompt}?width=1280&height=720&nologo=true&seed={seed}",
    ]
    for url in urls:
        for attempt in range(2):
            try:
                res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
                if res.status_code == 200 and len(res.content) > 5000:
                    with open(img_path, "wb") as f:
                        f.write(res.content)
                    with Image.open(img_path) as im:
                        im.verify()
                    return True
            except Exception as e:
                print(f"Image fetch retry ({attempt+1}) failed: {e}")
                time.sleep(3)
    return False

def create_fallback_image(text, img_path, idx):
    colors = [(52, 152, 219), (155, 89, 182), (46, 204, 113), (230, 126, 34), (231, 76, 60)]
    bg_color = colors[idx % len(colors)]
    img = Image.new("RGB", (1280, 720), color=bg_color)
    draw = ImageDraw.Draw(img)
    wrapped = "\n".join(textwrap.wrap(text, width=55))
    draw.text((120, 300), wrapped, fill=(255, 255, 255))
    img.save(img_path)

clips = []
for idx, scene in enumerate(story_data["scenes"]):
    print(f"Processing Scene {idx + 1}/{len(story_data['scenes'])}...")
    audio_path = f"assets/audio_{idx}.mp3"
    img_path = f"assets/img_{idx}.jpg"

    asyncio.run(generate_voice(scene["narration"], audio_path))

    success = download_cartoon_image(scene["image_prompt"], img_path, idx + 100)
    if not success:
        print(f"Using fallback scene card for scene {idx + 1}")
        create_fallback_image(scene["narration"], img_path, idx)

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
    time.sleep(2)

print("Rendering final cartoon video...")
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac")
print("Cartoon creation complete!")
