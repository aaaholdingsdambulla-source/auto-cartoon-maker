import os
import json
import time
import asyncio
import requests
import edge_tts
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
HF_TOKEN = os.environ["HF_TOKEN"]
os.makedirs("assets", exist_ok=True)

prompt = """
Write a fun, engaging 2-to-3 minute children's cartoon story broken into 10 scenes.
Return ONLY valid JSON in this exact format, with no markdown formatting:
{
  "title": "Story Title",
  "scenes": [
    {
      "narration": "Engaging storytelling narration or character dialogue for this scene (around 25-35 words).",
      "image_prompt": "3D Pixar animation style movie still, cute vibrant cartoon scene, [describe visual action and characters clearly], cinematic lighting, 8k, detailed"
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

def generate_cartoon_image(image_prompt, img_path):
    api_url = "https://huggingface.co"
    headers = {"Authorization": f"Bearer {HF_TOKEN}"}
    payload = {"inputs": image_prompt}
    
    for attempt in range(4):
        res = requests.post(api_url, headers=headers, json=payload, timeout=60)
        if res.status_code == 200:
            with open(img_path, "wb") as f:
                f.write(res.content)
            return True
        print(f"Model loading or busy (status {res.status_code}), retrying in 10s...")
        time.sleep(10)
    raise RuntimeError(f"Failed to generate image: {res.text}")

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
    time.sleep(2)

print("Rendering final cartoon video...")
final_video = concatenate_videoclips(clips, method="compose")
final_video.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac")
print("Cartoon creation complete!")
