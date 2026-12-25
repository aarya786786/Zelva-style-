# Story Shorts Pipeline

Ye project ek **automatic YouTube Shorts banane wala pipeline** hai. Aap sirf topic dete ho (jaise "Apollo 13 ki real story"), aur GitHub Actions apne aap ye sab karta hai:

1. **Script** likhta hai (Gemini AI se) aur ek **fact-check** list banata hai
2. **Voice** (narration) banata hai (ElevenLabs, fail ho to free Edge voice)
3. **Images** banata hai (2D graphic-novel style)
4. **ffmpeg** se sab jod kar vertical `video.mp4` banata hai, bade **peele (yellow) captions** ke saath

Sab kuch phone se ho jata hai. Laptop ki zaroorat nahi.

> **Sirf Shorts.** Long video format hata diya gaya hai. Ab sirf `short` (vertical, 58 sec tak) chalta hai.

> **Honest note:** Offline tests pass hote hain, lekin real API keys aur real ffmpeg ke saath abhi test **nahi** hua. Pehli baar chalane par chhoti errors aa sakti hain. Pehle `mock` mode se start karo. Neeche "Kya pakka nahi hai" section padho.

## Style

- Real survival aur shocking true stories
- Title: "Why/How + dramatic detail + ek emoji", jaise `She Survived Her Own Execution 😱`
- Visual: 2D illustrated graphic-novel, moti kali outline, flat colours, halki texture, garam dhundhli roshni (yellow, orange, pink). Characters aur palette original hain
- Narration: simple English, chhote sentences, pehla sentence shocking hook, story order me, end me twist
- Kabhi kabhi screen par location card (script me scene ka `location` field)
- Violence **non-graphic** (`graphic_content: "implied"`): silhouettes, shadows, off-screen action, dim shots. Gore ya khoon ke close-up nahi

## Folder map

| Folder / file | Kya hai |
|---|---|
| `config/style.json` | Channel ka style, providers, models, caption settings |
| `prompts/` | AI ko diye jane wale instructions (script short, image) |
| `src/` | Python code (script, voice, images, ffmpeg assembly, CLI) |
| `tests/` | Automatic tests (internet ke bina chalte hain) |
| `.github/workflows/make-video.yml` | Wo button jo pipeline chalata hai |
| `output/` | Result yahin banta hai (GitHub par save nahi hota, sirf artifact me milta hai) |

## Step 1: API keys lo (phone se)

