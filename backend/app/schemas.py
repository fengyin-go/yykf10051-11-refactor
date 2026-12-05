"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class SettlementPayload(BaseModel):
    """分项办结入参：回执编号 + 申报施工范围 + 分项名称，登记/确认/撤回契约不变。"""

    receipt_no: str = ""
    scope: str = ""
    subitem: str = ""


class TakeoverResult(BaseModel):
    ok: bool
    message: str
    effective: list[dict[str, Any]] = Field(default_factory=list)
    pending_review: list[dict[str, Any]] = Field(default_factory=list)
