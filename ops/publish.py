"""Create an allowlisted Pages directory. No configs, backend or test files."""
import argparse
import os
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlencode

from .catalog import preview_files, require, validate

ROOT = Path(__file__).resolve().parents[1]
STATIC = (
    "index.html store.css icons.js catalog.js store.js freshness.js "
    "assets/community.svg assets/octicons-LICENSE.txt "
    "assets/fonts/chakra-petch-LICENSE.txt assets/fonts/ibm-plex-sans-LICENSE.txt "
    "assets/fonts/chakra-petch-latin-600-normal.woff2 assets/fonts/chakra-petch-latin-700-normal.woff2 "
    "assets/fonts/ibm-plex-sans-latin-400-normal.woff2 assets/fonts/ibm-plex-sans-latin-500-normal.woff2 "
    "assets/fonts/ibm-plex-sans-latin-600-normal.woff2"
).split()


def write_sitemap(destination, rows):
    owner, repo = os.getenv("GITHUB_REPOSITORY", "jpbot0/una-watch-store").split("/")
    host = owner.lower() + ".github.io"
    base = f"https://{host}/"
    if repo.lower() != host:
        base += repo + "/"
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    ET.SubElement(ET.SubElement(root, "url"), "loc").text = base
    for app_id in sorted(row["id"] for row in rows):
        url = ET.SubElement(root, "url")
        ET.SubElement(url, "loc").text = base + "?" + urlencode({"app": app_id})
    ET.indent(root)
    ET.ElementTree(root).write(destination / "sitemap.xml", encoding="utf-8", xml_declaration=True)


def build(data, destination):
    snapshot, status, icons = validate(data)
    destination.mkdir(parents=True, exist_ok=False)
    for root, files, target in [
        (ROOT, STATIC, destination),
        (data, ["apps.json", "status.json"], destination / "data"),
        (data / "icons", icons, destination / "data" / "icons"),
        (data / "previews", preview_files(snapshot["data"]), destination / "data" / "previews"),
    ]:
        for name in files:
            path = root / name
            require(not path.is_symlink() and path.resolve().is_relative_to(root.resolve()))
            (target / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, target / name)
    validate(destination / "data")
    write_sitemap(destination, snapshot["data"])
    return len(snapshot["data"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print("Packaged", build(args.data, args.destination), "listings.")
