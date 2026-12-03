from io import BytesIO
from pathlib import Path
import shutil

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app import vision, vision_media
from app.commerce import seed_commerce
from app.core import DEMO_EMAIL, DEMO_PASSWORD, VENDOR_DEMO_EMAIL, create_user
from app.database import Base, get_db
from app.main import app
from app.seed import seed_catalog
from app.vision_media import Observation, _has_ultralytics, _weight
from app.vision_processing import _font, date_candidates


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(vision, 'MEDIA', tmp_path / 'media')
    monkeypatch.delenv('IMAGE_GENERATION_API_KEY', raising=False)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    engine = create_engine(f"sqlite:///{tmp_path / 'commerce_vision.sqlite'}", connect_args={'check_same_thread': False})

    @event.listens_for(engine, 'connect')
    def configure(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')

    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions() as db:
        seed_catalog(db)
        demo = create_user(db, name='Maya', email=DEMO_EMAIL, password=DEMO_PASSWORD)
        vendor = create_user(db, name='Ananya', email=VENDOR_DEMO_EMAIL, password=DEMO_PASSWORD, role='vendor')
        seed_commerce(db, vendor.id, demo.household_id)
        db.commit()

    def isolated_db():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = isolated_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def login(client, email=DEMO_EMAIL):
    checked(client.post('/api/auth/login', json={'email': email, 'password': DEMO_PASSWORD}))


def test_container_tiles_map_to_photo_coordinates_and_remove_partial_duplicates(monkeypatch):
    def proposal(label, score, bounds):
        return Observation(label, score, bounds, 'yolo-container')

    calls = []

    def predict(image, path, *, container_model):
        assert container_model
        calls.append(image.size)
        if len(calls) == 1:
            return [proposal('steel bowl', 0.55, [0.17, 0.17, 0.35, 0.35]),
                    proposal('milk pouch', 0.93, [0.57, 0, 0.76, 0.24])]
        if len(calls) == 2:
            return [proposal('steel dabba', 0.88, [0.3, 0.3, 0.6, 0.6]),
                    proposal('steel bowl', 0.90, [0, 0.15, 0.25, 0.4])]
        return []

    monkeypatch.setattr(vision_media, '_yolo_rows', predict)
    rows = vision_media._trained_container_rows(Image.new('RGB', (600, 400)), 'unused.pt')
    assert calls == [(600, 400)] + [(348, 232)] * 4
    assert [row.label for row in rows] == ['steel dabba']
    assert rows[0].bbox == pytest.approx([0.174, 0.174, 0.348, 0.348])


def register(client, role='customer'):
    checked(client.post('/api/auth/register', json={'name': 'New Account', 'email': f'new-{role}@example.com',
                         'password': 'a private test password', 'role': role}), 201)


def checked(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def test_marketplace_rank_cart_checkout_and_order_access(client):
    assert client.get('/api/marketplace').status_code == 401
    login(client)
    apples = checked(client.get('/api/marketplace', params={'q': 'apple', 'category': 'Fruits', 'sort': 'price', 'page_size': 1}))
    assert apples['total'] == 1
    assert checked(client.get('/api/marketplace', params={'q': '%'}))['total'] == 0
    detail = checked(client.get(f"/api/marketplace/{apples['items'][0]['id']}"))
    listings = [row for row in detail['listings'] if row['available']]
    assert len(listings) >= 2 and {tag for listing in listings for tag in listing['tags']} == {'Best Value', 'Best Rated', 'Cheapest'}
    selected = next(row for row in listings if row['vendor_name'] == 'Harvest Basket')
    alternate = next(row for row in listings if row != selected)
    assert client.post('/api/cart/items', json={'listing_id': selected['id'], 'quantity': 99}).status_code == 409
    cart = checked(client.post('/api/cart/items', json={'listing_id': selected['id'], 'quantity': 2}))
    item_id = cart['groups'][0]['items'][0]['cart_item_id']
    assert cart['subtotal'] == 2 * selected['price']
    assert cart['savings'] == 2 * (selected['list_price'] - selected['price'])
    assert cart['total'] == 2 * selected['price'] + selected['delivery_fee']
    switched = checked(client.post(f'/api/cart/items/{item_id}/switch', json={'listing_id': alternate['id']}))
    assert switched['groups'][0]['vendor_id'] == alternate['vendor_id'] and switched['item_count'] == 2
    checked(client.post(f'/api/cart/items/{item_id}/switch', json={'listing_id': selected['id']}))
    assert checked(client.patch(f'/api/cart/items/{item_id}', json={'quantity': 3}))['item_count'] == 3
    assert client.post('/api/cart/checkout', json={'address': 'Test House, Bengaluru', 'delivery_option': 'standard',
                                                   'payment_method': 'credit_card'}).status_code == 422
    order = checked(client.post('/api/cart/checkout', json={'address': 'Test House, Bengaluru', 'delivery_option': 'priority'}), 201)
    assert order['simulated'] and order['status'] == 'confirmed'
    assert order['total'] == 3 * selected['price'] + selected['delivery_fee'] + 25
    assert checked(client.get('/api/cart'))['item_count'] == 0
    assert any(row['id'] == order['id'] for row in checked(client.get('/api/orders')))
    register(client)
    assert client.get(f"/api/orders/{order['id']}").status_code == 404
    assert client.get('/api/vendors/me').status_code == 403
    login(client, VENDOR_DEMO_EMAIL)
    vendor = checked(client.get('/api/vendors/me'))
    assert vendor['profile']['name'] == 'Harvest Basket' and vendor['analytics']['orders'] >= 1
    assert any(row['id'] == order['id'] for row in vendor['orders'])
    assert all(row['vendor_name'] == 'Harvest Basket' for row in vendor['orders'][0]['items'])
    assert checked(client.patch(f"/api/vendors/me/orders/{order['id']}", json={'status': 'delivered'}))['status'] == 'delivered'
    login(client)
    review = checked(client.post('/api/vendors/reviews', json={'order_vendor_id': order['vendors'][0]['id'],
                       'rating': 5, 'body': 'Fresh apples in the demo checkout.'}), 201)
    login(client, VENDOR_DEMO_EMAIL)
    assert any(row['id'] == review['id'] for row in checked(client.get('/api/vendors/me'))['reviews'])


def test_vendor_isolation_listing_creation_and_offer_edit(client):
    login(client, VENDOR_DEMO_EMAIL)
    foreign_listing = checked(client.get('/api/vendors/me'))['listings'][0]
    register(client, role='vendor')
    assert checked(client.get('/api/vendors/me'))['profile'] is None
    profile = {'name': 'Independent Produce', 'description': 'Small fruit seller', 'delivery_fee': 20, 'eta_min': 25, 'eta_max': 35}
    assert checked(client.patch('/api/vendors/me', json=profile))['profile']['name'] == profile['name']
    entries = {'name': 'Ruby Grapefruit', 'category': 'Fruits', 'unit': '1 pc', 'description': 'Seasonal citrus',
               'price': 80, 'stock': 12, 'available': True, 'offer': 'Launch price', 'offer_price': 68}
    listing = checked(client.post('/api/vendors/me/listings', json=entries), 201)
    assert listing['price'] == 68 and listing['list_price'] == 80
    assert client.patch(f"/api/vendors/me/listings/{foreign_listing['id']}", json=entries).status_code == 404
    assert client.delete(f"/api/vendors/me/listings/{foreign_listing['id']}").status_code == 404
    assert checked(client.patch(f"/api/vendors/me/listings/{listing['id']}", json={**entries, 'stock': 0}))['available'] is False
    assert client.delete(f"/api/vendors/me/listings/{listing['id']}").status_code == 204
    assert checked(client.get('/api/vendors/me'))['listings'] == []


def image_file(image):
    buffer = BytesIO()
    image.save(buffer, 'PNG')
    return ('sample.png', buffer.getvalue(), 'image/png')


def _test_scene():
    image = Image.new('RGB', (600, 400), '#f4f3ea')
    draw = ImageDraw.Draw(image)
    draw.line((0, 143, 599, 143), fill='#aaa99e', width=5)
    draw.line((0, 272, 599, 272), fill='#aaa99e', width=5)
    draw.ellipse((160, 42, 250, 127), fill='#bf342e')
    return image


def test_upload_grabcut_confirmation_dedup_memory_space_and_privacy(client, monkeypatch):
    monkeypatch.setenv('YOLO_DETECT_WEIGHTS', '/unavailable/detection.pt')
    monkeypatch.setenv('YOLO_SEG_WEIGHTS', '/unavailable/segmentation.pt')
    monkeypatch.setenv('FRIDGE_CONTAINER_WEIGHTS', '/unavailable/containers.pt')
    login(client)
    assert client.post('/api/scans', files={'file': ('broken.jpg', b'not a photograph', 'image/jpeg')}).status_code == 422
    scan = checked(client.post('/api/scans', files={'file': image_file(_test_scene())}), 201)
    assert client.get(scan['image_url']).headers['content-type'] == 'image/jpeg'
    scan_id = scan['id']
    analyzed = checked(client.post(f'/api/scans/{scan_id}/analyze'))
    assert analyzed['detections'] == [] and not analyzed['analysis_status']['detection_available']
    assert 'unavailable' in analyzed['analysis_status']['detection']
    segmented = checked(client.post(f'/api/scans/{scan_id}/segment', json={'name': 'Apple', 'bbox': [.23, .07, .46, .34]}))
    row = segmented['detections'][0]
    assert row['has_mask'] and row['mask']['area_pixels'] > 100
    assert client.get(row['mask']['url']).headers['content-type'] == 'image/png'
    saved = checked(client.post(f'/api/scans/{scan_id}/confirm', json={'items': [
        {'detection_id': row['id'], 'name': 'Apple', 'category': 'Fruits', 'quantity': 1, 'location': 'Top shelf'},
    ]}))
    assert saved['status'] == 'confirmed' and len(saved['inventory_snapshot']) == 1
    assert client.get(saved['detection_url']).status_code == 200
    assert client.get(saved['segmentation_url']).status_code == 200
    optimizer = checked(client.get(f'/api/space-optimizer/{scan_id}'))
    assert len(optimizer['shelves']) >= 2 and any(shelf['occupancy'] > 0 for shelf in optimizer['shelves'])
    assert any(shelf['clear_bounds'] for shelf in optimizer['shelves'])
    assert '2D' in optimizer['method'] and client.get(optimizer['overlay_url']).status_code == 200

    other = checked(client.post('/api/scans', files={'file': image_file(_test_scene())}), 201)
    second_id = other['id']
    assert client.get('/api/scans/compare', params={'left': scan_id, 'right': second_id}).status_code == 409
    other_saved = checked(client.post(f'/api/scans/{second_id}/confirm', json={'items': [
        {'name': 'Apples', 'category': 'Fruits', 'quantity': 2, 'location': 'Top shelf'},
        {'name': 'Lime', 'category': 'Fruits', 'quantity': 1, 'location': 'Top shelf'},
    ]}))
    assert len(other_saved['inventory_snapshot']) == 2
    repeat = checked(client.post(f'/api/scans/{second_id}/confirm', json={'items': []}))
    assert repeat['snapshot'] == other_saved['snapshot']
    comparison = checked(client.get('/api/scans/compare', params={'left': scan_id, 'right': second_id}))
    assert comparison['changed'][0]['before'] == 1 and comparison['changed'][0]['after'] == 2
    assert comparison['added'][0]['name'] == 'Lime'
    stock = checked(client.get('/api/inventory'))
    assert next(row for row in stock if row['name'] == 'Apple')['quantity'] == 1
    assert len(checked(client.get('/api/scans'))) == 2
    generated = checked(client.post('/api/image-generation', json={
        'kind': 'before_after', 'scan_id': scan_id, 'prompt': 'Group the fruit together.',
    }), 201)
    assert generated['illustrative'] and generated['fallback']
    assert client.get(generated['image_url']).headers['content-type'] == 'image/jpeg'
    assert checked(client.get('/api/image-generation'))[0]['id'] == generated['id']

    register(client)
    assert client.get('/api/scans').json() == []
    assert client.get(f'/api/scans/{scan_id}').status_code == 404
    assert client.get(saved['image_url']).status_code == 404
    assert client.get(generated['image_url']).status_code == 404
    assert client.delete(f'/api/scans/{scan_id}').status_code == 404


def test_container_detections_remain_separate_from_food_inventory(client, monkeypatch, tmp_path):
    food_weights, container_weights = tmp_path / 'food.pt', tmp_path / 'containers.pt'
    food_weights.touch()
    container_weights.touch()
    monkeypatch.setattr(vision_media, '_has_ultralytics', lambda: True)
    monkeypatch.setenv('YOLO_DETECT_WEIGHTS', str(food_weights))
    monkeypatch.setenv('YOLO_SEG_WEIGHTS', '/unavailable/segmentation.pt')
    monkeypatch.setenv('SAM_WEIGHTS', '/unavailable/sam.pt')
    monkeypatch.setenv('FRIDGE_CONTAINER_WEIGHTS', str(container_weights))

    def predictions(image, path, *, container_model=False):
        if container_model:
            assert path == container_weights
            if image.size != (600, 400):
                return []  # Full-photo coordinates below do not correspond to a tile.
            return [Observation('steel dabba', .91, [.23, .07, .46, .34], 'yolo-container')]
        assert path == food_weights
        return [
            Observation('apple', .85, [.23, .07, .46, .34], 'yolo'),
            Observation('bowl', .77, [.23, .07, .46, .34], 'yolo-container-coco'),
            Observation('bottle', .76, [.56, .07, .75, .34], 'yolo-container-coco'),
            Observation('cup', .74, [.81, .52, .91, .64], 'yolo-container-coco'),
        ]

    monkeypatch.setattr(vision_media, '_yolo_rows', predictions)
    login(client)
    status = checked(client.get('/api/vision/status'))
    assert status['container_detection']['available']
    scan = checked(client.post('/api/scans', files={'file': image_file(_test_scene())}), 201)
    scan_id = scan['id']
    scanned = checked(client.post(f'/api/scans/{scan_id}/analyze'))
    by_label = {row['label']: row for row in scanned['detections']}
    assert set(by_label) == {'steel dabba', 'apple', 'bottle', 'cup'}
    assert by_label['apple']['observation_type'] == 'food'
    assert by_label['steel dabba']['observation_type'] == 'container'
    assert by_label['steel dabba']['mask']['provider'] == 'OpenCV GrabCut'
    assert scanned['analysis_status']['trained_container_detection_used']
    assert scanned['analysis_status']['food_detection_count'] == 1
    assert scanned['analysis_status']['container_detection_count'] == 3

    confirm_url = f'/api/scans/{scan_id}/confirm'
    dabba_id = by_label['steel dabba']['id']
    assert client.post(confirm_url, json={'items': [{'detection_id': dabba_id, 'name': 'Steel dabba'}]}).status_code == 422
    result = checked(client.post(confirm_url, json={
        'items': [{'detection_id': by_label['apple']['id'], 'name': 'Apple', 'category': 'Fruits'},
                  {'detection_id': dabba_id, 'name': 'Cooked rice'}],
        'dismissed_container_ids': [by_label['bottle']['id']],
    }))
    assert {item['name'] for item in result['inventory_snapshot']} == {'Apple', 'Cooked rice'}
    labels = {row['label']: row for row in result['detections']}
    assert set(labels) == {'steel dabba', 'apple', 'cup'}
    assert labels['cup']['inventory_id'] is None
    assert labels['steel dabba']['name'] == 'Cooked rice' and labels['steel dabba']['confidence'] == .91
    assert next(item for item in result['inventory_snapshot'] if item['name'] == 'Cooked rice')['confidence'] is None



def test_scan_concepts_respect_image_privacy_preference(client, monkeypatch):
    login(client)
    attempts = []

    def provider(prompt):
        attempts.append(prompt)
        return Image.new('RGB', (64, 64), '#F2EBDD'), 'Test image provider'

    monkeypatch.setattr(vision, '_provider_illustration', provider)
    scan = checked(client.post('/api/scans', files={'file': image_file(_test_scene())}), 201)
    payload = {'kind': 'organization', 'scan_id': scan['id'], 'prompt': 'Group the fruit on one shelf.'}
    private = checked(client.post('/api/image-generation', json=payload), 201)
    assert private['fallback'] and not attempts
    checked(client.patch('/api/users/me', json={'preferences': {'private_scans': False}}))
    illustration = checked(client.post('/api/image-generation', json=payload), 201)
    assert illustration['provider'] == 'Test image provider' and not illustration['fallback']
    assert len(attempts) == 1 and payload['prompt'] in attempts[0]


def test_ocr_date_parsing_and_inference(client):
    assert date_candidates('MFG 2026-09-04\nBEST BEFORE: 04/12/2026') == [
        {'date': '2026-12-04', 'raw': '04/12/2026', 'kind': 'best_before', 'ambiguous': True},
        {'date': '2026-04-12', 'raw': '04/12/2026', 'kind': 'best_before', 'ambiguous': True},
    ]
    if not shutil.which('tesseract'):
        pytest.skip('Tesseract is not installed.')
    login(client)
    image = Image.new('RGB', (950, 240), 'white')
    draw = ImageDraw.Draw(image)
    draw.text((40, 55), 'EXP: 2027-01-23', fill='black', font=_font(82))
    response = checked(client.post('/api/freshness/ocr', files={'file': image_file(image)}))
    assert response['provider'] == 'Tesseract OCR' and response['requires_confirmation']
    assert response['candidates'][0]['date'] == '2027-01-23'


def test_real_yolo_detection_and_model_masks(client):
    if not (_has_ultralytics() and _weight('YOLO_DETECT_WEIGHTS') and _weight('YOLO_SEG_WEIGHTS')):
        pytest.skip('Install YOLO detection and segmentation weights to exercise pretrained inference.')
    login(client)
    path = Path(__file__).resolve().parents[1] / 'app' / 'static' / 'demo-fridge.jpg'
    with path.open('rb') as photograph:
        scan = checked(client.post('/api/scans', files={'file': ('fridge.jpg', photograph, 'image/jpeg')}), 201)
    analyzed = checked(client.post(f"/api/scans/{scan['id']}/analyze"))
    assert analyzed['analysis_status']['detection_available'] and analyzed['analysis_status']['segmentation_available']
    observations = analyzed['detections']
    assert any(row['label'] in {'apple', 'banana', 'orange', 'carrot', 'broccoli'} and 0 < row['confidence'] <= 1
               for row in observations)
    native = next(row for row in observations if row['has_mask'] and row['mask']['provider'] == 'YOLO Segmentation')
    assert native['mask']['area_pixels'] > 0
    assert client.get(native['mask']['url']).headers['content-type'] == 'image/png'
    assert client.get(analyzed['segmentation_url']).status_code == 200
