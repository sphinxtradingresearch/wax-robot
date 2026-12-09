"""Bank of post ideas. Each one works with no AI at all; when the Gemini free tier is
switched on, the AI rewrites the wording fresh every time so posts never repeat word-for-word.

photo: which photos/ subfolder to pull pictures from (results, studio, her) or None for text-only design.
clip:  optional clips/ subfolder - if she has dropped real video clips there, the Reel uses them.
"""

PILLAR_SHARES = {
    "calm": 0.25,       # what to expect / first-timers (education)
    "fun": 0.20,        # funny cartoon posts (picture slots only)
    "results": 0.15,    # her real work (only when photos/results has her photos)
    "aftercare": 0.15,  # aftercare and skin tips
    "meet": 0.12,       # meet the Whisperer
    "offer": 0.13,      # booking and her tagline
}

IDEAS = [
    # ---------------- calm the nerves ----------------
    dict(id="first-wax-5-steps", pillar="calm", photo="studio",
         hook="Your first wax: 5 easy steps",
         slides=["Let hair grow to about a grain of rice (1/4 inch)",
                 "Skip retinol and exfoliating acids for 5 days on the area",
                 "Gently exfoliate the day before, not the day of",
                 "Wear loose, comfy clothes",
                 "Breathe out on each pull - I'll talk you through it"],
         caption="Nervous about your first wax? That's completely normal - and you're in experienced hands. Here's how to arrive ready."),
    dict(id="does-brazilian-hurt", pillar="calm", photo="studio",
         hook="Does a Brazilian hurt? Honest answer",
         slides=["A little - for a second at a time",
                 "The first visit is the most tender",
                 "By visit 3 most clients say it's easy",
                 "Good technique and the right wax make a big difference",
                 "You can ask me to pause any time"],
         caption="The honest truth, no sugar-coating (okay, maybe a little wax). It gets easier every visit."),
    dict(id="myth-thicker", pillar="calm", photo=None,
         hook="Myth: waxing makes hair grow back thicker",
         slides=["False!",
                 "Waxing pulls hair from the root",
                 "Regrowth comes in with a soft, tapered tip",
                 "With regular waxing many clients see finer, patchier regrowth"],
         caption="Let's bust this one for good. Waxing doesn't make hair thicker."),
    dict(id="minute-by-minute", pillar="calm", photo="studio",
         hook="What actually happens at your appointment",
         slides=["Quick chat about your skin and any meds",
                 "Area cleansed and prepped",
                 "Warm wax on, smooth pull off, small sections",
                 "Tweezing for strays",
                 "Soothing finish and aftercare tips"],
         caption="No surprises. Here's exactly what happens from the moment you walk in."),
    dict(id="wax-vs-shave-vs-laser", pillar="calm", photo=None,
         hook="Wax vs shave vs laser",
         slides=["Shave: 1-3 days smooth, quick, stubble returns fast",
                 "Wax: about 3-6 weeks smooth, softer regrowth",
                 "Laser: long-term reduction, several sessions",
                 "Waxing works on all hair colours"],
         caption="Which one is right for you? Here's the quick comparison."),
    dict(id="guys-welcome", pillar="calm", photo="studio",
         hook="Guys: yes, this is for you too",
         slides=["Back, chest, shoulders, brows",
                 "Private room, zero judgement",
                 "Lasts weeks, not days",
                 "Book the men's menu online"],
         caption="Plenty of guys wax. Back, chest, brows - book it and forget the razor."),
    dict(id="meds-check", pillar="calm", photo=None,
         hook="Tell me if you take these before waxing",
         slides=["Retinoids or acne medication",
                 "Isotretinoin in the last 6 months - no waxing",
                 "Recent peel, sunburn or broken skin",
                 "Not sure? Ask me or your pharmacist first"],
         caption="Your skin's safety comes first. A quick heads-up before your visit keeps waxing comfortable."),

    # ---------------- results ----------------
    dict(id="brow-before-after", pillar="results", photo="results",
         hook="Brow glow-up",
         slides=["Before", "After", "Shaped to suit HER face"],
         caption="Brows shaped to frame the face, not follow a trend. Shared with my client's permission."),
    dict(id="smooth-legs", pillar="results", photo="results",
         hook="Smooth for weeks, not days",
         slides=["Full leg wax", "No stubble", "No razor bumps"],
         caption="Toss the razor. Smooth legs that last."),
    dict(id="brow-timelapse", pillar="results", photo="results", clip="results",
         hook="Watch a brow come to life",
         slides=["Map", "Wax", "Tweeze", "Finish"],
         caption="Brow mapping, wax, tidy, done. Satisfying, right?"),
    dict(id="room-tour", pillar="results", photo="studio", clip="studio",
         hook="Step inside the studio",
         slides=["Clean, private, warm", "Fresh linens every client", "Single-use applicators - no double dipping"],
         caption="Where the experience happens. Spotless, private and professional - hygiene is never optional here."),

    # ---------------- aftercare ----------------
    dict(id="first-48-hours", pillar="aftercare", photo=None,
         hook="First 24-48 hours after waxing",
         slides=["Skip hot tubs, saunas and steam",
                 "Hold off on heavy workouts",
                 "No tanning beds or direct sun on the area",
                 "Loose clothing, clean hands off",
                 "Gentle fragrance-free moisturizer"],
         caption="Save this for after your appointment. Your skin will thank you."),
    dict(id="ingrown-fixes", pillar="aftercare", photo=None,
         hook="3 ways to stop ingrown hairs",
         slides=["Exfoliate gently 2-3 times a week, starting 2 days after",
                 "Moisturize every day",
                 "Stay on a 4-6 week waxing schedule"],
         caption="Ingrowns are the worst. Here's how to keep them away."),
    dict(id="dont-do-this", pillar="aftercare", photo=None,
         hook="Don't do this right after a wax",
         slides=["Scratch or pick", "Use scented lotion", "Jump in the hot tub", "Hit the tanning bed"],
         caption="Easy mistakes, easy to avoid. Share this with your wax buddy."),
    dict(id="how-often", pillar="aftercare", photo="studio",
         hook="How often should you wax?",
         slides=["Brows: every 3-4 weeks", "Bikini / Brazilian: every 4-5 weeks",
                 "Legs: every 4-6 weeks", "Staying on schedule = easier waxes"],
         caption="Consistency is the secret to easier, smoother waxes."),

    # ---------------- meet the Whisperer ----------------
    dict(id="hi-im", pillar="meet", photo="her", clip="her",
         hook="Hi, I'm the Wax Whisperer",
         slides=["Local waxing specialist", "Calm, gentle, judgement-free", "Let's get you smooth"],
         caption="Nice to meet you! Here's who'll be taking care of you."),
    dict(id="why-i-started", pillar="meet", photo="her",
         hook="Why I became a waxer",
         slides=["I wanted people to leave feeling confident",
                 "Most people dread waxing",
                 "I make it calm, quick and kind"],
         caption="The story behind the name."),
    dict(id="client-love", pillar="meet", photo="studio",
         hook="What clients say",
         slides=["{review}", "- {reviewer}"],
         caption="Real words from a real client. Thank you for trusting me.",
         requires="reviews"),

    # ---------------- funny (original jokes; picture posts only) ----------------
    dict(id="fun-hair-today", pillar="fun", photo=None, layout="funny", joke='Hair today. Gone tomorrow.',
         scene='A cheerful esthetician proudly holding up a used wax strip like a trophy while her relaxed client gives a big thumbs up from the treatment bed.',
         hook='Hair today. Gone tomorrow.', slides=['Hair today. Gone tomorrow.'], caption="Send this to the friend who still shaves."),
    dict(id="fun-smooth-man", pillar="fun", photo=None, layout="funny", joke="Behind every smooth man is a waxer trying not to laugh... book in if you're brave enough.",
         scene='A man on a treatment bed bracing dramatically with a wide-eyed expression while a friendly esthetician in a pink top bites her lip trying not to giggle.',
         hook="Behind every smooth man is a waxer trying not to laugh... book in if you're brave enough.", slides=["Behind every smooth man is a waxer trying not to laugh... book in if you're brave enough."], caption="Send this to the friend who still shaves."),
    dict(id="fun-razor-replaced", pillar="fun", photo=None, layout="funny", joke='My razor called. It says it feels replaced.',
         scene='A sad little cartoon razor with big eyes sitting alone on a bathroom shelf, while a woman with smooth legs happily walks out the door in the background.',
         hook='My razor called. It says it feels replaced.', slides=['My razor called. It says it feels replaced.'], caption="Send this to the friend who still shaves."),
    dict(id="fun-fling", pillar="fun", photo=None, layout="funny", joke='Shaving is a fling. Waxing is a relationship.',
         scene='A smiling woman waving goodbye to a tiny cartoon razor with a suitcase, while she holds a warm wax pot close like a best friend.',
         hook='Shaving is a fling. Waxing is a relationship.', slides=['Shaving is a fling. Waxing is a relationship.'], caption="Send this to the friend who still shaves."),
    dict(id="fun-pain-tolerance", pillar="fun", photo=None, layout="funny", joke='Me: “I have a really high pain tolerance.” Also me:',
         scene='A woman on a treatment bed gripping the edges with wide eyes and puffed cheeks, while a calm esthetician smiles kindly beside her.',
         hook='Me: “I have a really high pain tolerance.” Also me:', slides=['Me: “I have a really high pain tolerance.” Also me:'], caption="Send this to the friend who still shaves."),
    dict(id="fun-stubble", pillar="fun", photo=None, layout="funny", joke='Stubble? Never heard of her.',
         scene='A confident woman in big sunglasses striking a fabulous pose on a spa bed, showing off her smooth legs, sparkles around her.',
         hook='Stubble? Never heard of her.', slides=['Stubble? Never heard of her.'], caption="Send this to the friend who still shaves."),
    dict(id="fun-counting", pillar="fun", photo=None, layout="funny", joke='Some people count sheep. I count the weeks until my next wax.',
         scene='A woman asleep in bed dreaming of little cartoon wax pots hopping over a fence, soft night colours.',
         hook='Some people count sheep. I count the weeks until my next wax.', slides=['Some people count sheep. I count the weeks until my next wax.'], caption="Send this to the friend who still shaves."),
    dict(id="fun-silk-sheets", pillar="fun", photo=None, layout="funny", joke='Warning: freshly waxed legs may cause excessive sheet sliding.',
         scene='A delighted woman sliding across silky bed sheets like a figure skater, pillows flying, smooth legs.',
         hook='Warning: freshly waxed legs may cause excessive sheet sliding.', slides=['Warning: freshly waxed legs may cause excessive sheet sliding.'], caption="Send this to the friend who still shaves."),
    dict(id="fun-bring-a-friend", pillar="fun", photo=None, layout="funny", joke="First wax? Bring a friend to hold your hand. We'll handle the rest.",
         scene='Two friends on side-by-side spa chairs holding hands and laughing, an esthetician waving warmly.',
         hook="First wax? Bring a friend to hold your hand. We'll handle the rest.", slides=["First wax? Bring a friend to hold your hand. We'll handle the rest."], caption="Send this to the friend who still shaves."),
    dict(id="fun-breakup", pillar="fun", photo=None, layout="funny", joke='Waxing: the only breakup where you walk out looking better.',
         scene='A woman strutting out of a spa door with a hair flip, confident smile and sparkles, the esthetician waving goodbye.',
         hook='Waxing: the only breakup where you walk out looking better.', slides=['Waxing: the only breakup where you walk out looking better.'], caption="Send this to the friend who still shaves."),
    dict(id="fun-guys-promise", pillar="fun", photo=None, layout="funny", joke="Guys, we promise we won't laugh. Out loud.",
         scene='A nervous man peeking out from behind a spa curtain, while a smiling esthetician waves him in warmly.',
         hook="Guys, we promise we won't laugh. Out loud.", slides=["Guys, we promise we won't laugh. Out loud."], caption="Send this to the friend who still shaves."),
    dict(id="fun-see-you-in-a-month", pillar="fun", photo=None, layout="funny", joke="Shave, and I'm back tomorrow. Wax, and I'll see you in a month. — Your hair",
         scene='A cute little cartoon hair character with a tiny suitcase and hat waving goodbye at a bus stop.',
         hook="Shave, and I'm back tomorrow. Wax, and I'll see you in a month. — Your hair", slides=["Shave, and I'm back tomorrow. Wax, and I'll see you in a month. — Your hair"], caption="Send this to the friend who still shaves."),
    # ---------------- offers ----------------
    dict(id="openings", pillar="offer", photo="studio",
         hook="Openings this week",
         slides=["A few spots left", "Brows, legs, bikini and more", "Book online - link in bio"],
         caption="Grab a spot before they're gone."),
    dict(id="try-us", pillar="offer", photo="studio",
         hook="Come try us out - what have you got to lose? Hair?",
         slides=["New to waxing, or new to us?", "A professional, comfortable experience",
                 "Book online - link in bio"],
         caption="New to waxing, or new to us? Expect a professional, welcoming experience "
                 "from the moment you walk in."),
    dict(id="refer-friend", pillar="offer", photo=None, off=True,   # only if she runs this offer
         hook="Bring a friend, both save",
         slides=["Refer a friend", "You both get $10 off", "Just mention your name when they book"],
         caption="Waxing is better with a buddy."),
    dict(id="gift-cards", pillar="offer", photo=None, off=True,     # only if she sells gift cards
         hook="The gift of smooth",
         slides=["Gift cards available", "Any amount", "Perfect for birthdays and holidays"],
         caption="The easiest gift for the person who has everything."),
    dict(id="wedding-timeline", pillar="offer", photo=None,
         hook="Wax timeline before your wedding",
         slides=["8 weeks: start regular waxing", "4 weeks: brow shaping session",
                 "3-4 days before: final wax", "Never the day before"],
         caption="Brides, save this! Plan your smooth-skin timeline."),
]


