from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from io import BytesIO
import importlib.util
import logging
import os
from pathlib import Path
import shutil
from threading import Lock
import warnings

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .database import DATA_DIR, ROOT

log = logging.getLogger(__name__)
MEDIA = (ROOT / Path(os.getenv('FRIDGE_MEDIA_DIR', DATA_DIR / 'media')).expanduser()).resolve()
MAX_UPLOAD = 14 * 1024 * 1024
MAX_EDGE = 1920
MODEL_LOCK = Lock()
FOOD_CATEGORIES = {
    'apple': 'Fruits', 'banana': 'Fruits', 'orange': 'Fruits', 'tomato': 'Vegetables', 'carrot': 'Vegetables',
    'cucumber': 'Vegetables', 'broccoli': 'Vegetables', 'spinach': 'Vegetables', 'bread': 'Bakery', 'sandwich': 'Bakery',
    'cheese': 'Dairy', 'milk': 'Dairy', 'egg': 'Eggs', 'eggs': 'Eggs', 'yogurt': 'Dairy', 'pizza': 'Packaged food',
    'cake': 'Bakery', 'donut': 'Bakery', 'hot dog': 'Packaged food', 'juice': 'Beverages',
    'bottle': 'Other', 'bowl': 'Other', 'cup': 'Other',
}
COCO_FOOD = {'apple', 'banana', 'orange', 'carrot', 'broccoli', 'sandwich', 'pizza', 'cake', 'donut', 'hot dog'}
COCO_KITCHEN_OBJECTS = {'bottle', 'bowl', 'cup', 'wine glass', 'fork', 'knife', 'spoon'}
TRAINED_KITCHEN_OBJECTS = {
    'steel dabba', 'steel bowl', 'covered pot', 'glass jar', 'plastic container', 'milk pouch', 'egg tray', 'bottle',
}
WEIGHT_FILENAMES = {
    'YOLO_DETECT_WEIGHTS': 'yolo11n.pt',
    'YOLO_SEG_WEIGHTS': 'yolo11n-seg.pt',
    'FRIDGE_CONTAINER_WEIGHTS': 'fridgemind-containers.pt',
}


def is_container_source(source):
    return source.startswith('yolo-container')


class InvalidPhoto(ValueError):
    pass


@dataclass
class Observation:
    label: str
    confidence: float | None
    bbox: list[float]
    source: str
    mask: np.ndarray | None = field(default=None, repr=False)
    mask_provider: str = ''

    @property
    def name(self):
        return self.label.capitalize()

    @property
    def category(self):
        return FOOD_CATEGORIES.get(self.label.casefold(), 'Other')

    @property
    def is_container(self):
        return is_container_source(self.source)


