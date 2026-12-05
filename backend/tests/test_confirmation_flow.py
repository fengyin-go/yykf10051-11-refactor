# 完工验收与养护方案：共享确认处理、实地回执与分项办结
#
# 用例直接驱动领域服务与新增办结入口（与 tests/test_business.py 同一层级），
# 每个用例使用独立空库，避免示例数据与用例间互相串号。
from __future__ import annotations

import pytest

from app import confirmation
from app.services.accept import AcceptService
from app.services.repair import RepairService
from app.store import Store


@pytest.fixture()
def ctx(tmp_path, monkeypatch):
    db_path = tmp_path / "case.sqlite3"
    monkeypatch.setenv("WORKBENCH_DB", str(db_path))

    import app.store as store_module
    import app.services.base as base_module
    import app.services.repair as repair_module
    import app.services.accept as accept_module

    fresh_store = Store()
    # 新库仍会写入示例数据，用例需要从空清单开始，逐模块清空。
    for name in fresh_store.module_names():
        with fresh_store.edit(name):
            fresh_store.rows(name).clear()

    import app.services as services_module
    monkeypatch.setattr(store_module, "store", fresh_store)
    monkeypatch.setattr(base_module, "store", fresh_store)
    monkeypatch.setattr(repair_module, "store", fresh_store)
    monkeypatch.setattr(confirmation, "store", fresh_store)
    # 注册表中的服务实例在导入时已绑定旧库，统一按新库重建。
    for key, service in list(services_module.SERVICES.items()):
        services_module.SERVICES[key] = type(service)()

    return {
        "store": fresh_store,
        "repair": services_module.SERVICES["repair"],
        "accept": services_module.SERVICES["accept"],
    }


def _register(service, values):
    entry, missing = service.create_entry(values)
    assert entry is not None and not missing
    return entry


def test_same_numeric_id_stays_isolated_and_repair_keeps_draft(ctx):
    repair_svc, accept_svc = ctx["repair"], ctx["accept"]
    # 分别登记同数字 ID 的方案与验收：验收不关联该方案。
    repair = _register(repair_svc, {
        "方案编号": "REPA-N-1", "病害类型": "车辙", "处置措施": "铣刨重铺",
    })
    accept = _register(accept_svc, {
        "验收编号": "ACCE-N-1", "养护方案": "REPA-OTHER", "验收日期": "2026-12-01",
        "施工范围": "南幅",
    })
    assert repair["id"] == accept["id"] == 1

    confirmed, message = accept_svc.run_action(accept["id"], "验收确认")
    assert message == "完工验收已验收确认"
    # 旧回执字段形态不变，确认结果只落到验收清单。
    assert confirmed["status"] == "已确认"
    assert confirmed["实地回执"] == confirmed["回执编号"]
    assert confirmed["回执状态"] == confirmation.RECEIPT_ACTIVE

    repair_row = repair_svc.get_entry(repair["id"])
    assert repair_row["status"] == "草稿"  # 无关联验收确认，方案仍是草稿
    assert "回执编号" not in repair_row    # 同号操作不串到养护模块

    _, receipts, err = repair_svc.available_receipts(repair["id"])
    assert err == "" and receipts == []


def test_linked_receipt_settles_north_and_rejects_south(ctx):
    repair_svc, accept_svc = ctx["repair"], ctx["accept"]
    repair = _register(repair_svc, {
        "方案编号": "REPA-NORTH", "病害类型": "裂缝", "处置措施": "灌缝",
    })
    accept = _register(accept_svc, {
        "验收编号": "ACCE-NORTH", "养护方案": "REPA-NORTH", "验收日期": "2026-12-01",
        "验收结论": "合格", "施工范围": "北幅",
    })
    accept_svc.run_action(accept["id"], "提交确认")
    confirmed, _ = accept_svc.run_action(accept["id"], "验收确认")
    receipt_no = confirmed["回执编号"]

    # 北幅：方案页面查到真实原验收编号的合格回执。
    _, receipts, _ = repair_svc.available_receipts(repair["id"])
    assert len(receipts) == 1
    assert receipts[0]["验收编号"] == "ACCE-NORTH"
    assert receipts[0]["施工范围"] == "北幅"

    settled, message = repair_svc.settle_subitem(repair["id"], receipt_no, "北幅", "北幅灌缝分项")
    assert message == "分项已按实地回执办结"
    assert settled["分项办结"][0]["回执编号"] == receipt_no
    assert settled["分项办结"][0]["落账状态"] == "已结清"

    # 相同回执用于南幅应拒：施工范围与回执确切范围不一致。
    again, reject = repair_svc.settle_subitem(repair["id"], receipt_no, "南幅", "南幅灌缝分项")
    assert again is None and "施工范围" in reject

    # 重新进入北幅按真实回执编号仍能查到原验收编号。
    found = confirmation.find_receipt(receipt_no)
    assert found["验收编号"] == "ACCE-NORTH"