**Gemini key (script ke liye):**
1. Browser me [aistudio.google.com](https://aistudio.google.com) kholo, Google account se login karo
2. **Get API key** dabao, phir **Create API key**
3. Key copy karo

**ElevenLabs key (voice ke liye):**
1. [elevenlabs.io](https://elevenlabs.io) par login karo
2. Profile icon dabao, phir **API Keys**
3. Naya key banao aur copy karo (free plan par limits hoti hain)

## Step 2: Secrets add karo

1. Apni repo kholo, **Settings** par jao
2. **Secrets and variables** > **Actions** > **New repository secret**
3. Ye do secret banao (naam bilkul same, capital letters me):
   - `GEMINI_API_KEY`
   - `ELEVENLABS_API_KEY`
4. Optional (sirf agar OpenAI ya Claude use karna ho): `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`

Keys kabhi code, chat ya README me mat likho. Sirf secrets me.

## Step 3: Workflow chalao

1. Repo me **Actions** tab kholo
2. Left list me **Make video** chuno
3. **Run workflow** dabao
4. Fields bharo:
   - **topic**: story ka topic
   - **format**: `short`
   - **mock**: **pehli baar `true` rakho** (free, fake data, keys nahi chahiye). Sab theek chale to dubara `false` karke real run karo
5. Green **Run workflow** button dabao

Agar phone par Run workflow button na dikhe, browser me **Desktop site** ON karo.

## Step 4: Result download karo

1. Actions me apna run kholo
2. Neeche **Artifacts** me **video-output** milega (run fail ho tab bhi jo files bani wo milti hain)
3. Download karo (zip). Andar: `video.mp4`, `script.json`, `fact_check.md`, `manifest.json`

## Providers

| Kaam | Default | Fallback / options |
|---|---|---|
| Script (`llm`) | `gemini` (`gemini-2.5-flash`) | `openai`, `claude`, `mock` |
| Voice (`tts`) | `elevenlabs` | `edge` (free, key nahi) automatic fallback; `openai` |
| Images (`image`) | `pollinations` (free, key nahi) | `gemini` (Gemini image model), `openai`, `placeholder` (colour card); fail hone par placeholder |
| Sab kuch | `mock` | Free, fake output, testing ke liye |

Provider `config/style.json` ke `providers` me badlo. Network errors par har call kuch baar retry hoti hai.

**Image default kyun Pollinations?** Ye free hai aur key nahi maangta, isliye phone se setup sabse aasan. Gemini image free tier par har account me milega ye pakka nahi, isliye usse default nahi banaya. Ye meri judgement hai, test se confirm nahi hua. Agar Pollinations kharab nikle to `"image": "gemini"` try karo.

## Config ki important settings (`config/style.json`)

- `channel_name`: abhi `YOUR_CHANNEL_NAME` placeholder hai, apna naam daalo
- `graphic_content`: `implied` (default) ya `allowed`. Image prompt me hard rule ban kar jata hai
- `caption`: `color` (`#FFD400`), `outline`, `words_per_chunk` (2 se 3 shabd ek saath)
- `models`: `gemini`, `gemini_image`, `elevenlabs_model`, `elevenlabs_voice_id`, `elevenlabs_voice_settings`
- `formats.short`: `max_seconds` 58, `word_target` 130

**Length:** voice banne ke baad asli duration naapi jati hai. Agar 58 sec se zyada ho to script ek baar chhoti karke dobara likhi jati hai. Phir bhi zyada ho to error aata hai. Captions default ON hain (`--no-captions` se band).

## Kya pakka nahi hai (honest uncertainty)

- **Pollinations:** endpoint aur free limits badal sakte hain. Busy hone par rate limit ya error aa sakta hai. Tab placeholder card lagta hai (`manifest.json` me `image_fallbacks` count dikhta hai)
- **Gemini image:** `gemini-2.5-flash-image` free tier par available hai ya nahi, region aur account par depend karta hai
- **Model names badal sakte hain:** Gemini aur ElevenLabs (`eleven_multilingual_v2`) ke naam purane ho sakte hain. Error aaye to `models` me naya naam daalo
- **ElevenLabs:** free plan me monthly character limit hoti hai. Khatam hone par Edge voice fallback lagta hai
- **ffmpeg captions aur location cards:** `drawtext` filter real ffmpeg par abhi test nahi hua. Font ya spacing ki dikkat ho sakti hai
- Real API calls ka koi end-to-end test nahi hua (sandbox me internet nahi tha)

## Originality aur fact-check rules

- Content **original** hona chahiye. Kisi dusre channel ki script, images ya voice copy mat karo. Kisi reference channel ke assets use nahi hote.
- Story **real** honi chahiye. AI ko bola gaya hai ke facts invent na kare aur uncertain claims ko flag kare.
- AI galat bhi ho sakta hai. Isliye har video ke saath `fact_check.md` aati hai (sources aur flagged claims).
- **Upload se pehle insaan (aap) ko `fact_check.md` padhni hai aur sources khud check karne hain.** Ye step skip mat karo.

## YouTube upload

Upload abhi code me nahi hai. Video download karke aap khud upload karo.

## Computer par chalane ka tareeka (optional)

```
pip install -r requirements.txt
python -m pytest -q tests/
python -m src.main --topic "Test story" --format short --mock
```

Real mode me `GEMINI_API_KEY` aur `ELEVENLABS_API_KEY` environment variable me set karo (`--mock` hatao).
