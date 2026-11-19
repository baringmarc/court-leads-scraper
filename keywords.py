"""Keyword lists (English / Tagalog / Cebuano) and Philippine place names.

Edit freely - everything the scorer looks for lives here.
"""

SPORT_ALIASES = {
    "pickleball": ["pickleball", "pickle ball", "pickle-ball"],
    "badminton": ["badminton"],
    "basketball": ["basketball", "basketbol", "bball"],
    "tennis": ["tennis"],
    "volleyball": ["volleyball", "volley ball"],
    "futsal": ["futsal"],
    "table tennis": ["table tennis", "ping pong", "pingpong"],
}

# Sports used to build Google Maps / Facebook search queries.
SEARCH_SPORTS = ["pickleball", "badminton", "basketball", "tennis"]

# Court is offered for rent / hire.
RENTAL_TERMS = [
    "court rental", "court for rent", "for rent", "rent", "rental", "rentals",
    "per hour", "hourly", "open for rent", "available slots",
    "slots", "slot", "court time", "court available", "available today", "lock in", "game time",
    "promo", "promo rates", "reservation", "reservations", "reserve", "book", "booking", "bookings",
    # Tagalog
    "paupahan", "upahan", "pa-reserve", "pareserve", "pa-book", "pabook",
    "mag-reserve", "magreserve", "mag-book", "magbook", "rate", "rates",
    # Cebuano
    "arkila", "arkilahan", "paarkila", "pa-arkila", "giarkila", "gi-arkila",
    "reserbasyon", "reserba", "pareserba", "pa-reserba", "presyo",
]

# Opening / new-venue signals.
NEW_TERMS = [
    "grand opening", "soft opening", "now open", "opening soon", "coming soon",
    "newly opened", "newly built", "your new", "opening promo", "new pickleball spot", "new court", "new courts",
    # Tagalog
    "bagong", "bukas na", "magbubukas", "malapit nang magbukas",
    # Cebuano
    "bag-ong", "bag-o", "abli na", "naabli", "gi-abli", "giabli", "moabli",
]

# Signs bookings are handled by hand (no system) - strongest lead signal.
MANUAL_BOOKING_TERMS = [
    "pm to book", "pm to reserve", "pm for booking", "pm for bookings", "pm for reservation",
    "pm for reservations", "pm for slots", "pm for rates", "pm for rental", "pm us",
    "message us", "msg us", "dm us", "dm to", "dm for", "inbox us",
    "call or text", "text or call", "call/text", "text/call", "call us to",
    "contact us to book", "contact us to reserve", "for inquiries", "inquiries",
    "message our page", "message the page", "send us a message", "send us a dm", "send a message to book",
    "inquire", "for reservations", "for bookings", "book thru messenger",
    "book through messenger", "reserve thru", "walk-in", "walk in",
    # Tagalog / Cebuano
    "palihog pm", "palihug pm", "paki-pm", "paki pm", "pm lang para", "mensahe lang",
    "tawag o text", "text lang", "i-message", "imessage kami",
]

# Sale posts (gear, reselling booked slots, any product) -> not a venue renting a court. Hard disqualifier
# for posts. Deliberately NOT here: "sold" ("slots sold out"), "mop" ("MOP: GCash"), "meet up" - venues use them.
SELLING_TERMS = [
    "for sale", "fs", "lfb", "wts", "wtb", "selling", "pasalo", "preloved", "pre-loved",
    "bnib", "bnew", "brand new", "nego", "negotiable", "cod", "pa-sale", "sale", "on sale",
    "clearance sale", "free shipping", "shipping fee", "add to cart", "order now", "check out now",
]

# Booking platforms people name in plain text ("Book via Reclub", "RECLUB.CO") -> already has a system.
TEXT_BOOKING_PLATFORMS = [
    "playtomic", "courtreserve", "calendly", "playbypoint", "skedda", "courtsite",
    "gcourts", "bookeo", "setmore", "simplybook",
]

# Services / events that are not a venue renting out a court.
SERVICE_TERMS = [
    "painting", "paint", "coach", "coaching", "lessons", "clinic", "tournament", "training",
    "services", "repair", "contractor", "construction", "installation", "resurfacing", "flooring",
    "rsvp", "join us", "you're invited", "you’re invited",
]

# Someone LOOKING for a court (a player), not offering one.
SEEKING_TERMS = [
    "looking for", "anyone know", "any recommendation", "any recommendations", "recommend", "hanap", "naghahanap",
    "nangita", "nag-ila", "need a court", "need court", "lf court", "lf a court", "where can i", "where to rent",
    "where can we", "any court", "does anyone", "do you know", "pwede ba", "asking for",
]

