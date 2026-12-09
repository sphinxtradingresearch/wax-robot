"""Holiday greeting posts (BC / Canada). Worked out for any year, so nothing needs updating.

Each one becomes a special-day picture post on the day itself, in the "greeting" layout
(a big handwritten-style greeting over a seasonal photo). Like every special, it always comes
to her for approval first. Turn any of them off in config.yaml -> holidays: skip: [...].
"""
from datetime import date, timedelta


def _nth_weekday(year, month, weekday, n):          # weekday: Mon=0 ... Sun=6
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _easter(year):                                    # Anonymous Gregorian algorithm
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def _victoria(year):                                  # Monday before May 25
    d = date(year, 5, 24)
    return d - timedelta(days=d.weekday())


# key: (date function, greeting, small line, photo scene, palette)
HOLIDAYS = {
    "new-year": (lambda y: date(y, 1, 1), "Happy New Year", "Here's to a smooth start",
                 "A festive spa still life with two glasses of champagne, gold confetti, a lit candle and "
                 "neatly rolled white towels.", "champagne"),
    "family-day": (lambda y: _nth_weekday(y, 2, 0, 3), "Happy Family Day", "From our family to yours",
                   "Several hands of different skin tones gently forming a heart shape together on soft white "
                   "linen, warm and loving.", "blush"),
    "valentines": (lambda y: date(y, 2, 14), "Happy Valentine's Day", "Love the skin you're in",
                   "A romantic spa still life with red roses, rose petals, a lit candle and a soft folded towel.",
                   "blush"),
    "st-patricks": (lambda y: date(y, 3, 17), "Happy St. Patrick's Day", "Feeling lucky and smooth",
                    "A spa still life with fresh green eucalyptus, a few clover leaves, gold accents and white "
                    "towels.", "sage"),
    "easter": (_easter, "Happy Easter", "Wishing you a lovely long weekend",
               "A spring spa still life with pastel eggs in a small nest, tulips and soft folded towels.", "lavender"),
    "mothers-day": (lambda y: _nth_weekday(y, 5, 6, 2), "Happy Mother's Day", "For the mom who does it all",
                    "A soft spa still life with pink peonies, a cup of tea, a plush robe and a lit candle.", "blush"),
    "victoria-day": (_victoria, "Happy Victoria Day", "Enjoy the long weekend",
                     "A sunny patio scene with a sun hat, sunglasses, a glass of lemonade and smooth legs on a "
                     "lounge chair.", "champagne"),
    "fathers-day": (lambda y: _nth_weekday(y, 6, 6, 3), "Happy Father's Day", "Gentlemen always welcome",
                    "A refined men's grooming still life on dark wood: a folded towel, a leather watch, a candle "
                    "and a small plant.", "mocha"),
    "canada-day": (lambda y: date(y, 7, 1), "Happy Canada Day", "Proudly local in Langley",
                   "A summery still life with red and white flowers, a red maple leaf, white towels and "
                   "sunlight.", "terracotta"),
    "bc-day": (lambda y: _nth_weekday(y, 8, 0, 1), "Happy BC Day", "Enjoy the long weekend",
               "A sunny summer scene by a lake with a beach towel, sun hat and smooth legs in the sunshine.",
               "sage"),
    "labour-day": (lambda y: _nth_weekday(y, 9, 0, 1), "Happy Labour Day", "Rest, relax, recharge",
                   "A relaxed late-summer still life: a hammock, a book, a sun hat and soft golden light.",
                   "champagne"),
    "thanksgiving": (lambda y: _nth_weekday(y, 10, 0, 2), "Happy Thanksgiving", "Grateful for every one of you",
                     "A warm autumn spa still life with small pumpkins, maple leaves, candles and cozy towels.",
                     "terracotta"),
    "halloween": (lambda y: date(y, 10, 31), "Happy Halloween", "No tricks, just smooth treats",
                  "A playful, elegant autumn spa still life with small pumpkins, candles, dried leaves and a "
                  "wax warmer.", "mocha"),
    "christmas": (lambda y: date(y, 12, 25), "Merry Christmas", "Warmest wishes from our studio",
                  "A cozy holiday spa still life with pine branches, warm fairy lights, candles, a wrapped "
                  "present and soft white towels.", "cream"),
}


def upcoming(start: date, end: date, skip=()) -> list[dict]:
    out = []
    for year in {start.year, end.year}:
        for key, (fn, greeting, sub, scene, pal) in HOLIDAYS.items():
            if key in skip:
                continue
            d = fn(year)
            if start <= d <= end:
                out.append({"key": f"holiday-{key}-{year}", "date": d.isoformat(), "greeting": greeting,
                            "sub": sub, "scene": scene, "palette": pal, "name": key})
    return out
