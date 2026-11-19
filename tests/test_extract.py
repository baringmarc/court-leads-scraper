import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from extract import (  # noqa: E402
    assess, detect_location, extract_emails, extract_phones, find_sports, is_booking_platform, norm_url,
)


def test_phones_mobile_formats():
    t = "Call 0917 123 4567 or +63 928-765-4321 / 639171112222"
    assert extract_phones(t) == ["09171234567", "09287654321", "09171112222"]


def test_phones_landline_and_no_double_count():
    assert extract_phones("Cebu (032) 123 4567") == ["0321234567"]
    assert extract_phones("0917 123 4567") == ["09171234567"]


def test_emails_filters_noise():
    t = "mail me: court.owner@gmail.com and icon@2x.png sentry@sentry.io"
    assert extract_emails(t) == ["court.owner@gmail.com"]


def test_sports_table_tennis_not_tennis():
    assert find_sports("Table tennis club") == ["table tennis"]
    assert set(find_sports("Pickleball and badminton courts")) == {"pickleball", "badminton"}


def test_assess_manual_booking_owner():
    a = assess("Grand opening! Badminton court for rent P300/hr. PM us to reserve.", [], has_contact=True)
    assert not a.disqualified and a.score >= 8


def test_assess_cebuano_terms():
    a = assess("Bag-ong pickleball court sa Mandaue, paarkila na! Palihog pm para reserbasyon", [])
    assert a.score >= 6


def test_assess_booking_platform_disqualifies():
    a = assess("Pickleball court for rent", ["https://l.facebook.com/l.php?u=https%3A%2F%2Fwww.playtomic.io%2Fcourt"])
    assert a.disqualified


def test_assess_own_website_penalised():
    a = assess("Pickleball court rental", ["https://mycourts.ph"], has_contact=True)
    assert a.score < 4


def test_require_rental_for_posts():
    a = assess("Looking for pickleball buddies this weekend!", [], require_rental=True)
    assert a.disqualified


def test_norm_url():
    assert norm_url("https://m.facebook.com/SomeCourt/about?ref=x") == "facebook.com/somecourt"
    assert norm_url("https://www.facebook.com/profile.php?id=123&sk=about") == "facebook.com/profile.php?id=123"
    assert norm_url("https://www.facebook.com/groups/99/user/456/") == "facebook.com/profile.php?id=456"
    assert norm_url("https://www.google.com/maps/place/Foo+Court/@10.3,123.9,17z/data=!4m5") == "google.com/maps/place/Foo+Court"


def test_booking_platform_and_location():
    assert is_booking_platform("https://www.playtomic.io/x")
    assert not is_booking_platform("https://facebook.com/x")
    assert detect_location("Brgy. Subangdaku, Mandaue City near Cebu City") == "Mandaue"


def test_clean_text_strips_facebook_noise():
    from extract import clean_text
    raw = "Pickleball Cebu\nFacebook\no͏\ns͏\nFor bookings: 0917 123 4567\nFacebook"
    assert clean_text(raw) == "Pickleball Cebu\nFor bookings: 0917 123 4567"


def test_marketplace_profile_and_bing_map_is_not_a_website():
    assert norm_url("https://www.facebook.com/marketplace/profile/100003321508267/?product_id=1") == "facebook.com/profile.php?id=100003321508267"
    a = assess("Pickleball court for rent, PM to reserve", ["https://www.bing.com/maps/default.aspx?v=2"], has_contact=True)
    assert a.score >= 7 and not a.disqualified


def test_gear_sale_and_pasalo_penalised_and_court_required():
    sale = assess("FS Selkirk paddle brand new, pm for price, bagong stock", [], require_rental=True)
    assert sale.disqualified  # no court mention
    pasalo = assess("COURT PASALO!! The Pickle Tower 2 courts Nov 28 rate 400/hr", [], require_rental=True)
    assert pasalo.score < 4
    owner = assess("Grand opening! Pickleball court rental P500/hr, pm to reserve", [], require_rental=True)
    assert not owner.disqualified and owner.score >= 6


def test_site_signal():
    from extract import site_signal
    assert site_signal(["https://www.bing.com/maps", "https://l.facebook.com/l.php?u=https%3A%2F%2Fplaytomic.io%2Fx"]) == ("booking", "playtomic.io")
    assert site_signal(["https://paddlepointclub.com/?fbclid=1"]) == ("own", "paddlepointclub.com")
    assert site_signal(["https://instagram.com/x"]) is None


def test_seeker_posts_are_penalised_and_posted_parser():
    from extract import find_posted
    seeker = assess("Hi! Anyone know of a pickleball court available for rent on Friday?", [], require_rental=True, has_contact=False)
    assert seeker.score < 4
    assert find_posted("Juan Cruz\nFollow\n2d\nPickleball court rental") == "2d"
    assert find_posted("Juan Cruz\nabout an hour ago\nhello") == "about an hour ago"
    assert find_posted("Event Wed, Nov 18 6:00 PM") == ""


