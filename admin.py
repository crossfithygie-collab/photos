#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Administration de la galerie photos chiffrée (CrossFit Hygie).

Commandes :
  python3 admin.py add "Titre de l'album" /chemin/vers/photos [--date 2026-07-26]
  python3 admin.py list
  python3 admin.py remove <slug>
  python3 admin.py change-code

Le code d'accès est demandé à chaque commande (jamais stocké).
Les photos sont redimensionnées puis chiffrées en AES-GCM ; seuls les
fichiers .enc sont conservés dans le repo — sans le code, rien n'est lisible.
"""

import argparse
import base64
import getpass
import io
import json
import os
import re
import secrets
import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageOps
try:
    from pillow_heif import register_heif_opener  # photos iPhone (.heic)
    register_heif_opener()
except ImportError:
    pass
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
ALBUMS = ROOT / "albums"
META = DATA / "meta.json"
INDEX = DATA / "albums.json.enc"

PBKDF2_ITER = 200_000
FULL_MAX = 1600   # px, côté le plus long
THUMB_MAX = 480
FULL_Q = 82
THUMB_Q = 72
IMG_EXT = {".jpg", ".jpeg", ".png", ".heic", ".webp"}


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "album"


def load_meta():
    if META.exists():
        return json.loads(META.read_text())
    meta = {"salt": base64.b64encode(secrets.token_bytes(16)).decode(), "iter": PBKDF2_ITER}
    DATA.mkdir(exist_ok=True)
    META.write_text(json.dumps(meta))
    return meta


def derive_key(code, meta):
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32,
                     salt=base64.b64decode(meta["salt"]), iterations=meta["iter"])
    return kdf.derive(code.encode())


def encrypt(key, data):
    iv = secrets.token_bytes(12)
    return iv + AESGCM(key).encrypt(iv, data, None)


def decrypt(key, blob):
    return AESGCM(key).decrypt(blob[:12], blob[12:], None)


def ask_code(confirm=False):
    code = getpass.getpass("Code d'accès : ")
    if not code:
        sys.exit("Code vide, abandon.")
    if confirm and getpass.getpass("Confirme le code : ") != code:
        sys.exit("Les codes ne correspondent pas.")
    return code


def read_index(key):
    if not INDEX.exists():
        return []
    try:
        return json.loads(decrypt(key, INDEX.read_bytes()))
    except Exception:
        sys.exit("Code incorrect (impossible de déchiffrer l'index).")


def write_index(key, index):
    INDEX.write_bytes(encrypt(key, json.dumps(index, ensure_ascii=False).encode()))


def resize_jpeg(img, max_side, quality):
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    img.thumbnail((max_side, max_side), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return buf.getvalue(), img.size


def capture_time(path):
    """Date de prise de vue EXIF, sinon date de modification du fichier."""
    try:
        exif = Image.open(path).getexif()
        dt = exif.get(36867) or exif.get(306)  # DateTimeOriginal, sinon DateTime
        if dt:
            return str(dt)
    except Exception:
        pass
    return "~" + str(path.stat().st_mtime)


def cmd_add(args):
    src = Path(args.source).expanduser()
    files = sorted((p for p in src.iterdir()
                    if p.suffix.lower() in IMG_EXT and not p.name.startswith(".")),
                   key=lambda p: (capture_time(p), p.name))
    if not files:
        sys.exit(f"Aucune photo trouvée dans {src}")

    meta = load_meta()
    code = ask_code(confirm=not INDEX.exists())
    key = derive_key(code, meta)
    index = read_index(key)

    slug = slugify(args.title)
    if any(a["slug"] == slug for a in index):
        sys.exit(f"L'album « {slug} » existe déjà (admin.py remove {slug} pour le supprimer).")

    full_dir = ALBUMS / slug / "full"
    thumb_dir = ALBUMS / slug / "thumb"
    full_dir.mkdir(parents=True)
    thumb_dir.mkdir(parents=True)

    # Préfixe aléatoire par version d'album : si on remplace un album (même
    # slug), les URLs changent et les caches navigateur ne servent rien de périmé.
    ver = secrets.token_hex(3)
    photos = []
    for i, path in enumerate(files, 1):
        try:
            img = Image.open(path)
        except Exception as e:
            print(f"  ignoré {path.name} : {e}")
            continue
        full, _ = resize_jpeg(img, FULL_MAX, FULL_Q)
        thumb, (tw, th) = resize_jpeg(Image.open(path), THUMB_MAX, THUMB_Q)
        name = f"{ver}-{i:03d}"
        (full_dir / f"{name}.enc").write_bytes(encrypt(key, full))
        (thumb_dir / f"{name}.enc").write_bytes(encrypt(key, thumb))
        photos.append({"n": name, "w": tw, "h": th})
        print(f"  [{i}/{len(files)}] {path.name} → {name}.enc")

    manifest = {"photos": photos}
    (ALBUMS / slug / "manifest.json.enc").write_bytes(
        encrypt(key, json.dumps(manifest).encode()))

    index.append({"slug": slug, "title": args.title, "date": args.date or "",
                  "count": len(photos), "cover": photos[0]["n"] if photos else ""})
    index.sort(key=lambda a: a.get("date", ""), reverse=True)
    write_index(key, index)
    print(f"\nAlbum « {args.title} » ajouté : {len(photos)} photos ({slug}/).")
    print("Pense à publier : git add -A && git commit && git push")


def cmd_list(args):
    meta = load_meta()
    key = derive_key(ask_code(), meta)
    for a in read_index(key):
        print(f"  {a['slug']:30s} {a.get('date',''):12s} {a['count']:4d} photos  — {a['title']}")


def cmd_remove(args):
    meta = load_meta()
    key = derive_key(ask_code(), meta)
    index = read_index(key)
    keep = [a for a in index if a["slug"] != args.slug]
    if len(keep) == len(index):
        sys.exit(f"Album « {args.slug} » introuvable.")
    write_index(key, keep)
    import shutil
    shutil.rmtree(ALBUMS / args.slug, ignore_errors=True)
    print(f"Album « {args.slug} » supprimé.")


def cmd_change_code(args):
    meta = load_meta()
    print("Ancien code :")
    old_key = derive_key(ask_code(), meta)
    index = read_index(old_key)
    print("Nouveau code :")
    new_code = ask_code(confirm=True)
    new_key = derive_key(new_code, meta)

    for enc in ALBUMS.rglob("*.enc"):
        enc.write_bytes(encrypt(new_key, decrypt(old_key, enc.read_bytes())))
    write_index(new_key, index)
    print("Code changé — tout a été rechiffré. Pense à publier (git push).")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="ajouter un album")
    a.add_argument("title")
    a.add_argument("source")
    a.add_argument("--date", help="AAAA-MM-JJ")
    a.set_defaults(func=cmd_add)
    sub.add_parser("list", help="lister les albums").set_defaults(func=cmd_list)
    r = sub.add_parser("remove", help="supprimer un album")
    r.add_argument("slug")
    r.set_defaults(func=cmd_remove)
    sub.add_parser("change-code", help="changer le code d'accès").set_defaults(func=cmd_change_code)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
