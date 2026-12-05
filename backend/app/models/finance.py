"""Finance tables (phase 1). See docs/DATA_MODEL.md."""

from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base, TimestampMixin


class Account(TimestampMixin, Base):
    """A bank account or a credit card."""

    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("user_id", "institution", "ref"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # bank | card
    institution: Mapped[str] = mapped_column(String(32))  # hapoalim | isracard | amex | max | cal
    ref: Mapped[str] = mapped_column(String(32))  # card last 4 / "acct-<last4>"
    label: Mapped[str] = mapped_column(String(100))
    scrape_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name_he: Mapped[str] = mapped_column(String(64), unique=True)
    icon: Mapped[str | None] = mapped_column(String(32))
    is_spending: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    budget_monthly_agorot: Mapped[int | None] = mapped_column(BigInteger)


class Merchant(TimestampMixin, Base):
    """Normalized merchant; ``category_source`` says how its category was decided (cached for AI)."""

    __tablename__ = "merchants"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    normalized_name: Mapped[str] = mapped_column(String(200), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    category_source: Mapped[str | None] = mapped_column(String(16))  # rule | known | hint | ai | user


class MerchantRule(TimestampMixin, Base):
    """Owner correction: descriptions containing ``pattern`` get ``category_id``."""

    __tablename__ = "merchant_rules"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    pattern: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))


class Upload(TimestampMixin, Base):
    __tablename__ = "uploads"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    detected_source: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|processing|done|failed
    rows_imported: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class ScraperRun(TimestampMixin, Base):
    __tablename__ = "scraper_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    company: Mapped[str] = mapped_column(
        String(16)
    )  # isracard | amex | max | visaCal (one login → many cards)
    status: Mapped[str] = mapped_column(String(32))  # running|ok|failed|skipped_otp_required
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rows_imported: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)  # an error *type* only, never site text


class Transaction(TimestampMixin, Base):
    __tablename__ = "transactions"
    __table_args__ = (Index("ix_transactions_user_date", "user_id", "txn_date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    txn_date: Mapped[date] = mapped_column(Date)
    charge_date: Mapped[date | None] = mapped_column(Date)
    amount_agorot: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="ILS")
    original_amount_agorot: Mapped[int | None] = mapped_column(BigInteger)
    original_currency: Mapped[str | None] = mapped_column(String(3))
    description: Mapped[str] = mapped_column(String(255))
    merchant_id: Mapped[int | None] = mapped_column(ForeignKey("merchants.id"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    category_hint: Mapped[str | None] = mapped_column(String(100))
    installment_no: Mapped[int | None] = mapped_column(Integer)
    installments_total: Mapped[int | None] = mapped_column(Integer)
    is_foreign: Mapped[bool] = mapped_column(Boolean, default=False)
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(8), default="posted")  # posted | pending
    kind: Mapped[str] = mapped_column(String(16), default="expense")
    reference: Mapped[str | None] = mapped_column(String(64))
    balance_agorot: Mapped[int | None] = mapped_column(BigInteger)
    notes: Mapped[str | None] = mapped_column(Text)
    dedup_key: Mapped[str] = mapped_column(String(64), unique=True)
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("uploads.id"))
    scraper_run_id: Mapped[int | None] = mapped_column(ForeignKey("scraper_runs.id"))


class CardDebit(TimestampMixin, Base):
    """Monthly card total debited from the bank (reconciliation)."""

    __tablename__ = "card_debits"
    __table_args__ = (UniqueConstraint("user_id", "card_last4", "charge_date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    card_last4: Mapped[str] = mapped_column(String(4))
    card_label: Mapped[str] = mapped_column(String(64))
    charge_date: Mapped[date] = mapped_column(Date)
    amount_agorot: Mapped[int] = mapped_column(BigInteger)


class Anomaly(TimestampMixin, Base):
    __tablename__ = "anomalies"
    __table_args__ = (UniqueConstraint("transaction_id", "kind"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24))  # high_amount|duplicate|foreign|new_merchant|price_increase
    score: Mapped[float] = mapped_column(Float, default=0)
    explanation_he: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|confirmed_ok|suspicious
    notify: Mapped[bool] = mapped_column(Boolean, default=False)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # queued for WhatsApp


class Insight(TimestampMixin, Base):
    __tablename__ = "insights"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    agent: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32))
    title_he: Mapped[str] = mapped_column(String(200))
    body_he: Mapped[str] = mapped_column(Text)
    period: Mapped[str | None] = mapped_column(String(16))


class SecretVault(TimestampMixin, Base):
    """Encrypted credentials (Fernet / MASTER_KEY). Never returned by the API."""

    __tablename__ = "secrets_vault"
    __table_args__ = (UniqueConstraint("user_id", "kind", "label"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(32))  # card_site
    label: Mapped[str] = mapped_column(String(64))  # e.g. isracard, max, cal
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)


class UserSettings(TimestampMixin, Base):
    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    whatsapp_number: Mapped[str | None] = mapped_column(String(32))
    quiet_start: Mapped[time] = mapped_column(Time, default=time(22, 0))
    quiet_end: Mapped[time] = mapped_column(Time, default=time(7, 0))
    high_amount_floor_agorot: Mapped[int] = mapped_column(BigInteger, default=30000)


class OutboundMessage(TimestampMixin, Base):
    """Notification queue (held during quiet hours). Body may not contain OTPs or health details."""

    __tablename__ = "outbound_messages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    channel: Mapped[str] = mapped_column(String(16))  # whatsapp
    template: Mapped[str] = mapped_column(String(32))
    payload: Mapped[str] = mapped_column(Text)  # JSON
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider_id: Mapped[str | None] = mapped_column(String(128))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
