"""Made-up purchase history for trying out the dashboard. Marked source='demo'; `clear()` removes it again."""
import random
from datetime import date, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from . import matching
from .models import ItemDiscount, Product, Receipt, ReceiptItem, Store

DEMO_CITY = '12345 Demostadt'
STORES = {  # chain: (name, kind)
    'rewe': ('REWE', 'grocery'), 'lidl': ('LIDL', 'grocery'), 'netto': ('Netto Marken-Discount', 'grocery'),
    'kaufland': ('Kaufland', 'grocery'), 'dm': ('dm-drogerie markt', 'drugstore'), 'takko': ('Takko Fashion', 'fashion'),
    'baeckerei': ('Bäckerei Sonnenschein', 'bakery'),
}
# (article as printed, generic product, category, typical price, kind, weekly probability)
CATALOGUE = [
    ('JA! H-Milch 1,5% 1L', 'H-Milch 1,5%', 'food.dairy.milk', 0.99, 'grocery', 0.8),
    ('Bio Vollmilch 3,8% 1L', 'Vollmilch', 'food.dairy.milk', 1.39, 'grocery', 0.3),
    ('Butter mildgesäuert 250g', 'Butter', 'food.dairy.butter', 2.29, 'grocery', 0.5),
    ('Gouda jung Scheiben 400g', 'Gouda', 'food.dairy.cheese', 2.79, 'grocery', 0.5),
    ('Mozzarella 125g', 'Mozzarella', 'food.dairy.cheese', 0.89, 'grocery', 0.4),
    ('Joghurt Natur 3,5% 500g', 'Naturjoghurt', 'food.dairy.yogurt', 0.89, 'grocery', 0.5),
    ('Skyr Vanille 450g', 'Skyr', 'food.dairy.yogurt', 1.69, 'grocery', 0.3),
    ('Freilandeier 10ST', 'Eier', 'food.dairy.eggs', 3.19, 'grocery', 0.5),
    ('Schlagsahne 30% 200g', 'Schlagsahne', 'food.dairy.cream', 0.99, 'grocery', 0.2),
    ('Haferdrink Barista 1L', 'Haferdrink', 'food.dairy.plant_based', 1.95, 'grocery', 0.3),
    ('Bananen', 'Bananen', 'food.produce.fruit', 1.49, 'grocery', 0.8),
    ('Äpfel Elstar 1kg', 'Äpfel', 'food.produce.fruit', 2.49, 'grocery', 0.5),
    ('Clementinen 750g', 'Clementinen', 'food.produce.fruit', 2.29, 'grocery', 0.3),
    ('Heidelbeeren 250g', 'Heidelbeeren', 'food.produce.fruit', 2.49, 'grocery', 0.2),
    ('Tomaten Rispe 500g', 'Tomaten', 'food.produce.vegetables', 1.99, 'grocery', 0.6),
    ('Paprika Mix 500g', 'Paprika', 'food.produce.vegetables', 1.99, 'grocery', 0.5),
    ('Salatgurke', 'Gurke', 'food.produce.vegetables', 0.79, 'grocery', 0.5),
    ('Zwiebeln 1kg', 'Zwiebeln', 'food.produce.vegetables', 1.29, 'grocery', 0.3),
    ('Karotten 1kg', 'Karotten', 'food.produce.vegetables', 1.19, 'grocery', 0.3),
    ('Kartoffeln festk. 2,5kg', 'Kartoffeln', 'food.produce.potatoes', 3.49, 'grocery', 0.3),
    ('Eisbergsalat', 'Eisbergsalat', 'food.produce.salad', 0.99, 'grocery', 0.3),
    ('Champignons 400g', 'Champignons', 'food.produce.mushrooms', 1.79, 'grocery', 0.2),
    ('Walnusskerne 200g', 'Walnüsse', 'food.produce.nuts_dried', 2.99, 'grocery', 0.1),
    ('Vollkornbrot 750g', 'Vollkornbrot', 'food.bakery.bread', 2.19, 'grocery', 0.5),
    ('Toastbrötchen 6ST', 'Brötchen', 'food.bakery.rolls', 1.29, 'grocery', 0.3),
    ('Hähnchenbrustfilet 600g', 'Hähnchenbrust', 'food.meat.fresh', 6.99, 'grocery', 0.4),
    ('Hackfleisch gem. 500g', 'Hackfleisch gemischt', 'food.meat.minced', 4.49, 'grocery', 0.4),
    ('Salami Scheiben 100g', 'Salami', 'food.meat.sausage', 1.49, 'grocery', 0.4),
    ('Kochschinken 200g', 'Kochschinken', 'food.meat.sausage', 2.29, 'grocery', 0.3),
    ('Lachsfilet 250g', 'Lachs', 'food.meat.fish', 4.99, 'grocery', 0.2),
    ('Spaghetti 500g', 'Spaghetti', 'food.pantry.pasta_rice', 0.99, 'grocery', 0.4),
    ('Basmatireis 1kg', 'Basmatireis', 'food.pantry.pasta_rice', 2.49, 'grocery', 0.2),
    ('Tomaten passiert 500g', 'Passierte Tomaten', 'food.pantry.canned', 0.69, 'grocery', 0.4),
    ('Kichererbsen 400g', 'Kichererbsen', 'food.pantry.canned', 0.89, 'grocery', 0.2),
    ('Haferflocken zart 500g', 'Haferflocken', 'food.pantry.cereals', 0.89, 'grocery', 0.3),
    ('Olivenöl nativ 750ml', 'Olivenöl', 'food.pantry.oil_vinegar', 7.99, 'grocery', 0.08),
    ('Pesto Genovese 190g', 'Pesto', 'food.pantry.sauces', 2.49, 'grocery', 0.2),
    ('Nuss-Nougat-Creme 450g', 'Nuss-Nougat-Creme', 'food.pantry.spreads', 3.29, 'grocery', 0.15),
    ('Pizza Margherita TK 350g', 'TK-Pizza', 'food.frozen.pizza', 2.49, 'grocery', 0.3),
    ('Rahmspinat TK 450g', 'TK-Spinat', 'food.frozen.vegetables', 1.29, 'grocery', 0.15),
    ('Vanilleeis 900ml', 'Speiseeis', 'food.frozen.ice_cream', 2.99, 'grocery', 0.15),
    ('Vollmilchschokolade 100g', 'Schokolade', 'food.snacks.chocolate', 1.19, 'grocery', 0.5),
    ('Butterkekse 200g', 'Kekse', 'food.snacks.biscuits', 1.09, 'grocery', 0.3),
    ('Kartoffelchips Paprika 175g', 'Chips', 'food.snacks.salty', 1.79, 'grocery', 0.3),
    ('Mineralwasser 6x1,5L', 'Mineralwasser', 'drinks.water', 3.29, 'grocery', 0.5),
    ('Apfelschorle 6x1L', 'Apfelschorle', 'drinks.soft', 4.49, 'grocery', 0.2),
    ('Orangensaft 1L', 'Orangensaft', 'drinks.juice', 2.29, 'grocery', 0.3),
    ('Kaffee Bohnen 1kg', 'Kaffeebohnen', 'drinks.coffee_tea', 13.99, 'grocery', 0.12),
    ('Pils 6x0,5L', 'Bier', 'drinks.beer', 4.99, 'grocery', 0.2),
    ('Rotwein Merlot 0,75L', 'Rotwein', 'drinks.wine', 5.99, 'grocery', 0.1),
    ('Spülmittel 500ml', 'Spülmittel', 'household.cleaning', 1.25, 'grocery', 0.1),
    ('Müllbeutel 35L 50ST', 'Müllbeutel', 'household.consumables', 2.49, 'grocery', 0.1),
    ('Waschmittel Color 20WL', 'Waschmittel', 'household.laundry', 5.95, 'drugstore', 0.5),
    ('Spülmaschinentabs 40ST', 'Spülmaschinentabs', 'household.dishwasher', 5.45, 'drugstore', 0.3),
    ('Toilettenpapier 8x150BL', 'Toilettenpapier', 'drugstore.paper', 3.95, 'drugstore', 0.6),
    ('Zahnpasta 75ml', 'Zahnpasta', 'drugstore.oral', 1.45, 'drugstore', 0.4),
    ('Duschgel 250ml', 'Duschgel', 'drugstore.body', 1.25, 'drugstore', 0.5),
    ('Shampoo 300ml', 'Shampoo', 'drugstore.hair', 2.45, 'drugstore', 0.3),
    ('Gesichtscreme 50ml', 'Gesichtscreme', 'drugstore.face_cosmetics', 6.95, 'drugstore', 0.2),
    ('Deo Spray 200ml', 'Deo', 'drugstore.hygiene', 1.95, 'drugstore', 0.3),
    ('Vitamin D3 Tabl. 60ST', 'Vitamin D', 'drugstore.health', 3.95, 'drugstore', 0.15),
    ('T-Shirt Basic', 'T-Shirt', 'clothing.men', 7.99, 'fashion', 0.6),
    ('Jeans Slim Fit', 'Jeans', 'clothing.women', 24.99, 'fashion', 0.3),
    ('Socken 5er', 'Socken', 'clothing.underwear_socks', 6.99, 'fashion', 0.5),
    ('Croissant', 'Croissant', 'eating_out', 1.30, 'bakery', 0.7),
    ('Cappuccino to go', 'Cappuccino', 'eating_out', 3.20, 'bakery', 0.7),
    ('Laugenbrezel', 'Brezel', 'eating_out', 0.95, 'bakery', 0.4),
]


