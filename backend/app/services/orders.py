"""Checkout transaction boundaries for a signed-in customer's cart."""

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models import (
    Address,
    CartItem,
    Order,
    OrderItem,
    OrderStatus,
    PaymentMethod,
    Product,
)


class CheckoutError(Exception):
    """The order cannot be confirmed with the supplied data."""


class StockUnavailable(CheckoutError):
    """An item is inactive or does not have enough available units."""


def confirm_order(
    session: Session,
    *,
    user_id: int,
    address_id: int,
    payment_method: PaymentMethod,
    shipping_cents: int,
) -> int:
    """Use a fresh session, an authenticated user ID and a server-side shipping quote."""
    if type(shipping_cents) is not int or shipping_cents < 0:
        raise CheckoutError("Invalid shipping quote")

    with session.begin():
        # A write first serializes competing checkouts. Rollback restores the cart.
        cart = session.execute(
            delete(CartItem)
            .where(CartItem.user_id == user_id)
            .returning(CartItem.product_id, CartItem.quantity)
        ).all()
        if not cart:
            raise CheckoutError("Empty cart")

        address = session.scalar(
            select(Address).where(Address.id == address_id, Address.user_id == user_id)
        )
        if address is None:
            raise CheckoutError("Unknown shipping address")

        items = []
        subtotal = 0
        for product_id, quantity in sorted(cart):
            product = session.scalar(
                update(Product)
                .where(
                    Product.id == product_id,
                    Product.is_active.is_(True),
                    Product.stock >= quantity,
                )
                .values(stock=Product.stock - quantity)
                .returning(Product)
            )
            if product is None:
                raise StockUnavailable(f"Product {product_id} is unavailable")

            price = product.effective_price_cents
            subtotal += price * quantity
            items.append(
                OrderItem(
                    product_id=product_id,
                    product_name=product.name,
                    quantity=quantity,
                    unit_price_cents=price,
                )
            )

        order = Order(
            user_id=user_id,
            address_id=address_id,
            shipping_address=address.snapshot(),
            payment_method=payment_method,
            subtotal_cents=subtotal,
            shipping_cents=shipping_cents,
            items=items,
        )
        session.add(order)
        session.flush()
        order_id = order.id
    return order_id


def cancel_pending_order(session: Session, *, user_id: int, order_id: int) -> None:
    """Restore reserved units once. Paid orders require a separate refund flow."""
    with session.begin():
        changed_id = session.scalar(
            update(Order)
            .where(
                Order.id == order_id,
                Order.user_id == user_id,
                Order.status == OrderStatus.PENDING,
            )
            .values(status=OrderStatus.CANCELLED)
            .returning(Order.id)
        )
        if changed_id is None:
            raise CheckoutError("No matching pending order")
        items = session.execute(
            select(OrderItem.product_id, OrderItem.quantity).where(
                OrderItem.order_id == order_id
            )
        ).all()
        for product_id, quantity in items:
            session.execute(
                update(Product)
                .where(Product.id == product_id)
                .values(stock=Product.stock + quantity)
            )