def test_foreign_receipt_and_withdrawn_receipt_block_new_settlement(ctx):
    repair_svc, accept_svc = ctx["repair"], ctx["accept"]
    repair_a = _register(repair_svc, {
        "方案编号": "REPA-A", "病害类型": "坑槽", "处置措施": "热补",
    })
    repair_b = _register(repair_svc, {
        "方案编号": "REPA-B", "病害类型": "坑槽", "处置措施": "热补",
    })
    accept_b = _register(accept_svc, {
        "验收编号": "ACCE-B", "养护方案": "REPA-B", "验收日期": "2026-12-01",
        "施工范围": "北幅",
    })
    accept_svc.run_action(accept_b["id"], "验收确认")
    receipt_b = repair_svc.available_receipts(repair_b["id"])[1][0]

    # 实际验收凭据只能用于相关方案：A 方案拿 B 的回执必须被拒。
    crossed, cross_msg = repair_svc.settle_subitem(
        repair_a["id"], receipt_b["回执编号"], "北幅", "越权分项")
    assert crossed is None and "不属于本养护方案" in cross_msg

    # 撤回 B 的验收：回执失效但留档可查，不能再办新的分项结清。
    withdrawn, wd_msg = accept_svc.run_action(accept_b["id"], "撤回记录")
    assert wd_msg == "完工验收已撤回记录"
    assert withdrawn["status"] == "已撤回"
    assert withdrawn["回执状态"] == confirmation.RECEIPT_REVOKED
    assert withdrawn["回执编号"] == receipt_b["回执编号"]  # 旧回执字段保留

    rejected, reject_msg = repair_svc.settle_subitem(
        repair_b["id"], receipt_b["回执编号"], "北幅", "再办分项")
    assert rejected is None and "已撤回" in reject_msg

    _, receipts, _ = repair_svc.available_receipts(repair_b["id"])
    assert receipts == []  # 合格回执列表不再包含该凭据
    scopes = confirmation.review_scopes()
    assert scopes[0]["施工范围"] == "北幅"
    assert scopes[0]["复核状态"] == confirmation.TAKEOVER_PENDING_REVIEW
    # 留档回执仍可追查。
    assert confirmation.find_receipt(receipt_b["回执编号"])["回执状态"] == confirmation.RECEIPT_REVOKED


def test_takeover_settles_two_accepted_but_not_effective_requests(ctx):
    repair_svc, accept_svc = ctx["repair"], ctx["accept"]
    repair = _register(repair_svc, {
        "方案编号": "REPA-TAKE", "病害类型": "车辙", "处置措施": "罩面",
    })
    # 北幅实地验收的签字提交已受理但无最终结果（待确认、无回执）。
    north = _register(accept_svc, {
        "验收编号": "ACCE-NORTH-PEND", "养护方案": "REPA-TAKE",
        "验收日期": "2026-12-02", "施工范围": "北幅",
    })
    accept_svc.run_action(north["id"], "提交确认")
    # 另一份撤回也已受理：记录停在已撤回，撤回先于最终确认到达。
    other = _register(accept_svc, {
        "验收编号": "ACCE-NORTH-WD", "养护方案": "REPA-TAKE",
        "验收日期": "2026-12-02", "施工范围": "北幅",
    })
    accept_svc.run_action(other["id"], "撤回记录")

    assert repair_svc.available_receipts(repair["id"])[1] == []  # 先前请求不算生效

    # 统一接管在验收模块的单次事务内办结（与路由层的写法一致）。
    with ctx["store"].edit("accept"):
        report = confirmation.takeover_pending_acceptance()
    # 不按先进入服务器推定先行签发：只按当前候选状态统一办结。
    assert len(report["生效回执"]) == 1
    assert report["生效回执"][0]["验收编号"] == "ACCE-NORTH-PEND"
    assert report["生效回执"][0]["办结结论"] == confirmation.TAKEOVER_EFFECTIVE
    assert len(report["待复核范围"]) == 1
    assert report["待复核范围"][0]["验收编号"] == "ACCE-NORTH-WD"

    _, receipts, _ = repair_svc.available_receipts(repair["id"])
    assert len(receipts) == 1 and receipts[0]["验收编号"] == "ACCE-NORTH-PEND"
    settled, message = repair_svc.settle_subitem(
        repair["id"], receipts[0]["回执编号"], "北幅", "接管后北幅罩面")
    assert message == "分项已按实地回执办结" and settled is not None


