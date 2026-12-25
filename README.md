# Zelva-style-

Ye project ek **automatic video banane wala pipeline** hai. Aap sirf topic dete ho (jaise "Apollo 13 ki real story"), aur GitHub Actions apne aap ye sab karta hai:

1. **Script** likhta hai (AI se) aur ek **fact-check** list banata hai
2. **Voice** (narration) banata hai
3. **Images** banata hai
4. **ffmpeg** se sab jod kar `video.mp4` banata hai

Sab kuch phone se ho jata hai. Laptop ki zaroorat nahi.

> **Honest note:** Ye abhi sirf skeleton hai. Offline tests pass hote hain, lekin real API keys aur real ffmpeg ke saath abhi test **nahi** hua. Pehli baar chalane par chhoti errors aa sakti hain. Pehle `mock` mode se start karo.

## Folder map

| Folder / file | Kya hai |
|---|---|
| `config/style.json` | Channel ka style (naam, tone, voice, image style, short/long settings, providers) |
| `prompts/` | AI ko diye jane wale instructions (script short, script long, image) |
| `src/` | Python code (script, voice, images, ffmpeg assembly, CLI) |
| `tests/` | Automatic tests (internet ke bina chalte hain) |
| `.github/workflows/make-video.yml` | Wo button jo pipeline chalata hai |
| `output/` | Result yahin banta hai (GitHub par save nahi hota, sirf artifact me milta hai) |

## Step 1: Secrets add karo (phone se)

Real mode ke liye API keys chahiye. Mock mode me keys nahi chahiye, to pehle skip kar sakte ho.

1. Apni repo kholo, **Settings** par jao
2. **Secrets and variables** > **Actions** > **New repository secret**
3. In naamo se secret banao (naam bilkul same hone chahiye, capital letters me):
   - `OPENAI_API_KEY`
   - `GEMINI_API_KEY`
   - `ANTHROPIC_API_KEY`
   - `ELEVENLABS_API_KEY`
4. Sirf wahi keys daalo jo aap use karoge. Baaki khaali chhod do.

Keys kabhi code, chat ya README me mat likho. Sirf secrets me.

## Step 2: Workflow chalao

1. Repo me **Actions** tab kholo
2. Left list me **Make video** chuno
3. **Run workflow** dabao
4. Fields bharo:
   - **topic**: story ka topic
   - **format**: `short` (vertical, 58 sec tak) ya `long` (horizontal, 8 se 12 min)
   - **mock**: **pehli baar ON (true) rakho**. Ye free hai aur fake data se test karta hai
5. Green **Run workflow** button dabao

Agar phone par Actions ya Run workflow button na dikhe, browser me **Desktop site** ON karo.

## Step 3: Result download karo

1. Actions me apna run kholo (jab tick green ho jaye)
2. Neeche **Artifacts** section me **video-output** milega
3. Usse download karo (zip file hogi). Andar: `video.mp4`, `script.json`, `fact_check.md`, `manifest.json`

## Style baad me bharna (`config/style.json`)

Is file me placeholders hain. Baad me inhe apne hisaab se badlo:

- `channel_name`: apne channel ka naam
- `visual_style`: abhi "2D/3D animated" placeholder hai
- `tone`, `voice`, `image_style_prompt`
- `style_guide_status`: abhi `TODO: fill after reference analysis`
- `formats`: short aur long ka size, time aur word count
- `providers`: kaun sa AI use hoga

## Provider options

| Kaam | Option | Cost |
|---|---|---|
| Script (`llm`) | `openai`, `gemini`, `claude`, `mock` | Paid (Gemini ka free tier ho sakta hai, apni limits check karo) |
| Voice (`tts`) | `edge` | Free, key nahi chahiye |
| | `openai`, `elevenlabs` | Paid |
| Images (`image`) | `placeholder` | Free, sirf colour card with text |
| | `openai` | Paid, real AI images |
| Sab kuch | `mock` | Free, fake output, testing ke liye |

Default: `llm=openai`, `tts=edge`, `image=placeholder`. Provider badalna ho to `config/style.json` ke `providers` me naam change karo.

## Originality aur fact-check rules

- Content **original** hona chahiye. Kisi dusre channel ki script, images ya voice copy mat karo. Reference channel ke assets use nahi hote.
- Story **real** honi chahiye. AI ko bola gaya hai ke facts invent na kare aur uncertain claims ko flag kare.
- AI galat bhi ho sakta hai. Isliye har video ke saath `fact_check.md` aati hai (sources aur flagged claims).
- **Upload se pehle insaan (aap) ko `fact_check.md` padhni hai aur sources khud check karne hain.** Ye step skip mat karo.

## YouTube upload

YouTube upload abhi **enabled nahi hai** aur code me hai bhi nahi. Video download karke aap khud upload karo. Baad me automatic upload add kiya ja sakta hai (uske liye alag YouTube API setup lagega).

## Computer par chalane ka tareeka (optional)

```
python -m pytest -q tests/
python -m src.main --topic "Test story" --format short --mock
```
