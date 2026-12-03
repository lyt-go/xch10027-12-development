"""生物多样性评估领域服务：整合浮游生物、底栖生物、沉积物数据计算多样性指数。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class BiodiversityIndexService(BaseModuleService):
    MODULE = "biodiversity_index"
    ENTITY = "评估记录"
    OPERATION_TERM = "提交评估"
    ACTION_HOLD = None
    LIST_FIELDS = ["评估区域", "Shannon指数", "Simpson指数", "物种丰富度", "均匀度指数", "评估人", "评估日期", "备注说明", "监测周期"]
    REQUIRED_FIELDS = ["评估区域", "Shannon指数", "Simpson指数"]
    STATUS_ORDER = ["待评估", "已评估", "已复核", "需重算"]
    ACTION_RULES = {"提交评估": "已评估", "复核通过": "已复核", "申请重算": "需重算"}
    NEGATIVE_ACTIONS = []

    def _on_update(self, entry: dict[str, Any], changed_fields: list[str], values: dict[str, Any]) -> None:
        """更正整条评估时生成新版本并留痕：指数与物种/丰富度同属一个版本，禁止拼合。"""
        if not changed_fields:
            return
        try:
            current = int(str(entry.get("评估版本", "v1")).lstrip("vV") or "1")
        except ValueError:
            current = 1
        new_version = f"v{current + 1}"
        entry["评估版本"] = new_version
        entry["pending"] = True
        history = entry.setdefault("修订历史", [])
        history.append({
            "版本": new_version,
            "时间": datetime.now().isoformat(timespec="seconds"),
            "变更字段": changed_fields,
            "说明": str(values.get("_correction_note") or "工作台更正：整条评估按新调查结果重新确认"),
        })

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            area = item.get("评估区域", "")
            plankton = [r for r in store.rows("plankton_survey") if area in r.get("调查站点", "")]
            benthos = [r for r in store.rows("benthos_survey") if area in r.get("调查站点", "")]
            sediment = [r for r in store.rows("sediment_analysis") if area in r.get("采样站点", "")]
            assessment = [r for r in store.rows("assessment_report") if area in r.get("评价海域", "")]
            item["_link_plankton"] = len(plankton)
            item["_link_benthos"] = len(benthos)
            item["_link_sediment"] = len(sediment)
            item["_link_assessment"] = len(assessment)
            item["_input_ready"] = len(plankton) > 0 and len(benthos) > 0 and len(sediment) > 0
        return items, total

    def cross_module_snapshot(self) -> dict:
        return {
            "regions": [r.get("评估区域") for r in store.rows(self.MODULE)],
            "regions_with_full_data": len([r for r in store.rows(self.MODULE)
                                           if r.get("Shannon指数") and float(str(r.get("Shannon指数", "0") or "0")) > 0]),
        }

    def _on_status_change(self, entry_id: int, action: str, target: str) -> None:
        if target == "已复核":
            entry = store.find(self.MODULE, entry_id)
            if entry:
                area = entry.get("评估区域", "")
                for r in store.rows("assessment_report"):
                    if r.get("评价海域") == area and r.get("status") in ("编写中",):
                        r["status"] = "已提交"
                        r["pending"] = False