def _price(rng: random.Random, base: float, day: date, start: date) -> Decimal:
    inflation = 1 + 0.03 * (day - start).days / 180          # prices drift up slowly over the half year
    return Decimal(str(round(base * inflation * rng.uniform(0.93, 1.08), 2)))


def _trips(rng: random.Random, week_start: date) -> list[tuple[date, str]]:
    trips = [(week_start + timedelta(days=5), rng.choice(['rewe', 'kaufland']))]   # Saturday big shop
    for _ in range(rng.randint(1, 3)):
        trips.append((week_start + timedelta(days=rng.randint(0, 4)), rng.choice(['lidl', 'netto', 'rewe'])))
    if rng.random() < 0.45:
        trips.append((week_start + timedelta(days=rng.randint(0, 5)), 'dm'))
    for _ in range(rng.randint(0, 3)):
        trips.append((week_start + timedelta(days=rng.randint(0, 6)), 'baeckerei'))
    if rng.random() < 0.12:
        trips.append((week_start + timedelta(days=5), 'takko'))
    return trips


def _store(db: Session, chain: str) -> Store:
    name = STORES[chain][0]
    s = db.scalar(select(Store).where(Store.chain == chain, Store.address == f'Hauptstraße 1, {DEMO_CITY}'))
    if s is None:
        s = Store(chain=chain, name=name, address=f'Hauptstraße 1, {DEMO_CITY}')
        db.add(s)
        db.flush()
    return s


