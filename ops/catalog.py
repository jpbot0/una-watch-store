"""Strict public catalog projection and transactional snapshot builder."""
import hashlib
import json
import math
import re
import struct
import zlib
from datetime import datetime, timezone

from .metadata import CLEANERS

CDN = "https://d1ae59zjveti90.cloudfront.net/"
KINDS = {"clockface", "activity", "utility", "glance"}
MAX_ICON = 2 * 1024 * 1024
MAX_PREVIEW = 8 * 1024 * 1024
CREDENTIAL = re.compile(r"(?i)(?:bearer\s+[a-z0-9._~-]{12,}|eyJ[\w-]{8,}\.[\w-]+\.[\w-]+|"
                        r"gh[pousr]_\w{20,}|github_pat_\w{20,}|/api/webhook/[\w-]{12,}|"
                        r"-----BEGIN [\w ]*PRIVATE KEY-----)")


class Invalid(ValueError):
    pass


def require(ok):
    if not ok:
        raise Invalid("Invalid public catalog data")


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def instant(value):
    dt = datetime.fromisoformat(value)
    require(dt.tzinfo is not None)
    return dt


def text(value, *, identifier=False, required=True):
    require(isinstance(value, str) and len(value) <= 100_000)
    require(not required or value.strip())
    require(not CREDENTIAL.search(value))
    if identifier:
        require(re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value))
    return value


def number(value, nullable=False):
    if value is None and nullable:
        return None
    require(type(value) is int and value >= 0)
    return value


def preview_source(app_id, filename):
    # Only accept UNA's public artwork for this listing, without URL parameters.
    text(filename)
    require(re.fullmatch(r"[a-fA-F0-9-]{36}--" + re.escape(app_id)
                         + r"-[a-zA-Z0-9._-]{0,70}preview-[0-9]{8,20}\.(?:png|jpe?g|webp)", filename, re.I))
    return filename


def preview_sources(row, detail):
    require(detail["id"] == row["id"] and detail["lastVersion"]["id"] == row["lastVersion"]["id"])
    images = detail["previewImages"]
    require(isinstance(images, list) and len(images) <= 32)
    files = []
    for entry in sorted(images, key=lambda item: int(item["orderId"])):
        url = entry["url"]
        require(isinstance(url, str) and url.startswith(CDN))
        name = preview_source(row["id"], url[len(CDN):])
        if name not in files:
            files.append(name)
    return files


def preview_key(source):
    return hashlib.sha256(source.encode("ascii")).hexdigest()


def projected_images(row):
    images = row["previewImages"]
    require(isinstance(images, list) and len(images) <= 32)
    result = []
    for image in images:
        filename = text(image["file"])
        require(re.fullmatch(r"[a-f0-9]{64}\.(?:png|jpg|webp)", filename))
        result.append({"file": filename})
    return result


def listing(item):
    # Never persist the raw response, arbitrary developer fields, or signed URLs.
    v = item["lastVersion"]
    dev = item["developer"]
    icon = v["icon"]
    require(item["status"] == "published" and icon["mimeType"] == "image/png")
    for field in ("fileName", "fileId"):
        require(re.fullmatch(r"[a-zA-Z0-9._-]{1,512}\.png", icon[field], re.I))
    require(icon["publicUrl"] == CDN + icon["fileId"])
    rating = item["ratingAvg"]
    require(type(rating) in (int, float) and math.isfinite(rating) and 0 <= rating <= 5)
    kinds = [c["id"] for c in v["categories"]]
    require(kinds and set(kinds) <= KINDS)
    return {
        "id": text(item["id"], identifier=True),
        "name": text(item["name"]),
        "description": text(item["description"]),
        "status": "published",
        "ratingAvg": rating,
        **({"previewImages": projected_images(item)} if "previewImages" in item else {}),
        "reviewsCount": number(item["reviewsCount"]),
        "downloadsCount": number(item["downloadsCount"]),
        "lastVersion": {
            "id": text(v["id"], identifier=True),
            "version": text(v["version"]),
            "description": text(v.get("description") or "", required=False),
            "categories": [{"id": k} for k in kinds],
            "icon": {"id": text(icon["id"], identifier=True),
                     **{k: text(icon[k]) for k in ("fileId", "publicUrl", "fileName", "mimeType")}},
            "sizeBytes": number(v["sizeBytes"]),
            "uappSizeBytes": number(v.get("uappSizeBytes"), nullable=True),
        },
        "developer": {"id": text(dev["id"], identifier=True), "name": text(dev["name"])},
    }


