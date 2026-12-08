"""The categories every database starts with: main categories and their subcategories.

Pure data. The migration that creates the `categories` table imports it, and so do the tests, so both
start from the same list. Admins edit categories afterwards in the site; changing this file later only
affects databases created from scratch.

There is deliberately no kitchen category: kitchen goods are not allowed on campus.
"""

import re

# (label, icon key, [(leaf label, keywords, applies_to)])
SEED: list[tuple[str, str, list[tuple[str, str, str]]]] = [
    ("Sports", "trophy", [
        ("Badminton rackets", "badminton, racket, racquet, yonex, li-ning", "BOTH"),
        ("Shuttlecocks", "shuttle, shuttlecock, badminton, feather", "BOTH"),
        ("Table tennis bats", "tt, table tennis, ping, pong, pingpong, paddle, stiga", "BOTH"),
        ("Table tennis balls", "tt, table tennis, ping, pong, pingpong", "BOTH"),
        ("Cricket bats", "cricket, bat", "BOTH"),
        ("Cricket kits", "cricket, kit, pads, gloves, helmet, wicket, stumps", "BOTH"),
        ("Footballs", "football, soccer, ball", "BOTH"),
        ("Basketballs", "basketball, hoop, ball", "BOTH"),
        ("Sports shoes", "shoes, studs, spikes, running, trainers", "BOTH"),
        ("Sports jerseys", "jersey, kit, team", "BOTH"),
        ("Sports bags", "kit bag, duffel, gym bag", "BOTH"),
        ("Gym equipment", "gym, fitness, workout, bench, skipping rope", "BOTH"),
        ("Dumbbells", "dumbbell, weights, gym", "BOTH"),
        ("Resistance bands", "resistance, band, gym, stretch", "BOTH"),
        ("Yoga mats", "yoga, mat, exercise", "BOTH"),
        ("Tennis & squash rackets", "tennis, squash, racket, racquet", "BOTH"),
        ("Pool & snooker gear", "pool, snooker, billiards, cue", "BOTH"),
        ("Other sports gear", "sports", "BOTH"),
    ]),
    ("Electronics", "laptop", [
        ("Laptops", "laptop, notebook, macbook, thinkpad", "BOTH"),
        ("Desktops", "desktop, pc, cpu, computer", "BOTH"),
        ("Monitors", "monitor, screen, display", "BOTH"),
        ("Keyboards", "keyboard, mechanical", "BOTH"),
        ("Mouse", "mouse, mice, trackpad", "BOTH"),
        ("Printers", "printer, scanner", "BOTH"),
        ("Headphones", "headphone, headset, over ear", "BOTH"),
        ("Earphones", "earphone, earbuds, airpods, tws, buds", "BOTH"),
        ("Bluetooth speakers", "speaker, bluetooth, jbl", "BOTH"),
        ("Smartwatches", "smartwatch, fitness band, watch", "BOTH"),
        ("Smartphones", "phone, mobile, smartphone, iphone, android", "BOTH"),
        ("Tablets", "tablet, ipad, tab", "BOTH"),
        ("Power banks", "power bank, powerbank, battery", "BOTH"),
        ("Chargers", "charger, adapter, fast charger", "BOTH"),
        ("USB cables", "usb, cable, type c, lightning, hdmi", "BOTH"),
        ("Hard drives", "hard drive, hard disk, hdd, external", "BOTH"),
        ("SSDs", "ssd, solid state, nvme", "BOTH"),
        ("Webcams", "webcam, camera", "BOTH"),
        ("Calculators", "calculator", "BOTH"),
        ("Other electronics", "electronics, gadget", "BOTH"),
    ]),
    ("Jewellery & accessories", "gem", [
        ("Rings", "ring, jewellery, jewelry", "BOTH"),
        ("Necklaces", "necklace, chain, pendant, jewellery, jewelry", "BOTH"),
        ("Bracelets", "bracelet, bangle, jewellery, jewelry", "BOTH"),
        ("Earrings", "earring, studs, jhumka, jewellery, jewelry", "BOTH"),
        ("Watches", "watch, wristwatch", "BOTH"),
        ("Sunglasses", "sunglasses, shades, goggles", "BOTH"),
        ("Wallets", "wallet, card holder", "BOTH"),
        ("Purses", "purse, clutch", "BOTH"),
        ("Handbags", "handbag, tote, sling bag", "BOTH"),
        ("Backpacks", "backpack, laptop bag, rucksack", "BOTH"),
        ("Belts", "belt", "BOTH"),
        ("Caps", "cap, hat", "BOTH"),
        ("Luggage", "luggage, suitcase, trolley, travel bag", "BOTH"),
        ("Other accessories", "accessory, accessories", "BOTH"),
    ]),
    ("Clothing & footwear", "shirt", [
        ("T-shirts", "tshirt, t-shirt, tee", "BOTH"),
        ("Shirts", "shirt", "BOTH"),
        ("Jeans", "jeans, denim", "BOTH"),
        ("Trousers", "trousers, pants, chinos", "BOTH"),
        ("Shorts", "shorts", "BOTH"),
        ("Hoodies", "hoodie", "BOTH"),
        ("Sweatshirts", "sweatshirt, sweater, pullover", "BOTH"),
        ("Jackets", "jacket, coat, blazer, windcheater", "BOTH"),
        ("Traditional wear", "kurta, saree, ethnic, traditional, sherwani", "BOTH"),
        ("Formal wear", "formal, suit, tie", "BOTH"),
        ("Dresses", "dress, gown, frock", "BOTH"),
        ("Shoes", "shoes, formal shoes, loafers", "BOTH"),
        ("Sneakers", "sneakers, casual shoes", "BOTH"),
        ("Sandals", "sandals, floaters", "BOTH"),
        ("Slippers", "slippers, flip flops, crocs", "BOTH"),
        ("Other clothing", "clothes, clothing, apparel", "BOTH"),
    ]),
    ("Food & supplements", "cookie", [
        ("Whey protein", "whey, protein, gym, supplement", "BOTH"),
        ("Protein bars", "protein bar, bar", "BOTH"),
        ("Protein powders", "protein powder, mass gainer, plant protein", "BOTH"),
        ("Creatine", "creatine, supplement", "BOTH"),
        ("Vitamins", "vitamin, multivitamin, omega", "BOTH"),
        ("Health supplements", "supplement, bcaa, pre workout", "BOTH"),
        ("Packaged snacks", "snack, chips, namkeen, packaged", "BOTH"),
        ("Biscuits", "biscuit, cookies", "BOTH"),
        ("Chocolates", "chocolate, candy", "BOTH"),
        ("Instant noodles", "noodles, maggi, instant", "BOTH"),
        ("Breakfast cereals", "cereal, oats, muesli, cornflakes", "BOTH"),
        ("Energy bars", "energy bar, granola", "BOTH"),
        ("Late-night snacks", "late night, midnight, snack, maggi, hungry, food", "NEED"),
        ("Other packaged food", "food, packaged", "BOTH"),
        ("Drinks", "drink, juice, soda, cold coffee, milk, buttermilk, lemonade", "BOTH"),
    ]),
    ("Books & stationery", "book", [
        ("Engineering textbooks", "engineering, textbook, programming, java, dsa", "BOTH"),
        ("Academic textbooks", "textbook, academic, course", "BOTH"),
        ("Competitive exam books", "gate, cat, upsc, aptitude, exam", "BOTH"),
        ("Novels", "novel, fiction, story", "BOTH"),
        ("Notebooks", "notebook, notepad, diary", "BOTH"),
        ("Registers", "register, long book", "BOTH"),
        ("Drawing books", "drawing, sketch book", "BOTH"),
        ("Lab records", "lab record, lab manual", "BOTH"),
        ("Scientific calculators", "scientific calculator, casio", "BOTH"),
        ("Pens", "pen, gel pen, ball pen", "BOTH"),
        ("Pencils", "pencil, eraser, sharpener", "BOTH"),
        ("Highlighters", "highlighter, marker", "BOTH"),
        ("Geometry boxes", "geometry, compass, ruler, scale", "BOTH"),
        ("Art supplies", "art, paint, brush, colours, colors", "BOTH"),
        ("Other stationery", "stationery", "BOTH"),
    ]),
    ("Other", "package", [
        ("Musical instruments", "guitar, keyboard, ukulele, flute, music, instrument", "BOTH"),
        ("Cycle accessories", "cycle, bicycle, lock, pump, helmet", "BOTH"),
        ("Travel accessories", "travel, neck pillow, organiser", "BOTH"),
        ("Collectibles", "collectible, coins, stamps, figurine", "BOTH"),
        ("Hobby items", "hobby, craft", "BOTH"),
        ("Board games", "board game, chess, carrom, cards, ludo, uno", "BOTH"),
        ("Toys", "toy, puzzle, rubik", "BOTH"),
        ("Personal care items", "personal care, trimmer, hair dryer, grooming", "BOTH"),
        ("Other items", "", "BOTH"),
    ]),
]

