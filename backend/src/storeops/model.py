"""The synthetic world: stores, products, agents and traffic shape.

Everything is derived from a fixed random seed, so the seeder and the live
generator agree on what each store and product looks like.
"""
from functools import cached_property

import numpy as np
import pyarrow as pa

from .config import settings

# Daily volumes at SCALE=1.0, chain wide.
LINES_PER_DAY = 4_500_000
ORDERS_PER_DAY = 200_000
CONVERSATIONS_PER_DAY = 420_000
N_STORES = 200

# city, state, region, lat, lon, UTC offset (December, so no DST)
METROS = [
    ("Boston", "MA", "Northeast", 42.36, -71.06, -5), ("New York", "NY", "Northeast", 40.73, -73.99, -5),
    ("Philadelphia", "PA", "Northeast", 39.95, -75.17, -5), ("Pittsburgh", "PA", "Northeast", 40.44, -80.0, -5),
    ("Washington", "DC", "Northeast", 38.9, -77.03, -5), ("Buffalo", "NY", "Northeast", 42.89, -78.88, -5),
    ("Atlanta", "GA", "South", 33.75, -84.39, -5), ("Miami", "FL", "South", 25.76, -80.19, -5),
    ("Orlando", "FL", "South", 28.54, -81.38, -5), ("Charlotte", "NC", "South", 35.23, -80.84, -5),
    ("Nashville", "TN", "South", 36.16, -86.78, -6), ("Dallas", "TX", "South", 32.78, -96.8, -6),
    ("Houston", "TX", "South", 29.76, -95.37, -6), ("Austin", "TX", "South", 30.27, -97.74, -6),
    ("New Orleans", "LA", "South", 29.95, -90.07, -6), ("Chicago", "IL", "Midwest", 41.88, -87.63, -6),
    ("Minneapolis", "MN", "Midwest", 44.98, -93.27, -6), ("Detroit", "MI", "Midwest", 42.33, -83.05, -5),
    ("Columbus", "OH", "Midwest", 39.96, -83.0, -5), ("Indianapolis", "IN", "Midwest", 39.77, -86.16, -5),
    ("St. Louis", "MO", "Midwest", 38.63, -90.2, -6), ("Kansas City", "MO", "Midwest", 39.1, -94.58, -6),
    ("Milwaukee", "WI", "Midwest", 43.04, -87.91, -6), ("Omaha", "NE", "Midwest", 41.26, -95.93, -6),
    ("Denver", "CO", "West", 39.74, -104.99, -7), ("Salt Lake City", "UT", "West", 40.76, -111.89, -7),
    ("Phoenix", "AZ", "West", 33.45, -112.07, -7), ("Albuquerque", "NM", "West", 35.08, -106.65, -7),
    ("Los Angeles", "CA", "West", 34.05, -118.24, -8), ("San Diego", "CA", "West", 32.72, -117.16, -8),
    ("San Francisco", "CA", "West", 37.77, -122.42, -8), ("Sacramento", "CA", "West", 38.58, -121.49, -8),
    ("Portland", "OR", "West", 45.52, -122.68, -8), ("Seattle", "WA", "West", 47.61, -122.33, -8),
    ("Las Vegas", "NV", "West", 36.17, -115.14, -8), ("Boise", "ID", "West", 43.62, -116.2, -7),
]

