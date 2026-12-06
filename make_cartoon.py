import os, json, time, base64, asyncio, textwrap, requests, edge_tts
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
CF_ID = os.environ["CLOUDFLARE_ACCOUNT_ID"].strip()
CF_TOK = os.environ["CLOUDFLARE_API_TOKEN"].strip()
os.makedirs("assets", exist_ok=True)

prompt = 'Write a heartwarming 2-minute kids moral bedtime story about a brave little puppy in 8 scenes. Return ONLY valid JSON: {"title": "Story Title", "scenes": [{"narration": "25 words story text", "image_prompt": "3D Pixar animation movie still, cute golden puppy, vibrant colors, cinematic lighting, 8k, no text"}]}'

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
    for _ in range(3):
        r = requests.post(url, headers=headers, json={"prompt": img_prompt, "steps": 4}, timeout=60)
        if r.status_code == 200 and r.json().get("success"):
            b64 = r.json()["result"]["image"]
            Image.open(BytesIO(base64.b64decode(b64))).convert("RGB").resize((1280, 720)).save(path)
            return
        time.sleep(4)
    raise RuntimeError(f"Cloudflare error: {r.status_code} {r.text[:120]}")

def add_subtitle(img_path, text):
    img = Image.open(img_path).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle([80, 560, 1200, 685], fill=(0, 0, 0, 175))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
    except Exception:
        font = ImageFont.load_default()
    lines = "\n".join(textwrap.wrap(text, width=68))
    draw.multiline_text((110, 580), lines, fill=(255, 255, 255, 255), font=font, spacing=8)
    Image.alpha_composite(img, overlay).convert("RGB").save(img_path)

async def make_voice(text, path):
    await edge_tts.Communicate(text, "en-US-AnaNeural").save(path)

story = get_story()
print("Title:", story["title"])

clips = []
for i, sc in enumerate(story["scenes"]):
    print(f"Scene {i+1}/{len(story['scenes'])}...")
    ap, ip = f"assets/a_{i}.mp3", f"assets/i_{i}.jpg"
    asyncio.run(make_voice(sc["narration"], ap))
    make_image(sc["image_prompt"], ip)
    add_subtitle(ip, sc["narration"])
    ac = AudioFileClip(ap)
    dur = ac.duration + 0.5
    clip = ImageClip(ip).set_duration(dur).resize(lambda t: 1 + 0.04 * t).set_position("center").set_audio(ac)
    clips.append(clip)

final = concatenate_videoclips(clips, method="compose")
final.write_videofile("final_cartoon.mp4", fps=24, codec="libx264", audio_codec="aac")
print("Done!")
