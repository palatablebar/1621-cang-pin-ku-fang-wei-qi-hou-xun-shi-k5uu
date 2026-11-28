# 藏品库房微气候巡视

博物馆库房保管员每日核对柜组巡查单。对同一柜组的湿度与露点偏移做时序监测，沿库房开放时段派发复测巡查。临展借出柜与无校准源分开处理，开柜时段外只排外壁监测。
内置数据是模拟业务单据，带历史结果、迟到回报、失校与缺测等情况，供本地复盘。

## 启动与跑一班

```sh
docker compose up --build -d --wait
curl -fsS http://127.0.0.1:19290/health
docker compose exec -T app python -m climatevault.cli validate
docker compose exec -T app python -m climatevault.cli preview --budget 10 --reserve 1
docker compose exec -T app python -m climatevault.cli replay
docker compose exec -T app pytest -q -p no:cacheprovider
```

打开 [工作台](http://127.0.0.1:19290/)，可以调预算、选片区、看单据与近窗回放。 [接口说明](http://127.0.0.1:19290/docs)由 OpenAPI 生成，可离线获取 `/openapi.json`。
查询 `/api/decisions?limit=5` 可快速查看当班处置，`/api/replay` 返回近窗实测对照，`/api/compare` 同时回看两个方案的处置变化和预计暴露。
`POST /api/scenario` 接收 `budget`、`reserve`、`region`、`start`、`stop`。在 `POST /api/compare` 中将两份参数分别放进 `baseline`、`proposal`。发布时把预览的摘要、版号与当时参数交给 `/api/publish`。

通过 `SOURCE_FILE` 指定自备 CSV，在隔离环境中使用 `DISPATCH_STORE` 指向独立归档目录。
`docker compose down` 停止服务，已发布记录保存在 Compose 的归档卷中。

### 临展借出午前窗（柜组一次开柜）

临展借出只剩午前窗时，用柜组编排把同柜多张复测单合并为一次开柜，避免各占一次额度：

```sh
python -m climatevault.cli preview --budget 12 --start 360 --stop 720 --grouping cabinet
```

`grouping=cabinet` 要求 `stop≤720`；同柜组按组内最高时长与监测单元执行、逐单保留风险等级，任一单进不了共同窗则整组候补不拆排。结果见 `loan_window.cabinet_groups` 与逐单 `loan_group` 追溯，发布与回查仍走 `/api/publish`、`/api/ledger/{id}`。工作台表单的「开柜编排」可直接切换。

[数据和模型契约](docs/SPEC.md) · [操作与处置流程](docs/OPERATIONS.md) · [回归索引](docs/DEPTH.md)