DEPARTMENTS = {
    "Grocery": (["Organic", "Classic", "Family", "Roasted", "Honey"], ["Granola", "Coffee", "Pasta Sauce", "Crackers", "Cereal"], 2, 14),
    "Beverages": (["Sparkling", "Cold Brew", "Citrus", "Zero Sugar", "Tropical"], ["Water", "Tea", "Soda", "Juice", "Energy Drink"], 1, 12),
    "Household": (["Fresh Linen", "Heavy Duty", "Eco", "Lemon", "Ultra"], ["Detergent", "Paper Towels", "Trash Bags", "Dish Soap", "Wipes"], 3, 22),
    "Health": (["Daily", "Maximum", "Gentle", "Kids", "Night"], ["Vitamins", "Pain Relief", "Allergy Tabs", "Bandages", "Cough Syrup"], 4, 28),
    "Beauty": (["Hydrating", "Matte", "Rose", "Charcoal", "Vitamin C"], ["Face Wash", "Lotion", "Shampoo", "Lip Balm", "Serum"], 3, 30),
    "Baby": (["Soft", "Overnight", "Sensitive", "Organic", "Newborn"], ["Diapers", "Baby Wipes", "Formula", "Bottles", "Onesie"], 5, 45),
    "Pet": (["Grain Free", "Chicken", "Salmon", "Senior", "Puppy"], ["Dog Food", "Cat Food", "Treats", "Litter", "Chew Toy"], 4, 50),
    "Electronics": (["Wireless", "Compact", "Pro", "Mini", "Rapid"], ["Earbuds", "Charger", "Speaker", "HDMI Cable", "Power Bank"], 9, 120),
    "Toys": (["Deluxe", "Glow", "Jumbo", "Puzzle", "Adventure"], ["Building Set", "Plush", "Board Game", "Action Kit", "Art Set"], 6, 60),
    "Apparel": (["Cozy", "Slim", "Thermal", "Everyday", "Relaxed"], ["Socks", "Hoodie", "Tee", "Joggers", "Beanie"], 5, 40),
    "Home": (["Ceramic", "Bamboo", "Linen", "Matte Black", "Woven"], ["Mug", "Cutting Board", "Throw Pillow", "Candle", "Storage Bin"], 5, 45),
    "Seasonal": (["Holiday", "Winter", "Festive", "Snowflake", "Peppermint"], ["Lights", "Wrapping Paper", "Ornament", "Cocoa Kit", "Stocking"], 3, 35),
}
SKUS_PER_DEPT = 250

MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]
# Illustrative demo prices, USD per million tokens (input, output). Not a price list.
MODEL_PRICES = np.array([[1.0, 5.0], [3.0, 15.0], [5.0, 25.0]])
MODEL_LATENCY_MS = np.array([450.0, 1100.0, 2300.0])

TOOLS = ["inventory_lookup", "planogram_lookup", "policy_search", "order_status", "price_check", "task_list"]
TOOL_LATENCY_MS = np.array([180.0, 120.0, 350.0, 220.0, 90.0, 110.0])

# name, model index, tool indexes, current and candidate version
AGENTS = [
    ("inventory_assistant", 0, [0, 1], ("1.4", "1.5")),
    ("product_finder", 0, [1, 0], ("2.1", "2.2")),
    ("policy_helper", 1, [2, 2], ("3.0", "3.1")),
    ("order_support", 1, [3, 0], ("1.8", "1.9")),
    ("price_checker", 0, [4, 4], ("1.1", "1.2")),
    ("task_coach", 2, [5, 2], ("0.9", "1.0")),
]

# intent, agent index, share of conversations, base resolution rate, question templates
INTENTS = [
    ("inventory_location", 1, 0.27, 0.78, ["Where is the {p}?", "Which aisle has {p}?", "Guest can't find {p} on the shelf, where is it?", "Is there backstock of {p}?"]),
    ("stock_check", 0, 0.22, 0.91, ["How many {p} do we have on hand?", "Do we have {p} in stock?", "When is the next truck with {p}?"]),
    ("price_question", 4, 0.16, 0.96, ["What is the price of {p}?", "Is {p} on sale this week?", "{p} rang up wrong, what should it be?"]),
    ("return_policy", 2, 0.12, 0.86, ["Can a guest return opened {p}?", "What is the return window for {p}?", "Price match request on {p}, is it allowed?"]),
    ("order_status", 3, 0.13, 0.88, ["Is the pickup order with {p} ready?", "Guest is waiting in drive up for {p}, status?", "Can I substitute {p} on an order?"]),
    ("task_help", 5, 0.10, 0.90, ["How do I zone the {p} section?", "What is my next task after stocking {p}?", "How do I process a damaged {p}?"]),
]

# Relative traffic by local hour of day.
_HOURS = np.arange(25)
_CURVE = np.array([.06, .04, .03, .03, .05, .12, .3, .6, .9, 1.1, 1.3, 1.6, 1.9,
                   1.8, 1.4, 1.35, 1.6, 2.1, 2.2, 1.8, 1.4, 1.0, .5, .2, .06])
_CURVE = _CURVE / _CURVE[:-1].mean()