def _ignore_progress(stage, **positions):
    pass


def collect(fetch, *, progress=_ignore_progress):
    rows, seen = [], set()
    for page in range(1, 501):
        progress("Store request", page=page)
        result = fetch(page)
        progress("pagination", page=page)
        meta = result["pagination"]
        count = number(meta["totalRecords"])
        pages = number(meta["totalPages"])
        if page == 1:
            expected = (count, pages)
        require(expected == (count, pages) and 1 <= page <= pages <= 500)
        require(number(meta["currentPage"]) == page)
        require(isinstance(result["data"], list) and result["data"])
        for raw in result["data"]:
            progress("listing validation", page=page, listing=len(rows) + 1)
            row = listing(raw)
            progress("duplicate check", page=page, listing=len(rows) + 1)
            require(row["id"] not in seen)
            seen.add(row["id"])
            rows.append(row)
        progress("record count", page=page)
        if page == pages:
            require(len(rows) == count)
            return rows
        require(len(rows) < count)
    raise Invalid("Too many pages")


def png(blob, limit=MAX_ICON):
    require(len(blob) <= limit and blob.startswith(b"\x89PNG\r\n\x1a\n"))
    offset, pixels = 8, False
    while offset + 12 <= len(blob):
        length, kind = struct.unpack_from(">I4s", blob, offset)
        end = offset + 8 + length
        require(end + 4 <= len(blob))
        require(zlib.crc32(blob[offset+4:end]) == int.from_bytes(blob[end:end+4], "big"))
        if offset == 8:
            require(kind == b"IHDR" and length == 13)
            require(all(0 < n <= 4096 for n in struct.unpack_from(">II", blob, 16)))
        if kind == b"IDAT" and length:
            pixels = True
        if kind == b"IEND":
            require(pixels and length == 0 and end + 4 == len(blob))
            return blob
        offset = end + 4
    raise Invalid("Incomplete icon")


def image_type(blob):
    # Some UNA assets have a .png suffix and image/png header but contain JPEG.
    require(12 <= len(blob) <= MAX_PREVIEW)
    if blob.startswith(b"\x89PNG"):
        png(blob, MAX_PREVIEW)
        return "png"
    if blob.startswith(b"\xff\xd8") and blob.endswith(b"\xff\xd9"):
        offset, frame = 2, False
        while offset + 4 <= len(blob):
            marker, kind, size = struct.unpack_from(">BBH", blob, offset)
            require(marker == 255 and 2 <= size <= len(blob) - offset - 2)
            if kind in (192, 193, 194):
                require(size >= 8)
                require(all(0 < d <= 4096 for d in struct.unpack_from(">HH", blob, offset + 5)))
                frame = True
            if kind == 218:
                require(frame and offset + size + 4 < len(blob))
                return "jpg"
            offset += size + 2
    if blob.startswith(b"RIFF") and blob[8:12] == b"WEBP":
        require(len(blob) >= 30 and int.from_bytes(blob[4:8], "little") == len(blob) - 8)
        kind = blob[12:16]
        require(1 <= int.from_bytes(blob[16:20], "little") <= len(blob) - 20)
        if kind == b"VP8X":
            dims = [1 + int.from_bytes(blob[i:i+3], "little") for i in (24, 27)]
        elif kind == b"VP8L" and blob[20] == 47:
            bits = int.from_bytes(blob[21:25], "little")
            dims = [1 + ((bits >> n) & 16383) for n in (0, 14)]
        else:
            require(kind == b"VP8 " and blob[23:26] == b"\x9d\x01\x2a")
            dims = [d & 16383 for d in struct.unpack_from("<HH", blob, 26)]
        require(all(0 < d <= 4096 for d in dims))
        return "webp"
    raise Invalid("Invalid preview image")


