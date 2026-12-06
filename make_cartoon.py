import os, json, time, base64, requests
from io import BytesIO
from PIL import Image
from gtts import gTTS
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
CF_ID = os.environ["CLOUDFLARE_ACCOUNT_ID"].strip()
CF_TOK = os.environ["CLOUDFLARE_API_TOKEN"].strip()
os.makedirs("assets", exist_ok=True)

prompt = """
Write a heartwarming 2-minute children's moral bedtime story in simple, natural spoken Sinhala (කතා කරන සිංහල) broken into 8 scenes.
Rules for Sinhala text: Use simple everyday Sinhala words, short sentences, proper commas and periods for natural pauses, and ZERO English words or complex conjunct letters.
For EACH scene, provide:
1. "narration": Simple spoken Sinhala storytelling (around 20-30 words).
2. "image_prompt": Safe, family-friendly English prompt for a 3D Pixar animation movie still focusing on cute animals, nature, glowing stars, and magical landscapes (avoid words like kid, child, bed, naked, or body parts).
Return ONLY valid JSON in this exact format:
{"title": "Sinhala Story Title", "scenes": [{"narration": "සිංහල කතාව...", "image_prompt": "3D Pixar animation..."}]}
"""

def get_story():
    for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]:
        try:
            res = client.models.generate_content(model=m, contents=prompt)
            txt = res.text.strip().strip("`").removeprefix("json").strip()
            data = json.loads(txt)
            if data.get("scenes"):
                return data
        except Exception:
            time.sleep(5)
    raise RuntimeError("Gemini busy, please retry.")

def make_image(img_prompt, path):
    host = "api." + "cloudflare." + "com"
    url = f"https://{host}/client/v4/accounts/{CF_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    headers = {"Authorization": f"Bearer {CF_TOK}"}
    prompts_to_try = [
        img_prompt,
        "3D Pixar animation style, cute magical forest landscape with glowing fireflies, flowers, and a happy little puppy, cinematic lighting, 8k, no text",
        "3D Pixar animation style, colorful sunny meadow with rainbow, butterflies, and lush green trees, cinematic lighting, 8k, no text"
    ]
    for p in prompts_to_try:
        for _ in range(2):
            r = requests.post(url, headers=headers, json={"prompt": p, "steps": 4}, timeout=60)
            if r.status_code == 200 and r.json().get("success"):
                b64 = r.json()["result"]["image"]
                Image.open(BytesIO(base64.b64decode(b64))).convert("RGB").resize((1280, 720)).save(path)
                return
            if r.status_code == 400:
                break
            time.sleep(4)
    raise RuntimeError(f"Cloudflare error: {r.status_code} {r.text[:120]}")

def make_voice(text, path):
    tts = gTTS(text=text, lang="si", slow=False)
    tts.save(path)

story = get_story()
print("Story Title:", story["title"])

clips = []
for i, sc in enumerate(story["scenes"]):
    print(f"Scene {i+1}/{len(story['scenes'])}...")
    ap, ip = f"assets/a_{i}.mp3", f"assets/i_{i}.jpg"
    make_voice(sc["narration"], ap)
    make_image(sc["image_prompt"], ip)
    ac = AudioFileClip(ap)
    dur = ac.duration + 0.5
    clip = ImageClip(ip).set_duration(dur).resize(lambda t: 1 + 0.04 * t).set_position("center").set_audio(ac)
    clips.append(clip)

final = concatenate_videoclips(clips, method="compose")
final.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac")
print("Done!")

