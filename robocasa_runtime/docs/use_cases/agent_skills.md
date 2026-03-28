# RoboCasa Runtime Agent Skills

本文档描述 `robocasa_runtime` 面向外部 agent 的 skill 设计。这里的 skill 不是某个特定 agent 框架的实现细节，而是一层稳定、机器可读、围绕仿真生命周期组织过的能力契约。

如果你后续要自己接 OpenClaw 或别的 agent，这一层就是推荐的对接边界。当前不内置任何具体 agent adapter，这样 runtime 保持为通用仿真后端。

## 1. 最佳生命周期设计

对外接 agent 的仿真套件，最稳妥的设计不是“暴露很多原始函数”，而是明确划分下面五层责任：

1. 进程层
   运行时进程常驻，环境不随着一次 episode 结束而退出。
2. session 层
   一个打开的环境实例就是一个 session；它持续到显式关闭，或被新的 open 覆盖。
3. episode 层
   一个 episode 由 reset 边界定义；同一 session 内可以多次 reset。
4. control / perception 层
   控制和观测表面分离，step 是唯一推进仿真的操作，观测读取应支持“缓存读取”和“按需渲染”两种模式。
5. skill 层
   对 agent 暴露语义稳定的技能，而不是要求 agent 直接理解所有底层 `/api/*` 路由细节。

这套设计的核心收益是：

- agent 不会把 session、episode、step 混在一起
- `done`、`success`、`auto reset` 可以被清楚区分
- 视觉型 agent 和低维状态型 agent 可以共享同一个 runtime，但使用不同 skill set
- 未来替换外部 agent 框架时，不必改动仿真核心

## 2. 当前实现了哪些

当前 runtime 已经实现：

- 单个常驻 session 的 HTTP runtime server
- `open -> reset -> step* -> reset -> close` 的完整单环境生命周期
- `open_runtime_session` 启动首个 episode 的明确约定
- `step_runtime_action` 作为唯一推进仿真的 skill
- `get_runtime_status` 返回 session / episode / lifecycle 信号
- `read_runtime_observation`、`render_runtime_camera`、`read_runtime_state_snapshot` 三种不同粒度的观测面
- `inspect_action_schema` 暴露动作维度、上下界和分机器人 action 切片
- `inspect_runtime_observables` 暴露 observable 元数据与当前 observation keys
- `control_runtime_viewer` 作为调试型 skill
- 推荐 skill sets：`catalog_agent`、`minimal_control_agent`、`state_agent`、`vision_agent`、`debug_agent`

当前还没有做，且现在刻意不做：

- 内置 OpenClaw / 其他 agent adapter
- 多 session 并发托管
- 流式 observation 推送
- 批量环境或分布式 rollout 管理
- agent memory / planner / tool router

这些应该留在 runtime 外层，由你后续按具体 agent 框架决定。

## 3. 本次谨慎改进

为了让未来外接 agent 更稳，这次 runtime 做了几项克制但关键的增强：

### 3.1 生命周期信号更明确

`get_runtime_status` 和 `step_runtime_action` 现在会显式返回：

- `lifecycle_phase`
  当前是 `idle`、`episode_active`、`episode_done` 还是 `episode_done_pending_auto_reset`
- `episode_step_count`
  当前 episode 内的 step 计数
- `session_step_count`
  当前 session 内累计的 step 计数
- `auto_reset_performed`
  这次 `step_runtime_action` 之前是否先自动 reset 了
- `previous_episode_id`
  若自动 reset 发生，返回上一个 episode id，便于 agent 做边界对齐

### 3.2 动作输入更安全

`step_runtime_action` 现在强制要求四种动作形式里“恰好一种”：

- `action_vector`
- `action_dict`
- `robot_actions`
- `sample_random_action=true`

同时对 `action_vector` 做了维度校验，避免外部 agent 误传错误长度后在底层控制器里静默失败。

### 3.3 观测发现能力补齐

此前 raw API 有 `/api/env/observables`，但 skill 层没有等价能力。现在新增：

- `inspect_runtime_observables`

它返回：

- observable 元数据
- 当前缓存 observation keys
- 当前缓存 observation summary

这样 agent 在第一次 `open_runtime_session` 后，就能先理解“有哪些可读信号”和“当前 observation 实际带了哪些 key”，而不是盲猜。

## 4. 关键设计约定

### 4.1 session 与 episode

- `open_runtime_session`
  打开环境并立即开始首个 episode
- `reset_runtime_episode`
  在同一 session 内开始下一局
- `close_runtime_session`
  关闭 session，清空缓存状态

### 4.2 step 是唯一推进仿真的 skill

下面这些 skill 都不推进仿真：

- `get_runtime_status`
- `inspect_action_schema`
- `inspect_runtime_observables`
- `read_runtime_observation`
- `read_runtime_state_snapshot`
- `render_runtime_camera`
- `control_runtime_viewer`

### 4.3 viewer skill 是本地调试面，不是主视觉面

- `render_onscreen=true` 主要服务于本机开发和排障
- `control_runtime_viewer` 只应该用于本地调试，不应成为 agent 的主 perception 通道
- 视觉型 agent 仍应优先使用 `render_runtime_camera`
- runtime 现在把 viewer 状态拆成 `viewer_initialized`、`viewer_handle_created`、`viewer_active`，避免把“请求开窗”误报成“窗口一定正常运行”

