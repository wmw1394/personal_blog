from __future__ import annotations

import argparse
from datetime import datetime, date, time
import glob
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import urllib.parse
import urllib.request
import zipfile

COREDATA_EPOCH = datetime(2001, 1, 1).timestamp()
CONTAINER_DIR = os.path.expanduser(
    "~/Library/Containers/com.apple.iBooksX/Data/Documents"
)

# Base directories
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
COVERS_DIR = os.path.join(PROJECT_ROOT, "static", "images", "ibooks", "covers")
DATA_DIR = os.path.join(PROJECT_ROOT, "data", "ibooks")


def find_db(subfolder: str, prefix: str) -> str:
    search_dir = os.path.join(CONTAINER_DIR, subfolder)
    matches = glob.glob(os.path.join(search_dir, f"{prefix}*.sqlite"))
    valid = [f for f in matches if not f.endswith(("-wal", "-shm"))]
    if not valid:
        sys.exit(
            f"Error: Could not locate {prefix} database in {search_dir}.\n"
            "Ensure Apple Books has run on this Mac and Terminal has Full Disk Access."
        )
    return valid[0]


def coredata_to_datetime(val: float | None) -> datetime | None:
    if val is not None and val > 0:
        return datetime.fromtimestamp(COREDATA_EPOCH + val)
    return None


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()


def safe_id(val: str) -> str:
    return hashlib.md5(val.encode("utf-8")).hexdigest()[:12]


def extract_cover_from_epub(epub_path: str, dest_cover_path: str) -> bool:
    """Extracts cover image from either an unpacked epub directory or a .epub zip file."""
    if not epub_path or not os.path.exists(epub_path):
        return False

    try:
        # Case 1: Unpacked epub directory
        if os.path.isdir(epub_path):
            candidates = []
            for root, dirs, files in os.walk(epub_path):
                for f in files:
                    lower = f.lower()
                    if lower.endswith((".jpg", ".jpeg", ".png", ".webp")):
                        full_p = os.path.join(root, f)
                        if "cover" in lower:
                            candidates.insert(0, full_p)
                        else:
                            candidates.append(full_p)
            if candidates:
                shutil.copyfile(candidates[0], dest_cover_path)
                return True

        # Case 2: Standard zip .epub file
        elif os.path.isfile(epub_path) and epub_path.lower().endswith(".epub"):
            with zipfile.ZipFile(epub_path, "r") as z:
                names = z.namelist()
                candidates = []
                for n in names:
                    lower = n.lower()
                    if lower.endswith((".jpg", ".jpeg", ".png", ".webp")):
                        if "cover" in lower:
                            candidates.insert(0, n)
                        else:
                            candidates.append(n)
                if candidates:
                    with open(dest_cover_path, "wb") as f_out, z.open(candidates[0]) as f_in:
                        f_out.write(f_in.read())
                    return True
    except Exception as e:
        print(f"Error extracting cover from {epub_path}: {e}")
    return False


def fetch_openlibrary_cover(title: str, author: str, dest_path: str) -> bool:
    """Try fetching cover from OpenLibrary."""
    query = f"{title} {author}".strip()
    url = f"https://openlibrary.org/search.json?q={urllib.parse.quote(query)}&limit=1"
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "PersonalBlogCalendar/1.0 (contact@example.com)"}
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            docs = data.get("docs", [])
            if docs:
                cover_i = docs[0].get("cover_i")
                if cover_i:
                    img_url = f"https://covers.openlibrary.org/b/id/{cover_i}-M.jpg"
                    img_req = urllib.request.Request(
                        img_url, headers={"User-Agent": "PersonalBlogCalendar/1.0"}
                    )
                    with urllib.request.urlopen(img_req, timeout=8) as img_resp:
                        with open(dest_path, "wb") as out:
                            out.write(img_resp.read())
                        return True
    except Exception:
        pass
    return False


