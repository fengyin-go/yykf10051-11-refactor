"""确认处理共享内核。

养护方案与完工验收共用同一条动作路由（见 BaseModuleService._run_action）：
应用动作先在 ``candidate_status`` 里被翻译成业务确认的候选状态，再由
``post_confirmation`` 完成各自模块的最终落账。两边登记、确认、撤回的
入参与返回结构保持不变，差异只体现在落账钩子上。

完工验收确认后形成可追查的实地回执；回执随验收记录一起存放，撤回只是让回执
失效并冻结其施工范围，历史回执仍然保留可查，不能被拿去办新的分项结清。
"""
from __future__ import annotations

from typing import Any

from app.store import store

# 回执生命周期：有效回执可用于相关方案的分项办结；撤回后的回执仅留档。
RECEIPT_ACTIVE = "有效"
RECEIPT_REVOKED = "已撤回"

# 统一接管入口对“已受理未生效”申请的办结结论。
TAKEOVER_EFFECTIVE = "确认生效"
TAKEOVER_PENDING_REVIEW = "待复核"


def candidate_status(action_rules: dict[str, str], action: str) -> str | None:
    """把应用动作译成业务确认候选状态；未知动作返回 None，由调用方报错。"""
    return action_rules.get(action)


def post_confirmation(module: str, entry: dict[str, Any], action: str, target: str) -> None:
    """确认后的最终落账分派：验收发/撤回执，方案确认不动清单。

    各模块的确认结果只写各自的清单，绝不跨模块改写同号记录。
    """
    if module == "accept":
        if action == "验收确认":
            issue_accept_receipt(entry)
        elif action == "撤回记录":
            revoke_accept_receipts(entry)


def issue_accept_receipt(entry: dict[str, Any]) -> None:
    """验收确认形成可追查的实地回执，回执编号与验收编号一一对应。"""
    existing = entry.get("回执编号")
    if existing and entry.get("回执状态") == RECEIPT_ACTIVE:
        return
    accept_rows = store.rows("accept")
    sequence = sum(
        1
        for row in accept_rows
        for receipt in row.get("回执档案", [])
    ) + 1
    receipt = {
        "回执编号": f"RC-{entry['验收编号']}-{sequence}",
        "验收编号": entry["验收编号"],
        "验收记录ID": entry["id"],
        "养护方案": entry.get("养护方案", ""),
        "施工范围": entry.get("施工范围", ""),
        "回执状态": RECEIPT_ACTIVE,
    }
    history = list(entry.get("回执档案", []))
    history.append(receipt)
    entry["回执档案"] = history
    # 当前回执字段沿用既有记录结构，撤回前一直指向最新有效回执。
    entry["回执编号"] = receipt["回执编号"]
    entry["回执状态"] = RECEIPT_ACTIVE
    entry["实地回执"] = receipt["回执编号"]


def revoke_accept_receipts(entry: dict[str, Any]) -> None:
    """撤回验收：有效回执失效，施工范围冻结为待复核，旧回执留档可查。"""
    history = entry.get("回执档案", [])
    for receipt in history:
        if receipt.get("回执状态") == RECEIPT_ACTIVE:
            receipt["回执状态"] = RECEIPT_REVOKED
    if entry.get("回执状态") == RECEIPT_ACTIVE:
        entry["回执状态"] = RECEIPT_REVOKED


def all_accept_receipts() -> list[dict[str, Any]]:
    """汇总各验收清单上的全部回执（含已撤回留档），按验收记录排列。"""
    receipts: list[dict[str, Any]] = []
    for row in store.rows("accept"):
        receipts.extend(row.get("回执档案", []))
    return receipts


def find_receipt(receipt_no: str) -> dict[str, Any] | None:
    """按回执编号查真实回执，返回的是留档副本，避免调用方改写档案。"""
    for receipt in all_accept_receipts():
        if receipt.get("回执编号") == receipt_no:
            return dict(receipt)
    return None


