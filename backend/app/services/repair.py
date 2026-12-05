"""养护方案领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

与完工验收共用同一条动作路由：方案确认的落账只写养护方案自己的清单，
不会改写同号验收记录。新增的分项办结入口按完工验收实地回执核验确切
施工范围后再结清；常规方案确认及撤回沿用原返回字段、错误与办理状态。
"""
from __future__ import annotations

from typing import Any

from app import confirmation
from app.services.base import BaseModuleService
from app.store import store


class RepairService(BaseModuleService):
    MODULE = "repair"
    ENTITY = "养护方案"
    OPERATION_TERM = "方案确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["方案编号", "病害类型", "处置措施", "预估造价", "负责人", "附注"]
    REQUIRED_FIELDS = ["方案编号", "病害类型", "处置措施"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"方案确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def available_receipts(self, entry_id: int) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str]:
        """查询方案当前可独立结清的合格北幅等回执（只读，不改两模块清单）。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, [], f"{self.ENTITY} {entry_id} 不存在或已归档"
        receipts = confirmation.available_receipts_for_repair(entry)
        return entry, receipts, ""

    def settle_subitem(
        self, entry_id: int, receipt_no: str, scope: str, subitem: str
    ) -> tuple[dict[str, Any] | None, str]:
        """分项办结入口：按回执确认的确切施工范围结清，落账职责留在养护清单。"""
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            record, message = confirmation.settle_repair_subitem(
                entry, receipt_no.strip(), scope, subitem.strip()
            )
            if record is None:
                return None, message
            return entry, message