def test_rollback_keeps_historical_credentials_and_constraints(ctx):
    repair_svc, accept_svc = ctx["repair"], ctx["accept"]
    repair = _register(repair_svc, {
        "方案编号": "REPA-HIST", "病害类型": "裂缝", "处置措施": "贴缝",
    })
    accept = _register(accept_svc, {
        "验收编号": "ACCE-HIST", "养护方案": "REPA-HIST", "验收日期": "2026-12-03",
        "施工范围": "北幅",
    })
    accept_svc.run_action(accept["id"], "验收确认")
    receipt_no = repair_svc.available_receipts(repair["id"])[1][0]["回执编号"]
    repair_svc.settle_subitem(repair["id"], receipt_no, "北幅", "历史北幅分项")

    second = _register(accept_svc, {
        "验收编号": "ACCE-HIST-2", "养护方案": "REPA-HIST", "验收日期": "2026-12-03",
        "施工范围": "南幅",
    })
    accept_svc.run_action(second["id"], "撤回记录")

    # 回滚确认入口：先前已办成的北幅结清保留当时真正采用的凭据与约束。
    repair_row = repair_svc.get_entry(repair["id"])
    assert repair_row["分项办结"][0]["回执编号"] == receipt_no
    assert repair_row["分项办结"][0]["施工范围"] == "北幅"
    pending = confirmation.review_scopes()
    assert {item["验收编号"] for item in pending} == {"ACCE-HIST-2"}

    # 未关联的同号验收仍不改变养护进度。
    unrelated = _register(accept_svc, {
        "验收编号": "ACCE-UNLINKED", "养护方案": "REPA-OTHER-PLAN",
        "验收日期": "2026-12-03", "施工范围": "北幅",
    })
    accept_svc.run_action(unrelated["id"], "验收确认")
    _, receipts, _ = repair_svc.available_receipts(repair["id"])
    assert {r["验收编号"] for r in receipts} == {"ACCE-HIST"}
    assert repair_svc.get_entry(repair["id"])["status"] == "草稿"


def test_legacy_confirm_and_withdraw_contracts_unchanged(ctx):
    repair_svc, accept_svc = ctx["repair"], ctx["accept"]
    repair = _register(repair_svc, {
        "方案编号": "REPA-LEGACY", "病害类型": "坑槽", "处置措施": "挖补",
    })
    accept = _register(accept_svc, {
        "验收编号": "ACCE-LEGACY", "养护方案": "REPA-LEGACY", "验收日期": "2026-12-04",
    })
    # 常规方案确认沿用原返回字段、错误与办理状态。
    confirmed, message = repair_svc.run_action(repair["id"], "方案确认")
    assert message == "养护方案已方案确认"
    assert confirmed["status"] == "已确认" and confirmed["pending"] is False

    bad, bad_msg = repair_svc.run_action(repair["id"], "不存在的动作")
    assert bad is None and "可执行范围" in bad_msg

    missing_entry, missing = accept_svc.create_entry({})
    assert missing_entry is None and set(missing) == {"验收编号", "养护方案", "验收日期"}

    # 撤回返回字段与状态不变（abnormal 由原通用逻辑给出）。
    withdrawn, wd_msg = accept_svc.run_action(accept["id"], "撤回记录")
    assert wd_msg == "完工验收已撤回记录"
    assert withdrawn["status"] == "已撤回" and withdrawn["abnormal"] is True


def test_unknown_and_revoked_receipt_messages(ctx):
    repair_svc, _ = ctx["repair"], ctx["accept"]
    repair = _register(repair_svc, {
        "方案编号": "REPA-MSG", "病害类型": "裂缝", "处置措施": "灌缝",
    })
    entry, message = repair_svc.settle_subitem(repair["id"], "RC-GHOST", "北幅", "幽灵分项")
    assert entry is None and "不存在" in message