def _receipt(db: Session, rng: random.Random, day: date, chain: str, start: date) -> Receipt | None:
    kind = STORES[chain][1]
    big = chain in ('rewe', 'kaufland') and day.weekday() == 5
    pool = [a for a in CATALOGUE if a[4] == kind]
    picked = [a for a in pool if rng.random() < a[5] * (1.0 if big else 0.45 if kind == 'grocery' else 1.0)]
    if not picked:
        picked = [rng.choice(pool)]
    r = Receipt(source='demo', status='done', verified=True, purchase_date=day, date_source='printed',
                purchase_time=time(rng.randint(8, 19), rng.randint(0, 59)), store=_store(db, chain),
                payment_methods=[{'method': rng.choice(['card', 'card', 'cash'])}], review_reasons=[])
    db.add(r)
    total = Decimal(0)
    for pos, (raw, product, category, base, _, _) in enumerate(picked):
        count = 2 if rng.random() < 0.12 else 1
        unit_price = _price(rng, base, day, start)
        line = unit_price * count
        item = ReceiptItem(position=pos, type='product', raw_text=raw, line_total=line, paid_total=line,
                           quantity=Decimal(count) if count > 1 else None, unit_price=unit_price,
                           match_source='user', match_confidence=1.0,
                           product=matching.get_or_create_product(db, product, category, None, 'demo'))
        if kind != 'bakery' and rng.random() < 0.08:
            off = (line * Decimal('0.3')).quantize(Decimal('0.01'))
            item.discounts.append(ItemDiscount(raw_text='Rabatt 30%', amount=-off, percent=30, kind='markdown_sticker'))
            item.paid_total = line - off
        matching.apply_quantities(item, None, None)
        r.items.append(item)
        total += item.paid_total
    if any('6x' in a[0] for a in picked):
        r.items.append(ReceiptItem(position=len(picked), type='deposit', raw_text='Pfand 1,50', line_total=Decimal('1.50'),
                                   paid_total=Decimal('1.50')))
        total += Decimal('1.50')
    r.total = total
    return r


def generate(db: Session, weeks: int = 26, today: date | None = None, seed: int = 7) -> int:
    rng = random.Random(seed)
    today = today or date.today()
    first_monday = today - timedelta(days=today.weekday(), weeks=weeks - 1)
    n = 0
    for w in range(weeks):
        for day, chain in _trips(rng, first_monday + timedelta(weeks=w)):
            if day <= today and _receipt(db, rng, day, chain, first_monday):
                n += 1
    db.commit()
    return n


def clear(db: Session) -> int:
    n = db.execute(delete(Receipt).where(Receipt.source == 'demo')).rowcount
    db.execute(delete(Product).where(Product.source == 'demo',
                                     ~exists().where(ReceiptItem.product_id == Product.id)))
    db.execute(delete(Store).where(Store.address.like(f'%{DEMO_CITY}'),
                                   ~exists().where(Receipt.store_id == Store.id)))
    db.commit()
    return n
