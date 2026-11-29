# 有轨电车制动片镟磨复核

车组检修工使用本工程处理制动闸位。模型输出剩余磨耗裕量（毫米），再结合现场证据决定本班资源去向。

## 运行

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
docker compose exec -T app python -m tram_brake.cli audit
docker compose exec -T app python -m tram_brake.cli preview
docker compose exec -T app python -m tram_brake.cli export
```

工作台位于 `http://127.0.0.1:21807/`。 接口说明见 `/docs`。Docker 以外可安装 `requirements.txt` 并设置 `PYTHONPATH=src`。不联网下载模型或样本。演练样本由确定性程序合成，与任何真实客户、资产和生产记录无关。

## 交班

- 保守裕量越低越早安排。
- 同车对称闸位需成对入位，缺一侧读数先封存。
- 量具批次带校验偏差范围，同批闸片厚度随同一偏差漂移；偏差范围内入位结论会变的车先候核。
- 预览附量具复测单，复测名额有限，按裕量从低到高排序，并标注每单复测能了结的候核车数。
- 合格量具的复测记录只校正原量具批次；复测记录可晚于截点送达，重放预览即更新待签安排，已签发凭证保留原判断。
- 在预览中检查复核卡、模型留出验证和已安排数量。签发须传该预览指纹以及当前签发指纹。重复签发回读原凭证，旧版本与并行写入发生冲突时保留最新记录。
- `GET /api/profile` 查看隔离记录，`GET /api/model/audit` 查看训练与留出验证，`GET /api/tickets/{ticket}` 回查观测源。`GET /api/plan` 预览，`POST /api/plan/issue` 签发。`GET /api/export` 下载清单，`GET /api/compare?capacity=0` 回读额度变更在各区域的调入调出。单据依据显示测量扰动对预测的影响。

[业务契约](docs/SPEC.md) · [模块与测试](docs/DEPTH.md) · [交班与回放](docs/OPERATIONS.md)