# Where listings and needs saved under the old fixed list belong now. The old codes are also still
# accepted from older clients and old links (`?category=BADMINTON`).
LEGACY_TO_SLUG: dict[str, str] = {
    "BADMINTON": "badminton-rackets",
    "TABLE_TENNIS": "table-tennis-bats",
    "POOL_SNOOKER": "pool-snooker-gear",
    "SQUASH": "tennis-squash-rackets",
    "TENNIS": "tennis-squash-rackets",
    "CRICKET": "cricket-bats",
    "FOOTBALL": "footballs",
    "BASKETBALL": "basketballs",
    "OTHER": "other-items",
}

# The value written to the old enum column for the previous release to read. Anything new is "OTHER" there.
SLUG_TO_LEGACY: dict[str, str] = {
    "badminton-rackets": "BADMINTON",
    "shuttlecocks": "BADMINTON",
    "table-tennis-bats": "TABLE_TENNIS",
    "table-tennis-balls": "TABLE_TENNIS",
    "pool-snooker-gear": "POOL_SNOOKER",
    "tennis-squash-rackets": "TENNIS",
    "cricket-bats": "CRICKET",
    "cricket-kits": "CRICKET",
    "footballs": "FOOTBALL",
    "basketballs": "BASKETBALL",
}


def slugify(label: str) -> str:
    """ "Tennis & squash rackets" -> "tennis-squash-rackets". """
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:40]


def seed_rows() -> list[dict]:
    """Flat rows in insert order: each main category, then its subcategories (`parent` holds the main's slug)."""
    rows: list[dict] = []

    for main_order, (label, icon, leaves) in enumerate(SEED, start=1):
        main_slug = slugify(label)
        rows.append(
            dict(slug=main_slug, label=label, icon=icon, parent=None, applies_to="BOTH", keywords=None, sort_order=main_order)
        )

        for leaf_order, (leaf_label, keywords, applies_to) in enumerate(leaves, start=1):
            rows.append(
                dict(
                    slug=slugify(leaf_label),
                    label=leaf_label,
                    icon=icon,
                    parent=main_slug,
                    applies_to=applies_to,
                    keywords=keywords or None,
                    sort_order=leaf_order,
                )
            )

    return rows