def pick_idea(state: dict, cfg: dict, fmt: str | None = None) -> dict:
    """Pick the pillar that is most behind its target share, then the least recently used idea in it."""
    recent = [p for p in state["posts"] if p.get("status") not in ("skipped",)][-20:]
    counts = {k: 0 for k in PILLAR_SHARES}
    for p in recent:
        counts[p.get("pillar", "calm")] = counts.get(p.get("pillar", "calm"), 0) + 1
    total = max(1, len(recent))
    last_pillar = recent[-1]["pillar"] if recent else None
    deficit = sorted(PILLAR_SHARES, key=lambda k: counts[k] / total - PILLAR_SHARES[k])
    used = state["used_ideas"]
    for pillar in deficit:
        if pillar == last_pillar and len(deficit) > 1:
            continue
        from .graphics import list_photos
        options = [i for i in IDEAS if i["pillar"] == pillar and not i.get("off")
                   and not (fmt == "reel" and i.get("layout") == "funny")
                   and not (i.get("requires") == "reviews" and not cfg.get("reviews"))
                   and not (i.get("photo") == "results" and not list_photos("results"))]
        if not options:
            continue
        # never-used ideas first, then the one used longest ago
        never = [i for i in options if i["id"] not in used]
        if never:
            return never[0]
        last_seen = {i["id"]: max(idx for idx, u in enumerate(used) if u == i["id"]) for i in options}
        return min(options, key=lambda i: last_seen[i["id"]])
    return IDEAS[0]