# Real-estate listings (condos, houses, rooms) - they mention "basketball court" as an amenity
# and "for rent" / "paupahan", but they are not court venues. Hard disqualifier.
# ("subdivision" is deliberately left out - many real courts are inside one.)
REAL_ESTATE_TERMS = [
    "condo", "condos", "condominium", "condo unit", "studio unit", "solo unit", "apartment", "apartments",
    "house for rent", "house for sale", "houses for sale", "room for rent", "rooms for rent", "bed space", "bedspace",
    "rent to own", "rent-to-own", "house and lot", "lot for sale", "lot only", "townhouse", "town house",
    "real estate", "realty", "realtor", "property for sale", "preselling", "pre-selling", "model house",
    "reservation fee", "downpayment", "down payment", "pag-ibig", "pagibig", "pag-ibig financing",
    "dormitory", "dorm", "boarding house", "residential estates", "residential estate", "dream home", "your next home", "your own home",
    "investment property", "preselling condo",
]

# A post about renting must actually talk about a court / venue.
COURT_TERMS = ["court", "courts", "kort", "venue", "facility", "arena", "sports complex", "sportsplex"]

# NOTE: Reclub is deliberately NOT a booking platform here - venues often use it only for open-play
# sessions and still take court rentals manually (Marc's rule, Nov 2026).

# Venue already has a booking system -> not a lead.
BOOKING_PLATFORM_DOMAINS = [
    "playtomic", "courtreserve", "calendly", "bookeo", "setmore", "simplybook",
    "square.site", "squareup.com", "acuityscheduling", "reservio", "booksy",
    "fresha", "playbypoint", "skedda", "sportsbooking", "bookzy",
    "gcourts", "courtsite", "matchpoint", "teamup", "mindbody", "zenplanner",
    "plotline",  # your own product - already a customer
]

# Links that say nothing about whether a real website / booking system exists.
NEUTRAL_DOMAINS = [
    "facebook.com", "fb.com", "fb.me", "m.me", "messenger.com", "instagram.com",
    "reclub", "dinkpro", "tiktok.com", "linktr.ee", "linktree", "wa.me", "whatsapp.com", "viber.com",
    "t.me", "telegram.me", "youtube.com", "youtu.be", "google.com", "goo.gl",
    "g.page", "maps.app.goo.gl", "bit.ly", "twitter.com", "x.com", "carrd.co",
    "wixsite.com", "business.site", "weebly.com", "blogspot.com",
    "bing.com", "waze.com", "openstreetmap.org", "apple.com", "maps.google",
]

# Philippine places by region. Used (1) to spot a venue's location in free text and
# (2) to drive searches: the list is INTERLEAVED across regions so every daily batch
# spans the country (Cebu, Manila, Mindanao, Visayas, ...) instead of one region at a time.
PH_REGIONS = {
    "cebu": ["Cebu City", "Mandaue", "Lapu-Lapu", "Mactan", "Talisay", "Consolacion", "Liloan",
             "Minglanilla", "Naga Cebu", "Danao", "Toledo", "Bogo", "Carcar", "Moalboal",
             "Camotes", "Bantayan", "Balamban", "Pinamungajan"],
    "metro_manila": ["Manila", "Quezon City", "Makati", "Taguig", "Pasig", "Mandaluyong", "San Juan",
                     "Pasay", "Parañaque", "Las Piñas", "Muntinlupa", "Marikina", "Caloocan",
                     "Valenzuela", "Malabon", "Navotas", "Pateros"],
    "mindanao": ["Davao City", "Cagayan de Oro", "General Santos", "Zamboanga", "Butuan", "Iligan",
                 "Koronadal", "Cotabato", "Surigao", "Kidapawan", "Tagum", "Digos", "Dipolog",
                 "Pagadian", "Ozamiz", "Malaybalay"],
    "visayas": ["Iloilo City", "Bacolod", "Dumaguete", "Tacloban", "Ormoc", "Tagbilaran", "Bohol",
                "Catbalogan", "Roxas City", "Kalibo", "Boracay", "Siquijor"],
    "calabarzon": ["Antipolo", "Cainta", "Taytay", "San Mateo Rizal", "Bacoor", "Imus", "Dasmariñas",
                   "Cavite", "Santa Rosa Laguna", "Calamba", "Biñan", "San Pablo Laguna", "Laguna",
                   "Batangas City", "Lipa", "Tanauan", "Tagaytay", "Lucena"],
    "central_luzon": ["San Jose del Monte", "Meycauayan", "Malolos", "Bulacan", "San Fernando Pampanga",
                      "Angeles City", "Clark", "Pampanga", "Olongapo", "Subic", "Tarlac", "Cabanatuan"],
    "north_luzon_bicol_palawan": ["Baguio", "La Union", "Dagupan", "Laoag", "Tuguegarao", "Naga City",
                                  "Legazpi", "Puerto Princesa", "Vigan", "Santiago Isabela"],
}


def _interleave(regions: dict) -> list[str]:
    """Round-robin across regions: Cebu, Manila, Davao, Iloilo, Antipolo, ... then the 2nd of each, etc."""
    lists = [list(v) for v in regions.values()]
    out: list[str] = []
    while any(lists):
        for l in lists:
            if l:
                out.append(l.pop(0))
    return out


PH_PLACES = _interleave(PH_REGIONS)

# Always searched in addition to the rotating places (catches venues outside the list).
NATIONWIDE_QUERIES = ["Philippines"]