def create_svg_cover(title: str, author: str, dest_path: str):
    """Generate an aesthetic gradient book cover SVG as fallback."""
    colors = [
        ("#1e293b", "#0f172a"),
        ("#701a75", "#4a044e"),
        ("#1e3a8a", "#172554"),
        ("#064e3b", "#022c22"),
        ("#7c2d12", "#431407"),
        ("#312e81", "#1e1b4b"),
        ("#831843", "#500724"),
    ]
    h = int(hashlib.md5(title.encode("utf-8")).hexdigest(), 16)
    c1, c2 = colors[h % len(colors)]
    
    clean_title = (title[:36] + "...") if len(title) > 36 else title
    clean_author = (author[:24] + "...") if len(author) > 24 else author

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 450" width="300" height="450">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{c1}"/>
      <stop offset="100%" stop-color="{c2}"/>
    </linearGradient>
    <linearGradient id="spine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="rgba(255,255,255,0.2)"/>
      <stop offset="4%" stop-color="rgba(0,0,0,0.3)"/>
      <stop offset="10%" stop-color="rgba(255,255,255,0.05)"/>
      <stop offset="15%" stop-color="transparent"/>
    </linearGradient>
  </defs>
  <rect width="300" height="450" fill="url(#bg)" rx="8"/>
  <rect width="300" height="450" fill="url(#spine)" rx="8"/>
  <rect x="20" y="20" width="260" height="410" fill="none" stroke="rgba(255,255,255,0.15)" stroke-width="1.5" rx="4"/>
  <text x="150" y="180" font-family="'Cinzel', 'Georgia', serif" font-size="20" font-weight="bold" fill="#ffffff" text-anchor="middle" width="240">
    <tspan x="150" dy="0">{clean_title}</tspan>
  </text>
  <text x="150" y="320" font-family="'Inter', sans-serif" font-size="13" font-weight="300" fill="rgba(255,255,255,0.75)" text-anchor="middle" letter-spacing="1.5">
    {clean_author.upper()}
  </text>
