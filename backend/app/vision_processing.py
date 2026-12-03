from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from textwrap import wrap

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .database import DATA_DIR
from .vision_media import MODEL_LOCK, is_container_source

log = logging.getLogger(__name__)
PALETTE = ((123, 186, 121), (226, 161, 117), (111, 171, 195), (218, 194, 105), (182, 147, 205))


def _font(size):
    try:
        return ImageFont.truetype('DejaVuSans.ttf', size=size)
    except OSError:
        return ImageFont.load_default(size=size)


def pixel_bounds(bounds, width, height):
    return tuple(round(value * scale) for value, scale in zip(bounds, (width, height, width, height)))


def _label(draw, text, x, y, color, font, padding=5):
    left, top, right, bottom = draw.textbbox((x + padding, y + padding), text, font=font)
    draw.rectangle((x, y, right + padding, bottom + padding), fill=color)
    draw.text((left, y + padding), text, font=font, fill=(30, 34, 27))


def detection_overlay(image, detections):
    result = image.copy()
    width, height = image.size
    draw = ImageDraw.Draw(result)
    font = _font(max(13, min(25, width // 55)))
    for index, row in enumerate(detections):
        if not row.bbox:
            continue
        color = PALETTE[index % len(PALETTE)]
        x, y, right, bottom = pixel_bounds(row.bbox, width, height)
        draw.rectangle((x, y, right, bottom), outline=color, width=3)
        suffix = f' {row.confidence:.0%}' if row.confidence is not None else ' (manual)'
        name = row.label.capitalize() if is_container_source(row.source) else row.name
        _label(draw, name + suffix, x, max(0, y - font.size - 12), color, font)
    return result


def segmentation_overlay(image, masks):
    pixels = np.array(image)
    for index, mask in enumerate(masks):
        if mask is None:
            continue
        color = np.asarray(PALETTE[index % len(PALETTE)])
        pixels[mask] = (0.58 * pixels[mask] + 0.42 * color).astype(np.uint8)
        outline = cv2.morphologyEx(mask.astype('uint8'), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
        pixels[outline] = color
    return Image.fromarray(pixels)


def shelf_regions(image):
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
    height, width = gray.shape
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 40, 125)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=max(25, width // 12),
                            minLineLength=int(width * .32), maxLineGap=max(12, width // 14))
    candidates = []
    if lines is not None:
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            length = abs(x2 - x1)
            y = (y1 + y2) / (2 * height)
            if abs(y2 - y1) <= max(4, length * .047) and .15 < y < .89:
                candidates.append((length, y))
    dividers = []
    for _, y in sorted(candidates, reverse=True):
        if all(abs(y - previous) > .18 for previous in dividers):
            dividers.append(y)
        if len(dividers) == 3:
            break
    source = 'Horizontal shelf-edge candidates from OpenCV Canny and Hough lines.' if dividers else (
        'No strong shelf edges found. Equal image bands are used as estimated review regions.')
    bounds = [.025, *sorted(dividers or [.348, .662]), .975]
    labels = {2: ('Upper shelf', 'Lower shelf'), 3: ('Upper shelf', 'Middle shelf', 'Lower shelf'),
              4: ('Upper shelf', 'Middle shelf', 'Lower shelf', 'Bottom shelf')}
    shelves = [{'label': label, 'bounds': [.03, round(y1, 5), .97, round(y2, 5)]}
               for label, y1, y2 in zip(labels[len(bounds) - 1], bounds, bounds[1:])]
    return shelves, source


def shelf_for_box(box, shelves):
    if not box:
        return 'Middle shelf'
    center = (box[1] + box[3]) / 2
    return min(shelves, key=lambda s: abs(center - (s['bounds'][1] + s['bounds'][3]) / 2))['label']


def _clear_region(region, shelf_bounds):
    columns, rows = 18, 7
    grid = cv2.resize(region.astype('float32'), (columns, rows), interpolation=cv2.INTER_AREA) < .04
    best, area = None, 0
    for top in range(rows):
        clear_columns = np.ones(columns, dtype=bool)
        for bottom in range(top, rows):
            clear_columns &= grid[bottom]
            if bottom == top:
                continue
            start = 0
            for end, clear in enumerate([*clear_columns, False]):
                if clear:
                    continue
                cells = (end - start) * (bottom + 1 - top)
                if end - start >= 3 and cells > area:
                    best, area = (start, top, end, bottom + 1), cells
                start = end + 1
    if not best:
        return None
    left, top, right, bottom = shelf_bounds
    fractions = (best[0] / columns, best[1] / rows, best[2] / columns, best[3] / rows)
    return [round(left + (right - left) * fractions[0], 5), round(top + (bottom - top) * fractions[1], 5),
            round(left + (right - left) * fractions[2], 5), round(top + (bottom - top) * fractions[3], 5)]


def spatial_analysis(image, detections, masks):
    shelves, method = shelf_regions(image)
    width, height = image.size
    union = np.zeros((height, width), dtype=bool)
    sources = set()
    for row, mask in zip(detections, masks):
        if mask is not None:
            union |= mask
            sources.add('mask')
        elif row.bbox:
            left, top, right, bottom = pixel_bounds(row.bbox, width, height)
            union[top:bottom, left:right] = True
            sources.add('box')
    for shelf in shelves:
        left, top, right, bottom = pixel_bounds(shelf['bounds'], width, height)
        region = union[top:bottom, left:right]
        occupancy = round(float(region.mean()) * 100, 1) if sources and region.size else None
        shelf['occupancy'] = occupancy
        shelf['unused'] = round(100 - occupancy, 1) if occupancy is not None else None
        shelf['clear_bounds'] = _clear_region(region, shelf['bounds']) if occupancy is not None else None
        shelf['crowded'] = occupancy is not None and occupancy >= 55
        shelf['visible_count'] = sum(bool(item.bbox) and shelf_for_box(item.bbox, shelves) == shelf['label'] for item in detections)
    if not sources:
        suggestions = ['Add or segment visible products to estimate how much of each shelf region they cover.']
        method += ' Product occupancy is unavailable until a product region has been identified.'
    else:
        crowded = max(shelves, key=lambda row: row['occupancy'])
        open_shelf = min(shelves, key=lambda row: row['occupancy'])
        suggestions = [
            f"{open_shelf['label']} has the most visible free image area. Check depth and clearance before moving anything.",
            'Bring items with the earliest expiry dates to the front and keep their labels visible.',
        ]
        if crowded['occupancy'] - open_shelf['occupancy'] >= 10:
            suggestions.insert(0, f"Consider moving compatible items from {crowded['label'].lower()} to {open_shelf['label'].lower()}.")
        method += ' Occupancy is the union of visible mask pixels'
        if 'box' in sources:
            method += ' and estimated bounding-box pixels where a mask is missing'
        method += '. Green areas are image gaps with low observed coverage. Hidden items and physical volume cannot be measured from this 2D view.'
    return {'shelves': shelves, 'suggestions': suggestions, 'method': method}


def spatial_overlay(image, detections, masks, spatial):
    result = detection_overlay(segmentation_overlay(image, masks), detections)
    original = result.convert('RGBA')
    layer = Image.new('RGBA', image.size)
    draw = ImageDraw.Draw(layer)
    width, height = image.size
    font = _font(max(13, min(25, width // 53)))
    for shelf in spatial['shelves']:
        left, top, right, bottom = pixel_bounds(shelf['bounds'], width, height)
        color = (217, 161, 125) if shelf['crowded'] else (166, 165, 138)
        draw.rectangle((left, top, right, bottom), fill=(*color, 19), outline=(*color, 230), width=2)
        if shelf['clear_bounds']:
            gap = pixel_bounds(shelf['clear_bounds'], width, height)
            draw.rectangle(gap, fill=(152, 215, 146, 55), outline=(102, 161, 94, 235), width=2)
        occupancy = f" · {shelf['occupancy']:.0f}% visible coverage" if shelf['occupancy'] is not None else ''
        _label(draw, shelf['label'] + occupancy, left + 5, min(bottom - 5, top + 5), (*color, 245), font)
    return Image.alpha_composite(original, layer).convert('RGB')


NUMERIC_DATE = re.compile(r'(?<!\d)(?:\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}[-./]\d{1,2}[-./]\d{2,4})(?!\d)')
WORD_DATE = re.compile(r'(?i)\b(?:\d{1,2}[\s./-]+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)[\s./,-]+\d{2,4}|(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)[\s./-]+\d{1,2}[\s./,-]+\d{2,4})\b')
FIELD_TYPE = re.compile(r'(?i)\bbest\s*before\b|\bexpiry\b|\bexpiration\b|\bexpires?\b|\bexp\b|\buse\s*by\b|\bmfg\b|\bpacked\b|\bmanufactur\w*|\bprod(?:uction)?\b')


def _possible_dates(text):
    parts = re.split(r'[.\s/,-]+', text.strip())
    if len(parts) != 3:
        return []
    if all(part.isdigit() for part in parts):
        first, second, last = (int(part) for part in parts)
        if len(parts[0]) == 4:
            patterns = [(first, second, last)]
        else:
            year = last + (2000 if last <= 68 else 1900) if len(parts[-1]) == 2 else last
            patterns = [(year, second, first), (year, first, second)]
        valid = []
        for year, month, day in patterns:
            try:
                value = date(year, month, day)
                if 1990 <= year <= 2150 and value not in valid:
                    valid.append(value)
            except ValueError:
                continue
        return valid
    cleaned = ' '.join('Sep' if part.casefold() == 'sept' else part for part in parts)
    for fmt in ('%d %b %Y', '%d %B %Y', '%b %d %Y', '%B %d %Y', '%d %b %y', '%d %B %y', '%b %d %y', '%B %d %y'):
        try:
            return [datetime.strptime(cleaned, fmt).date()]
        except ValueError:
            continue
    return []


def date_candidates(text):
    candidates = []
    seen = set()
    previous_field = None
    for line in text.splitlines():
        field_type = None
        cursor = 0
        matches = sorted([*NUMERIC_DATE.finditer(line), *WORD_DATE.finditer(line)], key=lambda match: match.start())
        for match in matches:
            field = list(FIELD_TYPE.finditer(line[cursor:match.start()]))
            field_type = field[-1].group().casefold() if field else field_type or previous_field
            raw = match.group()
            cursor = match.end()
            if field_type and field_type.startswith(('mfg', 'packed', 'manufactur', 'prod')):
                continue
            kind = 'best_before' if field_type and 'best' in field_type else 'expiry' if field_type else 'unknown'
            values = _possible_dates(raw)
            for value in values:
                key = (value, kind)
                if key not in seen:
                    candidates.append({'date': value.isoformat(), 'raw': raw, 'kind': kind, 'ambiguous': len(values) > 1})
                    seen.add(key)
        next_field = list(FIELD_TYPE.finditer(line[cursor:]))
        previous_field = next_field[-1].group().casefold() if next_field else None
    return candidates


@lru_cache(maxsize=1)
def _easyocr():
    import easyocr
    return easyocr.Reader(['en'], gpu=False, model_storage_directory=str(DATA_DIR / 'models' / 'easyocr'),
                          download_enabled=os.getenv('EASYOCR_DOWNLOAD', '').casefold() in {'1', 'true'})


def run_ocr(image):
    if os.getenv('OCR_PROVIDER', '').casefold() == 'easyocr':
        try:
            with MODEL_LOCK:
                items = _easyocr().readtext(np.asarray(image), detail=0, paragraph=False)
            return '\n'.join(items), 'EasyOCR'
        except Exception:
            log.exception('Configured EasyOCR could not complete. Trying Tesseract.')
    command = shutil.which(os.getenv('TESSERACT_CMD', 'tesseract'))
    if command is None:
        return None, None
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
    if gray.shape[1] < 1000:
        scale = min(3, 1000 / gray.shape[1])
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    input_image = Image.fromarray(gray)
    with TemporaryDirectory() as temp:
        path = Path(temp) / 'label.png'
        input_image.save(path)
        result = subprocess.run([command, str(path), 'stdout', '-l', 'eng', '--psm', '11'],
                                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20, check=True)
    return result.stdout.strip(), 'Tesseract OCR'


def _wrap_text(draw, text, left, top, font, *, width=80, lines=5, color='#292F24', line_height=None):
    for index, line in enumerate(wrap(' '.join(text.split()), width=width)[:lines]):
        draw.text((left, top + index * (line_height or font.size + 7)), line, fill=color, font=font)


def _diagram_shelves(draw, left, top, width, height, shelves, *, layout=False):
    draw.rounded_rectangle((left, top, left + width, top + height), radius=22, fill='#FFFFFF', outline='#E5DED0', width=2)
    labels = [row['label'] for row in shelves] or ['Upper shelf', 'Middle shelf', 'Lower shelf']
    row_height = height / len(labels)
    font = _font(17)
    for index, label in enumerate(labels):
        start = int(top + index * row_height)
        end = int(top + (index + 1) * row_height)
        draw.text((left + 23, start + 17), label, fill='#414A36', font=font)
        if index > 0:
            draw.line((left + 8, start, left + width - 8, start), fill='#E5DED0', width=2)
        coverage = shelves[index].get('occupancy') if index < len(shelves) else None
        band = '#D9A17D' if index == 0 else '#A6A58A' if index == 1 else '#65869B'
        if layout:
            for j in range(max(2, 4 - index)):
                x = left + 25 + j * (width - 50) / 5
                draw.rounded_rectangle((x, start + 47, x + (width - 55) / 6, end - 16), radius=7, fill=band)
        elif coverage is not None:
            draw.rounded_rectangle((left + 24, start + 60, left + width - 24, start + 70), radius=5, fill='#F2EBDD')
            if coverage > 0:
                draw.rounded_rectangle((left + 24, start + 60, left + 24 + (width - 48) * coverage / 100, start + 70),
                                       radius=5, fill=band)
            draw.text((left + 24, start + 78), f'{coverage:.0f}% visible coverage', fill='#414A36', font=_font(15))
        else:
            draw.text((left + 24, start + 50), 'Coverage unavailable', fill='#817F72', font=_font(15))


def local_illustration(kind, prompt, spatial, recipe_name=None, ingredients=None):
    image = Image.new('RGB', (1100, 740), '#F8F6F0')
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((36, 34, 1064, 704), radius=24, fill='#F2EBDD', outline='#E5DED0', width=2)
    draw.text((70, 63), 'FRIDGEMIND  /  LOCAL CONCEPT', fill='#414A36', font=_font(19))
    is_shelf = kind in {'organization', 'before_after'}
    title = 'Fridge arrangement concept' if is_shelf else recipe_name or 'Recipe presentation concept'
    draw.text((70, 100), title[:55], fill='#292F24', font=_font(35))
    _wrap_text(draw, prompt, 70, 155, _font(17), width=100, lines=3)
    if is_shelf:
        shelves = spatial.get('shelves', [])
        draw.text((72, 240), 'Visible shelf information', fill='#414A36', font=_font(21))
        draw.text((570, 240), 'Suggested arrangement', fill='#414A36', font=_font(21))
        _diagram_shelves(draw, 70, 276, 458, 340, shelves)
        _diagram_shelves(draw, 570, 276, 458, 340, shelves, layout=True)
        draw.text((72, 644), 'Illustrative positions and packaging. Physical capacity is unknown.', fill='#817F72', font=_font(17))
    else:
        draw.ellipse((107, 237, 476, 606), fill='#FFFFFF', outline='#E5DED0', width=3)
        draw.ellipse((143, 273, 440, 570), fill='#F8F6F0', outline='#E5DED0', width=2)
        ingredient_colors = ['#527B52', '#D9A17D', '#A6A58A', '#D29A43', '#B85F4C']
        visible_ingredients = (ingredients or ['Main ingredient', 'Vegetables', 'Garnish'])[:5]
        for i, ingredient in enumerate(visible_ingredients):
            x = 207 + i % 2 * 93
            y = 317 + i // 2 * 69
            color = ingredient_colors[i % len(ingredient_colors)]
            draw.ellipse((x, y, x + 72, y + 52), fill=color)
            draw.rounded_rectangle((555, 287 + 48 * i, 579, 311 + 48 * i), radius=6, fill=color)
            draw.text((595, 287 + 48 * i), str(ingredient)[:38], fill='#292F24', font=_font(19))
        draw.text((72, 644), 'Illustrative plating diagram.', fill='#817F72', font=_font(17))
    return image
