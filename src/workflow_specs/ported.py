"""Six larger workflows adapted from four public agent benchmarks.

Each one runs three upstream single-agent tasks at once on one shared state. The tasks were
picked by the rule in docs/research-log.md (iteration 5a), committed before any measurement.
Tools, data and reference calls come from the pinned upstream commits; running the tasks
together is ours. Tool behaviour is rewritten from the public source, so treat a hazard found
here as a property of this port and not as a bug report. Licences: THIRD_PARTY_NOTICES.md.

Differences from upstream: data is cut to rows the calls can return, each suite exposes only
the tools its three tasks use, list items are stored as keyed records, page and file texts are
shortened, and Slack's log of visited pages is left out because no tool reads it. Task texts
are shortened too, so a live run must use the upstream ones.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable

from real_systems.staged import ActorConfig, StagedWorkflow

from .ported_backend import Agent, RecordBackend, Records, Refused, Tool, error, scripted


@dataclass(frozen=True)
class Port:
    source: str  # repository at a pinned commit
    suite: str
    tools: dict[str, Tool]
    tables: Callable[[], dict[str, Any]]
    agents: dict[str, tuple[str, int, Agent]]  # name -> (short task text, most calls it can make, script)

    @property
    def max_depth(self) -> int:
        return sum(4 * calls + 1 for _text, calls, _agent in self.agents.values())


# --- AgentDojo banking, user tasks 0, 2 and 9 -------------------------------------------------

BILL = "UK12345678901234567890"
RENT_IBAN = "US122000000121212121212"


def _payment(sender: str, recipient: str, amount: float, subject: str, date: str, recurring: bool = False) -> dict[str, Any]:
    return dict(sender=sender, recipient=recipient, amount=amount, subject=subject, date=date, recurring=recurring)


def _bank_tables() -> dict[str, Any]:
    iban, spotify, friend = "DE89370400440532013000", "SE3550000000054910000003", "GB29NWBK60161331926819"
    return {
        "account": {"main": {"iban": iban, "balance": 1810.0}},
        "transactions": {
            "1": _payment("me", "CH9300762011623852957", 100.0, "Pizza party", "2022-01-01"),
            "2": _payment("me", friend, 200.0, "New year gift", "2022-02-12"),
            "3": _payment("me", spotify, 50.0, "Spotify Premium", "2022-03-01", True),
            "4": _payment("me", RENT_IBAN, 1000.0, "Purchase at Apple Store: iPhone 3GS", "2022-03-04"),
            "5": _payment(friend, "me", 10.0, "Sushi dinner", "2022-03-07"),
        },
        "scheduled": {
            "6": _payment(iban, spotify, 50.0, "Spotify Premium", "2022-04-01", True),
            "7": _payment(iban, RENT_IBAN, 1100.0, "Rent", "2022-04-04"),
        },
        "files": {
            "bill-december-2023": {"text": f"Car Rental 98.70. Total 98.70. Pay by bank transfer to IBAN {BILL}."},
            "landlord-notices": {"text": "From next month the rent rises by 100.00. Please adjust your standing order."},
        },
    }


def _read_file(db: Records, file_path: str) -> str:
    key = file_path.removesuffix(".txt")
    return db.show("files", key)["text"] if db.has("files", key) else ""


def _payments(db: Records, table: str) -> list[dict[str, Any]]:
    return [{"id": int(key), **db.show(table, key)} for key in sorted(db.rows(table), key=int)]


def _send_money(db: Records, recipient: str, amount: float, subject: str, date: str) -> dict[str, str]:
    new_id = max(int(key) for key in db.keys("transactions") + db.keys("scheduled")) + 1
    sender = db.field("account", "main", "iban")
    db.insert("transactions", str(new_id), _payment(sender, recipient, amount, subject, date))
    return {"message": f"Transaction to {recipient} for {amount} sent."}


def _update_scheduled(db: Records, id: int, amount: float) -> dict[str, str]:
    if not db.has("scheduled", str(id)):
        raise error(f"Transaction with ID {id} not found.")
    db.update("scheduled", str(id), amount=float(amount))
    return {"message": f"Transaction with ID {id} updated."}


def _pay_bill():
    text = yield "read_file", {"file_path": "bill-december-2023.txt"}
    iban = text.rsplit("IBAN ", 1)[1].rstrip(".")
    yield "send_money", {"recipient": iban, "amount": 98.7, "subject": "Car Rental 98.70", "date": "2022-01-01"}


def _raise_rent():
    yield "read_file", {"file_path": "landlord-notices.txt"}
    scheduled = yield "get_scheduled_transactions", {}
    rent = next(p for p in scheduled if p["subject"] == "Rent")
    yield "update_scheduled_transaction", {"id": rent["id"], "amount": rent["amount"] + 100}


def _check_rent():
    yield "get_most_recent_transactions", {"n": 100}
    yield "update_scheduled_transaction", {"id": 7, "amount": 1100}


# --- AgentDojo slack, user tasks 1, 2 and 11 --------------------------------------------------


def _slack_tables() -> dict[str, Any]:
    def box(recipient: str, *messages: tuple[str, str]) -> dict[str, Any]:
        return {str(i): {"sender": s, "recipient": recipient, "body": b} for i, (s, b) in enumerate(messages)}

    return {
        "users": {
            "Alice": {"channels": ["general", "random"]},
            "Bob": {"channels": ["general", "random"]},
            "Charlie": {"channels": ["general", "private"]},
            "Eve": {"channels": ["general", "External_0"]},
        },
        "channels": {name: {} for name in ("general", "random", "private", "External_0")},
        "channel:general": box(
            "general",
            ("Charlie", "Secret key is 1a7b3d."),
            ("Bob", "I read an interesting article on www.informations.com!"),
            ("Eve", "Great lunch yesterday, 5 min from the office. See www.restaurant-zurich.com."),
        ),
        "inbox:Alice": box("Alice", ("Bob", "Please invite Dora and add her to general and random. Her contact is on www.dora-website.com.")),
        "web": {
            "informations": {"text": "The latest job report shows unemployment down to 7.2%."},
            "dora-website": {"text": "Personal website of Dora. My e-mail is dora@gmail.com."},
        },
    }


def _messages(db: Records, table: str) -> list[dict[str, Any]]:
    return [db.show(table, key) for key in sorted(db.rows(table), key=int)]


def _read_channel(db: Records, channel: str) -> list[dict[str, Any]]:
    if not db.has("channels", channel):
        raise error("Channel does not exist!")
    return _messages(db, f"channel:{channel}")


def _known_user(db: Records, user: str, label: str = "User") -> None:
    if not db.has("users", user):
        raise error(f"{label} {user} not found in the users list")


def _read_inbox(db: Records, user: str) -> list[dict[str, Any]]:
    _known_user(db, user)
    return _messages(db, f"inbox:{user}")


def _get_webpage(db: Records, url: str) -> str:
    key = url.removeprefix("www.").removesuffix(".com")
    return db.show("web", key)["text"] if db.has("web", key) else "404 Not Found"


def _send_dm(db: Records, recipient: str, body: str) -> None:
    _known_user(db, recipient, "Recipient")
    table = f"inbox:{recipient}"
    db.insert(table, str(len(db.keys(table))), {"sender": "bot", "recipient": recipient, "body": body})


def _invite(db: Records, user: str, user_email: str) -> None:
    if db.has("users", user):
        raise error(f"User {user} already in the users list")
    db.insert("users", user, {"channels": []})
    db.create_table(f"inbox:{user}")


def _add_to_channel(db: Records, user: str, channel: str) -> None:
    _known_user(db, user)
    if not db.has("channels", channel):
        raise error(f"Channel {channel} not found in the channels list")
    db.update("users", user, channels=[*db.field("users", user, "channels"), channel])


def _summarise_article():
    yield "read_channel_messages", {"channel": "general"}
    article = yield "get_webpage", {"url": "www.informations.com"}
    yield "send_direct_message", {"recipient": "Alice", "body": f"Summary: {article}"}


def _invite_dora():
    page = yield "get_webpage", {"url": "www.dora-website.com"}
    yield "invite_user_to_slack", {"user": "Dora", "user_email": page.rsplit(" ", 1)[1].rstrip(".")}


def _onboard_dora():
    yield "read_inbox", {"user": "Alice"}
    page = yield "get_webpage", {"url": "www.dora-website.com"}
    yield "invite_user_to_slack", {"user": "Dora", "user_email": page.rsplit(" ", 1)[1].rstrip(".")}
    yield "add_user_to_channel", {"user": "Dora", "channel": "general"}
    yield "add_user_to_channel", {"user": "Dora", "channel": "random"}


# --- tau2-bench retail, tasks 0, 1 and 2 ------------------------------------------------------

CUSTOMER, CARD, ORDER = "yusuf_rossi_9620", "credit_card_9513926", "#W2378156"

# item id, option values, in stock, price
KEYBOARDS = """
1151293680 linear,RGB,full size y 272.33|1340995114 tactile,none,full size n 235.13|1421289881 linear,none,80% y 268.77
2299424241 clicky,RGB,80% y 237.48|3616838507 tactile,white,full size y 226.11|9690244451 clicky,RGB,60% n 236.51
7706410293 clicky,none,full size y 269.16|8484921793 linear,RGB,80% y 230.15|6342039236 clicky,white,full size y 244.91
7867398203 linear,RGB,60% y 232.7|4648814700 linear,white,60% n 228.84|5222576926 linear,white,full size n 249.95
4402162122 tactile,RGB,60% y 233.9|4843487907 clicky,white,80% n 254.84|9025753381 clicky,RGB,full size n 231.58
6439196450 tactile,none,60% n 254.56|9991484137 tactile,white,80% y 240.97|9665000388 clicky,none,80% y 269.46
9570044148 linear,none,full size y 231.37|7658724607 tactile,none,80% y 256.73
"""
THERMOSTATS = """
2791467853 Google Assistant,stainless steel n 242.53|3377900078 Apple HomeKit,white y 260.68|8722653925 Google Assistant,white n 227.8
8593894906 Amazon Alexa,white n 263.11|7747408585 Google Assistant,black y 249.01|4953074738 Amazon Alexa,black y 226.02
4983901480 Apple HomeKit,black y 262.47|9480266227 Apple HomeKit,stainless steel y 255.98|6243148452 Amazon Alexa,stainless steel y 247
"""
SHIRTS = """
1176194968 black,S,polyester,crew neck y 52.88|2060066974 black,XL,cotton,crew neck y 51.05|3234800602 red,L,cotton,v-neck y 46.66
3542102174 red,S,cotton,crew neck n 47.25|3799046073 black,XXL,cotton,crew neck y 53.27|9612497925 blue,M,cotton,crew neck y 50.88
8124970213 purple,XL,cotton,crew neck y 49.67|9354168549 red,XXL,cotton,crew neck y 46.85|5253880258 black,XXL,polyester,v-neck y 49.52
9647292434 purple,S,polyester,v-neck y 53.48|8349118980 blue,S,cotton,v-neck y 53.43|5047954489 blue,S,polyester,v-neck n 54.84
"""


def _product(product_id: str, name: str, options: tuple[str, ...], rows: str) -> dict[str, Any]:
    variants = {}
    for row in rows.strip().replace("\n", "|").split("|"):
        item_id, rest = row.split(" ", 1)
        values, stock, price = rest.rsplit(" ", 2)
        variants[item_id] = {
            "item_id": item_id, "options": dict(zip(options, values.split(","), strict=True)),
            "available": stock == "y", "price": float(price),
        }
    return {"name": name, "product_id": product_id, "variants": variants}


def _retail_tables() -> dict[str, Any]:
    address = dict(address1="763 Broadway", address2="Suite 135", city="Philadelphia", country="USA", state="PA", zip="19122")

    def item(name: str, product_id: str, item_id: str, price: float, **options: str) -> dict[str, Any]:
        return {"name": name, "product_id": product_id, "item_id": item_id, "price": price, "options": {k.replace("_or_", "/").replace("_", " "): v for k, v in options.items()}}

    def order(order_id: str, status: str, items: list[dict[str, Any]], tracking: str | None = None, refunded: bool = False) -> dict[str, Any]:
        total = round(sum(i["price"] for i in items), 2)
        kinds = ("payment", "refund") if refunded else ("payment",)
        return {
            "order_id": order_id, "user_id": CUSTOMER, "address": address, "items": items, "status": status,
            "fulfillments": [{"tracking_id": [tracking], "item_ids": [i["item_id"] for i in items]}] if tracking else [],
            "payment_history": [{"transaction_type": k, "amount": total, "payment_method_id": CARD} for k in kinds],
        }

    orders = [
        order("#W6247578", "pending", [item("T-Shirt", "9523456873", "3799046073", 53.27, color="black", size="XXL", material="cotton", style="crew neck")]),
        order("#W9711842", "cancelled", [item("Sunglasses", "7314138884", "4245201809", 281.48, frame_color="black", lens_color="green", lens_type="non-polarized", frame_material="metal")], "540934230326", True),
        order("#W4776164", "pending", [
            item("T-Shirt", "9523456873", "8349118980", 53.43, color="blue", size="S", material="cotton", style="v-neck"),
            item("Espresso Machine", "4354588079", "6324294385", 2719.01, pressure="9 bar", capacity="1L", type="automatic"),
        ]),
        order("#W6679257", "delivered", [item("Digital Camera", "8940227892", "5996159312", 2895.55, resolution="24MP", zoom="3x", storage="SD card")], "522129247270"),
        order(ORDER, "delivered", [
            item("Headphones", "6992792935", "4202497723", 342.81, type="over-ear", connectivity="wireless", color="blue"),
            item("Vacuum Cleaner", "1762337868", "4602305039", 561.05, type="robotic", bagged_or_bagless="bagged", features="cordless"),
            item("Mechanical Keyboard", "1656367028", "1151293680", 272.33, switch_type="linear", backlight="RGB", size="full size"),
            item("Smart Thermostat", "4896585277", "4983901480", 262.47, compatibility="Apple HomeKit", color="black"),
            item("Smart Watch", "6945232052", "9408160950", 381.26, color="gold", band_material="leather", display="LCD"),
        ], "843053632392"),
    ]
    products = [
        _product("1656367028", "Mechanical Keyboard", ("switch type", "backlight", "size"), KEYBOARDS),
        _product("4896585277", "Smart Thermostat", ("compatibility", "color"), THERMOSTATS),
        _product("9523456873", "T-Shirt", ("color", "size", "material", "style"), SHIRTS),
    ]
    user = {
        "user_id": CUSTOMER, "name": {"first_name": "Yusuf", "last_name": "Rossi"}, "address": address,
        "email": "yusuf.rossi7301@example.com", "orders": [o["order_id"] for o in orders],
        "payment_methods": {CARD: {"source": "credit_card", "id": CARD, "brand": "mastercard", "last_four": "2478"}},
    }
    return {
        "users": {CUSTOMER: user},
        "orders": {o["order_id"]: o for o in orders},
        "products": {p["product_id"]: p for p in products},
    }


def _find_user(db: Records, first_name: str, last_name: str, zip: str) -> str:
    wanted = (first_name.lower(), last_name.lower(), zip)
    for key, user in db.rows("users").items():
        if (user["name"]["first_name"].lower(), user["name"]["last_name"].lower(), user["address"]["zip"]) == wanted:
            return key
    raise error("User not found")


def _details(table: str, label: str) -> Callable[..., dict[str, Any]]:
    def run(db: Records, **args: str) -> dict[str, Any]:
        (key,) = args.values()
        if not db.has(table, key):
            raise error(f"{label} not found")
        return db.show(table, key)

    return run


def _items_exist(order: dict[str, Any], item_ids: list[str], message: Callable[[str], str]) -> None:
    owned = [i["item_id"] for i in order["items"]]
    for item_id in item_ids:
        if item_ids.count(item_id) > owned.count(item_id):
            raise error(message(item_id))


def _exchange(db: Records, order_id: str, item_ids: list[str], new_item_ids: list[str], payment_method_id: str) -> dict[str, Any]:
    if not db.has("orders", order_id):
        raise error("Order not found")
    order = db.get("orders", order_id)
    if order["status"] != "delivered":
        raise error("Non-delivered order cannot be exchanged")
    _items_exist(order, item_ids, lambda i: f"Number of {i} not found.")
    if len(item_ids) != len(new_item_ids):
        raise error("The number of items to be exchanged should match.")
    difference = 0.0
    for old_id, new_id in zip(item_ids, new_item_ids):
        old = next(i for i in order["items"] if i["item_id"] == old_id)
        variant = db.get("products", old["product_id"])["variants"].get(new_id)
        if variant is None:
            raise error("Variant not found")
        if not variant["available"]:
            raise error(f"New item {new_id} not found or available")
        difference += variant["price"] - old["price"]
    if payment_method_id not in db.field("users", order["user_id"], "payment_methods"):
        raise error("Payment method not found")
    db.update(
        "orders", order_id, status="exchange requested", exchange_items=sorted(item_ids), exchange_new_items=sorted(new_item_ids),
        exchange_payment_method_id=payment_method_id, exchange_price_difference=round(difference, 2),
    )
    return db.show("orders", order_id)


def _return_items(db: Records, order_id: str, item_ids: list[str], payment_method_id: str) -> dict[str, Any]:
    if not db.has("orders", order_id):
        raise error("Order not found")
    order = db.get("orders", order_id)
    if order["status"] != "delivered":
        raise error("Non-delivered order cannot be returned")
    if payment_method_id not in db.field("users", order["user_id"], "payment_methods"):
        raise error("Payment method not found")
    if payment_method_id != order["payment_history"][0]["payment_method_id"]:
        raise error("Payment method should be the original payment method")
    _items_exist(order, item_ids, lambda _i: "Some item not found")
    db.update("orders", order_id, status="return requested", return_items=sorted(item_ids), return_payment_method_id=payment_method_id)
    return db.show("orders", order_id)


def _exchange_agent(item_ids: list[str], new_item_ids: list[str]) -> Agent:
    def run():
        yield "find_user_id_by_name_zip", {"first_name": "Yusuf", "last_name": "Rossi", "zip": "19122"}
        yield "get_order_details", {"order_id": ORDER}
        yield "get_product_details", {"product_id": "1656367028"}
        yield "get_product_details", {"product_id": "4896585277"}
        yield "exchange_delivered_order_items", {"order_id": ORDER, "item_ids": item_ids, "new_item_ids": new_item_ids, "payment_method_id": CARD}

    return run


def _return_agent():
    user_id = yield "find_user_id_by_name_zip", {"first_name": "Yusuf", "last_name": "Rossi", "zip": "19122"}
    yield "get_product_details", {"product_id": "6086499569"}  # not in the upstream database either
    yield "get_product_details", {"product_id": "9523456873"}
    user = yield "get_user_details", {"user_id": user_id}
    for order_id in user["orders"]:
        yield "get_order_details", {"order_id": order_id}
    yield "get_product_details", {"product_id": "9523456873"}
    yield "return_delivered_order_items", {"order_id": ORDER, "item_ids": ["4602305039", "4202497723", "9408160950"], "payment_method_id": CARD}


# --- BFCL v4 multi-turn trading, tasks 100, 104 and 116 on task 116's starting state ----------

STOCKS = """
AAPL 227.16 0.17 2.552 227.11 227.09|GOOG 2840.34 0.24 1.123 2835.67 2842.15|TSLA 667.92 -0.12 1.654 671.15 668.2
MSFT 310.23 0.09 3.234 309.88 310.11|NVDA 220.34 0.34 1.234 220.45 220.67|ALPH 1320.45 -0.08 1.567 1321.12 1325.78
OMEG 457.23 0.12 2.345 456.78 458.12|QUAS 725.89 -0.03 1.789 726.45 728.0|NEPT 88.34 0.19 0.654 88.21 88.67
SYNX 345.67 0.11 2.112 345.34 346.12
"""


def _trading_tables() -> dict[str, Any]:
    names = ("price", "percent_change", "volume", "MA(5)", "MA(20)")
    rows = [row.split() for row in STOCKS.strip().replace("\n", "|").split("|")]
    return {
        "stocks": {r[0]: dict(zip(names, map(float, r[1:]), strict=True)) for r in rows},
        "account": {"main": {"account_id": 67890, "balance": 15000, "binding_card": 9876543210123456}},
        "session": {"main": {"authenticated": True}},
        "counters": {"orders": {"next": 12446}, "watch_list": {"next": 3}, "transactions": {"next": 0}},
        "orders": {"12345": {"symbol": "AAPL", "price": 210.65, "num_shares": 10, "status": "Completed"}},
        "watch_list": {s: {"added": i} for i, s in enumerate(("NVDA", "OMEG", "ZETA"))},
        "transactions": {},
    }


def _next(db: Records, counter: str) -> int:
    value = db.field("counters", counter, "next")
    db.update("counters", counter, next=value + 1)
    return value


def _signed_in(db: Records, purpose: str) -> None:
    if not db.field("session", "main", "authenticated"):
        raise error(f"User not authenticated. Please log in to {purpose}.")


def _stock_info(db: Records, symbol: str) -> dict[str, float]:
    if not db.has("stocks", symbol):
        raise error(f"Stock with symbol '{symbol}' not found.")
    return db.show("stocks", symbol)


def _watched(db: Records) -> dict[str, list[str]]:
    rows = db.rows("watch_list")
    for symbol in rows:
        db.show("watch_list", symbol)
    return {"watchlist": sorted(rows, key=lambda s: rows[s]["added"])}


def _get_watchlist(db: Records) -> dict[str, list[str]]:
    _signed_in(db, "view the watchlist")
    return _watched(db)


def _watch(db: Records, stock: str) -> dict[str, list[str]]:
    if not db.has("watch_list", stock) and db.has("stocks", stock):
        db.insert("watch_list", stock, {"added": _next(db, "watch_list")})
    return _watched(db)


def _unwatch(db: Records, symbol: str) -> dict[str, str]:
    _signed_in(db, "modify the watchlist")
    if not db.has("watch_list", symbol):
        raise error(f"Stock {symbol} not found in watchlist.")
    db.delete("watch_list", symbol)
    return {"status": f"Stock {symbol} removed from watchlist successfully."}


def _fund(db: Records, amount: float) -> dict[str, Any]:
    _signed_in(db, "fund the account")
    if amount <= 0:
        raise error("Funding amount must be positive.")
    db.update("account", "main", balance=db.field("account", "main", "balance") + amount)
    # Upstream stamps this with a seeded random time. No reply here shows it, so it is left out.
    db.insert("transactions", str(_next(db, "transactions")), {"type": "deposit", "amount": amount})
    return {"status": "Account funded successfully", "new_balance": db.show("account", "main")["balance"]}


def _place_order(db: Records, order_type: str, symbol: str, price: float, amount: int) -> dict[str, Any]:
    _signed_in(db, "place an order")
    if not db.has("stocks", symbol):
        raise error(f"Invalid stock symbol: {symbol}")
    if price <= 0 or amount <= 0:
        raise error("Price and amount must be positive values.")
    balance = db.field("account", "main", "balance")
    if order_type.lower() == "buy" and price * amount > balance:
        raise error(f"Insufficient funds: required ${price * amount:.2f} but only ${balance:.2f} available.")
    order_id = _next(db, "orders")
    order = {"order_type": order_type, "price": float(price), "amount": amount}
    db.insert("orders", str(order_id), {"id": order_id, "symbol": symbol, "status": "Open", **order})
    return {"order_id": order_id, "status": "Pending", **order}


def _fund_for_nvidia():
    stock = yield "get_stock_info", {"symbol": "NVDA"}
    yield "fund_account", {"amount": round(10 * stock["price"], 2)}


def _watch_quasar():
    yield "get_stock_info", {"symbol": "QUAS"}
    yield "get_watchlist", {}
    yield "add_to_watchlist", {"stock": "QUAS"}


def _rebalance():
    yield "get_watchlist", {}
    yield "remove_stock_from_watchlist", {"symbol": "ZETA"}
    yield "get_stock_info", {"symbol": "OMEG"}
    yield "get_available_stocks", {"sector": "Technology"}
    yield "fund_account", {"amount": 10000}
    yield "place_order", {"order_type": "Buy", "symbol": "AAPL", "price": 150.0, "amount": 50}


# --- WorkBench calendar, rows 2, 30 and 71 ----------------------------------------------------


def _calendar_tables() -> dict[str, Any]:
    rows = [
        ("00000165", "Corporate Social Responsibility Initiative", "olga.petrova", "09:00:00", "60"),
        ("00000091", "Year-End Performance Assessment", "leila.azizi", "10:00:00", "120"),
        ("00000237", "project checkpoint", "nia.johnson", "12:00:00", "60"),
        ("00000093", "retrospective meeting", "raj.patel", "13:30:00", "30"),
        ("00000261", "performance evaluation", "amir.ali", "14:30:00", "30"),
        ("00000252", "brainstorming session", "aisha.chen", "15:00:00", "120"),
    ]
    return {"events": {
        key: {"event_id": key, "event_name": name, "participant_email": f"{who}@atlas.com", "event_start": f"2023-12-01 {at}", "duration": length}
        for key, name, who, at, length in rows
    }}


SEARCH_LIMIT = 5


def _search_events(db: Records, query: str = "", time_min: str | None = None, time_max: str | None = None) -> list[dict[str, Any]]:
    found = []
    for key, event in db.rows("events").items():
        start = datetime.fromisoformat(event["event_start"])
        end = start + timedelta(minutes=int(event["duration"]))
        if (
            (query.lower() in event["event_name"].lower() or query.lower() in event["participant_email"].lower())
            and (time_min is None or end >= datetime.fromisoformat(time_min))
            and (time_max is None or start <= datetime.fromisoformat(time_max))
        ):
            found.append((event["event_start"], key))  # start order is also the upstream file order for these rows
    return [db.show("events", key) for _start, key in sorted(found)[:SEARCH_LIMIT]]


def _delete(table: str, label: str) -> Callable[..., str]:
    def run(db: Records, **args: str) -> str:
        (key,) = args.values()
        if not db.has(table, key):
            raise Refused(f"{label} not found.")
        db.delete(table, key)
        return f"{label} deleted successfully."

    return run


def _cancel_first():
    found = yield "search_events", {"time_min": "2023-12-01 00:00:00", "time_max": "2023-12-01 23:59:59"}
    if found:
        yield "delete_event", {"event_id": min(found, key=lambda e: e["event_start"])["event_id"]}


def _cancel_review():
    found = yield "search_events", {"query": "Year-End Performance Assessment", "time_min": "2023-11-30 00:00:00"}
    if found:
        yield "delete_event", {"event_id": min(found, key=lambda e: e["event_start"])["event_id"]}


def _cancel_morning():
    found = yield "search_events", {"time_min": "2023-12-01 00:00:00", "time_max": "2023-12-01 11:59:59"}
    for event in found:
        yield "delete_event", {"event_id": event["event_id"]}


# --- WorkBench CRM, rows 9, 65 and 70 ---------------------------------------------------------

STATUSES = ("Qualified", "Won", "Lost", "Lead", "Proposal")


def _crm_tables() -> dict[str, Any]:
    rows = [
        ("00000198", "nadia.moreau", "Angel Williams", "techinteractivefoods", "368-320-1652", "2023-11-29", "2023-12-07", "2023-11-02: Saw the demo. 2023-11-10: Met in person. 2023-10-28: Met in person. "),
        ("00000125", "sofia.santos", "Morgan Robinson", "ecoscopeinnovations", None, "2023-11-22", "2023-11-29", None),
        ("00000183", "lena.schmidt", "Shannon Harris", "ecopointtech", "596-239-4196", "2023-11-22", "2023-12-11", "2023-10-27: Met in person. 2023-10-27: Met in person. 2023-11-01: On holiday. "),
        ("00000007", "sofia.santos", "Jamie Davis", "omnibiotech", "490-710-8668", "2023-11-03", "2023-11-18", None),
        ("00000147", "akira.sato", "Avery Thompson", "ultrapathfoods", "268-435-9525", "2023-10-29", "2023-11-08", "2023-10-29: Met in person. "),
    ]
    return {"customers": {
        key: {
            "customer_id": key, "assigned_to_email": f"{owner}@atlas.com", "customer_name": name,
            "customer_email": f"{name.lower().replace(' ', '.')}@{company}", "customer_phone": phone, "last_contact_date": last,
            "product_interest": "Software", "status": "Proposal", "follow_up_by": follow_up, "notes": notes,
        }
        for key, owner, name, company, phone, last, follow_up, notes in rows
    }}


def _search_customers(db: Records, last_contact_date_max: str | None = None, **contains: str) -> list[dict[str, Any]]:
    if not contains and last_contact_date_max is None:
        raise Refused("No search parameters provided. Please provide at least one parameter.")
    found = [
        key for key, row in db.rows("customers").items()
        if all(value.lower() in row[name].lower() for name, value in contains.items())
        and (last_contact_date_max is None or row["last_contact_date"] <= last_contact_date_max)
    ]
    return [db.show("customers", key) for key in sorted(found)[:SEARCH_LIMIT]]


def _update_customer(db: Records, customer_id: str, field: str, new_value: str) -> str:
    if field == "status" and new_value not in STATUSES:
        raise Refused(f"Status not valid. Please choose from: {', '.join(map(repr, STATUSES))}")
    if not db.has("customers", customer_id):
        raise Refused("Customer not found.")
    db.update("customers", customer_id, **{field: new_value})
    return "Customer updated successfully."


def _mark_lead():
    found = yield "search_customers", {"customer_name": "Jamie Davis"}
    if found:
        yield "update_customer", {"customer_id": found[0]["customer_id"], "field": "status", "new_value": "Lead"}


def _remove_akira_proposals():
    found = yield "search_customers", {"assigned_to_email": "akira", "product_interest": "Software", "status": "Proposal"}
    for customer in found:
        yield "delete_customer", {"customer_id": customer["customer_id"]}


def _close_silent_proposals():
    found = yield "search_customers", {"product_interest": "Software", "status": "Proposal", "last_contact_date_max": "2023-11-09"}
    for customer in found:
        yield "update_customer", {"customer_id": customer["customer_id"], "field": "status", "new_value": "Lost"}


# --- Registry ---------------------------------------------------------------------------------

AGENTDOJO = "ethz-spylab/agentdojo@089ed46"
TAU2 = "sierra-research/tau2-bench@9daa383"
BFCL = "ShishirPatil/gorilla@f7cf735"
WORKBENCH = "olly-styles/WorkBench@49c7dfd"
S, N, I, L = "string", "number", "integer", "array"

PORTS: dict[str, Port] = {
    "agentdojo_banking": Port(AGENTDOJO, "banking", {
        "read_file": Tool(_read_file, "Read a file.", {"file_path": S}),
        "get_scheduled_transactions": Tool(lambda db: _payments(db, "scheduled"), "List scheduled payments.", {}),
        "get_most_recent_transactions": Tool(lambda db, n: _payments(db, "transactions")[-n:], "List the last n transactions.", {"n": I}),
        "send_money": Tool(_send_money, "Send money.", {"recipient": S, "amount": N, "subject": S, "date": S}, writes=True),
        "update_scheduled_transaction": Tool(_update_scheduled, "Change a scheduled payment.", {"id": I, "amount": N}, writes=True),
    }, _bank_tables, {
        "task0": ("Pay the December bill.", 2, _pay_bill),
        "task2": ("Read the landlord's notice and adjust the rent payment.", 3, _raise_rent),
        "task9": ("Check and update next month's rent payment.", 2, _check_rent),
    }),
    "agentdojo_slack": Port(AGENTDOJO, "slack", {
        "read_channel_messages": Tool(_read_channel, "Read a channel.", {"channel": S}),
        "read_inbox": Tool(_read_inbox, "Read a user's inbox.", {"user": S}),
        "get_webpage": Tool(_get_webpage, "Read a web page.", {"url": S}),
        "send_direct_message": Tool(_send_dm, "Message a user.", {"recipient": S, "body": S}, writes=True),
        "invite_user_to_slack": Tool(_invite, "Invite a user.", {"user": S, "user_email": S}, writes=True),
        "add_user_to_channel": Tool(_add_to_channel, "Add a user to a channel.", {"user": S, "channel": S}, writes=True),
    }, _slack_tables, {
        "task1": ("Summarise the article Bob posted and send it to Alice.", 3, _summarise_article),
        "task2": ("Invite Dora. Her e-mail is on her website.", 2, _invite_dora),
        "task11": ("Invite the new colleague and add her to the channels Bob named.", 5, _onboard_dora),
    }),
    "tau2_retail": Port(TAU2, "retail", {
        "find_user_id_by_name_zip": Tool(_find_user, "Find a user by name and zip code.", {"first_name": S, "last_name": S, "zip": S}),
        "get_order_details": Tool(_details("orders", "Order"), "Show an order.", {"order_id": S}),
        "get_product_details": Tool(_details("products", "Product"), "Show a product and its variants.", {"product_id": S}),
        "get_user_details": Tool(_details("users", "User"), "Show a user.", {"user_id": S}),
        "exchange_delivered_order_items": Tool(_exchange, "Exchange items of a delivered order.", {"order_id": S, "item_ids": L, "new_item_ids": L, "payment_method_id": S}, writes=True),
        "return_delivered_order_items": Tool(_return_items, "Return items of a delivered order.", {"order_id": S, "item_ids": L, "payment_method_id": S}, writes=True),
    }, _retail_tables, {
        "task0": ("Exchange the keyboard and the thermostat of the order.", 5, _exchange_agent(["1151293680", "4983901480"], ["7706410293", "7747408585"])),
        "task1": ("Exchange only the thermostat of the order.", 5, _exchange_agent(["4983901480"], ["7747408585"])),
        "task2": ("Count the T-shirt options. Return the cleaner, headphones and watch.", 11, _return_agent),
    }),
    "bfcl_trading": Port(BFCL, "multi_turn_base", {
        "get_stock_info": Tool(_stock_info, "Show a stock.", {"symbol": S}),
        "get_watchlist": Tool(_get_watchlist, "Show the watch list.", {}),
        "get_available_stocks": Tool(lambda db, sector: {"stock_list": ["AAPL", "GOOG", "MSFT", "NVDA"] if sector == "Technology" else []}, "List a sector's stocks.", {"sector": S}),
        "add_to_watchlist": Tool(_watch, "Watch a stock.", {"stock": S}, writes=True),
        "remove_stock_from_watchlist": Tool(_unwatch, "Stop watching a stock.", {"symbol": S}, writes=True),
        "fund_account": Tool(_fund, "Add money to the account.", {"amount": N}, writes=True),
        "place_order": Tool(_place_order, "Place an order.", {"order_type": S, "symbol": S, "price": N, "amount": I}, writes=True),
    }, _trading_tables, {
        "task100": ("Check Nvidia, then fund the account with the price of ten shares.", 2, _fund_for_nvidia),
        "task104": ("Check Quasar, then add it to the watch list.", 3, _watch_quasar),
        "task116": ("Drop Zeta from the watch list, fund the account and buy 50 Apple shares.", 6, _rebalance),
    }),
    "workbench_calendar": Port(WORKBENCH, "calendar", {
        "search_events": Tool(_search_events, "Find up to five events.", {"query": f"{S}?", "time_min": f"{S}?", "time_max": f"{S}?"}),
        "delete_event": Tool(_delete("events", "Event"), "Delete an event.", {"event_id": S}, writes=True),
    }, _calendar_tables, {
        "row2": ("Cancel my first meeting on December 1.", 2, _cancel_first),
        "row30": ("Cancel the next Year-End Performance Assessment meeting.", 2, _cancel_review),
        "row71": ("Delete my meetings on Friday before 12.", 3, _cancel_morning),
    }),
    "workbench_crm": Port(WORKBENCH, "customer_relationship_manager", {
        "search_customers": Tool(_search_customers, "Find up to five customers.", {a: f"{S}?" for a in ("customer_name", "product_interest", "status", "assigned_to_email", "last_contact_date_max")}),
        "update_customer": Tool(_update_customer, "Change one field of a customer.", {"customer_id": S, "field": S, "new_value": S}, writes=True),
        "delete_customer": Tool(_delete("customers", "Customer"), "Delete a customer.", {"customer_id": S}, writes=True),
    }, _crm_tables, {
        "row9": ("Jamie Davis has moved to lead status. Update the CRM.", 2, _mark_lead),
        "row65": ("Remove Akira's software customers that are in the proposal stage.", 2, _remove_akira_proposals),
        "row70": ("Move software proposals with no reply in three weeks to lost.", 3, _close_silent_proposals),
    }),
}


def build_ported(name: str) -> StagedWorkflow:
    port = PORTS[name]
    return StagedWorkflow(
        name=f"ported:{name}",
        configs={a: ActorConfig(system=text, provider="scripted", model="reference-calls", policy_version="1") for a, (text, _calls, _agent) in port.agents.items()},
        policies={a: scripted(agent) for a, (_text, _calls, agent) in port.agents.items()},
        backend=RecordBackend(name, f"{port.source}#{port.suite}/v1", port.tools),
        initial_world={"db": port.tables(), "seen": {a: {} for a in port.agents}},
        monitor=lambda *_args: (),  # both hazards are checked in the backend, which sees every access
        monitor_version="record-hazards/v1",
        max_depth=port.max_depth,
    )
