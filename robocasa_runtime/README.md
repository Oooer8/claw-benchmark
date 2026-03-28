# RoboCasa Runtime

`robocasa_runtime` 是 RoboCasa / robosuite 的常驻仿真运行时封装。它把单个环境实例托管成一个长期存活的 HTTP 服务，让外部程序可以在不嵌入仿真进程的情况下完成：

- 打开环境并启动 session / episode
- 连续读取 observation / state / render
- 按步发送控制信号
- 调试 viewer
- 通过一层更稳定的 agent skills 暴露能力

当前推荐先读三份文档：

- 开发者接口与生命周期: `docs/use_cases/runtime_api.md`
- 面向外部 agent 的 skills 设计: `docs/use_cases/agent_skills.md`
- RoboCasa 侧入口说明: `/home/superpku/clawbenchmark/robocasa/docs/use_cases/runtime_api.md`

## 快速开始

说明：

- runtime server 现在刻意使用单线程请求模型，以保证 `render_onscreen=true` 时 MuJoCo viewer 的桌面窗口由稳定的 runtime 线程驱动。
- onscreen viewer 主要用于本机调试；外部 agent 仍建议优先使用 `render_runtime_camera` 获取图像。

启动服务：

```bash
python -m robocasa_runtime.scripts.runtime_api_server --host 127.0.0.1 --port 8765
```

查看目录信息：

```bash
python -m robocasa_runtime.scripts.runtime_api_client options
python -m robocasa_runtime.scripts.runtime_api_client skills
python -m robocasa_runtime.scripts.runtime_api_client env-spec --env-name PickPlaceCounterToCabinet
```

打开环境：

```bash
python -m robocasa_runtime.scripts.runtime_api_client open \
  --body '{"env_name":"PickPlaceCounterToCabinet","robots":"PandaOmron"}'
```

通过 skill 打开环境：

```bash
python -m robocasa_runtime.scripts.runtime_api_client invoke-skill \
  --skill open_runtime_session \
  --body '{"env_name":"PickPlaceCounterToCabinet","robots":"PandaOmron"}'
```

检查动作和观测契约：

```bash
python -m robocasa_runtime.scripts.runtime_api_client invoke-skill \
  --skill inspect_action_schema \
  --body '{}'

python -m robocasa_runtime.scripts.runtime_api_client invoke-skill \
  --skill inspect_runtime_observables \
  --body '{}'
```

跑 demo：

```bash
python -m robocasa_runtime.scripts.demo_runtime_api --random-actions --with-depth
python -m robocasa_runtime.scripts.demo_runtime_api --onscreen --random-actions --with-depth --steps 50 --step-delay 0.1
```

关闭服务：

```bash
python -m robocasa_runtime.scripts.runtime_api_client shutdown
```

## 生命周期约定

- `open` / `open_runtime_session` 会直接 `reset()`，因此首个 episode 已经启动。
- `step` / `step_runtime_action` 是唯一推进仿真的操作。
- `reset_runtime_episode` 只在同一 session 内开始下一局。
- `done` 与 `success` 是不同信号，尤其在 `ignore_done=True` 时不能混为一谈。
- `auto_reset_on_done=True` 时，下一次 `step_runtime_action` 之前会先 reset，并在返回值里显式给出 `auto_reset_performed=true`。
- `get_runtime_status` 和 step 返回都会带 `lifecycle_phase`、`episode_step_count`、`session_step_count`，方便外部 agent 做状态机同步。

## 推荐接入方式

- 人类脚本调试：可以直接使用底层 `/api/*` 路由。
- 外部 agent：优先使用 `/api/skills` 和 `/api/skills/invoke`。
- 低维 / 状态型 agent：优先使用 `state_agent` skill set。
- 视觉型 agent：优先使用 `vision_agent` skill set，并倾向 `render_runtime_camera` 按需拉图，而不是每步携带大图 observation。

## 当前边界

目前 runtime 已经提供稳定的仿真生命周期和 skills 暴露面，但还没有绑定任何具体 agent 框架：

- 还没有内置 OpenClaw / OpenAI agent adapter
- 还没有多 session / 多环境并发托管
- 还没有 WebSocket / streaming observation 通道

这部分保持为“外接层”，便于你后续自行接入具体 agent。
