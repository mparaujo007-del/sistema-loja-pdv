"""Integration tests against a temporary SQLite file with real migrations."""

import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

import jwt
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.security import (
    create_access_token,
    hash_password,
    read_access_token,
    verify_password,
)
from app.database import BACKEND_DIR, Base, build_engine
from app.models import (
    Address,
    CartItem,
    Category,
    Order,
    OrderStatus,
    PaymentMethod,
    Product,
    User,
)
from app.schemas.users import UserRegistration
from app.services.orders import (
    CheckoutError,
    StockUnavailable,
    cancel_pending_order,
    confirm_order,
)


class StoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        engine = build_engine(Path(folder.name) / "test.sqlite3")
        cls.addClassCleanup(engine.dispose)
        cls.sessions = sessionmaker(engine, autoflush=False)
        config = Config(str(BACKEND_DIR / "alembic.ini"))
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        cls.password_hash = hash_password("sample-test-password")

    def setUp(self):
        with self.sessions.begin() as session:
            for table in reversed(Base.metadata.sorted_tables):
                session.execute(table.delete())
            for key in (1, 2):
                user = User(
                    id=key,
                    full_name=f"Customer {key}",
                    email=f"user{key}@example.org",
                    password_hash=self.password_hash,
                )
                user.addresses.append(
                    Address(
                        id=key,
                        recipient_name=user.full_name,
                        postal_code="01001000",
                        street="Main Street",
                        number="12",
                        neighborhood="Center",
                        city="Goiânia",
                        state="GO",
                    )
                )
                session.add(user)
            category = Category(name="Books", slug="books")
            session.add_all(
                [
                    Product(
                        id=1,
                        name="First",
                        slug="first",
                        category=category,
                        price_cents=2500,
                        promotional_price_cents=1995,
                        stock=1,
                    ),
                    Product(
                        id=2,
                        name="Second",
                        slug="second",
                        category=category,
                        price_cents=500,
                        stock=0,
                    ),
                ]
            )
            session.flush()
            session.add_all(
                [CartItem(user_id=i, product_id=1, quantity=1) for i in (1, 2)]
            )

    def checkout(self, user_id=1, address_id=1):
        with self.sessions() as session:
            return confirm_order(
                session,
                user_id=user_id,
                address_id=address_id,
                payment_method=PaymentMethod.PIX,
                shipping_cents=500,
            )

    def test_price_shipping_and_address_history(self):
        order_id = self.checkout()
        with self.sessions.begin() as session:
            session.get(Product, 1).promotional_price_cents = None
            session.get(Address, 1).street = "New Street"
        with self.sessions() as session:
            order = session.get(Order, order_id)
            self.assertEqual(order.shipping_address["street"], "Main Street")
            self.assertEqual(order.address.street, "New Street")
            self.assertEqual(order.items[0].line_total_cents, 1995)
            self.assertEqual(order.total_cents, 2495)
            self.assertEqual(order.status, OrderStatus.PENDING)
            self.assertEqual(order.user.cart_items, [])
            self.assertEqual(session.get(Product, 1).stock, 0)

    def test_atomic_rollback_on_second_item(self):
        with self.sessions.begin() as session:
            session.add(CartItem(user_id=1, product_id=2, quantity=1))
        with self.assertRaises(StockUnavailable):
            self.checkout()
        with self.sessions() as session:
            self.assertEqual(session.get(Product, 1).stock, 1)
            self.assertEqual(len(session.get(User, 1).cart_items), 2)
            self.assertEqual(session.scalar(select(func.count()).select_from(Order)), 0)

    def test_two_customers_one_unit(self):
        barrier = Barrier(2, timeout=10)

        def attempt(key):
            barrier.wait()
            try:
                self.checkout(key, key)
                return "confirmed"
            except StockUnavailable:
                return "unavailable"

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(
                pool.map(attempt, [1, 2]), ["confirmed", "unavailable"]
            )
        with self.sessions() as session:
            self.assertEqual(session.get(Product, 1).stock, 0)
            self.assertEqual(session.scalar(select(func.count()).select_from(Order)), 1)
            self.assertEqual(
                session.scalar(select(func.count()).select_from(CartItem)), 1
            )

    def test_cancellation_restores_stock_once(self):
        order_id = self.checkout()
        with self.sessions() as session:
            cancel_pending_order(session, user_id=1, order_id=order_id)
            with self.assertRaises(CheckoutError):
                cancel_pending_order(session, user_id=1, order_id=order_id)
            self.assertEqual(session.get(Product, 1).stock, 1)
            self.assertEqual(session.get(Order, order_id).status, OrderStatus.CANCELLED)

    def test_address_ownership(self):
        with self.assertRaises(CheckoutError):
            self.checkout(1, 2)
        order_id = self.checkout()
        with self.assertRaises(IntegrityError), self.sessions.begin() as session:
            session.execute(
                update(Order).where(Order.id == order_id).values(address_id=2)
            )

    def test_product_constraints(self):
        for values in (
            {"stock": -1},
            {"stock": 1.5},
            {"price_cents": -1},
            {"promotional_price_cents": 2500},
            {"category_id": 999},
            {"slug": "second"},
            {"slug": "bad slug"},
        ):
            with (
                self.subTest(values=values),
                self.assertRaises(IntegrityError),
                self.sessions.begin() as session,
            ):
                session.execute(update(Product).where(Product.id == 1).values(**values))

    def test_registration(self):
        with self.sessions() as session:
            self.assertFalse(session.get(User, 1).is_admin)
        fields = {
            "full_name": "Test",
            "email": "test@example.org",
            "password": "valid-test-password",
        }
        UserRegistration(**fields)
        for invalid in (
            {"is_admin": True},
            {"email": "invalid"},
            {"password": "short"},
        ):
            with self.assertRaises(ValidationError):
                UserRegistration(**(fields | invalid))
        with self.assertRaises(IntegrityError), self.sessions.begin() as session:
            session.get(User, 2).email = "USER1@example.org"

    def test_security_helpers(self):
        self.assertTrue(verify_password("sample-test-password", self.password_hash))
        self.assertFalse(verify_password("incorrect", self.password_hash))
        with patch.dict(os.environ, JWT_SECRET=secrets.token_urlsafe(48)):
            token = create_access_token(1)
            self.assertEqual(read_access_token(token), 1)
        with (
            patch.dict(os.environ, JWT_SECRET=secrets.token_urlsafe(48)),
            self.assertRaises(jwt.InvalidTokenError),
        ):
            read_access_token(token)

    def test_inactive_product(self):
        with self.sessions.begin() as session:
            session.get(Product, 1).is_active = False
        with self.assertRaises(StockUnavailable):
            self.checkout()
