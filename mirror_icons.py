"""Turns any supported image source into an icon PS5 Payload Manager accepts.

Limits are defined by its custom repository format: base64 PNG, JPEG or SVG data
URIs of at most 12,288 characters, ideally around 128x128 pixels.
https://github.com/itsPLK/ps5-payload-manager/blob/main/CUSTOM_REPOSITORIES.md
"""

import base64
import binascii
import io
import re
import urllib.request

from PIL import Image, ImageOps

MAX_URI_CHARS = 12_000  # the format allows 12,288; leaves some headroom
MAX_INPUT_BYTES = 5 * 1024 * 1024
MAX_INPUT_PIXELS = 40_000_000
MAX_DIMENSION = 128
FETCH_TIMEOUT_SECONDS = 20


class IconError(ValueError):
    """The given source can't be used as an icon; the message is user-readable."""


def _resolve_url(source):
    """Expand ``@user`` and GitHub page links to the URL of the actual image."""
    if match := re.fullmatch(r"@([A-Za-z0-9-]+)", source):
        return f"https://github.com/{match.group(1)}.png"
    if match := re.fullmatch(r"https?://github\.com/([A-Za-z0-9-]+)/?", source):
        return f"https://github.com/{match.group(1)}.png"
    if match := re.fullmatch(r"https?://github\.com/([^/]+/[^/]+)/(?:blob|raw)/(.+)", source):
        path = match.group(2).split("?")[0]
        return f"https://raw.githubusercontent.com/{match.group(1)}/{path}"
    return source


def _load(source):
    """Read the raw image bytes from a data URI, URL or ``@user``."""
    source = source.strip()
    if source.startswith("data:"):
        header, _, payload = source.partition(",")
        if not header.endswith(";base64"):
            raise IconError("unsupported data URI.")
        if len(payload) > MAX_INPUT_BYTES * 4 // 3 + 4:
            raise IconError("the image is larger than 5 MB.")
        try:
            return base64.b64decode(payload, validate=True)
        except binascii.Error as e:
            raise IconError("the uploaded image is damaged.") from e

    url = _resolve_url(source)
    if not re.match(r"https?://", url, re.IGNORECASE):
        raise IconError("enter an http(s) image URL or @github-user.")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT_SECONDS) as response:
            data = response.read(MAX_INPUT_BYTES + 1)
    except (OSError, ValueError) as e:
        raise IconError(f"could not load the image from the URL ({e}).") from e
    if len(data) > MAX_INPUT_BYTES:
        raise IconError("the image is larger than 5 MB.")
    return data


def _data_uri(mime, data):
    return f"data:image/{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _encode(image, fmt, **options):
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, optimize=True, **options)
    return _data_uri(fmt.lower(), buffer.getvalue())


def _encodings(image, transparent):
    """Encodings to try for one size, best quality first."""
    yield _encode(image, "PNG")
    if not transparent:
        for quality in (85, 75):
            yield _encode(image, "JPEG", quality=quality)
    for colors in (128, 64, 32):
        yield _encode(image.quantize(colors, method=Image.Quantize.FASTOCTREE), "PNG")


def _is_svg(data):
    return re.match(
        rb"(?:\xef\xbb\xbf)?\s*(?:<\?xml.*?\?>\s*|<!--.*?-->\s*|<!DOCTYPE[^>]*>\s*)*<svg[\s>]",
        data, re.DOTALL | re.IGNORECASE,
    ) is not None


def normalize_icon(source):
    """Return ``source`` (data URI, image URL, GitHub link or ``@user``) as a
    data URI within the format's limits. Raises :class:`IconError`."""
    data = _load(source)

    if _is_svg(data):
        uri = _data_uri("svg+xml", data)
        if len(uri) > MAX_URI_CHARS:
            raise IconError("this SVG is too large (about 9 KB at most). Use a PNG instead.")
        return uri

    try:
        image = Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP", "GIF"])
        if image.width * image.height > MAX_INPUT_PIXELS:
            raise IconError("the image has too many pixels.")
        image = ImageOps.exif_transpose(image).convert("RGBA")
    except IconError:
        raise
    except Exception as e:  # Pillow raises many types for damaged files
        raise IconError("not a supported image (PNG, JPEG, WebP, GIF or SVG).") from e

    transparent = image.getchannel("A").getextrema()[0] < 250
    if not transparent:
        image = image.convert("RGB")
    for dimension in (MAX_DIMENSION, 96, 64, 48):
        resized = image.copy()
        resized.thumbnail((dimension, dimension), Image.Resampling.LANCZOS)
        for uri in _encodings(resized, transparent):
            if len(uri) <= MAX_URI_CHARS:
                return uri
    raise IconError("the image could not be made small enough.")