def preview_files(rows):
    return {image["file"] for row in rows for image in row.get("previewImages", [])}


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def read(path):
    require(not path.is_symlink())
    return json.loads(path.read_text(encoding="utf-8"))


def validate(folder):
    require(not folder.is_symlink() and not (folder / "icons").is_symlink())
    snapshot = read(folder / "apps.json")
    require(set(snapshot) == {"retrieved", "data"} and snapshot["data"])
    instant(snapshot["retrieved"])
    ids, icons = set(), set()
    for row in snapshot["data"]:
        require(listing(row) == row and row["id"] not in ids)
        ids.add(row["id"])
        icon = row["lastVersion"]["icon"]["id"] + ".png"
        path = folder / "icons" / icon
        require(not path.is_symlink())
        blob = png(path.read_bytes())
        require(CLEANERS["png"](blob) == blob)
        icons.add(icon)
    require(not (folder / "previews").is_symlink())
    for name in preview_files(snapshot["data"]):
        path = folder / "previews" / name
        require(not path.is_symlink())
        blob = path.read_bytes()
        ext = image_type(blob)
        require(name.endswith("." + ext) and CLEANERS[ext](blob) == blob)
    status = read(folder / "status.json")
    require(set(status) == {"state", "lastSuccessfulSync", "lastAttempt"})
    require(status["state"] in ("ok", "paused", "delayed"))
    require(snapshot["retrieved"] == status["lastSuccessfulSync"])
    require(instant(status["lastAttempt"]) >= instant(snapshot["retrieved"]))
    return snapshot, status, icons


def write_snapshot(folder, rows, retrieved, attempted, state):
    save(folder / "apps.json", {"retrieved": retrieved, "data": rows})
    save(folder / "status.json", {"lastSuccessfulSync": retrieved, "lastAttempt": attempted,
                                  "state": state})


def populate(previous, target, rows, get_icon, *, progress=_ignore_progress):
    cached = {x["lastVersion"]["icon"]["id"]: x["lastVersion"]["icon"]["fileId"]
              for x in read(previous / "apps.json")["data"]}
    used = {}
    for index, row in enumerate(rows, 1):
        progress("icon", listing=index)
        icon = row["lastVersion"]["icon"]
        key = icon["id"]
        require(used.setdefault(key, icon["fileId"]) == icon["fileId"])
        name = key + ".png"
        path = target / "icons" / name
        if path.exists():
            continue
        if cached.get(key) == icon["fileId"]:
            blob = (previous / "icons" / name).read_bytes()
        else:
            blob = CLEANERS["png"](png(get_icon(icon["publicUrl"])))
        path.write_bytes(blob)


def populate_previews(previous, target, rows, get_details, get_image, *, progress=_ignore_progress):
    # Cache by digest so the public export never links to the original photo.
    cached = {name.split(".")[0]: name for name in preview_files(read(previous / "apps.json")["data"])}
    destination = target / "previews"
    destination.mkdir(exist_ok=True)
    for index, row in enumerate(rows, 1):
        # Developers can replace photos without a new release. Recheck the list
        # each run, but only fetch image bytes for a new CDN object.
        progress("details", listing=index)
        detail = get_details(row["id"])
        progress("preview list", listing=index)
        sources = preview_sources(row, detail)
        row["previewImages"] = []
        for position, source in enumerate(sources, 1):
            progress("preview", listing=index, preview=position)
            key = preview_key(source)
            if key in cached:
                name = cached[key]
                blob = (previous / "previews" / name).read_bytes()
            else:
                blob = get_image(CDN + source)
                ext = image_type(blob)
                blob = CLEANERS[ext](blob)
                name = key + "." + ext
            (destination / name).write_bytes(blob)
            row["previewImages"].append({"file": name})
