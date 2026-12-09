# The Wax Whisperer – Instagram robot

**What it does each week (4 posts: 2 Reels + 2 still images):** picks a topic, has Gemini write the
headline, Reel phrases and caption (with the booking link), has Gemini make a photorealistic photo,
lays it out in the high-end style (Cormorant Garamond + Jost, cream wash, thin frame), adds
royalty-free music to Reels, emails each post to thewaxwhisperer@gmail.com for approval, then posts it to
Instagram at the scheduled time.

Instagram: @the_wax_whisperer_ · Website: thewaxwhisperer.ca · Approvals: thewaxwhisperer@gmail.com

She approves every post by email (tap APPROVED / NOT APPROVED / REDO, or reply yes / no / redo) until she has answered at least 50 posts with a
90%+ approval rate. Then the robot emails her to choose: AUTO (post automatically - she still gets
every post first and can tap NOT APPROVED or REDO) or KEEP <days> (keep approving; it asks again after
that many days). Her own ideas and special-day posts always wait for her YES.

Cost: about $1-2 a month for Gemini photos; everything else is free (GitHub Actions, Meta's
Instagram API, Gmail, Gemini's free tier for writing).

---

## How it works

Every hour GitHub wakes the robot (`.github/workflows/waxbot.yml`). It:

1. reads her email answers (APPROVED / NOT APPROVED / REDO, or typed yes / no / redo) and commands (PAUSE / RESUME / STATUS)
2. publishes any post that is due and approved (or automatic once she chooses AUTO)
3. makes posts for the next 7 days of time slots and emails each one to her
4. once a week reads each post's reach; after about 8 weeks it swaps her weakest time slot for a
   new one (one change every 4 weeks) and tells her by email

| File | What it does |
| --- | --- |
| `config.yaml` | Her settings: handle, city, services, colours, schedule, hashtags, reviews |
| `waxbot/ideas.py` | 22 post ideas across 5 themes (calm the nerves, results, aftercare, meet her, offers) |
| `waxbot/captions.py` | Words: Gemini free tier rewrites each idea fresh; built-in wording if AI is off |
| `waxbot/luxe.py` | The high-end look for images and Reels |
| `waxbot/photosource.py` | Photos: her own first, then Gemini, then free fallbacks |
| `waxbot/graphics.py` | Older bold-box style (used only for carousels) |
| `waxbot/reels.py` | 9:16 Reels with gentle zoom, her clips, music, voiceover (ffmpeg) |
| `waxbot/voice.py` | Optional voiceover: her recordings, or her AI-cloned voice |
| `waxbot/instagram.py` | Publishing through Meta's official API |
| `waxbot/telegram.py` | Approval buttons on her phone |
| `waxbot/robot.py` | The hourly routine and time-slot learning |

---

## Setup (about 1 hour, once) - do the steps in this order

### 1. GitHub (where the robot lives - free, nothing to keep switched on)
1. Create a free account at github.com → **New repository** → name `wax-robot` → **Public** → Create.
   (Public = unlimited free robot time. Passwords stay hidden in Secrets; only her post photos and
   the robot's to-do list are visible.)
2. On the repo page: **Add file → Upload files** → drag in everything from this folder (including the
   hidden `.github` folder: on Windows/Mac, drag the folder contents after unzipping) → Commit.
3. **Settings → Pages → Build and deployment → Source: GitHub Actions.** (This is where each post
   is placed for the few minutes Instagram needs to fetch it.)
4. **Settings → Secrets and variables → Actions → New repository secret** for each secret below.

### 2. Instagram connection (no Facebook needed)
Her account @the_wax_whisperer_ must be a **Business** or **Creator** account
(Instagram → Settings → Account type and tools).
1. developers.facebook.com → log in → **My Apps → Create app** → choose the **Instagram** use case
   ("Manage messaging & content on Instagram") → name it "Wax robot".
   The developer account can be **yours** (whoever sets this up). Her Instagram account is only
   connected in step 2; she never needs Facebook, and nothing is posted to Facebook.
2. In the app: **Instagram → API setup with Instagram business login → Generate access tokens →
   Add account** → log in as @the_wax_whisperer_ → allow. Copy the token shown.
3. Add secrets: `IG_ACCESS_TOKEN` = that token, and `TOKEN_KEY` = any long random phrase you make up
   (e.g. four random words). The robot renews the token every 30 days and keeps it encrypted with
   this phrase, so it never expires.
4. The app can stay in **Development mode**: it only posts to accounts added to the app, which is
   exactly her account. No Meta app review is needed.

### 3. Email approval (Gmail) - run from YOUR Gmail, approvals go to HER
The robot sends from your Gmail account and emails every post to **thewaxwhisperer@gmail.com**.
Posts arrive **5 at a time in one email** (`approval.batch_size` in config.yaml; set 1 for one email per post). She taps **APPROVE ALL** once, or answers single posts with the buttons under each one. A batch goes out early if a post is less than 2 days away. Her **IDEA** emails skip the line: the idea takes the next slot at least 6 hours away, and the post that was there moves one week later (she gets an email saying what moved).

Every Monday morning she gets a **weekly report**: followers, accounts reached, profile visits, booking-link taps, and views/likes/saves/shares for each post (needs the insights permission on the Meta app).

Each email has three buttons: **APPROVED** · **NOT APPROVED** · **REDO** (make a different one). Tapping one opens a reply that is already filled in; she just taps **Send**. Or she can type **yes**, **no** or **redo** (extra words after it are fine, e.g. "Yes, go ahead"). Her replies
land in your inbox, where the robot reads them. You never need her Gmail password.
To stop everything she (or you) sends an email with the subject **PAUSE** (later **RESUME**);
**STATUS** lists what's coming up. Only replies from her address or yours are obeyed.

Setup (5 minutes, on YOUR Google account):
1. myaccount.google.com → Security → turn on **2-Step Verification**.
2. myaccount.google.com/apppasswords → create an app password named "Wax robot"; copy the 16 letters.
3. GitHub secrets: `GMAIL_ADDRESS` = your Gmail address, `GMAIL_APP_PASSWORD` = the 16 letters,
   `APPROVER_EMAIL` = thewaxwhisperer@gmail.com.

### 3b. Telegram bot (optional alternative)
Set `approval.channel: "telegram"` in `config.yaml`, then:
1. In Telegram, message **@BotFather** → `/newbot` → name it e.g. "Wax Whisperer Robot".
   Copy the token it gives (`TELEGRAM_BOT_TOKEN`).
2. She opens her new bot and taps **Start** (send any message).
3. Run `TELEGRAM_BOT_TOKEN=... python run.py chatid` to print her chat id (`TELEGRAM_CHAT_ID`).
   The robot ignores everyone else who messages the bot.

### 4. Gemini key (writing + photos)
aistudio.google.com → **Get API key**, add it as the `GEMINI_API_KEY` secret.
- **Writing** (headlines, captions) runs on the free tier. Copy the exact free text model name into
  `ai.model` in `config.yaml`.
- **Photos** use Gemini's image model (`photos.gemini_model`). Google charges for image generation
  through the API, about 4 cents an image (roughly $1–2 a month at 4 posts a week). Turn on billing
  in AI Studio and set a budget alert of a few dollars. Without billing, the robot falls back to the
  free generator (lower quality) and her own photos.
Free-tier prompts may be used by Google to improve its products, so the robot never sends client
names or private details.

### 4b. Photorealistic photos (optional, free)
Until her own photos are uploaded, the robot can fill backgrounds with:
- **Pexels stock photos** (free for business use): get a free key at pexels.com/api and add it as the
  `PEXELS_API_KEY` secret.
- **AI spa/studio scenes** from Pollinations (free, no key; an optional `POLLINATIONS_TOKEN` secret
  removes the speed limit). These posts get Instagram's "AI info" label automatically.
Before/after "results" posts never use stock or AI, only her real photos.
Without either, the robot uses a soft candle-light background.

### 5. Feed it her photos, clips and music
Upload into these folders (from a phone: open the repo in the browser → folder → Add file → Upload):

| Folder | What to put there |
| --- | --- |
| `photos/results/` | Before/after brows, smooth legs – **only with the client's written OK**, no faces unless they agreed |
| `photos/studio/` | The room, wax pot, linens, products, the front door |
| `photos/her/` | Photos of her: working, smiling, holding a gift card |
| `clips/her/` | 5–15 s vertical videos of her talking to camera ("Hi, I'm…") |
| `clips/studio/`, `clips/results/` | Room tour, brow time-lapse |
| `music/` | 5–10 calm royalty-free tracks (.mp3) she is allowed to use commercially, e.g. from Pixabay Music or the YouTube Audio Library; check each track's licence. If the folder is empty, Reels get a soft ambient tune the robot composes itself (no copyright). |
| `fonts/` | Already includes Montserrat (open font licence); replace to change the look |
| `voice/` | Her voice recordings, see below |

Delete the `test*.jpg` files if any are present. The more real photos, the better the posts.

---

## Her voice (AI clone) and AI videos of her

**Her cloned voice on Reels (free).**
1. Record 15-20 seconds of her speaking naturally in a quiet room (phone voice memo is fine), e.g.
   reading a caption out loud. Name it `reference.wav` or `reference.m4a` (a phone voice memo is fine) and upload it
   to the `voice/` folder on GitHub.
2. That's it - `config.yaml` already has `reels.voiceover: "clone"` and `voiceover_share: 0.5`
   (half the Reels get her voice reading a short script Gemini writes in her words).
3. On runs that make a new Reel, GitHub installs Chatterbox (MIT licence, free) and makes the
   voiceover; it is saved in `voice/generated/` so the Reel she approves is exactly the one posted.
   The approval email says when a Reel uses her AI voice, and Instagram's "AI info" label is applied.

**AI videos of herself.** Make the video in an avatar tool (e.g. HeyGen, Captions, Hedra - free tiers
are limited and may add a watermark), or film real ones on her phone. Then either:
- upload it to `clips/ai/` (AI videos) or `clips/her/` (real videos) - the robot uses them for Reels,
  or
- email it as an IDEA with the video attached; add a line `ai: yes` if it's an AI video.
The Reel keeps her voice from the video, adds quiet music underneath, the high-end headline at the
start and the booking card at the end. AI videos get Instagram's "AI info" label automatically.

## Her face and voice (other options)

- **Her real clips (best, free):** film 10–20 short clips in one afternoon, drop them in `clips/`.
  Real beats AI for trust in a personal service.
- **Her recorded voice (free):** set `reels.voiceover: "files"` and record `voice/<idea-id>.m4a`
  reading that idea (ids are in `waxbot/ideas.py`).
- **Her AI-cloned voice (free):** set `reels.voiceover: "clone"`, add `voice/reference.wav`
  (10–20 s of her talking clearly). Uses Chatterbox (MIT licence). It is a 2–3 GB download and
  slow without a graphics card, so make voiceovers on her computer or a free Google Colab notebook:
  `pip install chatterbox-tts`, then run the robot there. Posts with her AI voice get Instagram's
  "AI info" label automatically (`ai.label_ai_likeness`).
- **AI avatar of her face:** free tools are trials (HeyGen's free plan: up to 3 watermarked 1-minute
  videos a month). Make those by hand and drop them into `clips/her/`.

Never use AI to fake results (before/afters) or reviews. Reviews come only from `reviews:` in
`config.yaml`, copied from real clients with their OK.

---

### 6. Test, then switch on
1. **Actions → Test idea → Run workflow** (any time, even before Instagram is connected): she emails an IDEA, you run this, and she gets her idea back as a finished post with the buttons. Practice only: nothing is saved or posted.
1. **Actions → Test approval → Run workflow**: she gets the test post by email, taps APPROVED then Send, and
   receives "Test passed".
2. **Actions → Wax Whisperer robot → Enable / Run workflow**: the first week of posts arrives in her
   inbox within a few minutes. From then on it runs by itself every hour.

## Her ideas and special days
**She emails an idea.** New email to your address, subject starting with **IDEA**, e.g.

    Subject: IDEA
    Post about our new hard wax for sensitive skin - gentler on the face and bikini area.
    headline: Gentle wax, / happy skin.        (optional)
    date: 2027-03-15                           (optional - post on that day)
    format: reel                               (optional - image or reel)

Attach a photo to use it in the post. Without a date, the idea replaces the next regular post that
isn't approved yet (at least a day away), so she sees it within the hour. With a date, the robot
makes it about a week before. These posts **always** come back to her for a YES, even in automatic mode. Any offer or price must be in her words - the robot never invents discounts.

**Special-days calendar.** `specials.yaml` (edit on GitHub with the pencil icon) lists dated posts:
holiday gift cards, New Year, Valentine's, Galentine's, wedding season, Mother's Day, summer, and so on.
Each one takes over that day's regular slot. Add, change or delete entries any time.

## Booking link
Her Acuity booking page (https://app.acuityscheduling.com/schedule/e1de9c7d) is set in `config.yaml`.
**Put this link in her Instagram bio** (@the_wax_whisperer_ → Edit profile → Links). Instagram doesn't make links in captions tappable, so every caption ends with "Book your appointment:
tap the booking link in our bio", the "DM me WAX" line and "Langley, BC". Images and Reels show
thewaxwhisperer.ca on screen.

## Everyday use

| She wants to… | She does… |
| --- | --- |
| Approve / skip / redo a post | Tap APPROVED, NOT APPROVED or REDO in its email (or reply yes / no / redo) |
| Go automatic / back to approving | Email with subject AUTO or MANUAL |
| Suggest a post | Email with subject IDEA (+ optional photo, date, headline) |
| Plan a holiday post | Add it to `specials.yaml` |
| Stop everything | Email with subject PAUSE (then RESUME) |
| See what's coming | Email with subject STATUS |
| Post 5 times a week | Add a line under `schedule.slots` in `config.yaml` |
| Change prices, offer, handle | Edit `config.yaml` on GitHub (pencil icon) |

Test locally: `pip install -r requirements.txt` (plus ffmpeg), then `python run.py sample` makes a
sample carousel and Reel in `samples/` without posting. `python run.py check` tests every secret.

## Limits to know
- GitHub may run the hourly job a few minutes late; posts can land 0–30 min after the slot.
- GitHub pauses scheduled robots in repos with no activity for 60 days; the robot's own commits
  normally prevent that. If posts stop, open Actions and re-enable the workflow.
- Instagram allows 100 API posts a day; the robot uses 4 a week.
- If Meta changes its API version, update `API` in `waxbot/instagram.py` (currently v25.0).
