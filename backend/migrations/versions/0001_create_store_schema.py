"""Create store schema"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100, collation="NOCASE"), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.CheckConstraint(
            "length(slug) > 0 AND slug NOT GLOB '*[^a-z0-9-]*' AND slug NOT LIKE '-%' AND slug NOT LIKE '%-' AND slug NOT LIKE '%--%'",
            name=op.f("ck_categories_valid_slug"),
        ),
        sa.CheckConstraint(
            "length(trim(name)) > 0", name=op.f("ck_categories_name_present")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_categories_name")),
        sa.UniqueConstraint("slug", name=op.f("uq_categories_slug")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=320, collation="NOCASE"), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "is_admin",
            sa.Boolean(create_constraint=True, name="admin_flag"),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(password_hash) > 0", name=op.f("ck_users_password_hash_present")
        ),
        sa.CheckConstraint(
            "length(trim(email)) > 0 AND email = trim(email)",
            name=op.f("ck_users_valid_email_text"),
        ),
        sa.CheckConstraint(
            "length(trim(full_name)) > 0", name=op.f("ck_users_full_name_present")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "addresses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("recipient_name", sa.String(length=150), nullable=False),
        sa.Column("postal_code", sa.String(length=8), nullable=False),
        sa.Column("street", sa.String(length=180), nullable=False),
        sa.Column("number", sa.String(length=20), nullable=False),
        sa.Column("complement", sa.String(length=120), nullable=True),
        sa.Column("neighborhood", sa.String(length=100), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.CheckConstraint(
            "length(postal_code) = 8 AND postal_code NOT GLOB '*[^0-9]*'",
            name=op.f("ck_addresses_postal_code_format"),
        ),
        sa.CheckConstraint(
            "state GLOB '[A-Z][A-Z]'", name=op.f("ck_addresses_state_format")
        ),
        sa.CheckConstraint(
            "length(trim(recipient_name)) > 0 AND length(trim(street)) > 0 AND length(trim(number)) > 0 AND length(trim(neighborhood)) > 0 AND length(trim(city)) > 0",
            name=op.f("ck_addresses_required_fields"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_addresses_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_addresses")),
        sa.UniqueConstraint("user_id", "id", name="uq_address_owner"),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=180), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False),
        sa.Column("promotional_price_cents", sa.Integer(), nullable=True),
        sa.Column("stock", sa.Integer(), server_default="0", nullable=False),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(create_constraint=True, name="active_flag"),
            server_default="1",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(slug) > 0 AND slug NOT GLOB '*[^a-z0-9-]*' AND slug NOT LIKE '-%' AND slug NOT LIKE '%-' AND slug NOT LIKE '%--%'",
            name=op.f("ck_products_valid_slug"),
        ),
        sa.CheckConstraint(
            "promotional_price_cents IS NULL OR (typeof(promotional_price_cents) = 'integer' AND promotional_price_cents >= 0 AND promotional_price_cents < price_cents)",
            name=op.f("ck_products_promotional_price_range"),
        ),
        sa.CheckConstraint(
            "typeof(price_cents) = 'integer' AND price_cents >= 0",
            name=op.f("ck_products_price_cents_range"),
        ),
        sa.CheckConstraint(
            "typeof(stock) = 'integer' AND stock >= 0",
            name=op.f("ck_products_stock_range"),
        ),
        sa.CheckConstraint(
            "length(trim(name)) > 0", name=op.f("ck_products_name_present")
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_products_category_id_categories"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.UniqueConstraint("slug", name=op.f("uq_products_slug")),
    )
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.create_index(
            "ix_catalog", ["category_id", "is_active", "name"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_products_name"), ["name"], unique=False)

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("address_id", sa.Integer(), nullable=False),
        sa.Column("shipping_address", sa.JSON(none_as_null=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "paid",
                "shipped",
                "delivered",
                "cancelled",
                name="order_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "payment_method",
            sa.Enum(
                "pix",
                "credit_card",
                "debit_card",
                "bank_slip",
                name="payment_method",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("subtotal_cents", sa.Integer(), nullable=False),
        sa.Column("shipping_cents", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "total_cents",
            sa.Integer(),
            sa.Computed(
                "subtotal_cents + shipping_cents",
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "typeof(shipping_cents) = 'integer' AND shipping_cents >= 0",
            name=op.f("ck_orders_shipping_cents_range"),
        ),
        sa.CheckConstraint(
            "typeof(subtotal_cents) = 'integer' AND subtotal_cents >= 0",
            name=op.f("ck_orders_subtotal_cents_range"),
        ),
        sa.CheckConstraint(
            "typeof(total_cents) = 'integer' AND total_cents >= 0",
            name=op.f("ck_orders_total_cents_range"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "address_id"],
            ["addresses.user_id", "addresses.id"],
            name="fk_order_address_owner",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_orders_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
    )
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.create_index(
            "ix_customer_orders", ["user_id", "created_at"], unique=False
        )
        batch_op.create_index("ix_order_queue", ["status", "created_at"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_orders_address_id"), ["address_id"], unique=False
        )

    op.create_table(
        "order_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("product_name", sa.String(length=160), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_cents", sa.Integer(), nullable=False),
        sa.Column(
            "line_total_cents",
            sa.Integer(),
            sa.Computed(
                "quantity * unit_price_cents",
            ),
            nullable=False,
        ),
        sa.CheckConstraint(
            "typeof(line_total_cents) = 'integer' AND line_total_cents >= 0",
            name=op.f("ck_order_items_line_total_cents_range"),
        ),
        sa.CheckConstraint(
            "typeof(quantity) = 'integer' AND quantity >= 1",
            name=op.f("ck_order_items_quantity_range"),
        ),
        sa.CheckConstraint(
            "typeof(unit_price_cents) = 'integer' AND unit_price_cents >= 0",
            name=op.f("ck_order_items_unit_price_cents_range"),
        ),
        sa.CheckConstraint(
            "length(trim(product_name)) > 0",
            name=op.f("ck_order_items_product_name_present"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_order_items_order_id_orders")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_order_items_product_id_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
        sa.UniqueConstraint("order_id", "product_id", name="uq_order_product"),
    )
    with op.batch_alter_table("order_items", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_order_items_product_id"), ["product_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("order_items", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_order_items_product_id"))

    op.drop_table("order_items")
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_orders_address_id"))
        batch_op.drop_index("ix_order_queue")
        batch_op.drop_index("ix_customer_orders")

    op.drop_table("orders")
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_products_name"))
        batch_op.drop_index("ix_catalog")

    op.drop_table("products")
    op.drop_table("addresses")
    op.drop_table("users")
    op.drop_table("categories")
