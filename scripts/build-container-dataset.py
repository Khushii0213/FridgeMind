#!/usr/bin/env python3
"""Create a labeled YOLO dataset from separately drawn object sheets and empty fridge images."""

from argparse import ArgumentParser
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

CLASSES = (
    'steel dabba', 'steel bowl', 'covered pot', 'glass jar',
    'plastic container', 'milk pouch', 'egg tray', 'bottle',
)
COLUMNS = 4
ROWS = 2
# Relative object sizes preserve the approximate differences between bulky cookware and milk packets.
OBJECT_WIDTH = {
    'steel dabba': (.17, .32), 'steel bowl': (.19, .34), 'covered pot': (.23, .41),
    'glass jar': (.10, .19), 'plastic container': (.18, .34), 'milk pouch': (.15, .24),
    'egg tray': (.21, .38), 'bottle': (.095, .16),
}


@dataclass(frozen=True)
class Background:
    image: Image.Image
    shelves: tuple[float, ...]


def image_rgb(path: Path):
    with Image.open(path) as original:
        return ImageOps.exif_transpose(original).convert('RGB')


def largest_foreground(mask):
    count, labels, components, _ = cv2.connectedComponentsWithStats(mask.astype('uint8'), connectivity=8)
    if count <= 1:
        return np.zeros_like(mask, dtype=bool)
    main = 1 + int(np.argmax(components[1:, cv2.CC_STAT_AREA]))
    return labels == main


