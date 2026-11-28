# 业务模块与回归证据

AI/ML / 传统ML · 中型

## 功能模块

| 编号 | 业务模块 | 交付内容 | 核心文件 | 测试文件 |
| --- | --- | --- | --- | --- |
| M1 | `vault_observations` | 验签、换版与隔离 | `src/climatevault/vault_observations/contracts.py` `src/climatevault/vault_observations/parsing.py` `src/climatevault/vault_observations/service.py` | `tests/test_vault_observations.py` |
| M2 | `logger_timestamps` | 按可见时点冻结样本和结果 | `src/climatevault/logger_timestamps/contracts.py` `src/climatevault/logger_timestamps/revisions.py` `src/climatevault/logger_timestamps/service.py` | `tests/test_logger_timestamps.py` |
| M3 | `case_microclimate` | 形成训练与当班共用的领域特征 | `src/climatevault/case_microclimate/contracts.py` `src/climatevault/case_microclimate/indicators.py` `src/climatevault/case_microclimate/service.py` | `tests/test_case_microclimate.py` |
| M4 | `humidity_envelope` | 估计业务结果并输出本地归因 | `src/climatevault/humidity_envelope/contracts.py` `src/climatevault/humidity_envelope/estimator.py` `src/climatevault/humidity_envelope/service.py` | `tests/test_humidity_envelope.py` |
| M5 | `gallery_replay` | 逐窗校准并与历史基线比较 | `src/climatevault/gallery_replay/contracts.py` `src/climatevault/gallery_replay/calibration.py` `src/climatevault/gallery_replay/service.py` | `tests/test_gallery_replay.py` |
| M6 | `sensor_transitions` | 识别缺测、未建档与分布变动 | `src/climatevault/sensor_transitions/contracts.py` `src/climatevault/sensor_transitions/distribution.py` `src/climatevault/sensor_transitions/service.py` | `tests/test_sensor_transitions.py` |
| M7 | `custodian_rounds` | 按业务规则锁定和分派资源 | `src/climatevault/custodian_rounds/contracts.py` `src/climatevault/custodian_rounds/domain.py` `src/climatevault/custodian_rounds/service.py` | `tests/test_custodian_rounds.py` |
| M8 | `vault_dossier` | 按版本发布、导出、回查与对账 | `src/climatevault/vault_dossier/contracts.py` `src/climatevault/vault_dossier/storage.py` `src/climatevault/vault_dossier/service.py` | `tests/test_vault_dossier.py` |
| M9 | `loan_window` | 临展午前窗柜组一次开柜、整组候补与逐单追溯 | `src/climatevault/loan_window/contracts.py` `src/climatevault/loan_window/modes.py` `src/climatevault/loan_window/service.py` | `tests/test_loan_window.py` |

## 高风险边界

| 编号 | 可观察后果 | 处理位置 | 回归用例 |
| --- | --- | --- | --- |
| TRAP-14 | 同版互斥读数隔离后继续处理其他单据 | `src/climatevault/logger_timestamps/service.py` | `tests/test_logger_timestamps.py::test_exact_resends_and_conflicts` |
| TRAP-19 | 单据锁定优先于排队和默认动作 | `src/climatevault/custodian_rounds/service.py` | `tests/test_custodian_rounds.py::test_locked_cannot_book` |
| TRAP-23 | 可见日等于截止的单据属于下一个窗口 | `src/climatevault/logger_timestamps/service.py` | `tests/test_logger_timestamps.py::test_at_cut_is_future` |
| TRAP-26 | 陈旧发布请求保留已生效的派工版 | `src/climatevault/vault_dossier/service.py` | `tests/test_vault_dossier.py::test_stale_leaves_head` |
| TRAP-32 | 恒定训练轴避免除零和新偏移误放 | `src/climatevault/case_microclimate/service.py` | `tests/test_case_microclimate.py::test_constant_axis` |
| TRAP-42 | 未来修订绝不替换前序训练证据 | `src/climatevault/logger_timestamps/service.py` | `tests/test_logger_timestamps.py::test_late_revision_cannot_revise_past` |
| TRAP-43 | 回放没有正例时说明指标不可定义 | `src/climatevault/gallery_replay/service.py` | `tests/test_gallery_replay.py::test_no_positive_average_precision` |
| TRAP-44 | 未建档片区会拒识，异常流量高时禁止发布 | `src/climatevault/sensor_transitions/service.py` | `tests/test_sensor_transitions.py::test_unseen_blocks_when_majority` |
| TRAP-53 | 批中相邻样本不改变单条评分 | `src/climatevault/humidity_envelope/service.py` | `tests/test_humidity_envelope.py::test_point_invariance` |
| TRAP-54 | 账簿参数变化会改变模型摘要并重算 | `src/climatevault/humidity_envelope/service.py` | `tests/test_humidity_envelope.py::test_fitted_signature_tracks_source` |
| TRAP-61 | 柜组共同窗放不下任一单时整组候补，不拆排 | `src/climatevault/loan_window/service.py` | `tests/test_loan_window.py::test_any_member_without_common_window_moves_whole_group_to_wait` |
| TRAP-62 | 同柜组按组内最高时长与监测单元执行，高风险不降级 | `src/climatevault/loan_window/service.py` | `tests/test_loan_window.py::test_group_uses_highest_duration_and_monitoring_without_downgrade` |
| TRAP-63 | 柜组开柜截止不得越过午前窗 720 | `src/climatevault/loan_window/service.py` | `tests/test_loan_window.py::test_noon_window_is_a_hard_guard` |
| TRAP-64 | 同批柜组编排重跑逐单一致且可按原组合回查 | `src/climatevault/process.py` | `tests/test_loan_window.py::test_preview_rerun_is_stable_and_every_booking_traceable` |
