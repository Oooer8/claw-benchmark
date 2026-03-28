# RoboCasa Runtime API 开发者文档

本文档面向需要把 RoboCasa 当作“长期驻留的可控仿真后端”来使用的开发者。重点不是枚举所有底层实现细节，而是明确：

- 运行时的系统边界
- session / episode / step 的生命周期设计
- 当前代码已经实现了什么
- 对外 agent 应该优先依赖哪些接口与 skills

如果你的接入对象是外部 agent，而不是人类脚本，请同时阅读 [agent_skills.md](/home/superpku/clawbenchmark/robocasa_runtime/docs/use_cases/agent_skills.md)。

## 1. 代码入口

核心代码位于：

- 服务端入口: [runtime_api_server.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/scripts/runtime_api_server.py)
- 运行时主体: [runtime_api.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/runtime_api.py)
- skill 定义: [runtime_skills.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/runtime_skills.py)
- CLI client: [runtime_api_client.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/scripts/runtime_api_client.py)
- Demo: [demo_runtime_api.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/scripts/demo_runtime_api.py)

底层环境能力来自：

- RoboCasa kitchen tasks: [kitchen.py](/home/superpku/clawbenchmark/robocasa/robocasa/environments/kitchen/kitchen.py)
- robosuite 基础环境生命周期: [base.py](/home/superpku/clawbenchmark/robosuite/robosuite/environments/base.py)
- robosuite 机器人动作拼装: [robot.py](/home/superpku/clawbenchmark/robosuite/robosuite/robots/robot.py)

## 2. 系统结构

运行结构可以理解为三层：

1. `runtime_api_server.py`
   负责 HTTP 路由、JSON 编解码、错误处理、服务启动与关闭。
2. `RoboCasaRuntime`
   负责单个活动环境实例的 open / reset / step / render / close 和 skill 调度。
3. RoboCasa / robosuite / MuJoCo
   负责环境本体、控制器、观测、渲染、viewer 和任务成功判定。

当前 runtime 的关键边界是：

- 一次只托管一个活动环境
- 服务常驻，episode 结束不导致进程退出
- 所有共享状态通过 `threading.RLock()` 保护
- HTTP 服务刻意保持单线程请求执行，这样 `render_onscreen=true` 时 viewer 生命周期会落在稳定的 runtime 线程上
- `GET /api/skills` / `POST /api/skills/invoke` 是面向 agent 的稳定表面

## 3. 最佳生命周期设计

对于“外接 agent 控制仿真”的场景，建议把生命周期拆成四个层级：

### 3.1 进程生命周期

- 启动 server
- server 常驻
- 关闭 server

### 3.2 session 生命周期

- `open_runtime_session`
  创建或替换当前环境实例
- `close_runtime_session`
  释放环境、清空缓存状态

### 3.3 episode 生命周期

- `open_runtime_session` 会立即启动首个 episode
- `reset_runtime_episode` 在同一 session 内开启下一局
- `done` 只是当前 episode 的终止信号，不代表 server 停止

### 3.4 step 生命周期

- `step_runtime_action` 是唯一推进仿真的操作
- 观测读取和渲染都不推进仿真
- 若 `auto_reset_on_done=True`，下一次 step 前会先 reset，再应用动作

## 4. 当前实现状态

当前代码已经实现了以下关键点：

- 单环境常驻 runtime
- `open` 触发首局 `reset()`
- step / observation / state / render / viewer 的统一 JSON 接口
- skill 目录与 skill 调用入口
- `success` 与 `done` 的分离
- `pending_auto_reset` 标记
- `lifecycle_phase`、`episode_step_count`、`session_step_count`
- `auto_reset_performed` 与 `previous_episode_id`
- `inspect_runtime_observables` 观测自描述能力
- 动作输入“一次只能选一种 payload 形式”的显式校验
- viewer 状态信号区分 `viewer_initialized`、`viewer_handle_created` 与真正运行中的 `viewer_active`

当前尚未实现：

- 多环境并发托管
- WebSocket / streaming observation
- 任何具体 agent adapter
- batch rollout manager

这部分是有意保留的，因为它们属于 runtime 外层，而不是仿真套件内核。

## 5. 生命周期状态机

runtime 会在状态里暴露 `lifecycle_phase`：

- `idle`
  当前没有打开环境
- `episode_active`
  session 已打开，episode 正在运行
- `episode_done`
  当前 episode 已结束，等待显式 reset
- `episode_done_pending_auto_reset`
  当前 episode 已结束，且下一次 step 前会自动 reset

推荐 agent 始终把 `lifecycle_phase` 当成主状态，而不是只盯着单个 `done` 字段。

## 6. 信号解释

### 6.1 `success`

由 RoboCasa 任务自身 `_check_success()` 给出，代表任务目标是否达成。

### 6.2 `done`

由环境 episode 终止条件给出，通常受 horizon 和 `ignore_done` 影响。

### 6.3 `pending_auto_reset`

如果 `auto_reset_on_done=True` 且上一步已经 `done`，那么 runtime 会标记下一次 step 前需要 reset。

### 6.4 `auto_reset_performed`

只在 `step_runtime_action` 返回中出现。表示这次真正执行 action 之前，runtime 已经自动 reset 过了。

### 6.5 `episode_step_count` / `session_step_count`

- `episode_step_count`
  当前 episode 内步数
- `session_step_count`
  当前 session 自打开以来累计步数