def test_real_false_positives_from_dry_run():
    painting = assess("NEED PAINTING SERVICES? Transform your home and sports court with quality painting. Message us to book!", [], require_rental=True, has_contact=True)
    coach = assess("Afraid and not ready for Openplay!? Coach Ljay is here to help you become a better pickleball player", [], require_rental=True)
    event = assess("YOU'RE INVITED! Join us this Thursday for a pickleball session! Open play to all levels", [], require_rental=True)
    reclub = assess("Midnight Open Play Tue PASAY Pickleball Court RSVP RECLUB.CO", [], require_rental=True)
    for a in (painting, coach, event, reclub):
        assert a.disqualified or a.score < 4, a
    owner = assess("Pickleball court for rent in Mandaue! P500/hr. Message us to reserve", [], require_rental=True, has_contact=True)
    assert not owner.disqualified and owner.score >= 6
    owner2 = assess("Bagong badminton court sa Lapu-Lapu, paarkila na! PM para reserbasyon", [], require_rental=True)
    assert not owner2.disqualified and owner2.score >= 4


# ---- Marc's four real example leads (page text abridged from live Facebook, Nov 2026)
BING = "https://www.bing.com/maps/default.aspx?v=2&pc=FACEBK"
SAMPLES = {
    "jbs_pickleball": ("JB's Pickleball 1.6K followers Message Smash and dash Entrepreneur Reservations Online booking Contact info 0921 236 6522 "
                       "Looking for a place to play? We have court available today from 3 PM to 10 PM. Lock in your game time now and take advantage of our Opening Promo rates before the slot", [BING]),
    "conceza": ("Conceza Sports Hub 570 followers Move. Play. Live better! We bring people together through sports. Business Center Bobon Links wixsite.com "
                "Contact info salconstructionitofficial24@gmail.com Master Scudink Open play (3 courts 4 hours with Prizes) Ready for some court time, good vibes", [BING, "http://itofficialsalcon.wixsite.com/salconstruction"]),
    "sideout": ("11-0-2 Sideout Pickleball Your new pickleball spot in Dumaguete Message us for court reservations. Contact info 0917 961 7582 "
                "Updated Rates COURT 1 7AM-5PM P200/hour Book your slot now! Message our page to book your slot.", [BING]),
    "dink_alley": ("Dink Alley Reclub code: 32KG1 Sports & recreation PLANNING YOUR NEXT PICKLEBALL SESSION? Check out our rates for court rentals and open play. Private Court Rental - Send us a message on our "
                   "Facebook page, Dink Alley, for court availability. Open play sessions through Reclub.", ["https://www.instagram.com/thedinkalley", BING]),
}


def test_marcs_sample_leads_all_qualify():
    for name, (text, links) in SAMPLES.items():
        a = assess(text, links, has_contact=bool(extract_phones(text) or extract_emails(text)))
        assert not a.disqualified and a.score >= 4, (name, a)


def test_reclub_is_not_disqualifying_but_is_flagged():
    a = assess(*[SAMPLES["dink_alley"][0]], [])
    assert not a.disqualified
    assert any("Reclub" in sig for sig in a.signals)
    from extract import find_address
    assert find_address("Details\nJb commercial, Tiangue road, Lapu-Lapu City, Philippines, 6015\nLapu-Lapu City, Philippines · Cebu City, Philippines") == "Jb commercial, Tiangue road, Lapu-Lapu City, Philippines, 6015"


def test_address_ignores_hashtag_lines():
    from extract import find_address
    assert find_address("#MatchPointCebu #PickleballPhilippines See less") == ""


def test_place_rotation_spans_the_country():
    from keywords import PH_PLACES, PH_REGIONS
    first_batch = PH_PLACES[:6]
    regions_hit = {r for r, ps in PH_REGIONS.items() if any(p in ps for p in first_batch)}
    assert len(regions_hit) >= 5, first_batch
    assert len(PH_PLACES) == sum(len(v) for v in PH_REGIONS.values())
    assert len(set(PH_PLACES)) == len(PH_PLACES)


def test_real_estate_listing_disqualified():
    for text in (
        "murang paupahan sa paranaque room for rent. Condo for rent, amenities: basketball court, pool. PM us",
        "HOUSE FOR RENT PHirst Park Homes Tanza, near basketball court. Call or text 09171234567",
        "Deca Homes Meycauayan - P10,000 reservation fee, Pag-IBIG financing, with basketball court",
    ):
        a = assess(text, [], has_contact=True, require_rental=True)
        assert a.disqualified and "real-estate" in a.signals[0], text


def test_court_inside_subdivision_still_ok():
    a = assess("Badminton court for rent inside the subdivision, P250/hr. PM to reserve", [], require_rental=True)
    assert not a.disqualified and a.score >= 4


def test_sale_posts_disqualified():
    for text in (
        "BER MONTHS SALE, MGA BOSS IDOL! ORIGINAL basketball shoes, court ready. PM for price, COD available",
        "COURT PASALO!! The Pickle Tower 2 courts Nov 28 rate 400/hr",
        "Pickleball paddles on sale! Free shipping. Court tested, PM us to order",
    ):
        a = assess(text, [], require_rental=True)
        assert a.disqualified, text


def test_venue_words_like_sold_out_and_mop_still_ok():
    a = assess("Pickleball court for rent! Evening slots sold out, morning available. P300/hr. MOP: GCash. PM to reserve",
               [], require_rental=True)
    assert not a.disqualified and a.score >= 4
