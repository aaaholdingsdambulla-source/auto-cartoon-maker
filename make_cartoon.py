import os
import json
import time
import asyncio
import textwrap
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont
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
      "image_prompt": "3D Pixar animation style, cute vibrant cartoon scene, [describe visual action and characters clearly], cinematic lighting"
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

def clean_ascii(text):
    return (
        text.replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("—", "-")
        .replace("–", "-")
        .encode("ascii", "ignore")
        .decode("ascii")
    )

def download_cartoon_image(image_prompt, img_path, seed):
    encoded = requests.utils.quote(image_prompt)
    urls = [
        f"https://pollinations.ai{encoded}?width=1280&height=720&nologo=true&seed={seed}&model=flux",
        f"https://api.airforce{encoded}&model=flux&size=16:9",
    ]
    for url in urls:
        for attempt in range(2):
            try:
                res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
                if res.status_code == 200 and len(res.content) > 10000:
                    with open(img_path, "wb") as f:
                        f.write(res.content)
                    with Image.open(img_path) as im:
                        im.verify()
                    return True
            except Exception as e:
                print(f"Fetch retry ({attempt+1}): {e}")
                time.sleep(2)
    return False

def create_fallback_image(text, img_path, idx):
    palettes = [
        ((41, 128, 185), (109, 213, 250)),
        ((142, 68, 173), (195, 155, 211)),
        ((39, 174, 96), (130, 224, 170)),
        ((211, 84, 0), (245, 176, 65)),
        ((192, 57, 43), (241, 148, 138)),
    ]
    c1, c2 = palettes[idx % len(palettes)]
    img = Image.new("RGB", (1280, 720), color=c1)
    draw = ImageDraw.Draw(img)
    for y in range(720):
        r = int(c1[0] + (c2[0] - c1[0]) * (y / 720))
        g = int(c1[1] + (c2[1] - c1[1]) * (y / 720))
        b = int(c1[2] + (c2[2] - c1[2]) * (y / 720))
        draw.line([(0, y), (1280, y)], fill=(r, g, b))

    draw.rounded_rectangle([80, 120, 1200, 600], radius=30, fill=(20, 20, 35))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 36)
    except Exception:
        font = ImageFont.load_default()

    safe_text = clean_ascii(text)
    wrapped = "\n".join(textwrap.wrap(safe_text, width=48))
    draw.multiline_text((130, 220), wrapped, fill=(255, 255, 255), font=font, spacing=14)
    img.save(img_path)

clips = []
for idx, scene in enumerate(story_data["scenes"]):
    print(f"Processing Scene {idx + 1}/{len(story_data['scenes'])}...")
    audio_path = f"assets/audio_{idx}.mp3"
    img_path = f"assets/img_{idx}.jpg"

    asyncio.run(generate_voice(scene["narration"], audio_path))

    success = download_cartoon_image(scene["image_prompt"], img_path, idx + 100)
    if not success:
        print(f"Generating illustrated scene card for scene {idx + 1}")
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
    time.sleep(1)

print("Rendering final cartoon video...")
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac")
print("Cartoon creation complete!")
