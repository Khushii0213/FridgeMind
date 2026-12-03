from __future__ import annotations

import base64
import binascii
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
from typing import Literal
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .core import get_user, require_household
from .database import ROOT, get_db
from .kitchen import ProductCreate, create_inventory, inventory_data, name_key, products, record_transaction
from .models import Household, Recipe, RecipeIngredient, Refrigerator, User
from .vision_media import MAX_UPLOAD, MEDIA, InvalidPhoto, Observation, analyze_photo, decode_photo, grabcut_mask, is_container_source, model_status, same_position, save_image
from .vision_models import DetectionResult, FridgeScan, GeneratedImage, SegmentationResult
from .vision_processing import date_candidates, detection_overlay, local_illustration, run_ocr, segmentation_overlay, shelf_for_box, shelf_regions, spatial_analysis, spatial_overlay

log = logging.getLogger(__name__)
vision_router = APIRouter(prefix='/api', tags=['Fridge vision'])
ASSETS = {'original': 'original.jpg', 'detection': 'detection.jpg', 'segmentation': 'segmentation.jpg', 'space': 'space.jpg'}
FILE_HEADERS = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'}
Box = tuple[float, float, float, float]


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')


class ConfirmItem(Input):
    name: str = Field(min_length=1, max_length=120)
    quantity: float = Field(default=1, ge=0, le=1_000_000, allow_inf_nan=False)
    category: str = Field(default='Other', min_length=1, max_length=40)
    unit: str = Field(default='pcs', min_length=1, max_length=24)
    location: str = Field(default='Middle shelf', min_length=1, max_length=80)
    confidence: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    detection_id: int | None = Field(default=None, gt=0)
    inventory_id: int | None = Field(default=None, gt=0)
    bbox: Box | None = None
    replace_quantity: bool = False
    create_new: bool = False

    @model_validator(mode='after')
    def validate_fields(self):
        if self.bbox:
            _validate_box(self.bbox)
        if self.create_new and self.inventory_id:
            raise ValueError('Choose an existing product or create a new one.')
        return self


class ConfirmScan(Input):
    items: list[ConfirmItem] = Field(max_length=200)
    dismissed_container_ids: list[int] = Field(default_factory=list, max_length=200)

    @model_validator(mode='after')
    def distinct_detections(self):
        ids = [item.detection_id for item in self.items if item.detection_id is not None]
        if len(ids) != len(set(ids)):
            raise ValueError('Each detected product can be confirmed once.')
        dismissed = set(self.dismissed_container_ids)
        if dismissed & set(ids):
            raise ValueError('Remove the contents entry before hiding its container.')
        return self


class SegmentBox(Input):
    name: str = Field(default='Selected object', min_length=1, max_length=120)
    bbox: Box
    detection_id: int | None = Field(default=None, gt=0)

    @model_validator(mode='after')
    def validate_region(self):
        _validate_box(self.bbox)
        return self


class ImageInput(Input):
    prompt: str = Field(min_length=4, max_length=1500)
    kind: Literal['organization', 'before_after', 'recipe', 'recipe_presentation']
    scan_id: int | None = Field(default=None, gt=0)
    recipe_id: int | None = Field(default=None, gt=0)


def _validate_box(box):
    left, top, right, bottom = box
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1 and right - left >= .008 and bottom - top >= .008):
        raise ValueError('Select a region contained within the photograph.')


def _asset_path(scan, name):
    return MEDIA / 'scans' / scan.storage_key / ASSETS[name]


def _generated_path(key):
    return MEDIA / 'generated' / f'{key}.jpg'


def _scan_photo(scan):
    path = _asset_path(scan, 'original')
    if not path.is_file():
        raise HTTPException(404, 'The original scan image is missing from local storage.')
    with Image.open(path) as source:
        return source.convert('RGB')


def _owned_scan(db, user, scan_id, *, lock=False):
    query = select(FridgeScan).where(FridgeScan.id == scan_id, FridgeScan.household_id == require_household(user))
    if lock:
        query = query.with_for_update()
    scan = db.scalar(query)
    if not scan:
        raise HTTPException(404, 'Scan not found.')
    return scan