def decode_photo(raw, max_edge=MAX_EDGE):
    if not raw:
        raise InvalidPhoto('The uploaded file is empty.')
    if len(raw) > MAX_UPLOAD:
        raise InvalidPhoto('Images must be 14 MB or smaller.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as source:
                if source.format not in {'JPEG', 'PNG', 'WEBP'}:
                    raise InvalidPhoto('Choose a JPEG, PNG, or WebP image.')
                if source.width * source.height > 32_000_000:
                    raise InvalidPhoto('Images must be smaller than 32 megapixels.')
                if source.width < 24 or source.height < 24:
                    raise InvalidPhoto('Use an image at least 24 × 24 pixels.')
                image = ImageOps.exif_transpose(source).convert('RGB')
                image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise InvalidPhoto('The file could not be decoded as a supported image.') from exc
    return image


def save_image(path, image, format='JPEG'):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    try:
        image.save(temp, format=format, quality=92, optimize=True)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _weight(name):
    value = os.getenv(name, '').strip()
    if value:
        configured = Path(value).expanduser()
        path = (ROOT / configured).resolve()
        return path if path.is_file() else None
    filename = WEIGHT_FILENAMES.get(name)
    if filename:
        for directory in (DATA_DIR / 'models', ROOT / 'models'):
            path = directory / filename
            if path.is_file():
                return path
    return None


def _has_ultralytics():
    return importlib.util.find_spec('ultralytics') is not None


def _vision_weights():
    names = ('YOLO_DETECT_WEIGHTS', 'YOLO_SEG_WEIGHTS', 'SAM_WEIGHTS', 'FRIDGE_CONTAINER_WEIGHTS')
    return tuple(_weight(name) for name in names) if _has_ultralytics() else (None,) * len(names)


def model_status():
    detection, segmentation, sam, containers = _vision_weights()
    classes = os.getenv('YOLO_FOOD_CLASSES', '').strip()
    easy = os.getenv('OCR_PROVIDER', '').casefold() == 'easyocr' and importlib.util.find_spec('easyocr') is not None
    tess = bool(shutil.which(os.getenv('TESSERACT_CMD', 'tesseract')))
    api = bool(os.getenv('IMAGE_GENERATION_API_KEY') or os.getenv('OPENAI_API_KEY'))
    return {
        'detection': {'available': bool(detection or segmentation), 'provider': 'Ultralytics YOLO',
                      'detail': ('Configured classes: ' + classes if classes else
                                 'Default COCO weights include visible foods such as apples, bananas, oranges, carrots, and broccoli. Custom weights may support other classes.')
                      if detection or segmentation else 'Install Ultralytics and local YOLO weights to enable detection. Saved photographs can still be reviewed and entered manually.'},
        'container_detection': {
            'available': bool(containers or detection or segmentation),
            'provider': 'FridgeMind cookware YOLO' if containers else 'Ultralytics YOLO',
            'detail': ('The local cookware checkpoint recognizes steel dabbas, steel bowls, covered pots, glass jars, '
                       'plastic containers, milk pouches, egg trays, and bottles. Name the contents yourself if you want to track them.')
            if containers else ('The general model can find bottles, bowls, cups, and some cutlery. '
                                 'The FridgeMind cookware checkpoint adds more specific container types.')
            if detection or segmentation else 'Install a supported local checkpoint to enable container detection.',
        },
        'segmentation': {'available': True, 'provider': 'SAM + OpenCV' if sam else 'YOLO Segmentation + OpenCV' if segmentation else 'OpenCV GrabCut',
                         'detail': 'Pretrained instance masks are enabled when a model finds a compatible object. The box-prompted OpenCV fallback can mix similarly colored foreground and background.'
                         if sam or segmentation else 'The box-prompted GrabCut fallback can segment a selected object. Automatic product recognition requires YOLO.'},
        'ocr': {'available': easy or tess, 'provider': 'EasyOCR' if easy else 'Tesseract OCR',
                'detail': 'Review each extracted date against the label before saving it.' if easy or tess
                else 'Install Tesseract or configure EasyOCR. Printed dates can also be transcribed manually.'},
        'image_generation': {'available': True, 'provider': 'Configured image API + local diagram' if api else 'Local illustration',
                             'detail': 'Generated images are illustrative. The local diagram is available when the API cannot be reached.' if api
                             else 'A local diagram can illustrate the requested concept. Configure an API key for pretrained image generation.'},
    }


@lru_cache(maxsize=5)
def _model(path, architecture):
    os.environ.setdefault('YOLO_CONFIG_DIR', str(DATA_DIR / 'models' / 'config'))
    if architecture == 'SAM':
        from ultralytics import SAM
        return SAM(str(path))
    from ultralytics import YOLO
    return YOLO(str(path))


def _allowed(names):
    explicit = os.getenv('YOLO_FOOD_CLASSES', '').strip()
    if explicit:
        return {item.strip().casefold() for item in explicit.split(',')}
    labels = {str(value).casefold() for value in (names.values() if isinstance(names, dict) else names)}
    return COCO_FOOD if {'person', 'truck', 'toothbrush', 'apple'}.issubset(labels) else labels


def _normalized_box(raw, width, height):
    x1, y1, x2, y2 = [float(value) for value in raw]
    return [round(max(0, min(1, value)), 6) for value in (x1 / width, y1 / height, x2 / width, y2 / height)]


def _binary_mask(mask, width, height):
    if mask is None:
        return None
    if mask.shape != (height, width):
        mask = cv2.resize(mask.astype('uint8'), (width, height), interpolation=cv2.INTER_NEAREST)
    mask = mask.astype('uint8') > 0
    return mask if mask.any() else None


def _yolo_rows(image, path, segment=False, *, container_model=False):
    width, height = image.size
    bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    confidence = os.getenv('FRIDGE_CONTAINER_CONFIDENCE', '0.32') if container_model else os.getenv('YOLO_CONFIDENCE', '0.28')
    kwargs = {'conf': float(confidence), 'verbose': False, 'max_det': 45,
              'device': os.getenv('YOLO_DEVICE', 'cpu')}
    if segment:
        kwargs['retina_masks'] = True
    if container_model:
        kwargs['agnostic_nms'] = True
    with MODEL_LOCK:
        result = _model(path, 'YOLO').predict(bgr, **kwargs)[0]
    if result.boxes is None:
        return []
    names = result.names
    allowed = TRAINED_KITCHEN_OBJECTS if container_model else _allowed(names) | COCO_KITCHEN_OBJECTS
    masks = result.masks.data.cpu().numpy() if segment and result.masks is not None else []
    boxes = result.boxes
    rows = []
    for index, coords in enumerate(boxes.xyxy.cpu().numpy()):
        label = str(names[int(boxes.cls[index].item())]).strip().casefold()
        if label not in allowed:
            continue
        mask = _binary_mask(masks[index], width, height) if index < len(masks) else None
        source = 'yolo-seg' if segment else 'yolo'
        if container_model:
            source = 'yolo-container'
        elif label in TRAINED_KITCHEN_OBJECTS or label in COCO_KITCHEN_OBJECTS:
            source = 'yolo-container-coco-seg' if segment else 'yolo-container-coco'
        rows.append(Observation(label, round(float(boxes.conf[index].item()), 4), _normalized_box(coords, width, height),
                                source, mask, 'YOLO Segmentation' if mask is not None else ''))
    return rows


def _iou(first, second):
    x1, y1 = max(first[0], second[0]), max(first[1], second[1])
    x2, y2 = min(first[2], second[2]), min(first[3], second[3])
    overlap = max(0, x2 - x1) * max(0, y2 - y1)
    first_area = (first[2] - first[0]) * (first[3] - first[1])
    second_area = (second[2] - second[0]) * (second[3] - second[1])
    return overlap / max(first_area + second_area - overlap, 0.00001)


def same_position(first, second):
    return bool(first and second and _iou(first, second) >= 0.22)


def _is_complete_box(box):
    left, top, right, bottom = box
    return min(left, top, 1 - right, 1 - bottom) > 0.012


def _trained_container_rows(image, path):
    width, height = image.size
    # A cropped package can resemble a pouch. Keep proposals whose silhouette is visible.
    candidates = [row for row in _yolo_rows(image, path, container_model=True)
                  if _is_complete_box(row.bbox)]
    if width >= 480 and height >= 360:
        tall = height >= 1.25 * width
        tile_width = round(width * 0.58)
        tile_height = round(height * (0.36 if tall else 0.58))
        y_steps = 4 if tall else 2
        for x in (0, width - tile_width):
            for step in range(y_steps):
                y = round((height - tile_height) * step / (y_steps - 1))
                tile = image.crop((x, y, x + tile_width, y + tile_height))
                for row in _yolo_rows(tile, path, container_model=True):
                    if (row.confidence or 0) < 0.5 or not _is_complete_box(row.bbox):
                        continue
                    left, top, right, bottom = row.bbox
                    row.bbox = [(x + left * tile_width) / width, (y + top * tile_height) / height,
                                (x + right * tile_width) / width, (y + bottom * tile_height) / height]
                    candidates.append(row)

    results = []
    for row in sorted(candidates, key=lambda candidate: candidate.confidence or 0, reverse=True):
        if not any(_iou(row.bbox, existing.bbox) >= 0.48 for existing in results):
            if row.label == 'milk pouch':
                row.label = 'packaged item'
            results.append(row)
        if len(results) >= 45:
            break
    return results


def _combine_segmented_observations(observations, segmented):
    for row in segmented:
        matches = (previous for previous in observations
                   if row.label == previous.label and row.is_container == previous.is_container)
        best = max(matches, key=lambda previous: _iou(row.bbox, previous.bbox), default=None)
        if best and _iou(row.bbox, best.bbox) > 0.45:
            if row.mask is not None:
                best.mask, best.mask_provider = row.mask, row.mask_provider
        else:
            observations.append(row)


def _combine_trained_containers(observations, trained):
    for row in trained:
        coarse_matches = [previous for previous in observations
                          if previous.is_container and previous.source != 'yolo-container'
                          and _iou(row.bbox, previous.bbox) >= 0.60]
        matching_masks = (previous for previous in coarse_matches if previous.mask is not None)
        best_mask = max(matching_masks, key=lambda previous: _iou(row.bbox, previous.bbox), default=None)
        if row.mask is None and best_mask and _iou(row.bbox, best_mask.bbox) >= 0.75:
            row.mask, row.mask_provider = best_mask.mask, best_mask.mask_provider
        replaced = {id(previous) for previous in coarse_matches}
        observations[:] = [previous for previous in observations if id(previous) not in replaced]
        observations.append(row)


def _sam_masks(image, path, rows):
    width, height = image.size
    bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    boxes = [[box[0] * width, box[1] * height, box[2] * width, box[3] * height] for box in (row.bbox for row in rows)]
    with MODEL_LOCK:
        result = _model(path, 'SAM').predict(bgr, bboxes=boxes, verbose=False, device=os.getenv('YOLO_DEVICE', 'cpu'))[0]
    if result.masks is None:
        return
    for row, mask in zip(rows, result.masks.data.cpu().numpy()):
        data = _binary_mask(mask, width, height)
        if data is not None:
            row.mask, row.mask_provider = data, 'SAM'


def grabcut_mask(image, bounds):
    width, height = image.size
    left, top, right, bottom = [round(value * scale) for value, scale in zip(bounds, (width, height, width, height))]
    left, top = max(1, left), max(1, top)
    right, bottom = min(width - 1, right), min(height - 1, bottom)
    if min(right - left, bottom - top) < 6:
        return None
    mask = np.zeros((height, width), dtype=np.uint8)
    source = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    try:
        cv2.grabCut(source, mask, (left, top, right - left, bottom - top),
                    np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64), 2, cv2.GC_INIT_WITH_RECT)
    except cv2.error:
        log.warning('GrabCut could not segment a region.')
        return None
    object_mask = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD))
    return object_mask if object_mask.any() else None


