"""Pydantic schemas for products, inventory, purchases, sales and expenses."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from .common import EXPENSE_CATEGORIES


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: str = Field(min_length=1, max_length=80)
    brand: str = ""
    description: str = ""
    image_url: str = ""
    purchase_price: float = Field(ge=0)
    selling_price: float = Field(gt=0)
    quantity: int = Field(default=0, ge=0)
    min_stock_level: int = Field(default=5, ge=0)
    expiry_date: Optional[datetime] = None
    batch_number: str = ""


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    category: Optional[str] = Field(default=None, min_length=1, max_length=80)
    brand: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    purchase_price: Optional[float] = Field(default=None, ge=0)
    selling_price: Optional[float] = Field(default=None, gt=0)
    min_stock_level: Optional[int] = Field(default=None, ge=0)
    expiry_date: Optional[datetime] = None
    batch_number: Optional[str] = None


class StockAdjust(BaseModel):
    product_id: str
    quantity: int
    note: str = ""


class SupplierCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    contact_person: str = ""
    mobile: str = ""
    email: Optional[str] = None
    address: str = ""


class SupplierUpdate(BaseModel):
    name: Optional[str] = None
    contact_person: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    mobile: str = ""
    address: str = ""


class PurchaseItemIn(BaseModel):
    product_id: str
    quantity: int = Field(gt=0)
    unit_price: float = Field(ge=0)


class PurchaseCreate(BaseModel):
    supplier_id: Optional[str] = None
    supplier_name: str = ""
    items: List[PurchaseItemIn] = Field(min_length=1)
    purchase_date: Optional[datetime] = None
    notes: str = ""


class SaleItemIn(BaseModel):
    product_id: str
    quantity: int = Field(gt=0)


class SaleCreate(BaseModel):
    customer_name: str = Field(default="Walk-in Customer", max_length=120)
    customer_mobile: str = ""
    items: List[SaleItemIn] = Field(min_length=1)
    discount: float = Field(default=0, ge=0)
    tax_rate: float = Field(default=0, ge=0, le=100)
    payment_method: str = Field(default="cash", max_length=30)
    sale_date: Optional[datetime] = None


class ExpenseCreate(BaseModel):
    category: str
    description: str = ""
    amount: float = Field(gt=0)
    expense_date: Optional[datetime] = None

    @field_validator("category")
    @classmethod
    def valid_category(cls, value: str) -> str:
        if value not in EXPENSE_CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(EXPENSE_CATEGORIES)}")
        return value


class ExpenseUpdate(BaseModel):
    category: Optional[str] = None
    description: Optional[str] = None
    amount: Optional[float] = Field(default=None, gt=0)
    expense_date: Optional[datetime] = None
