"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import joint_review, resource, analysis, stats

# 多站合审的 /api/joint-review/* 是多段专用路由，必须排在通用资源路由
# /api/{module}/{entry_id} 之前注册，避免 "joint-review" 被当成模块名。
ROUTERS = [joint_review, resource, analysis, stats]
