"""Reading text from a receipt on the Pi itself: nothing leaves the home network.

A PDF that has real text in it (most e-receipts) is read with `pdftotext`: instant and exact.
A photo or a scanned PDF page is tidied with Pillow (upright, grey, more contrast, not huge)
and read with Tesseract in Swedish and English. Both are command-line tools run with a time
limit, one at a time, so a Pi with 2 GB of memory is never asked to do two receipts at once.
"""

import io
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)

MAX_SIDE = 1800  # long side of the kept photo, in pixels: sharp enough to read, ~300 KB
MAX_READ_SIDE = 4200  # the copy Tesseract reads can be larger than the one that is kept
TIMEOUT = 90
LANGUAGES = ("swe", "eng")
MAX_PDF_PAGES = 3
MIN_PDF_TEXT = 40  # fewer characters than this: the PDF is a scan, read its pictures


class OcrError(Exception):
    """The message is written for the user."""


class Ocr:
    def __init__(self, tesseract: str = "tesseract", languages: tuple[str, ...] = LANGUAGES):
        self.tesseract = tesseract
        self.languages = languages

    # -- what this Pi can do -----------------------------------------------------------------

    def installed_languages(self) -> list[str]:
        if not shutil.which(self.tesseract):
            return []
        try:
            out = subprocess.run([self.tesseract, "--list-langs"], capture_output=True,
                                 text=True, timeout=15, check=False)  # fmt: skip
        except (OSError, subprocess.TimeoutExpired):
            return []
        return [ln.strip() for ln in out.stdout.splitlines()[1:] if ln.strip()]

    def can_read_photos(self) -> bool:
        return bool(self.installed_languages())

    def can_read_pdf(self) -> bool:
        return bool(shutil.which("pdftotext"))

    # -- the photo ----------------------------------------------------------------------------

    @staticmethod
    def tidy(data: bytes) -> bytes:
        """The photo as it is kept: upright, at most MAX_SIDE pixels, JPEG."""
        try:
            from PIL import Image, ImageOps, UnidentifiedImageError
        except ImportError as exc:  # Pillow missing: keep the file as it came
            raise OcrError("Pillow is not installed on the Pi (pip install pillow).") from exc
        try:
            img = Image.open(io.BytesIO(data))
            img = ImageOps.exif_transpose(img).convert("RGB")
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise OcrError("That file is not a picture I can open (try a JPEG or PNG).") from exc
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=85, optimize=True)
        return out.getvalue()

    @staticmethod
    def _otsu(histogram: list[int]) -> int:
        """The grey level that best splits a histogram into two groups (Otsu's method)."""
        total = sum(histogram)
        sum_all = sum(i * n for i, n in enumerate(histogram))
        weight_b = sum_b = 0
        best, threshold = 0.0, 0
        for level, count in enumerate(histogram):
            weight_b += count
            if weight_b == 0:
                continue
            weight_f = total - weight_b
            if weight_f == 0:
                break
            sum_b += level * count
            between = weight_b * weight_f * (sum_b / weight_b - (sum_all - sum_b) / weight_f) ** 2
            if between > best:
                best, threshold = between, level
        return threshold

    @classmethod
    def _paper(cls, img):
        """Where the receipt is in a photo of it on a table: the pale, colourless area (paper)
        against the coloured wood, skin and cloth around it. Returns (box, mask) with the box
        in the picture's own pixels and the mask small (white = paper); (None, None) if it
        fills the picture or cannot be told apart."""
        from PIL import Image, ImageChops, ImageFilter

        small = img.copy()
        small.thumbnail((320, 320))
        _, sat, val = small.convert("HSV").split()
        cut = cls._otsu(sat.histogram())
        paper = ImageChops.multiply(
            sat.point(lambda p: 255 if p <= cut else 0), val.point(lambda p: 255 if p >= 100 else 0)
        ).filter(ImageFilter.MedianFilter(5))
        w, h = paper.size
        cols = paper.resize((w, 1), Image.BOX).point(lambda p: 255 if p > 38 else 0).getbbox()
        rows = paper.resize((1, h), Image.BOX).point(lambda p: 255 if p > 38 else 0).getbbox()
        if not cols or not rows:
            return None, None
        sx, sy = img.width / w, img.height / h
        pad_x, pad_y = int(0.05 * img.width), int(0.01 * img.height)
        box = (
            max(0, int(cols[0] * sx) - pad_x), max(0, int(rows[1] * sy) - pad_y),
            min(img.width, int(cols[2] * sx) + pad_x), min(img.height, int(rows[3] * sy) + pad_y),
        )  # fmt: skip
        area = (box[2] - box[0]) * (box[3] - box[1]) / (img.width * img.height)
        if not 0.12 <= area < 0.97:
            return None, None
        # a little room around the paper, and the dark print inside it counted as paper too
        return box, paper.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(3))

    @classmethod
    def prepare(cls, data: bytes) -> bytes:
        """The picture as Tesseract reads it best: upright, cropped to the paper, what is not
        paper (wood grain, fingers) whitened, shadows and uneven light flattened, black text on
        white, text a readable size. From the original, not the shrunk copy that is kept."""
        from PIL import Image, ImageChops, ImageFilter, ImageOps

        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        box, mask = cls._paper(img)
        if box and mask:
            mask = mask.resize(img.size, Image.BILINEAR).point(lambda p: 255 if p > 100 else 0)
            img, mask = img.crop(box), mask.crop(box)
        gray = img.convert("L")
        w, h = gray.size
        # the paper's own brightness, area by area: text is thin, so the lightest nearby
        # pixel is the paper; dividing it out removes a shadow across the receipt
        small = gray.resize((max(1, w // 8), max(1, h // 8)))
        paper = small.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(4))
        paper = paper.resize((w, h), Image.BILINEAR)
        flat = ImageOps.invert(ImageChops.subtract(paper, gray, scale=0.55))
        if box and mask:
            flat = Image.composite(flat, Image.new("L", flat.size, 255), mask)
        scale = min(max(1500 / w, 1.0), 2.5)  # a narrow receipt needs its text enlarged
        if max(w, h) * scale > MAX_READ_SIDE:
            scale = MAX_READ_SIDE / max(w, h)
        if abs(scale - 1) > 0.05:
            flat = flat.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
        out = io.BytesIO()
        flat.save(out, "PNG")
        return out.getvalue()

    def read_photo(self, data: bytes) -> str:
        langs = [lang for lang in self.languages if lang in self.installed_languages()]
        if not langs:
            raise OcrError(
                "Reading photos is not set up on this Pi: install Tesseract with "
                "'sudo apt install tesseract-ocr tesseract-ocr-swe tesseract-ocr-eng'."
            )
        try:
            ready = self.prepare(data)
        except (OSError, ValueError) as exc:
            raise OcrError("That file is not a picture I can open (try a JPEG or PNG).") from exc
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "receipt.png"
            src.write_bytes(ready)
            try:
                done = subprocess.run(
                    [self.tesseract, str(src), "stdout", "-l", "+".join(langs), "--psm", "6",
                     "--dpi", "300", "-c", "preserve_interword_spaces=1"],
                    capture_output=True, text=True, timeout=TIMEOUT, check=False,
                )  # fmt: skip
            except subprocess.TimeoutExpired as exc:
                raise OcrError("Reading the photo took too long. Try a smaller picture.") from exc
            except OSError as exc:
                raise OcrError("Tesseract could not be started.") from exc
        if done.returncode != 0:
            log.warning("tesseract failed: %s", done.stderr[:200])
            raise OcrError("Tesseract could not read that picture.")
        return done.stdout

    # -- the PDF ------------------------------------------------------------------------------

    def read_pdf(self, data: bytes) -> tuple[str, bool]:
        """(text, was_ocr). The text layer if there is one, else the pages read as pictures."""
        if not self.can_read_pdf():
            raise OcrError("PDFs are not set up on this Pi: install poppler-utils.")
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "receipt.pdf"
            pdf.write_bytes(data)
            try:
                done = subprocess.run(
                    ["pdftotext", "-layout", "-l", str(MAX_PDF_PAGES), str(pdf), "-"],
                    capture_output=True, text=True, timeout=TIMEOUT, check=False,
                )  # fmt: skip
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise OcrError("That PDF could not be read.") from exc
            if done.returncode != 0:
                raise OcrError("That PDF could not be opened.")
            if len(done.stdout.strip()) >= MIN_PDF_TEXT:
                return done.stdout, False
            if not shutil.which("pdftoppm"):
                return done.stdout, False
            try:  # a scanned PDF: turn the pages into pictures and read those
                subprocess.run(
                    ["pdftoppm", "-r", "200", "-l", str(MAX_PDF_PAGES), "-png", str(pdf),
                     str(Path(tmp) / "page")],
                    capture_output=True, timeout=TIMEOUT, check=False,
                )  # fmt: skip
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise OcrError("That PDF could not be turned into pictures.") from exc
            pages = sorted(Path(tmp).glob("page*.png"))
            return "\n".join(self.read_photo(p.read_bytes()) for p in pages), True
