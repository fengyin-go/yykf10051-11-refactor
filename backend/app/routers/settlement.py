"""养护方案分项办结与确认接管路由。

只承载新增入口：分项办结、合格回执查询、已撤回待复核范围查询、
新版统一接管办结。登记、确认、撤回仍走通用资源路由，输入输出不变。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import confirmation
from app.schemas import ActionResult, SettlementPayload, TakeoverResult
from app.services import service_for

router = APIRouter(prefix="/api/repair", tags=["养护方案分项办结"])


def repair_service():
    service = service_for("repair")
    if service is None:  # pragma: no cover - 注册表固定包含 repair
        raise HTTPException(status_code=404, detail="未知业务模块：repair")
    return service


@router.get("/{entry_id}/receipts", response_model=dict)
def available_receipts(entry_id: int) -> dict:
    """方案视角：现在可以独立结清的合格回执，以及等待重新领用的待复核范围。"""
    service = repair_service()
    entry, receipts, message = service.available_receipts(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=message)
    return {
        "方案编号": entry.get("方案编号"),
        "合格回执": receipts,
        "待复核范围": confirmation.review_scopes(),
    }


@router.post("/{entry_id}/settle", response_model=ActionResult)
def settle_subitem(entry_id: int, payload: SettlementPayload) -> ActionResult:
    """按实地回执核验确切施工范围后办理分项结清，结果只落到养护方案清单。"""
    service = repair_service()
    if not payload.receipt_no.strip() or not payload.scope.strip() or not payload.subitem.strip():
        return ActionResult(ok=False, message="回执编号、施工范围和分项名称均为必填")
    entry, message = service.settle_subitem(
        entry_id, payload.receipt_no, payload.scope, payload.subitem
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/accept-takeover", response_model=TakeoverResult)
def accept_takeover() -> TakeoverResult:
    """新版接管：对两笔已受理未生效的北幅签字/撤回按当前候选状态统一办结。"""
    from app.store import store

    with store.edit("accept"):
        report = confirmation.takeover_pending_acceptance()
    return TakeoverResult(
        ok=True,
        message="已受理未生效申请统一办结完成",
        effective=report["生效回执"],
        pending_review=report["待复核范围"],
    )
