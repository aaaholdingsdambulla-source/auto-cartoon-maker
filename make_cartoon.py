import os
import json
import time
import asyncio
import cairosvg
import edge_tts
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
os.makedirs("assets", exist_ok=True)

prompt = """
Write a fun, engaging 2-minute children's cartoon story broken into 8 scenes.
For EACH scene, also generate a rich, colorful, cute 2D vector cartoon illustration in valid SVG code (viewBox="0 0 1280 720") showing the characters, background scenery, sky, trees, and action clearly.
Return ONLY valid JSON in this exact format, with no markdown formatting:
{
  "title": "Story Title",
  "scenes": [
    {
      "narration": "Engaging storytelling narration or character dialogue for this scene (around 25-30 words).",
      "svg_code": "<svg xmlns='http://w3.org' viewBox='0 0 1280 720' width='1280' height='720'>...</svg>"
    }
  ]
}
"""

def generate_story():
    models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]
    for attempt in range(6):
        model_name = models_to_try[attempt % len(models_to_try)]
        try:
            print(f"Generating cartoon story & artwork with {model_name} (attempt {attempt + 1})...")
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

story_data = generate_story()
print(f"Story Title: {story_data['title']}")

async def generate_voice(text, filename):
    communicate = edge_tts.Communicate(text, "en-US-AnaNeural")
    await communicate.save(filename)

clips = []
for idx, scene in enumerate(story_data["scenes"]):
    print(f"Processing Scene {idx + 1}/{len(story_data['scenes'])}...")
    audio_path = f"assets/audio_{idx}.mp3"
    img_path = f"assets/img_{idx}.png"

    asyncio.run(generate_voice(scene["narration"], audio_path))
    
    # Convert Gemini's SVG Cartoon Illustration into HD PNG Image
    cairosvg.svg2png(bytestring=scene["svg_code"].encode("utf-8"), write_to=img_path, output_width=1280, output_height=720)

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