def cut_out(tile: Image.Image, name: str, path: Path):
    rgba = np.array(tile.convert('RGBA'))
    rgb = rgba[..., :3]
    alpha = rgba[..., 3]
    if np.any(alpha == 0):
        mask = alpha > 10
    else:
        hue, saturation, value = cv2.split(cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV))
        green = (hue >= 31) & (hue <= 99) & (saturation >= 108) & (value >= 70)
        magenta = (hue >= 128) & (hue <= 175) & (saturation >= 105) & (value >= 65)
        border = np.zeros_like(green)
        pixels = max(1, min(tile.size) // 18)
        border[:pixels] = border[-pixels:] = True
        border[:, :pixels] = border[:, -pixels:] = True
        backdrop_range = max((green, magenta), key=lambda candidate: candidate[border].mean())
        if backdrop_range[border].mean() < .40:
            raise ValueError(f'{path.name}: {name} tile needs a vivid green or magenta backdrop.')
        backdrop_hue = float(np.median(hue[border & backdrop_range]))
        key = backdrop_range & (np.abs(hue.astype(float) - backdrop_hue) <= 14)
        mask = largest_foreground(~key)
        if not .018 < mask.mean() < .78:
            raise ValueError(f'{path.name}: {name} tile fill looks invalid ({mask.mean():.1%}).')
        # Anti-alias the cutout while keeping only the selected object pixels at its border.
        alpha = np.where(mask, 255, 0).astype('uint8')
        soft = cv2.GaussianBlur(alpha, (3, 3), .6)
        alpha = np.where(mask, soft, 0).astype('uint8')
    rgba[..., 3] = alpha
    object_image = Image.fromarray(rgba)
    bounds = object_image.getchannel('A').getbbox()
    if not bounds:
        raise ValueError(f'{path.name}: {name} tile has no visible foreground.')
    return object_image.crop(bounds)


def sheet_objects(paths):
    grouped = [[] for _ in CLASSES]
    for path in paths:
        with Image.open(path) as original:
            sheet = ImageOps.exif_transpose(original).convert('RGBA')
        if sheet.width < 320 or sheet.height < 160:
            raise ValueError(f'{path.name}: object sheet is too small.')
        for index, name in enumerate(CLASSES):
            column, row = index % COLUMNS, index // COLUMNS
            inset_x = max(2, round(sheet.width / COLUMNS * .02))
            inset_y = max(2, round(sheet.height / ROWS * .02))
            bounds = (
                round(column * sheet.width / COLUMNS) + inset_x,
                round(row * sheet.height / ROWS) + inset_y,
                round((column + 1) * sheet.width / COLUMNS) - inset_x,
                round((row + 1) * sheet.height / ROWS) - inset_y,
            )
            grouped[index].append(cut_out(sheet.crop(bounds), name, path))
    return grouped


def background_image(path: Path, size: int):
    image = ImageOps.fit(image_rgb(path), (size, size), method=Image.Resampling.LANCZOS)
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(gray, 45, 130)
    lines = cv2.HoughLinesP(edges, 1, math.pi / 180, size // 8, minLineLength=size * .34, maxLineGap=size * .045)
    groups = []
    if lines is not None:
        candidates = []
        for line in lines.reshape(-1, 4):
            x1, y1, x2, y2 = line
            level = (y1 + y2) / (2 * size)
            if abs(y2 - y1) < size * .018 and .28 < level < .89:
                candidates.append((level, abs(x2 - x1)))
        for level, _ in sorted(candidates, key=lambda value: -value[1]):
            if all(abs(level - other) > .13 for other in groups):
                groups.append(level)
    return Background(image, tuple(sorted(groups)) if len(groups) > 1 else (.43, .64, .84))


def adjust_colors(image: Image.Image, rng: random.Random, *, cutout=False):
    alpha = image.getchannel('A') if cutout else None
    source = image.convert('RGB')
    source = ImageEnhance.Brightness(source).enhance(rng.uniform(.78, 1.17) if cutout else rng.uniform(.83, 1.10))
    source = ImageEnhance.Color(source).enhance(rng.uniform(.74, 1.18))
    source = ImageEnhance.Contrast(source).enhance(rng.uniform(.88, 1.13))
    channels = source.split()
    balance = rng.choice(((1, 1, 1), (1.03, 1, .94), (.95, 1, 1.05)))
    if balance != (1, 1, 1):
        adjusted = [channel.point(lambda value, factor=factor: min(255, round(value * factor)))
                    for channel, factor in zip(channels, balance)]
        source = Image.merge('RGB', adjusted)
    if alpha is not None:
        source.putalpha(alpha)
    return source


def transformed(source: Image.Image, width: int, rng: random.Random):
    if rng.random() < .42:
        source = ImageOps.mirror(source)
    source = adjust_colors(source, rng, cutout=True)
    height = max(16, round(source.height * width / source.width * rng.uniform(.92, 1.08)))
    source = source.resize((width, height), Image.Resampling.LANCZOS)
    source = source.rotate(rng.uniform(-9, 9), resample=Image.Resampling.BICUBIC, expand=True)
    bounds = source.getchannel('A').getbbox()
    return source.crop(bounds) if bounds else source


def overlap_ratio(first, second):
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    intersection = max(0, right - left) * max(0, bottom - top)
    smaller = min((box[2] - box[0]) * (box[3] - box[1]) for box in (first, second))
    return intersection / max(smaller, 1)


def paint_shadow(image: Image.Image, bounds, rng: random.Random):
    left, _, right, bottom = bounds
    width = right - left
    length = max(2, int(width * rng.uniform(.09, .15)))
    shadow_pixels = np.zeros((length + 8, width + 8), dtype='uint8')
    cv2.ellipse(shadow_pixels,
                ((width + 8) // 2, (length + 8) // 2), (max(1, width // 2 - 3), max(1, length // 2)),
                0, 0, 360, rng.randint(35, 79), -1)
    mask = Image.fromarray(shadow_pixels).filter(ImageFilter.GaussianBlur(max(1, width / 35)))
    image.paste((22, 24, 29), (left - 4, bottom - length + 2), mask)


def placement(object_image: Image.Image, shelves, size, previous, rng):
    margin = round(size * .08)
    width, height = object_image.size
    if width >= size - margin * 2:
        return None
    for _ in range(16):
        left = rng.randint(margin, size - margin - width)
        if rng.random() < .84:
            bottom = round((rng.choice(shelves) + rng.uniform(-.026, .041)) * size)
        else:
            bottom = rng.randint(round(size * .34), round(size * .89))
        top = bottom - height
        if top >= margin and all(overlap_ratio((left, top, left + width, bottom), box) < .14 for box in previous):
            return left, top, left + width, bottom
    return None


def compose(background, objects, selected, size, rng):
    image = adjust_colors(background.image, rng)
    rows = []
    boxes = []
    for label in selected:
        name = CLASSES[label]
        low, high = OBJECT_WIDTH[name]
        object_image = transformed(rng.choice(objects[label]), round(size * rng.uniform(low, high)), rng)
        if object_image.height > size * .38:
            object_image.thumbnail((size, round(size * .38)), Image.Resampling.LANCZOS)
        bounds = placement(object_image, background.shelves, size, boxes, rng)
        if not bounds:
            continue
        boxes.append(bounds)
        paint_shadow(image, bounds, rng)
        image.paste(object_image, bounds[:2], object_image)
        x1, y1, x2, y2 = bounds
        rows.append((label, (x1 + x2) / (2 * size), (y1 + y2) / (2 * size), (x2 - x1) / size, (y2 - y1) / size))
    if rng.random() < .18:
        image = image.filter(ImageFilter.GaussianBlur(rng.uniform(.15, .85)))
    if rng.random() < .5:
        image = ImageOps.mirror(image)
        rows = [(label, 1 - x, y, width, height) for label, x, y, width, height in rows]
    return image, rows


def make_split(output, split, backgrounds, objects, count, size, seed):
    rng = random.Random(seed)
    images = output / 'images' / split
    labels = output / 'labels' / split
    images.mkdir(parents=True)
    labels.mkdir(parents=True)
    counts = [0] * len(CLASSES)
    for index in range(count):
        anchor = index % len(CLASSES)
        selected = [anchor, *rng.sample([label for label in range(len(CLASSES)) if label != anchor], rng.randint(0, 3))]
        background = rng.choice(backgrounds)
        if index % 19 == 0 and count >= 50:
            selected = []  # Empty shelves are deliberate negative examples.
        image, rows = compose(background, objects, selected, size, rng)
        key = f'{split}-{index:05d}'
        image.save(images / f'{key}.jpg', quality=rng.randint(78, 94))
        for row in rows:
            counts[row[0]] += 1
        (labels / f'{key}.txt').write_text(''.join(
            f'{label} {x:.6f} {y:.6f} {width:.6f} {height:.6f}\n' for label, x, y, width, height in rows
        ))
    return dict(zip(CLASSES, counts))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--train-sheet', type=Path, action='append', required=True)
    parser.add_argument('--val-sheet', type=Path, action='append', required=True)
    parser.add_argument('--background', type=Path, action='append', required=True)
    parser.add_argument('--val-background', type=Path, action='append')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--train-count', type=int, default=320)
    parser.add_argument('--val-count', type=int, default=80)
    parser.add_argument('--size', type=int, default=480)
    parser.add_argument('--seed', type=int, default=510)
    args = parser.parse_args()
    if args.train_count < len(CLASSES) * 2 or args.val_count < len(CLASSES) * 2 or args.size < 160:
        parser.error('Use at least 16 images for each split and a size of 160 pixels or larger.')
    if {path.resolve() for path in args.train_sheet} & {path.resolve() for path in args.val_sheet}:
        parser.error('Use separate object sheets for training and held-out validation.')
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f'{output} already contains files. Choose a fresh output directory.')

    train_objects = sheet_objects(args.train_sheet)
    val_objects = sheet_objects(args.val_sheet)
    backgrounds = [background_image(path, args.size) for path in args.background]
    val_backgrounds = [background_image(path, args.size) for path in args.val_background] if args.val_background else backgrounds

    summary = {
        'train': make_split(output, 'train', backgrounds, train_objects, args.train_count, args.size, args.seed),
        'val': make_split(output, 'val', val_backgrounds, val_objects, args.val_count, args.size, args.seed + 1),
    }
    (output / 'data.yaml').write_text(
        'path: ' + json.dumps(str(output)) + '\ntrain: images/train\nval: images/val\n'
        + 'names:\n'
        + ''.join(f'  {index}: {json.dumps(name)}\n' for index, name in enumerate(CLASSES))
    )
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({'dataset': str(output / 'data.yaml'), 'instances': summary}, indent=2))


if __name__ == '__main__':
    main()