### 6.6 `viewer_initialized` / `viewer_handle_created` / `viewer_active`

- `viewer_initialized`
  runtime 已经创建 viewer renderer 包装对象
- `viewer_handle_created`
  MuJoCo viewer handle 已经创建
- `viewer_active`
  viewer handle 仍在运行，而不只是“曾经创建过”

对于本机调试来说，这三个字段比单一布尔值更可靠。尤其 `viewer_active=true` 现在代表 viewer 句柄处于运行态，而不是只看内部对象是否非空。

## 7. 观测面设计

当前 runtime 提供三种互补的观测面：

### 7.1 缓存 observation

接口：

- `POST /api/env/observations`
- skill: `read_runtime_observation`

适合：

- 低维状态 agent
- 读取上一 step 已经计算好的 observation

### 7.2 observable 元数据

接口：

- `POST /api/env/observables`
- skill: `inspect_runtime_observables`

适合：

- 查看有哪些 observable
- 判断当前 observation 实际暴露了哪些 keys
- agent bootstrap 阶段做观测契约发现

### 7.3 按需 render

接口：

- `POST /api/env/render`
- skill: `render_runtime_camera`

适合：

- 视觉 agent
- 临时高分辨率拉图
- 不希望每步都在 observation 里携带大图像

## 8. 控制面设计

当前支持四种动作输入形式：

- `action_vector`
- `action_dict`
- `robot_actions`
- `sample_random_action=true`

现在 runtime 会强制要求四选一，避免外部 agent 同时传多种 payload 后产生歧义。

推荐：

- 单机器人优先 `action_dict`
- 多机器人优先 `robot_actions`
- 不建议 LLM 直接长期手写大 `action_vector`

## 9. Skills 与 raw API 的关系

raw API 是底层传输面：

- `GET /api/options`
- `POST /api/env/open`
- `POST /api/env/step`
- `POST /api/env/observations`
- `POST /api/env/observables`
- `POST /api/env/state`
- `POST /api/env/render`
- `POST /api/env/viewer/*`

skills 是对 agent 更友好的语义层：

- `GET /api/skills`
- `POST /api/skills/invoke`

其中 `/api/skills` 会返回：

- 所有 skill 定义
- 推荐 skill sets
- 生命周期契约
- 当前 runtime 状态快照

## 10. 推荐 skill sets

当前内置五组推荐 skill：

- `catalog_agent`
  只做任务发现，不打开环境
- `minimal_control_agent`
  只控制，不显式消费观测细节
- `state_agent`
  默认推荐，适合低维或混合状态型 agent
- `vision_agent`
  按需拉图，不依赖 observation 中的大图像
- `debug_agent`
  在 `state_agent` 基础上加入 viewer 控制

更详细说明见 [agent_skills.md](/home/superpku/clawbenchmark/robocasa_runtime/docs/use_cases/agent_skills.md)。

## 11. 推荐工作流

### 11.1 人类脚本 / 快速调试

1. `GET /api/options`
2. `POST /api/env/open`
3. `POST /api/env/action`
4. `POST /api/env/step`
5. `POST /api/env/observations` / `render`
6. `GET /api/status`
7. `POST /api/env/close`

### 11.2 外部状态型 agent

1. `list_runtime_catalog`
2. `describe_runtime_environment`
3. `open_runtime_session`
4. `inspect_action_schema`
5. `inspect_runtime_observables`
6. 循环：
   `step_runtime_action`
   `read_runtime_observation`
   `get_runtime_status`
7. `reset_runtime_episode`
8. `close_runtime_session`

### 11.3 外部视觉 agent

1. `list_runtime_catalog`
2. `describe_runtime_environment`
3. `open_runtime_session`
4. `inspect_action_schema`
5. `inspect_runtime_observables`
6. 循环：
   `step_runtime_action`
   `render_runtime_camera`
   `get_runtime_status`
7. `close_runtime_session`

## 12. 常用命令

启动服务：

```bash
python -m robocasa_runtime.scripts.runtime_api_server --host 127.0.0.1 --port 8765
```

查看 skills：

```bash
python -m robocasa_runtime.scripts.runtime_api_client skills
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

查看动作 schema：

```bash
python -m robocasa_runtime.scripts.runtime_api_client invoke-skill \
  --skill inspect_action_schema \
  --body '{}'
```

查看 observable 契约：

```bash
python -m robocasa_runtime.scripts.runtime_api_client invoke-skill \
  --skill inspect_runtime_observables \
  --body '{}'
```

运行 demo：

```bash
python -m robocasa_runtime.scripts.demo_runtime_api --random-actions --with-depth
```

关闭服务：

```bash
python -m robocasa_runtime.scripts.runtime_api_client shutdown
```

## 13. 实践建议

- 让 runtime 负责“仿真生命周期与执行”，让外部 agent 负责“规划与决策”。
- 不要让 agent 直接依赖 RoboCasa Python 对象；通过 skill 面通信更稳定。
- 视觉 agent 尽量按需拉图，而不是把 observation 变成大带宽视频流。
- 调试阶段多看 `lifecycle_phase`、`auto_reset_performed`、`episode_step_count`，这三个字段最能帮助定位 episode 边界错误。
- 如果未来要支持 OpenClaw，建议在 skill 层之上再做一层 adapter，而不是把 runtime 改造成 OpenClaw 私有后端。