def available_receipts_for_repair(repair_entry: dict[str, Any]) -> list[dict[str, Any]]:
    """方案可领用的合格回执：必须有效、且关联本方案（原工程范围）。

    已撤回的回执不返回；关联到其他方案的同号/同编号验收也不串用。
    """
    plan_no = str(repair_entry.get("方案编号", ""))
    return [
        dict(receipt)
        for receipt in all_accept_receipts()
        if receipt.get("回执状态") == RECEIPT_ACTIVE
        and str(receipt.get("养护方案", "")) == plan_no
    ]


def review_scopes() -> list[dict[str, Any]]:
    """撤回后尚未重新使用的范围：等待重新领用，不能直接办新的分项结清。

    撤回先于最终确认到达时，验收可能从未签发过回执，此时按验收记录自身的
    施工范围冻结；已经发过回执的，以留档回执里的确切范围为准。
    """
    scopes: list[dict[str, Any]] = []
    for row in store.rows("accept"):
        if row.get("status") != "已撤回":
            continue
        revoked = [
            receipt
            for receipt in row.get("回执档案", [])
            if receipt.get("回执状态") == RECEIPT_REVOKED
        ]
        if revoked:
            for receipt in revoked:
                scopes.append(
                    {
                        "验收编号": receipt.get("验收编号"),
                        "养护方案": receipt.get("养护方案"),
                        "施工范围": receipt.get("施工范围"),
                        "回执编号": receipt.get("回执编号"),
                        "复核状态": TAKEOVER_PENDING_REVIEW,
                    }
                )
        else:
            scopes.append(
                {
                    "验收编号": row.get("验收编号"),
                    "养护方案": row.get("养护方案"),
                    "施工范围": row.get("施工范围", ""),
                    "回执编号": row.get("回执编号", ""),
                    "复核状态": TAKEOVER_PENDING_REVIEW,
                }
            )
    return scopes


def settle_repair_subitem(
    repair_entry: dict[str, Any],
    receipt_no: str,
    scope: str,
    subitem: str,
) -> tuple[dict[str, Any] | None, str]:
    """按回执办理分项结清：核验回执确切施工范围，通过后落账到养护清单。"""
    receipt = find_receipt(receipt_no)
    if receipt is None:
        return None, f"回执「{receipt_no}」不存在，无法核验施工范围"
    if receipt.get("回执状态") != RECEIPT_ACTIVE:
        return None, f"回执「{receipt_no}」已撤回，凭据待复核，不能办新的分项结清"
    plan_no = str(repair_entry.get("方案编号", ""))
    if str(receipt.get("养护方案", "")) != plan_no:
        return None, "实际验收凭据只能用于相关方案，该回执不属于本养护方案"
    if str(receipt.get("施工范围", "")).strip() != str(scope).strip():
        return None, "申报施工范围与回执确认的确切施工范围不一致，拒绝办结"

    settled = list(repair_entry.get("分项办结", []))
    record = {
        "分项": subitem,
        "回执编号": receipt_no,
        "验收编号": receipt.get("验收编号"),
        "施工范围": receipt.get("施工范围"),
        "养护方案": plan_no,
        "落账状态": "已结清",
    }
    settled.append(record)
    repair_entry["分项办结"] = settled
    repair_entry["办结回执"] = receipt_no
    return record, "分项已按实地回执办结"


def takeover_pending_acceptance() -> dict[str, Any]:
    """新版接管：对已受理未生效的北幅签字/撤回统一办结（单次事务内完成）。

    先前到达服务器的请求不算生效，只看记录当前所处的候选状态：
    待确认且无有效回执的验收补发生效回执；已撤回的范围冻结为待复核。
    不按先进入服务器推定先行签发。调用方需在 store.edit("accept") 内调用。
    """
    effective: list[dict[str, Any]] = []
    for row in store.rows("accept"):
        if row.get("status") == "待确认" and row.get("回执状态") != RECEIPT_ACTIVE:
            issue_accept_receipt(row)
            effective.append(
                {
                    "验收编号": row.get("验收编号"),
                    "回执编号": row.get("回执编号"),
                    "施工范围": row.get("施工范围"),
                    "办结结论": TAKEOVER_EFFECTIVE,
                }
            )
    return {
        "生效回执": effective,
        "待复核范围": review_scopes(),
        "说明": "仅按当前候选状态统一办结，先前请求顺序不作为签发依据",
    }
