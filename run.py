# ---------------------------------------------------------------
#  The Wax Whisperer - Instagram robot settings
#  Edit this file on GitHub (pencil icon) - no coding needed.
# ---------------------------------------------------------------

business:
  name: "The Wax Whisperer"
  handle: "@the_wax_whisperer_"
  website: "thewaxwhisperer.ca"
  city: "Langley"
  booking_url: "https://app.acuityscheduling.com/schedule/e1de9c7d"   # Acuity booking page (put this in her Instagram bio)
  booking_cta: "Book at thewaxwhisperer.ca (link in bio)"
  tagline: "Come try us out, what have you got to lose? Hair?™"   # used in some captions
  dm_keyword: "WAX"                   # no longer used: posts send people to the booking link in the bio
  services:                           # <-- fill in her real menu and prices
    - "Brow shaping"
    - "Lip and chin"
    - "Underarm"
    - "Full leg / half leg"
    - "Bikini / Brazilian"
    - "Men's back and chest"
  offer: "Refer a friend and you both get $10 off"

brand:
  background: "#F6EEE8"   # warm cream
  primary: "#3E2C2A"      # espresso brown (text)
  accent: "#C9A27E"       # honey gold
  soft: "#E8D5C8"         # blush
  # Drop .ttf font files into the fonts/ folder and put their names here.
  # Free suggestions from Google Fonts: Playfair Display (heading), Lato (body).
  font_heading: "fonts/heading.ttf"
  font_body: "fonts/body.ttf"

instagram:
  login: "auto"               # auto: works out the kind from the token (IG... = Instagram Login, EAA... = Meta business token)

timezone: "America/Vancouver"      # Pacific time, adjusts for daylight saving

schedule:
  # 4 posts a week: 2 short Reels + 2 still images (all in the high-end style).
  # Formats: image, reel, carousel. Delete a line for 3 posts a week, add one for 5.
  slots:
    - { day: mon, time: "18:30", format: reel }
    - { day: wed, time: "12:00", format: image }
    - { day: thu, time: "09:00", format: reel }
    - { day: sun, time: "19:30", format: image }
  days_ahead: 10              # how far ahead posts are made (enough for a batch of 5)
  learn_after_posts: 32       # about 8 weeks at 4 posts/week
  # Times the robot may try when it swaps out the weakest slot (once every 4 weeks)
  candidate_times: ["07:30", "11:30", "13:00", "17:00", "20:00", "20:30"]

approval:
  channel: "email"            # "email" (buttons: APPROVED / NOT APPROVED / REDO) or "telegram"
  approver_emails: ["thewaxwhisperer@gmail.com"]   # posts are emailed here; replies from here (and the robot's own Gmail) are obeyed
  admin_email: "sphinxtradingresearch@gmail.com"    # gets an URGENT email whenever the robot is stuck or doesn't understand her
  # She approves every post until she has answered at least this many, with this approval rate.
  # Then she gets an email: go fully automatic, or keep approving and be asked again in N days.
  auto_after_posts: 50
  auto_min_rate: 0.90
  default_checkin_days: 30
  late_grace_hours: 20        # an approval that comes late still posts if within this many hours
  batch_size: 5               # posts are sent together in one email (APPROVE ALL, or answer each one).
                              # 1 = one email per post. A batch also goes out early if a post is <2 days away.
  idea_lead_hours: 6          # her emailed IDEA takes the next slot at least this many hours away

ai:
  provider: "gemini"                  # "gemini" (free tier) or "none" (built-in templates only)
  model: "gemini-3.5-flash-lite"      # copy the exact free model name from aistudio.google.com
  # Set true when a post uses her AI-cloned voice or an AI avatar of her face.
  # Instagram then shows its "AI info" label, as Meta's rules require for realistic AI media.
  label_ai_likeness: true

reels:
  seconds_per_scene: 3.2
  music_volume: 0.25
  voiceover: "clone"          # "off", "files" (recordings she makes per idea), or "clone" (her AI-cloned voice)
  voiceover_share: 0.5        # share of Reels that get her cloned voice (0.0 - 1.0)
  # Clone setup: put voice/reference.wav in the repo (15-20 s of her talking clearly, quiet room).
  # Until that file exists, Reels simply use music.

hashtags:
  always: ["#waxing", "#langley", "#langleybc", "#langleywaxing", "#fraservalley"]
  pool: ["#brazilianwax", "#browwax", "#browshaping", "#waxingspecialist", "#smoothskin",
         "#selfcare", "#esthetician", "#waxingsalon", "#bcbeauty", "#ingrownhair",
         "#firstwax", "#bodywax", "#mensgrooming", "#bridalprep", "#skincaretips",
         "#fortlangley", "#walnutgrove", "#aldergrove", "#surreybc", "#abbotsford"]
  per_post: 8

# Real client reviews (copy from Google, with the client's OK). The robot never invents reviews.
# Example:
#   - { text: "Fastest, least painful brow wax I've ever had!", name: "Jess M." }
reviews: []

photos:
  # When her own photo folder for a post is empty, the robot makes a photo, trying these in order:
  #   gemini - best quality, about 4 cents an image (GEMINI_API_KEY with billing on in Google AI Studio)
  #   ai     - free Pollinations generator (lower quality, sometimes busy)
  #   pexels - free stock photos (needs PEXELS_API_KEY)
  sources: ["gemini", "ai"]
  gemini_model: "gemini-2.5-flash-image"   # copy the current image model name from aistudio.google.com if this changes

holidays:                     # holiday greeting posts (BC/Canada), each sent to her for approval first
  enabled: true
  skip: []                    # e.g. [halloween, st-patricks]  (names are listed in waxbot/holidays.py)

stats:
  weekly_report: true         # Monday-morning email: followers, reach, profile visits, booking-link taps, best posts
  report_day: mon
  report_hour: 8