class World:
    def __init__(self, scale: float | None = None):
        self.scale = settings.scale if scale is None else scale
        rng = np.random.default_rng(42)

        metro = np.concatenate([np.arange(len(METROS)), rng.integers(0, len(METROS), N_STORES - len(METROS))])
        self.store_ids = np.arange(1, N_STORES + 1, dtype=np.uint16)
        self.store_metro = metro
        self.tz = np.array([METROS[m][5] for m in metro])
        self.lat = np.array([METROS[m][3] for m in metro]) + rng.normal(0, 0.35, N_STORES)
        self.lon = np.array([METROS[m][4] for m in metro]) + rng.normal(0, 0.45, N_STORES)
        size = rng.lognormal(0, 0.45, N_STORES)
        self.size = size / size.mean()
        self.adoption = rng.beta(2.2, 2.0, N_STORES) * 0.75 + 0.2  # latent, never stored
        self.associates = (20 + 25 * self.size).astype(np.uint16)

        names, depts, prices = [], [], []
        sizes = ["", " (2-pack)", " (Large)", " (Travel)", " (Value)", " XL", " Refill", " Bundle", " Mini", " Plus"]
        for dept, (adjectives, nouns, low, high) in DEPARTMENTS.items():
            for i in range(SKUS_PER_DEPT):
                names.append(f"{adjectives[i % 5]} {nouns[i // 5 % 5]}{sizes[i // 25]}")
                depts.append(dept)
                prices.append(round(float(rng.uniform(low, high)), 2))
        self.n_skus = len(names)
        self.sku_names, self.sku_depts, self.sku_price = names, depts, np.array(prices, dtype=np.float32)
        self.dept_names = list(DEPARTMENTS)
        self.sku_dept_code = np.repeat(np.arange(len(DEPARTMENTS)), SKUS_PER_DEPT)

        weights = 1.0 / np.arange(1, self.n_skus + 1) ** 0.85
        self.popular = rng.permutation(self.n_skus)  # popular[0] is the best seller (0-based index)
        self.sku_p = np.empty(self.n_skus)
        self.sku_p[self.popular] = weights / weights.sum()
        self.sku_cum = np.cumsum(self.sku_p)
        self.sku_cum[-1] = 1.0

        # Store-to-store variation, so adoption explains much (not all) of the outcomes.
        self.pick_noise = rng.lognormal(0, 0.11, N_STORES)
        self.find_noise = rng.normal(0, 0.022, N_STORES)

    # --- daily volume per store -------------------------------------------------
    @cached_property
    def daily_baskets(self):
        return LINES_PER_DAY * self.scale / 3 * self.size / N_STORES

    @cached_property
    def daily_orders(self):
        return ORDERS_PER_DAY * self.scale * self.size / N_STORES

    @cached_property
    def daily_conversations(self):
        weight = self.associates * (0.1 + self.adoption)
        return CONVERSATIONS_PER_DAY * self.scale * weight / weight.sum()

    def arrivals(self, rng, start: float, end: float, daily: np.ndarray):
        """Poisson arrivals per store in [start, end). Returns (epoch seconds, store index)."""
        steps = np.arange(start, end, 300.0)
        widths = np.minimum(steps + 300.0, end) - steps
        local = (steps + widths / 2)[:, None] + self.tz[None, :] * 3600.0
        rate = np.interp((local % 86400) / 3600, _HOURS, _CURVE)
        day = np.floor(local / 86400)
        weekend = np.isin((day + 4) % 7, (0, 6))  # 0 = Sunday
        rate *= np.where(weekend, 1.25, 1.0) * (1 + 0.02 * np.sin(day * 12.9898))
        counts = rng.poisson(daily[None, :] * rate * widths[:, None] / 86400).ravel()
        cell = np.repeat(np.arange(counts.size), counts)
        step, store = np.divmod(cell, len(daily))
        return steps[step] + rng.random(cell.size) * widths[step], store

    # --- dimension tables -------------------------------------------------------
    def stores_table(self) -> pa.Table:
        return pa.table({
            "store_id": self.store_ids,
            "name": [f"{METROS[m][0]} #{i:03d}" for i, m in zip(self.store_ids, self.store_metro)],
            "city": [METROS[m][0] for m in self.store_metro],
            "state": [METROS[m][1] for m in self.store_metro],
            "region": [METROS[m][2] for m in self.store_metro],
            "lat": self.lat.astype(np.float32),
            "lon": self.lon.astype(np.float32),
            "tz_offset": self.tz.astype(np.int8),
            "size": self.size.astype(np.float32),
            "associates": self.associates,
        })

    def products_table(self) -> pa.Table:
        return pa.table({
            "sku": np.arange(1, self.n_skus + 1, dtype=np.uint32),
            "name": self.sku_names,
            "dept": self.sku_depts,
            "price": self.sku_price,
        })