def analyze_photo(image):
    detection_path, segment_path, sam_path, container_path = _vision_weights()
    observations = []
    detection_ok = False
    trained_containers_ok = False
    segment_error = False
    if detection_path:
        try:
            observations = _yolo_rows(image, detection_path)
            detection_ok = True
        except Exception:
            log.exception('Configured YOLO detector did not complete.')
    if segment_path:
        try:
            segmented = _yolo_rows(image, segment_path, segment=True)
            detection_ok = True
            _combine_segmented_observations(observations, segmented)
        except Exception:
            log.exception('Configured YOLO segmentation model did not complete.')
            segment_error = True
    if container_path:
        try:
            _combine_trained_containers(observations, _trained_container_rows(image, container_path))
            trained_containers_ok = True
        except Exception:
            log.exception('Configured FridgeMind cookware detector did not complete.')
    if sam_path and observations:
        try:
            _sam_masks(image, sam_path, observations)
        except Exception:
            log.exception('Configured SAM model did not complete.')
            segment_error = True
    rows_needing_masks = [row for row in observations if row.mask is None]
    rows_needing_masks.sort(key=lambda row: row.confidence or 0, reverse=True)
    for row in rows_needing_masks[:30]:
        row.mask = grabcut_mask(image, row.bbox)
        if row.mask is not None:
            row.mask_provider = 'OpenCV GrabCut'
    masks = sorted({row.mask_provider for row in observations if row.mask is not None})
    container_count = sum(row.is_container for row in observations)
    food_count = len(observations) - container_count
    if detection_ok:
        detection = ('Food recognition completed with Ultralytics YOLO.' if food_count else
                     'YOLO ran successfully. No supported food classes were detected in this photo.')
    elif detection_path or segment_path:
        detection = 'YOLO inference failed. The original is saved, and products can be entered manually.'
    else:
        detection = 'YOLO weights are unavailable. The original is saved, and products can be entered manually.'
    if masks:
        segmentation = 'Masks created using ' + ', '.join(masks) + '.'
    elif segment_error:
        segmentation = 'The configured model failed to produce masks. You can try the box-based selection tool.'
    else:
        segmentation = 'No product masks are available. Select an object region to try OpenCV GrabCut.'
    if trained_containers_ok or detection_ok:
        suggestion = 'suggestion' if container_count == 1 else 'suggestions'
        container_detection = (f'Found {container_count} container or utensil {suggestion}. Review them before adding any contents.'
                               if container_count else 'No supported containers or utensils were found in this photo.')
        if container_path and not trained_containers_ok:
            container_detection += ' The trained cookware model did not finish, so these suggestions use the general detector.'
    else:
        container_detection = 'Container detection is unavailable for this scan.'
    return observations, {'detection': detection, 'segmentation': segmentation, 'container_detection': container_detection,
                          'detection_available': detection_ok or trained_containers_ok, 'food_detection_available': detection_ok,
                          'container_detection_available': detection_ok or trained_containers_ok,
                          'trained_container_detection_used': trained_containers_ok, 'segmentation_available': bool(masks),
                          'model_detection_count': len(observations), 'food_detection_count': food_count,
                          'container_detection_count': container_count}