只有 `step_runtime_action` 会真正调用 `env.step(...)`。

### 4.3 success 与 done 必须分开理解

在 RoboCasa / robosuite 里：

- `success`
  来自任务的 `_check_success()`
- `done`
  来自 episode 终止条件，通常和 horizon / `ignore_done` 有关

特别是在 kitchen 环境常见的 `ignore_done=True` 配置下：

- `success=True` 并不意味着 `done=True`
- `done=True` 也不应被理解为“服务停止了”

### 4.4 视觉输入推荐按需拉取

外部视觉 agent 推荐优先考虑：

- `use_camera_obs=false`
- 用 `render_runtime_camera` 在需要时拉图

这样可以避免每一步都把多视角图像塞进 observation，减少网络传输和 agent 上下文压力。

## 5. 推荐 skill sets

### 5.1 `catalog_agent`

适合只做发现和选型的 agent：

- `list_runtime_catalog`
- `describe_runtime_environment`

### 5.2 `minimal_control_agent`

适合已经知道观测契约、只需要控制闭环的 agent：

- `open_runtime_session`
- `get_runtime_status`
- `inspect_action_schema`
- `step_runtime_action`
- `reset_runtime_episode`
- `close_runtime_session`

### 5.3 `state_agent`

默认推荐给低维状态 / 混合状态型 agent：

- `list_runtime_catalog`
- `describe_runtime_environment`
- `open_runtime_session`
- `get_runtime_status`
- `inspect_action_schema`
- `inspect_runtime_observables`
- `step_runtime_action`
- `read_runtime_observation`
- `read_runtime_state_snapshot`
- `reset_runtime_episode`
- `close_runtime_session`

### 5.4 `vision_agent`

推荐给主要依赖图像输入的 agent：

- `list_runtime_catalog`
- `describe_runtime_environment`
- `open_runtime_session`
- `get_runtime_status`
- `inspect_action_schema`
- `inspect_runtime_observables`
- `step_runtime_action`
- `render_runtime_camera`
- `read_runtime_state_snapshot`
- `reset_runtime_episode`
- `close_runtime_session`

### 5.5 `debug_agent`

在 `state_agent` 的基础上增加：

- `control_runtime_viewer`

## 6. Skill 说明

### 6.1 discovery

- `list_runtime_catalog`
  列出任务、机器人、控制器、布局、风格、物体类别和默认 open 配置
- `describe_runtime_environment`
  返回环境类 docstring、模块路径、MRO 和构造签名

### 6.2 session / monitoring

- `open_runtime_session`
  打开环境并开始首个 episode
- `get_runtime_status`
  返回当前运行时状态，不推进仿真
- `reset_runtime_episode`
  开始下一局
- `close_runtime_session`
  关闭当前 session

### 6.3 control

- `inspect_action_schema`
  动作维度、上下界、机器人切片、payload 示例
- `step_runtime_action`
  单步控制，并返回 lifecycle / reward / success / done / auto reset 信号

### 6.4 perception / inspection

- `inspect_runtime_observables`
  查看 observable 清单以及当前 observation keys
- `read_runtime_observation`
  读取缓存 observation，或按 keys 过滤
- `render_runtime_camera`
  按需渲染 RGB / RGB-D
- `read_runtime_state_snapshot`
  读取 sim / scene / robot 层调试状态

### 6.5 debug

- `control_runtime_viewer`
  刷新 onscreen viewer 或切换 camera

## 7. 推荐调用顺序

### 7.1 低维状态 agent

1. `list_runtime_catalog`
2. `describe_runtime_environment`
3. `open_runtime_session`
4. `inspect_action_schema`
5. `inspect_runtime_observables`
6. 循环：
   `step_runtime_action`
   `read_runtime_observation`
   `get_runtime_status`
7. 需要新一局时：
   `reset_runtime_episode`
8. 结束时：
   `close_runtime_session`

### 7.2 视觉 agent

1. `list_runtime_catalog`
2. `describe_runtime_environment`
3. `open_runtime_session`
4. `inspect_action_schema`
5. `inspect_runtime_observables`
6. 循环：
   `step_runtime_action`
   `render_runtime_camera`
   `get_runtime_status`
7. 需要调试时再读：
   `read_runtime_state_snapshot`
8. 结束时：
   `close_runtime_session`

## 8. HTTP 对应关系

skill 层通过以下接口暴露：

- `GET /api/skills`
- `POST /api/skills/invoke`

raw API 仍然保留：

- 人类调试或脚本快速试验可以直连 `/api/*`
- 正式外接 agent 时，推荐优先使用 `/api/skills*`

## 9. 后续接 OpenClaw 时的建议边界

你后续自己接 OpenClaw 或其他 agent 时，建议这样分层：

- OpenClaw / agent 负责：
  planner、memory、tool routing、prompting、策略逻辑
- `robocasa_runtime` 负责：
  session / episode 生命周期、控制执行、观测读取、viewer 调试、skill 契约

不要让 agent 直接持有 RoboCasa 环境对象，也不要把 runtime 改成某个单一 agent 框架的内嵌插件。保持“外部 agent <-> skills <-> runtime <-> RoboCasa/robosuite”这条边界，会更稳，也更容易维护。