def _detection_list(db, scan_id, *, include_dismissed=False):
    query = select(DetectionResult).where(DetectionResult.scan_id == scan_id).order_by(DetectionResult.id)
    if not include_dismissed:
        query = query.where(DetectionResult.dismissed.is_(False))
    return list(db.scalars(query))


def _segments(db, detections):
    if not detections:
        return {}
    return {
        segment.detection_id: segment for segment in db.scalars(select(SegmentationResult).where(
            SegmentationResult.detection_id.in_([row.id for row in detections]),
        ))
    }


def _scan_data(db, scan):
    rows = _detection_list(db, scan.id)
    segments = _segments(db, rows)
    urls = {name: f'/api/scans/{scan.id}/asset/{name}' if _asset_path(scan, name).is_file() else None for name in ASSETS}
    if not any(row.bbox for row in rows):
        urls['detection'] = None
    if not segments:
        urls['segmentation'] = None
    return {
        'id': scan.id, 'status': scan.status, 'created_at': scan.created_at, 'filename': scan.filename,
        'width': scan.width, 'height': scan.height, 'image_url': urls['original'],
        'detection_url': urls['detection'], 'segmentation_url': urls['segmentation'], 'space_url': urls['space'],
        'demo': scan.demo, 'analysis_status': scan.analysis_status or None, 'detection_count': len(rows),
        'snapshot': scan.snapshot, 'inventory_snapshot': scan.inventory_snapshot, 'analyzed_at': scan.analyzed_at,
        'confirmed_at': scan.confirmed_at, 'spatial': scan.spatial,
        'detections': [
            {'id': row.id, 'name': row.name, 'label': row.label, 'category': row.category,
             'confidence': row.confidence, 'location': row.location, 'bbox': row.bbox, 'inventory_id': row.inventory_id,
             'source': row.source, 'observation_type': 'container' if is_container_source(row.source) else 'food',
             'has_mask': row.id in segments,
             'mask': {'provider': segments[row.id].model, 'area_pixels': segments[row.id].area_pixels,
                      'url': f'/api/scans/{scan.id}/masks/{row.id}'} if row.id in segments else None}
            for row in rows
        ],
    }


def recent_scan(db, household_id):
    scan = db.scalar(select(FridgeScan).where(FridgeScan.household_id == household_id).order_by(FridgeScan.created_at.desc(), FridgeScan.id.desc()).limit(1))
    return _scan_data(db, scan) if scan else None


def _upload_image(file):
    try:
        return decode_photo(file.file.read(MAX_UPLOAD + 1))
    except InvalidPhoto as exc:
        detail = str(exc)
        raise HTTPException(413 if '14 MB' in detail else 422, detail) from exc


def _new_scan(db, fridge, image, filename, *, demo=False, created_at=None):
    scan = FridgeScan(household_id=fridge.household_id, refrigerator_id=fridge.id,
                      filename=filename[:160], width=image.width, height=image.height,
                      storage_key=uuid4().hex, demo=demo, created_at=created_at or datetime.now(timezone.utc))
    db.add(scan)
    db.flush()
    save_image(_asset_path(scan, 'original'), image)
    return scan


@vision_router.get('/vision/status')
def vision_status(_user: User = Depends(get_user)):
    return model_status()


@vision_router.post('/scans', status_code=201)
def upload_scan(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_user)):
    household_id = require_household(user)
    image = _upload_image(file)
    fridge = db.scalar(select(Refrigerator).where(Refrigerator.household_id == household_id).order_by(Refrigerator.id).limit(1))
    if not fridge:
        raise HTTPException(409, 'This household has no refrigerator.')
    filename = (file.filename or 'fridge.jpg').replace('\\', '/').rsplit('/', 1)[-1]
    scan = _new_scan(db, fridge, image, filename)
    try:
        db.commit()
    except Exception:
        shutil.rmtree(_asset_path(scan, 'original').parent, ignore_errors=True)
        raise
    return _scan_data(db, scan)