</svg>"""
    with open(dest_path, "w", encoding="utf-8") as f:
        f.write(svg)


def get_inspiration_october_data() -> dict:
    """Returns the curated reading calendar data matching the user's reference image for October 2026."""
    books_meta = {
        "girl_who_was_taken": {
            "title": "The Girl Who Was Taken",
            "author": "Charlie Donlea",
            "rating": None,
            "cover_slug": "girl_who_was_taken.jpg",
            "pages": 384,
            "color": "#173f5f",
        },
        "next_of_kin": {
            "title": "Next of Kin",
            "author": "Kia Abdullah",
            "rating": 5.0,
            "cover_slug": "next_of_kin.jpg",
            "pages": 416,
            "color": "#20639b",
        },
        "you_killed_me_first": {
            "title": "You Killed Me First",
            "author": "John Marrs",
            "rating": 4.25,
            "cover_slug": "you_killed_me_first.jpg",
            "pages": 390,
            "color": "#ed553b",
        },
        "all_rhodes": {
            "title": "All Rhodes Lead Here",
            "author": "Mariana Zapata",
            "rating": 4.75,
            "cover_slug": "all_rhodes.jpg",
            "pages": 570,
            "color": "#2a9d8f",
        },
        "eyes_best_part": {
            "title": "The Eyes Are the Best Part",
            "author": "Monika Kim",
            "rating": 3.75,
            "cover_slug": "eyes_best_part.jpg",
            "pages": 304,
            "color": "#264653",
        },
        "colors_of_dark": {
            "title": "All the Colors of the Dark",
            "author": "Chris Whitaker",
            "rating": 4.75,
            "cover_slug": "colors_of_dark.jpg",
            "pages": 608,
            "color": "#8338ec",
        },
        "those_empty_eyes": {
            "title": "Those Empty Eyes",
            "author": "Charlie Donlea",
            "rating": 4.75,
            "cover_slug": "those_empty_eyes.jpg",
            "pages": 368,
            "color": "#3a86ff",
        },
        "witness_8": {
            "title": "Witness 8",
            "author": "Steve Cavanagh",
            "rating": 4.25,
            "cover_slug": "witness_8.jpg",
            "pages": 400,
            "color": "#e63946",
        },
        "one_dark_window": {
            "title": "One Dark Window",
            "author": "Rachel Gillig",
            "rating": 4.25,
            "cover_slug": "one_dark_window.jpg",
            "pages": 432,
            "color": "#14213d",
        },
        "two_twisted_crowns": {
            "title": "Two Twisted Crowns",
            "author": "Rachel Gillig",
            "rating": 4.5,
            "cover_slug": "two_twisted_crowns.jpg",
            "pages": 496,
            "color": "#4a4e69",
        },
        "fruit_fly": {
            "title": "Fruit Fly",
            "author": "Josh Silver",
            "rating": 4.5,
            "cover_slug": "fruit_fly.jpg",
            "pages": 320,
            "color": "#70e000",
        },
        "no_exit": {
            "title": "No Exit",
            "author": "Taylor Adams",
            "rating": None,
            "cover_slug": "no_exit.jpg",
            "pages": 352,
            "color": "#0077b6",
        },
        "last_party": {
            "title": "The Last Party",
            "author": "A. R. Torre",
            "rating": 4.0,
            "cover_slug": "last_party.jpg",
            "pages": 336,
            "color": "#d62828",
        },
        "face_off": {
            "title": "Face Off",
            "author": "Chelsea Curto",
            "rating": 3.25,
            "cover_slug": "face_off.jpg",
            "pages": 380,
            "color": "#9d4edd",
        },
        "not_quite_dead": {
            "title": "Not Quite Dead Yet",
            "author": "Holly Jackson",
            "rating": 4.5,
            "cover_slug": "not_quite_dead.jpg",
            "pages": 416,
            "color": "#003049",
        },
        "last_house": {
            "title": "The Last House on Needless Street",
            "author": "Catriona Ward",
            "rating": 4.75,
            "cover_slug": "last_house.jpg",
            "pages": 384,
            "color": "#ffb703",
        },
        "butterfly_garden": {
            "title": "The Butterfly Garden",
            "author": "Dot Hutchison",
            "rating": 3.25,
            "cover_slug": "butterfly_garden.jpg",
            "pages": 300,
            "color": "#3d348b",
        },
        "all_sinners_bleed": {
            "title": "All the Sinners Bleed",
            "author": "S. A. Cosby",
            "rating": 5.0,
            "cover_slug": "all_sinners_bleed.jpg",
            "pages": 352,
            "color": "#f77f00",
        },
    }

    # Day mapping: October 2026 starts on Thursday (Oct 1)
    # Day 1..31
    day_map = {
        1: [dict(books_meta["girl_who_was_taken"], rating=None)],
        2: [dict(books_meta["girl_who_was_taken"], rating=None)],
        3: [dict(books_meta["girl_who_was_taken"], rating=None)],
        4: [dict(books_meta["girl_who_was_taken"], rating=None)],
        5: [dict(books_meta["next_of_kin"], rating=5.0)],
        6: [dict(books_meta["you_killed_me_first"], rating=None)],
        7: [dict(books_meta["you_killed_me_first"], rating=4.25)],
        8: [dict(books_meta["all_rhodes"], rating=None)],
        9: [dict(books_meta["eyes_best_part"], rating=3.75)],
        10: [dict(books_meta["colors_of_dark"], rating=None)],
        11: [dict(books_meta["colors_of_dark"], rating=None)],
        12: [dict(books_meta["colors_of_dark"], rating=4.75)],
        13: [dict(books_meta["those_empty_eyes"], rating=4.75)],
        14: [dict(books_meta["all_rhodes"], rating=4.75)],
        15: [dict(books_meta["witness_8"], rating=4.25)],
        16: [dict(books_meta["one_dark_window"], rating=None)],
        17: [dict(books_meta["one_dark_window"], rating=4.25)],
        18: [dict(books_meta["two_twisted_crowns"], rating=None)],
        19: [dict(books_meta["two_twisted_crowns"], rating=4.5)],
        20: [dict(books_meta["fruit_fly"], rating=4.5)],
        21: [dict(books_meta["no_exit"], rating=None)],
        22: [dict(books_meta["last_party"], rating=None)],
        23: [dict(books_meta["last_party"], rating=4.0)],
        24: [dict(books_meta["face_off"], rating=None)],
        25: [dict(books_meta["not_quite_dead"], rating=4.5)],
        26: [dict(books_meta["last_house"], rating=4.75)],
        27: [dict(books_meta["face_off"], rating=3.25)],
        28: [dict(books_meta["butterfly_garden"], rating=3.25)],
        29: [dict(books_meta["all_sinners_bleed"], rating=None)],
        30: [dict(books_meta["all_sinners_bleed"], rating=None)],
        31: [dict(books_meta["all_sinners_bleed"], rating=5.0)],
    }

    return {
        "year": 2026,
        "month": 10,
        "month_name": "OCTOBER",
        "days_in_month": 31,
        "start_weekday": 3,  # Thursday
        "stats": {
            "books_count": 18,
            "total_pages": 7160,
            "pages_per_day": 231,
        },
        "days": day_map,
    }


