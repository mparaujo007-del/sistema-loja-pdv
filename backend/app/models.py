"""Online store schema. Prices are in BRL cents and stock in whole units."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Computed,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class OrderStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class PaymentMethod(StrEnum):
    PIX = "pix"
    CREDIT_CARD = "credit_card"
    DEBIT_CARD = "debit_card"
    BANK_SLIP = "bank_slip"


def enum_type(enum_class: type[StrEnum], name: str) -> Enum:
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )


def integer_check(column: str, minimum: int = 0) -> CheckConstraint:
    # SQLite INTEGER affinity by itself accepts fractional values.
    return CheckConstraint(
        f"typeof({column}) = 'integer' AND {column} >= {minimum}",
        name=f"{column}_range",
    )


def slug_check() -> CheckConstraint:
    return CheckConstraint(
        "length(slug) > 0 AND slug NOT GLOB '*[^a-z0-9-]*' "
        "AND slug NOT LIKE '-%' AND slug NOT LIKE '%-' AND slug NOT LIKE '%--%'",
        name="valid_slug",
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("length(trim(full_name)) > 0", name="full_name_present"),
        CheckConstraint(
            "length(trim(email)) > 0 AND email = trim(email)", name="valid_email_text"
        ),
        CheckConstraint("length(password_hash) > 0", name="password_hash_present"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(320, collation="NOCASE"), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(
        Boolean(create_constraint=True, name="admin_flag"), server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.current_timestamp()
    )

    cart_items: Mapped[list[CartItem]] = relationship(
        back_populates="user", passive_deletes="all"
    )
    addresses: Mapped[list[Address]] = relationship(
        back_populates="user", passive_deletes="all"
    )
    orders: Mapped[list[Order]] = relationship(
        back_populates="user", passive_deletes="all"
    )


class Address(Base):
    __tablename__ = "addresses"
    __table_args__ = (
        # This pair is referenced by orders to enforce address ownership.
        UniqueConstraint("user_id", "id", name="uq_address_owner"),
        CheckConstraint(
            "length(postal_code) = 8 AND postal_code NOT GLOB '*[^0-9]*'",
            name="postal_code_format",
        ),
        CheckConstraint("state GLOB '[A-Z][A-Z]'", name="state_format"),
        CheckConstraint(
            "length(trim(recipient_name)) > 0 AND length(trim(street)) > 0 "
            "AND length(trim(number)) > 0 AND length(trim(neighborhood)) > 0 "
            "AND length(trim(city)) > 0",
            name="required_fields",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    recipient_name: Mapped[str] = mapped_column(String(150))
    postal_code: Mapped[str] = mapped_column(String(8))
    street: Mapped[str] = mapped_column(String(180))
    number: Mapped[str] = mapped_column(String(20))
    complement: Mapped[str | None] = mapped_column(String(120))
    neighborhood: Mapped[str] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(2))

    user: Mapped[User] = relationship(back_populates="addresses")
    orders: Mapped[list[Order]] = relationship(back_populates="address", viewonly=True)

    def snapshot(self) -> dict[str, str | None]:
        return {
            "recipient_name": self.recipient_name,
            "postal_code": self.postal_code,
            "street": self.street,
            "number": self.number,
            "complement": self.complement,
            "neighborhood": self.neighborhood,
            "city": self.city,
            "state": self.state,
        }


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        slug_check(),
        CheckConstraint("length(trim(name)) > 0", name="name_present"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100, collation="NOCASE"), unique=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)

    products: Mapped[list[Product]] = relationship(
        back_populates="category", passive_deletes="all"
    )


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        slug_check(),
        CheckConstraint("length(trim(name)) > 0", name="name_present"),
        integer_check("price_cents"),
        integer_check("stock"),
        CheckConstraint(
            "promotional_price_cents IS NULL OR "
            "(typeof(promotional_price_cents) = 'integer' "
            "AND promotional_price_cents >= 0 AND promotional_price_cents < price_cents)",
            name="promotional_price_range",
        ),
        Index("ix_catalog", "category_id", "is_active", "name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    slug: Mapped[str] = mapped_column(String(180), unique=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str] = mapped_column(Text, server_default="")
    price_cents: Mapped[int]
    promotional_price_cents: Mapped[int | None]
    stock: Mapped[int] = mapped_column(server_default="0")
    image_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(
        Boolean(create_constraint=True, name="active_flag"), server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.current_timestamp()
    )

    category: Mapped[Category] = relationship(back_populates="products")
    cart_items: Mapped[list[CartItem]] = relationship(
        back_populates="product", passive_deletes="all"
    )
    order_items: Mapped[list[OrderItem]] = relationship(
        back_populates="product", passive_deletes="all"
    )

    @property
    def effective_price_cents(self) -> int:
        if self.promotional_price_cents is not None:
            return self.promotional_price_cents
        return self.price_cents


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "address_id"],
            ["addresses.user_id", "addresses.id"],
            name="fk_order_address_owner",
        ),
        integer_check("subtotal_cents"),
        integer_check("shipping_cents"),
        integer_check("total_cents"),
        Index("ix_customer_orders", "user_id", "created_at"),
        Index("ix_order_queue", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    address_id: Mapped[int] = mapped_column(index=True)
    shipping_address: Mapped[dict[str, str | None]] = mapped_column(
        JSON(none_as_null=True)
    )
    status: Mapped[OrderStatus] = mapped_column(
        enum_type(OrderStatus, "order_status"), server_default="pending"
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(
        enum_type(PaymentMethod, "payment_method")
    )
    subtotal_cents: Mapped[int]
    shipping_cents: Mapped[int] = mapped_column(server_default="0")
    total_cents: Mapped[int] = mapped_column(
        Computed("subtotal_cents + shipping_cents")
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.current_timestamp()
    )

    user: Mapped[User] = relationship(back_populates="orders")
    address: Mapped[Address] = relationship(back_populates="orders", viewonly=True)
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order", passive_deletes="all"
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "product_id", name="uq_order_product"),
        integer_check("quantity", minimum=1),
        integer_check("unit_price_cents"),
        integer_check("line_total_cents"),
        CheckConstraint("length(trim(product_name)) > 0", name="product_name_present"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(160))
    quantity: Mapped[int]
    unit_price_cents: Mapped[int]
    line_total_cents: Mapped[int] = mapped_column(
        Computed("quantity * unit_price_cents")
    )

    order: Mapped[Order] = relationship(back_populates="items")
    product: Mapped[Product] = relationship(back_populates="order_items")


class CartItem(Base):
    """Each signed-in customer has one persistent cart."""

    __tablename__ = "cart_items"
    __table_args__ = (integer_check("quantity", minimum=1),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id"), primary_key=True, index=True
    )
    quantity: Mapped[int]

    user: Mapped[User] = relationship(back_populates="cart_items")
    product: Mapped[Product] = relationship(back_populates="cart_items")
