# 示例（全部为虚构数据）

| 文件 | 说明 |
|---|---|
| `group-messages.json` | 统一消息 JSON：2 个虚构群、2026-10-19 至 10-23 共 35 条消息，含引用、链接、文件、zstd 长消息、系统消息、撤回、同名消歧、提示注入测试句 |
| `semantic.weekly.json` | 针对上面数据的周报语义稿示例（模拟 Agent 输出），可直接通过 `validate` |

生成同样数据的明文镜像（WeinanHu 目录布局）：

```bash
python -m wechat_summary.demo_data ./demo-mirror
```

用 JSON 跑通全流程：

```bash
python wechat_summary.py prepare --source-json examples/group-messages.json \
  --chats "独立开发者交流群,周末徒步小队" --period weekly --date 2026-10-21 --out-root ./out
python wechat_summary.py validate --run <run_dir> --semantic examples/semantic.weekly.json
python wechat_summary.py render --run <run_dir> --theme all --format md,html,png
```

示例语义稿里有 `for_me`，需要在配置里设置 `me.names: [阿栗]`（或 `me.ids: [wxid_demo_self]`），否则校验会提示“未配置我的身份”。
