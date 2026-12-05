"""完工验收领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

与养护方案共用同一条动作路由：动作先翻译成候选状态，再由共享确认内核落账。
验收确认的落账职责是形成可追查的实地回执；撤回只让回执失效并冻结施工范围，
旧回执字段与历史档案保留，登记、确认、撤回的输入输出不变。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AcceptService(BaseModuleService):
    MODULE = "accept"
    ENTITY = "完工验收"
    OPERATION_TERM = "验收确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["验收编号", "养护方案", "验收日期", "验收结论", "负责人", "附注", "施工范围"]
    REQUIRED_FIELDS = ["验收编号", "养护方案", "验收日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"验收确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