# High-end headline lines for each idea (used when AI wording is off or fails):
# kicker (small caps), upright line, italic line, and two more pairs for Reels.
LUX = {
    "first-wax-5-steps": ("Your first visit", "Your first wax,", "made easy.", [("Grow it out,", "rice-grain long."), ("Breathe out.", "We'll go slow.")]),
    "does-brazilian-hurt": ("The honest answer", "A little sting,", "a lot of smooth.", [("It gets easier", "every visit."), ("Pause any time.", "Always.")]),
    "myth-thicker": ("Myth, meet truth", "Not thicker.", "Softer.", [("Pulled from the root,", "regrowth is finer."), ("Smooth for weeks,", "not days.")]),
    "minute-by-minute": ("What to expect", "An experience,", "start to finish.", [("A quick chat.", "Gentle prep."), ("Warm wax.", "Soothing finish.")]),
    "wax-vs-shave-vs-laser": ("Wax vs shave", "Smooth for weeks,", "not days.", [("No stubble.", "No razor bumps."), ("Softer regrowth,", "visit after visit.")]),
    "guys-welcome": ("Gentlemen welcome", "Back, chest, brows.", "No judgement.", [("Private room.", "Quick visit."), ("Smooth for weeks.", "Book online.")]),
    "meds-check": ("Before you book", "Your skin", "comes first.", [("On retinoids?", "Tell me first."), ("Safe, gentle,", "and comfortable.")]),
    "brow-before-after": ("Brow shaping", "Brows that", "frame your face.", [("Mapped to you,", "not a trend."), ("Soft, clean,", "effortless.")]),
    "smooth-legs": ("Full leg wax", "Smooth legs,", "all season.", [("No stubble.", "No razor."), ("Weeks of smooth,", "in one visit.")]),
    "brow-timelapse": ("Brow artistry", "Map. Wax.", "Perfect.", [("Every brow", "is different."), ("Shaped for you.", "Only you.")]),
    "room-tour": ("Inside the studio", "Your waxing", "experience, Langley.", [("Fresh linens,", "every client."), ("Never a double dip.", "Ever.")]),
    "first-48-hours": ("Aftercare", "The first 48 hours", "matter.", [("Skip the hot tub,", "skip the sun."), ("Loose clothes,", "gentle lotion.")]),
    "ingrown-fixes": ("Skin care", "Goodbye,", "ingrown hairs.", [("Exfoliate gently,", "from day two."), ("Moisturize daily.", "Wax on schedule.")]),
    "dont-do-this": ("After your wax", "Hands off.", "Let skin rest.", [("No scented lotion.", "No tanning beds."), ("Cool showers.", "Soft cotton.")]),
    "how-often": ("Your rhythm", "Every four", "to six weeks.", [("Brows: three to four.", "Legs: four to six."), ("Stay on schedule,", "wax gets easier.")]),
    "hi-im": ("Hello, Langley", "Meet your", "Wax Whisperer.", [("Gentle hands.", "Calm room."), ("Smooth skin,", "zero judgement.")]),
    "why-i-started": ("Our story", "Waxing,", "made kind.", [("Most people dread it.", "I wanted to change that."), ("Calm, quick,", "and gentle.")]),
    "client-love": ("Kind words", "Loved by", "Langley.", [("Thank you", "for trusting me."), ("Your turn", "is waiting.")]),
    "try-us": ("Come try us out", "What have you got", "to lose? Hair?\u2122", [("Come try us out.", "You'll be back."), ("Book online,", "link in bio.")]),
    "openings": ("This week", "A few openings", "left.", [("Brows, legs,", "bikini and more."), ("Book online,", "link in bio.")]),
    "refer-friend": ("Better together", "Bring a friend.", "Both save.", [("$10 off", "for each of you."), ("Smooth is better", "shared.")]),
    "gift-cards": ("The gift of smooth", "Give the gift", "of smooth.", [("Any amount.", "Beautifully simple."), ("Perfect for", "everyone on your list.")]),
    "wedding-timeline": ("For the bride", "Smooth for", "your big day.", [("Start eight weeks out.", "Final wax days before."), ("Never the day", "before. Promise.")]),
}