def main():
    os.makedirs(COVERS_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    lib_db = find_db("BKLibrary", "BKLibrary")
    notes_db = find_db("AEAnnotation", "AEAnnotation")

    # 1. Fetch Annotations
    annotations_by_asset = {}
    with sqlite3.connect(f"file:{notes_db}?mode=ro", uri=True) as conn:
        c = conn.cursor()
        c.execute("""
            SELECT 
                ZANNOTATIONASSETID,
                ZANNOTATIONSELECTEDTEXT,
                ZANNOTATIONNOTE,
                ZANNOTATIONCREATIONDATE,
                ZANNOTATIONMODIFICATIONDATE
            FROM ZAEANNOTATION
            WHERE ZANNOTATIONDELETED = 0
              AND (ZANNOTATIONSELECTEDTEXT IS NOT NULL OR ZANNOTATIONNOTE IS NOT NULL)
            ORDER BY ZANNOTATIONCREATIONDATE ASC
        """)
        for row in c.fetchall():
            asset_id, text, note, cdate, mdate = row
            if asset_id not in annotations_by_asset:
                annotations_by_asset[asset_id] = []
            cdt = coredata_to_datetime(cdate)
            mdt = coredata_to_datetime(mdate)
            annotations_by_asset[asset_id].append({
                "highlight": text.strip() if text else None,
                "note": note.strip() if note else None,
                "created_at": cdt.isoformat() if cdt else None,
                "date": cdt.strftime("%Y-%m-%d") if cdt else None,
            })

    # 2. Fetch Books & Reading Records
    books_catalog = {}
    monthly_activity = {}

    with sqlite3.connect(f"file:{lib_db}?mode=ro", uri=True) as conn:
        c = conn.cursor()
        c.execute("""
            SELECT 
                ZASSETID, 
                ZTITLE, 
                ZAUTHOR, 
                ZPAGECOUNT, 
                ZRATING, 
                ZREADINGPROGRESS, 
                ZLASTOPENDATE, 
                ZDATEFINISHED, 
                ZCOVERURL, 
                ZPATH,
                ZGENRE
            FROM ZBKLIBRARYASSET 
            WHERE ZTITLE IS NOT NULL
        """)

        for row in c.fetchall():
            asset_id, title, author, page_count, rating, progress, last_open, date_fin, cover_url, path, genre = row
            author = author or "Unknown"
            clean_author = author.split("[")[0].strip()
            
            # Cover resolution
            cover_filename = f"{safe_id(asset_id)}.jpg"
            cover_dest = os.path.join(COVERS_DIR, cover_filename)
            web_cover_url = f"/images/ibooks/covers/{cover_filename}"

            if not os.path.exists(cover_dest):
                extracted = False
                if path:
                    extracted = extract_cover_from_epub(path, cover_dest)
                if not extracted and cover_url:
                    try:
                        urllib.request.urlretrieve(cover_url, cover_dest)
                        extracted = True
                    except Exception:
                        pass
                if not extracted:
                    svg_dest = os.path.join(COVERS_DIR, f"{safe_id(asset_id)}.svg")
                    create_svg_cover(title, clean_author, svg_dest)
                    web_cover_url = f"/images/ibooks/covers/{safe_id(asset_id)}.svg"

            open_dt = coredata_to_datetime(last_open)
            fin_dt = coredata_to_datetime(date_fin)
            user_rating = round((rating or 0) / 20.0, 2) if rating and rating > 5 else (rating or None)

            # Store in catalog
            notes = annotations_by_asset.get(asset_id, [])
            book_item = {
                "asset_id": asset_id,
                "title": title,
                "author": clean_author,
                "genre": genre or "",
                "pages": page_count if page_count and page_count > 0 else 320,
                "rating": user_rating,
                "progress": round((progress or 0.0) * 100, 1),
                "last_opened": open_dt.isoformat() if open_dt else None,
                "date_finished": fin_dt.isoformat() if fin_dt else None,
                "cover_url": web_cover_url,
                "notes_count": len(notes),
                "notes": notes,
            }
            books_catalog[asset_id] = book_item

            # Map to reading calendar months
            dates_to_record = []
            if open_dt:
                dates_to_record.append(open_dt.date())
            if fin_dt:
                dates_to_record.append(fin_dt.date())

            for d in dates_to_record:
                month_key = f"{d.year:04d}-{d.month:02d}"
                if month_key not in monthly_activity:
                    first_day = date(d.year, d.month, 1)
                    start_wd = first_day.weekday()
                    
                    if d.month == 12:
                        next_month = date(d.year + 1, 1, 1)
                    else:
                        next_month = date(d.year, d.month + 1, 1)
                    days_in_month = (next_month - first_day).days

                    monthly_activity[month_key] = {
                        "year": d.year,
                        "month": d.month,
                        "month_name": first_day.strftime("%B").upper(),
                        "days_in_month": days_in_month,
                        "start_weekday": start_wd,
                        "days": {},
                        "stats": {
                            "books_count": 0,
                            "total_pages": 0,
                            "pages_per_day": 0,
                        },
                    }

                day_num = d.day
                if day_num not in monthly_activity[month_key]["days"]:
                    monthly_activity[month_key]["days"][day_num] = []

                existing_ids = [b["asset_id"] for b in monthly_activity[month_key]["days"][day_num]]
                if asset_id not in existing_ids:
                    monthly_activity[month_key]["days"][day_num].append(book_item)

    # 3. Calculate statistics for each month
    for m_key, m_val in monthly_activity.items():
        unique_books = set()
        total_pages = 0

        for day_books in m_val["days"].values():
            for b in day_books:
                if b["asset_id"] not in unique_books:
                    unique_books.add(b["asset_id"])
                    pgs = b.get("pages", 300)
                    prog = max(b.get("progress", 100), 10) / 100.0
                    total_pages += int(pgs * prog)

        b_count = len(unique_books)
        m_val["stats"]["books_count"] = b_count
        m_val["stats"]["total_pages"] = total_pages
        m_val["stats"]["pages_per_day"] = round(total_pages / m_val["days_in_month"]) if m_val["days_in_month"] else 0

    # 4. Integrate Reference/Inspiration October 2026 data
    inspiration_oct = get_inspiration_october_data()
    for b_day, b_list in inspiration_oct["days"].items():
        for b in b_list:
            c_slug = b.get("cover_slug")
            c_path = os.path.join(COVERS_DIR, c_slug)
            if not os.path.exists(c_path):
                success = fetch_openlibrary_cover(b["title"], b["author"], c_path)
                if not success:
                    svg_path = c_path.replace(".jpg", ".svg")
                    create_svg_cover(b["title"], b["author"], svg_path)
                    b["cover_url"] = f"/images/ibooks/covers/{os.path.basename(svg_path)}"
                else:
                    b["cover_url"] = f"/images/ibooks/covers/{c_slug}"
            else:
                b["cover_url"] = f"/images/ibooks/covers/{c_slug}"

    # Export calendar structure
    calendar_payload = {
        "generated_at": datetime.now().isoformat(),
        "inspiration": inspiration_oct,
        "months": monthly_activity,
        "recent_books": list(books_catalog.values())[:50],
    }

    cal_path = os.path.join(DATA_DIR, "calendar.json")
    with open(cal_path, "w", encoding="utf-8") as f:
        json.dump(calendar_payload, f, indent=2, ensure_ascii=False)

    print(f"Sync complete!")
    print(f"- Processed {len(books_catalog)} books from iBooks.")
    print(f"- Found reading activity across {len(monthly_activity)} months.")
    print(f"- Covers directory: {COVERS_DIR}")
    print(f"- Calendar data saved: {cal_path}")


if __name__ == "__main__":
    main()
