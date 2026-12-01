"""
Turns a photo or scan of a handwritten signature into a clean PNG with a
transparent background, ready to be placed inside the approval stamp.
"""

import io

from PIL import Image

MAX_SIGNATURE_SIZE = (600, 300)
INK_COLOR = (20, 30, 110)  # dark blue ink


def _background_level(gray_image):
    """Estimates the paper brightness as the 90th percentile of pixel values."""
    histogram = gray_image.histogram()
    total = sum(histogram)
    running = 0
    for value, count in enumerate(histogram):
        running += count
        if running >= total * 0.90:
            return value
    return 255


def prepare_signature_png(image_bytes):
    """
    Returns PNG bytes: the signature in dark blue ink on a transparent
    background, cropped tightly. Raises ValueError if the file is not an
    image or no signature can be found.
    """
    try:
        image = Image.open(io.BytesIO(image_bytes))
        image.load()
    except Exception:
        raise ValueError("The file is not a valid image.")

    # Flatten any transparency onto white paper
    image = image.convert("RGBA")
    paper = Image.new("RGBA", image.size, (255, 255, 255, 255))
    paper.alpha_composite(image)

    gray = paper.convert("L")
    threshold = max(100, _background_level(gray) - 45)
    alpha = gray.point(
        lambda p: 0 if p >= threshold else min(255, (threshold - p) * 5)
    )

    bbox = alpha.getbbox()
    if bbox is None:
        raise ValueError(
            "No signature found. Sign with dark ink on plain white paper and try again."
        )

    signature = Image.new("RGBA", gray.size, INK_COLOR + (0,))
    signature.putalpha(alpha)
    signature = signature.crop(bbox)
    signature.thumbnail(MAX_SIGNATURE_SIZE)

    output = io.BytesIO()
    signature.save(output, format="PNG")
    return output.getvalue()
