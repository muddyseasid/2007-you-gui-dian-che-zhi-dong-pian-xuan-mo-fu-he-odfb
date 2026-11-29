# AI/ML · 传统 ML 深度登记

## 功能模块

| 模块 | 责任 | 依赖 | 核心文件 | 测试文件 |
| --- | --- | --- | --- | --- |
| M1 | 可追溯收单与修订 | 无 | `src/tram_brake/wheelbook/service.py` | `tests/test_intake.py` |
| M2 | 训练和在线特征投影 | M1 | `src/tram_brake/wear_indicators/service.py` | `tests/test_features.py` |
| M3 | 拟合及偏离识别 | M2 | `src/tram_brake/lining_quantile/service.py` | `tests/test_model.py` |
| M4 | 时间留出与误差估计 | M3 | `src/tram_brake/route_validation/service.py` | `tests/test_review.py` |
| M5 | 业务约束及资源安排 | M3 | `src/tram_brake/bay_interlocks/service.py` | `tests/test_planning.py` |
| M6 | 发布台账及版本回读 | M1 | `src/tram_brake/fitment_register/service.py` | `tests/test_ledger.py` |
| M7 | 量具偏差复测与候核 | M5 | `src/tram_brake/gauge_recheck/service.py` | `tests/test_recheck.py` |

## 深度登记

| 编号 | 现场风险 | 预期 | 核心文件 | 复现测试 |
| --- | --- | --- | --- | --- |
| TRAP-20 | 同号修订冲突 | 最高版本冲突后整单隔离 | `src/tram_brake/wheelbook/service.py` | `tests/test_intake.py::test_conflicting_latest_is_quarantined` |
| TRAP-42 | 未来资料污染训练 | 留出期开始之后确认的实绩无法进入训练 | `src/tram_brake/route_validation/service.py` | `tests/test_review.py::test_future_label_cannot_train` |
| TRAP-43 | 空评估分组 | 空留出保留空指标 | `src/tram_brake/route_validation/service.py` | `tests/test_review.py::test_empty_holdout_has_no_loss` |
| TRAP-44 | 新作业区高分误放 | 未知区域有显式复核原因 | `src/tram_brake/lining_quantile/service.py` | `tests/test_model.py::test_new_zone_is_distinct` |
| TRAP-53 | 批量推理受相邻行影响 | 输入顺序影响不了同一单项预测 | `src/tram_brake/lining_quantile/service.py` | `tests/test_model.py::test_prediction_is_independent` |
| TRAP-54 | 重算读取旧特征快照 | 更改观测数值后特征向量重新投影 | `src/tram_brake/wear_indicators/service.py` | `tests/test_features.py::test_changed_readings_are_reflected` |
| TRAP-24 | 资源超账 | 零额度不产生安排量 | `src/tram_brake/bay_interlocks/service.py` | `tests/test_planning.py::test_zero_capacity_cannot_allocate` |
| TRAP-26 | 重试重复签发 | 重复签发返回原凭证 | `src/tram_brake/fitment_register/service.py` | `tests/test_ledger.py::test_duplicate_issue_keeps_first_receipt` |
| TRAP-61 | 量具偏差漏候核 | 偏差内入位结论翻转的车先候核 | `src/tram_brake/gauge_recheck/service.py` | `tests/test_recheck.py::test_unstable_cars_wait_for_recheck` |
| TRAP-62 | 复测校正外溢 | 合格量具复测只校正原量具批次 | `src/tram_brake/gauge_recheck/service.py` | `tests/test_recheck.py::test_qualified_recheck_corrects_only_original_batch` |
| TRAP-63 | 晚到复测改旧账 | 晚到复测只更新待签安排，旧凭证保留原判断 | `src/tram_brake/gauge_recheck/service.py` | `tests/test_recheck.py::test_issued_receipt_keeps_original_judgment` |
