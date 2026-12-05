"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import resource, settlement

# 分项办结的固定路径需先于 /api/{module}/{entry_id} 注册，避免被动态路径截获。
ROUTERS = [settlement, resource]