@vision_router.get('/scans')
def scan_history(page: int = Query(1, ge=1), limit: int = Query(30, ge=1, le=50),
                 db: Session = Depends(get_db), user: User = Depends(get_user)):
    query = select(FridgeScan).where(FridgeScan.household_id == require_household(user)).order_by(FridgeScan.created_at.desc(), FridgeScan.id.desc())
    return [_scan_data(db, scan) for scan in db.scalars(query.offset((page - 1) * limit).limit(limit))]


def _visible_items(scan):
    if scan.confirmed_at:
        return scan.snapshot
    return []


def _comparison_map(rows):
    result = {}
    for row in rows:
        key = (name_key(row['name']), row.get('unit', 'pcs').casefold())
        if key not in result:
            result[key] = {**row}
        else:
            result[key]['quantity'] += row['quantity']
    return result


@vision_router.get('/scans/compare')
def compare_scans(left: int, right: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    previous, latest = _owned_scan(db, user, left), _owned_scan(db, user, right)
    if not previous.confirmed_at or not latest.confirmed_at:
        raise HTTPException(409, 'Confirm both scans before comparing their observations.')
    before, after = _comparison_map(_visible_items(previous)), _comparison_map(_visible_items(latest))
    result = {'added': [], 'missing': [], 'changed': [], 'unchanged': []}
    for key in sorted(set(before) | set(after)):
        old, new = before.get(key), after.get(key)
        entry = {'name': (new or old)['name'], 'unit': (new or old)['unit'],
                 'before': old['quantity'] if old else None, 'after': new['quantity'] if new else None}
        kind = 'added' if old is None else 'missing' if new is None else 'changed' if old['quantity'] != new['quantity'] else 'unchanged'
        result[kind].append(entry)
    return {'left': _scan_data(db, previous), 'right': _scan_data(db, latest), **result,
            'notice': 'Changes describe confirmed observations in these photos. A missing item may be hidden or outside the frame.'}


@vision_router.get('/scans/{scan_id}')
def scan_details(scan_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    return _scan_data(db, _owned_scan(db, user, scan_id))


@vision_router.get('/scans/{scan_id}/asset/{name}')
def scan_asset(scan_id: int, name: Literal['original', 'detection', 'segmentation', 'space'],
               db: Session = Depends(get_db), user: User = Depends(get_user)):
    path = _asset_path(_owned_scan(db, user, scan_id), name)
    if not path.is_file():
        raise HTTPException(404, 'This image view is not available for the scan.')
    return FileResponse(path, media_type='image/jpeg', headers=FILE_HEADERS)


@vision_router.get('/scans/{scan_id}/masks/{detection_id}')
def scan_mask(scan_id: int, detection_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    scan = _owned_scan(db, user, scan_id)
    segment = db.scalar(select(SegmentationResult).join(DetectionResult).where(
        DetectionResult.scan_id == scan.id, DetectionResult.id == detection_id, DetectionResult.dismissed.is_(False),
    ))
    path = (_asset_path(scan, 'original').parent / segment.path) if segment else None
    if not path or not path.is_file():
        raise HTTPException(404, 'This object has no available mask.')
    return FileResponse(path, media_type='image/png', headers=FILE_HEADERS)


def _save_mask(db, scan, row, mask, provider):
    existing = db.scalar(select(SegmentationResult).where(SegmentationResult.detection_id == row.id))
    if existing:
        db.delete(existing)
        db.flush()
    if mask is None:
        return
    filename = f'mask-{row.id}.png'
    save_image(_asset_path(scan, 'original').parent / filename, Image.fromarray(mask.astype('uint8') * 255), 'PNG')
    db.add(SegmentationResult(detection_id=row.id, model=provider, path=filename, bbox=row.bbox,
                              area_pixels=int(mask.sum())))


def _location_suggestion(row, spatial):
    return shelf_for_box(row.bbox, spatial).replace('Upper shelf', 'Top shelf').replace('Lower shelf', 'Bottom shelf') if len(spatial) < 4 else shelf_for_box(row.bbox, spatial)


def _previous_observations(db, scan):
    previous_scan = db.scalar(select(FridgeScan).where(
        FridgeScan.household_id == scan.household_id, FridgeScan.refrigerator_id == scan.refrigerator_id,
        FridgeScan.confirmed_at.is_not(None), FridgeScan.id != scan.id, FridgeScan.created_at <= scan.created_at,
    ).order_by(FridgeScan.created_at.desc(), FridgeScan.id.desc()).limit(1))
    return previous_scan.snapshot if previous_scan else []


def _suggest_inventory(db, scan, observations):
    previous = _previous_observations(db, scan)
    by_name = defaultdict(list)
    active = products(db, scan.household_id)
    for item in active:
        by_name[name_key(item.name)].append(item)
    active_ids = {item.id for item in active}
    suggestions = []
    for detection in observations:
        if detection.is_container:
            suggestions.append(None)
            continue
        label = name_key(detection.name)
        choices = [item for item in previous if item.get('inventory_id') in active_ids
                   and name_key(item['name']) == label and same_position(item.get('bbox'), detection.bbox)]
        matches = by_name[label]
        suggestions.append(choices[0]['inventory_id'] if choices else matches[0].id if len(matches) == 1 else None)
    return suggestions


def _update_views(db, scan, image, observations=None, masks=None):
    rows = _detection_list(db, scan.id) if observations is None else observations
    if masks is None:
        segments = _segments(db, rows)
        masks = []
        for row in rows:
            if row.id not in segments:
                masks.append(None)
                continue
            path = _asset_path(scan, 'original').parent / segments[row.id].path
            if not path.is_file():
                masks.append(None)
                continue
            with Image.open(path) as source:
                masks.append(np.asarray(source.convert('L')) > 0)
    save_image(_asset_path(scan, 'detection'), detection_overlay(image, rows))
    save_image(_asset_path(scan, 'segmentation'), segmentation_overlay(image, masks))
    scan.spatial = spatial_analysis(image, rows, masks)
    save_image(_asset_path(scan, 'space'), spatial_overlay(image, rows, masks, scan.spatial))


def _persist_observations(db, scan, image, observations, status):
    shelf_bounds, _ = shelf_regions(image)
    suggestions = _suggest_inventory(db, scan, observations)
    rows = []
    for observation, inventory_id in zip(observations, suggestions):
        row = DetectionResult(scan_id=scan.id, label=observation.label, name=observation.name,
                              confidence=observation.confidence, source=observation.source, category=observation.category,
                              bbox=observation.bbox, location=_location_suggestion(observation, shelf_bounds), inventory_id=inventory_id)
        db.add(row)
        db.flush()
        _save_mask(db, scan, row, observation.mask, observation.mask_provider)
        rows.append(row)
    _update_views(db, scan, image, rows, [observation.mask for observation in observations])
    scan.analysis_status = status
    scan.analyzed_at = datetime.now(timezone.utc)
    scan.status = 'analyzed'


@vision_router.post('/scans/{scan_id}/analyze')
def analyze_scan(scan_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    scan = _owned_scan(db, user, scan_id, lock=True)
    if scan.confirmed_at:
        raise HTTPException(409, 'This scan has already been confirmed. Upload a new photograph to run a new analysis.')
    photo = _scan_photo(scan)
    observations, status = analyze_photo(photo)
    db.execute(delete(DetectionResult).where(DetectionResult.scan_id == scan.id, DetectionResult.source != 'manual'))
    _persist_observations(db, scan, photo, observations, status)
    if db.scalar(select(DetectionResult.id).where(DetectionResult.scan_id == scan.id, DetectionResult.source == 'manual').limit(1)):
        _update_views(db, scan, photo)
    db.commit()
    return _scan_data(db, scan)


@vision_router.post('/scans/{scan_id}/segment')
def segment_scan(scan_id: int, payload: SegmentBox, db: Session = Depends(get_db), user: User = Depends(get_user)):
    scan = _owned_scan(db, user, scan_id, lock=True)
    if scan.confirmed_at:
        raise HTTPException(409, 'This scan has already been confirmed.')
    photo = _scan_photo(scan)
    bounds = list(payload.bbox)
    mask = grabcut_mask(photo, bounds)
    if mask is None:
        raise HTTPException(422, 'GrabCut did not identify a distinct foreground. Try a looser box with a visible edge around the product.')
    if payload.detection_id:
        row = db.scalar(select(DetectionResult).where(DetectionResult.scan_id == scan.id, DetectionResult.id == payload.detection_id))
        if row is None:
            raise HTTPException(404, 'Detection not found.')
        row.bbox = bounds
    else:
        shelves, _ = shelf_regions(photo)
        row = DetectionResult(scan_id=scan.id, label=payload.name, name=payload.name, confidence=None, source='manual',
                              bbox=bounds, location=_location_suggestion(payload, shelves))
        db.add(row)
    db.flush()
    _save_mask(db, scan, row, mask, 'OpenCV GrabCut')
    _update_views(db, scan, photo)
    scan.analysis_status = {**scan.analysis_status, 'segmentation': 'Selected region segmented using OpenCV GrabCut.',
                            'segmentation_available': True}
    scan.status = 'analyzed'
    scan.analyzed_at = datetime.now(timezone.utc)
    db.commit()
    return _scan_data(db, scan)


def _existing_match(payload, row, active):
    if payload.create_new:
        return None
    if payload.inventory_id:
        item = active.get(payload.inventory_id)
        if item is None:
            raise HTTPException(404, 'The linked inventory item is unavailable.')
        return item
    key = name_key(payload.name)
    suggested = active.get(row.inventory_id) if row else None
    if suggested and key == name_key(suggested.name):
        return suggested
    choices = [item for item in active.values() if name_key(item.name) == key]
    located = [item for item in choices if item.location.casefold() == payload.location.casefold()]
    if len(located) == 1:
        return located[0]
    if len(choices) == 1:
        return choices[0]
    if choices:
        raise HTTPException(409, f'Choose an inventory match for {payload.name} or mark it as a separate product.')
    return None


@vision_router.post('/scans/{scan_id}/confirm')
def confirm_scan(scan_id: int, payload: ConfirmScan, db: Session = Depends(get_db), user: User = Depends(get_user)):
    household_id = require_household(user)
    db.scalar(select(Household.id).where(Household.id == household_id).with_for_update())
    scan = _owned_scan(db, user, scan_id, lock=True)
    if scan.confirmed_at:
        return _scan_data(db, scan)
    detections = {row.id: row for row in _detection_list(db, scan.id)}
    container_ids = {row.id for row in detections.values() if is_container_source(row.source)}
    dismissed_container_ids = set(payload.dismissed_container_ids)
    if not dismissed_container_ids <= container_ids:
        raise HTTPException(422, 'Only containers from this scan can be hidden.')
    active = {item.id: item for item in products(db, household_id, for_update=True)}
    groups = defaultdict(list)
    for item in payload.items:
        row = detections.get(item.detection_id) if item.detection_id else None
        if item.detection_id and row is None:
            raise HTTPException(404, 'A detection was not found in this scan.')
        if item.detection_id in container_ids and name_key(item.name) == name_key(row.label):
            raise HTTPException(422, 'Enter the name of the contents to add this item to inventory.')
        existing = _existing_match(item, row, active)
        if existing:
            key = ('inventory', existing.id)
        else:
            key = ('new', name_key(item.name), item.category.casefold(), item.location.casefold(), item.unit.casefold())
        groups[key].append((item, row, existing))
    selected_ids = {item.detection_id for item in payload.items if item.detection_id}
    for row in detections.values():
        row.dismissed = row.id in dismissed_container_ids if row.id in container_ids else row.id not in selected_ids
    snapshot = []
    for entries in groups.values():
        first, first_detection, existing = entries[0]
        quantity = sum(item.quantity for item, _, _ in entries)
        if quantity > 1_000_000:
            raise HTTPException(422, 'Combined quantity exceeds the inventory limit.')
        confidence = (first_detection.confidence if first_detection and first_detection.id not in container_ids and
                      name_key(first_detection.label) == name_key(first.name) else None)
        if existing:
            if any(item.replace_quantity for item, _, _ in entries):
                if any(item.unit.casefold() != existing.unit.casefold() for item, _, _ in entries):
                    raise HTTPException(422, f'Use {existing.unit} to update the quantity of {existing.name}.')
                difference = quantity - existing.quantity
                if difference:
                    kind = 'restock' if difference > 0 else 'adjustment'
                    record_transaction(db, existing, kind, abs(difference), 'Quantity explicitly corrected during scan confirmation')
                    existing.quantity = quantity
            existing.location = first.location
            linked_item = existing
        else:
            linked_item = create_inventory(db, user, ProductCreate(name=first.name, category=first.category,
                                           quantity=quantity, unit=first.unit, location=first.location, confidence=confidence))
        for item, row, _ in entries:
            bounds = list(item.bbox) if item.bbox else row.bbox if row else []
            if row is None:
                row = DetectionResult(scan_id=scan.id, label=item.name, source='manual', confidence=None)
                db.add(row)
            elif row.id not in container_ids and name_key(row.label) != name_key(item.name):
                row.confidence = None
            row.name, row.category, row.location, row.bbox = item.name, item.category, item.location, bounds
            row.inventory_id = linked_item.id
            snapshot.append({'inventory_id': linked_item.id, 'name': item.name, 'category': item.category,
                             'quantity': item.quantity, 'unit': item.unit, 'location': item.location, 'bbox': bounds})
    db.flush()
    scan.snapshot = snapshot
    scan.inventory_snapshot = jsonable_encoder([inventory_data(row) for row in products(db, household_id)])
    scan.status = 'confirmed'
    scan.confirmed_at = datetime.now(timezone.utc)
    _update_views(db, scan, _scan_photo(scan))
    db.commit()
    return _scan_data(db, scan)


@vision_router.delete('/scans/{scan_id}', status_code=204)
def remove_scan(scan_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    scan = _owned_scan(db, user, scan_id, lock=True)
    folder = _asset_path(scan, 'original').parent
    db.delete(scan)
    db.commit()
    remove_vision_assets([folder])


@vision_router.get('/space-optimizer/{scan_id}')
def space_optimizer(scan_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    scan = _owned_scan(db, user, scan_id, lock=True)
    has_gap_data = scan.spatial and all('clear_bounds' in shelf for shelf in scan.spatial.get('shelves', []))
    if not has_gap_data:
        _update_views(db, scan, _scan_photo(scan))
        db.commit()
    return {**scan.spatial, 'image_url': f'/api/scans/{scan.id}/asset/original',
            'overlay_url': f'/api/scans/{scan.id}/asset/space', 'scan_id': scan.id}


@vision_router.post('/freshness/ocr')
def extract_label_date(file: UploadFile = File(...), user: User = Depends(get_user)):
    require_household(user)
    image = _upload_image(file)
    try:
        text, provider = run_ocr(image)
    except (subprocess.SubprocessError, OSError) as exc:
        log.warning('OCR processing failed: %s', type(exc).__name__)
        raise HTTPException(503, 'OCR could not read the image. You can enter the printed date manually.') from exc
    if provider is None:
        raise HTTPException(503, 'OCR is unavailable. Install Tesseract or EasyOCR, or enter the printed date manually.')
    return {'text': text, 'candidates': date_candidates(text), 'provider': provider, 'requires_confirmation': True,
            'notice': 'Confirm the date and format from the package before saving it.'}


def _image_data(image):
    return {'id': image.id, 'kind': image.kind, 'prompt': image.prompt, 'provider': image.provider,
            'image_url': f'/api/image-generation/{image.id}/asset', 'illustrative': True, 'created_at': image.created_at,
            'scan_id': image.scan_id, 'recipe_id': image.recipe_id,
            'fallback': image.provider == 'Local illustrative diagram'}


def _owned_generation(db, user, image_id, *, lock=False):
    query = select(GeneratedImage).where(GeneratedImage.id == image_id, GeneratedImage.household_id == require_household(user))
    if lock:
        query = query.with_for_update()
    image = db.scalar(query)
    if not image:
        raise HTTPException(404, 'Concept image not found.')
    return image


def _provider_illustration(prompt):
    key = os.getenv('IMAGE_GENERATION_API_KEY') or os.getenv('OPENAI_API_KEY')
    if not key:
        return None, ''
    base = os.getenv('IMAGE_GENERATION_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
    model = os.getenv('IMAGE_GENERATION_MODEL', 'gpt-image-1')
    body = json.dumps({'model': model, 'prompt': prompt, 'size': '1024x1024', 'n': 1}).encode()
    request = Request(f'{base}/images/generations', data=body, method='POST',
                      headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=35) as response:
            document = json.loads(response.read(20 * 1024 * 1024 + 1))
        raw = base64.b64decode(document['data'][0]['b64_json'], validate=True)
        return decode_photo(raw), f'Configured image API · {model}'
    except (URLError, OSError, ValueError, KeyError, IndexError, TypeError, binascii.Error):
        log.warning('The configured image generation API did not return a usable image. Using the local illustration.')
        return None, ''


@vision_router.post('/image-generation', status_code=201)
def generate_image(payload: ImageInput, db: Session = Depends(get_db), user: User = Depends(get_user)):
    household_id = require_household(user)
    scan = _owned_scan(db, user, payload.scan_id) if payload.scan_id else None
    recipe = db.get(Recipe, payload.recipe_id) if payload.recipe_id else None
    if payload.recipe_id and not recipe:
        raise HTTPException(404, 'Recipe not found.')
    spatial = scan.spatial if scan else {}
    ingredients = list(db.scalars(select(RecipeIngredient.name).where(RecipeIngredient.recipe_id == recipe.id).order_by(
        RecipeIngredient.id,
    ))) if recipe else []
    subject = f'Dish: {recipe.name}. Ingredients: {", ".join(ingredients)}.' if recipe else ''
    concept_prompt = f'Create an illustrative smart-kitchen concept for {payload.kind.replace("_", " ")}. {subject} {payload.prompt} Do not include claims about measurements or food safety.'
    private_scan = scan is not None and (user.preferences or {}).get('private_scans', True)
    image, provider = (None, '') if private_scan else _provider_illustration(concept_prompt)
    if image is None:
        image = local_illustration(payload.kind, payload.prompt, spatial, recipe.name if recipe else None, ingredients)
        provider = 'Local illustrative diagram'
    record = GeneratedImage(household_id=household_id, scan_id=payload.scan_id, recipe_id=payload.recipe_id, kind=payload.kind,
                            prompt=payload.prompt, provider=provider[:70], path=uuid4().hex)
    db.add(record)
    path = _generated_path(record.path)
    save_image(path, image)
    try:
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return _image_data(record)


@vision_router.get('/image-generation')
def generated_images(page: int = Query(1, ge=1), db: Session = Depends(get_db), user: User = Depends(get_user)):
    query = select(GeneratedImage).where(GeneratedImage.household_id == require_household(user)).order_by(
        GeneratedImage.created_at.desc(), GeneratedImage.id.desc(),
    ).offset((page - 1) * 40).limit(40)
    return [_image_data(image) for image in db.scalars(query)]


@vision_router.get('/image-generation/{image_id}/asset')
def generation_asset(image_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    image = _owned_generation(db, user, image_id)
    path = _generated_path(image.path)
    if not path.is_file():
        raise HTTPException(404, 'This concept image is missing from local storage.')
    return FileResponse(path, headers=FILE_HEADERS, media_type='image/jpeg')


@vision_router.delete('/image-generation/{image_id}', status_code=204)
def remove_generation(image_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    image = _owned_generation(db, user, image_id, lock=True)
    path = _generated_path(image.path)
    db.delete(image)
    db.commit()
    remove_vision_assets([path])


def collect_vision_assets(db, household_id):
    scans = db.scalars(select(FridgeScan.storage_key).where(FridgeScan.household_id == household_id))
    generated = db.scalars(select(GeneratedImage.path).where(GeneratedImage.household_id == household_id))
    return [*(MEDIA / 'scans' / key for key in scans), *(_generated_path(key) for key in generated)]


def remove_vision_assets(paths):
    for path in paths:
        try:
            if path.is_dir() and path.parent == MEDIA / 'scans':
                shutil.rmtree(path)
            elif path.parent == MEDIA / 'generated':
                path.unlink(missing_ok=True)
        except OSError:
            log.warning('A removed account media file could not be cleared.')


def seed_vision(db, demo_household_id):
    policy = os.getenv('FRIDGE_DEMO_IMAGE', '').strip()
    source = ROOT / Path(policy).expanduser() if policy else Path(__file__).parent / 'static' / 'demo-fridge.jpg'
    refrigerator = db.scalar(select(Refrigerator).where(Refrigerator.household_id == demo_household_id).limit(1))
    if not source.is_file() or not refrigerator:
        return
    if db.scalar(select(FridgeScan.id).where(FridgeScan.household_id == demo_household_id).limit(1)):
        return
    image = decode_photo(source.read_bytes(), max_edge=1200)
    positions = (
        ('Apples', 'Fruits', 4, (.09, .04, .34, .307)),
        ('Bananas', 'Fruits', 4, (.35, .10, .55, .312)),
        ('Oranges', 'Fruits', 3, (.55, .06, .738, .312)),
        ('Milk', 'Dairy', 1, (.107, .341, .234, .664)),
        ('Eggs', 'Eggs', 4, (.437, .415, .674, .672)),
        ('Lettuce', 'Vegetables', 1, (.698, .397, .908, .542)),
        ('Cheese', 'Dairy', 1, (.711, .535, .906, .661)),
        ('Carrots', 'Vegetables', 3, (.065, .698, .405, .966)),
        ('Broccoli', 'Vegetables', 1, (.389, .702, .591, .966)),
        ('Cherry tomatoes', 'Vegetables', 9, (.607, .773, .79, .955)),
    )
    active = {name_key(item.name): item for item in products(db, demo_household_id)}
    status = {
        'detection': 'Curated observations on a demonstration image. Run a new scan to see YOLO model results.',
        'segmentation': 'OpenCV GrabCut masks computed from manually marked regions.',
        'detection_available': False, 'segmentation_available': True,
    }
    for ago, fraction, filename in ((11, .71, 'Demo fridge · upper shelves.jpg'), (1, 1.0, 'Demo fridge · full view.jpg')):
        photo = image.crop((0, 0, image.width, round(image.height * fraction))) if fraction < 1 else image
        created = datetime.now(timezone.utc) - timedelta(days=ago)
        scan = _new_scan(db, refrigerator, photo, filename, demo=True, created_at=created)
        visible = [(name, category, quantity, bbox) for name, category, quantity, bbox in positions if bbox[3] <= fraction]
        rows = []
        for name, _category, _quantity, bbox in visible:
            bounds = [bbox[0], bbox[1] / fraction, bbox[2], bbox[3] / fraction]
            mask = grabcut_mask(photo, bounds)
            rows.append(Observation(name, None, bounds, 'demo_manual', mask, 'OpenCV GrabCut' if mask is not None else ''))
        _persist_observations(db, scan, photo, rows, status)
        detections = _detection_list(db, scan.id)
        snapshot = []
        for row, (name, category, quantity, _) in zip(detections, visible):
            item = active.get(name_key(name))
            row.name, row.category, row.inventory_id = name, category, item.id if item else None
            snapshot.append({'name': name, 'quantity': quantity, 'category': category, 'unit': 'pcs',
                             'location': row.location, 'inventory_id': row.inventory_id, 'bbox': row.bbox})
        scan.status = 'confirmed'
        scan.confirmed_at = created + timedelta(minutes=2)
        scan.analyzed_at = created + timedelta(minutes=1)
        scan.snapshot = snapshot
        scan.inventory_snapshot = jsonable_encoder([inventory_data(item) for item in active.values()])
