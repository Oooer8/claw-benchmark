# RoboCasa Runtime API 位置说明

RoboCasa 的 Runtime API 已迁移到独立兄弟包 `robocasa_runtime`。如果你是从 RoboCasa 主仓库文档跳转过来，当前推荐入口如下：

- 开发者接口与生命周期文档:
  [runtime_api.md](/home/superpku/clawbenchmark/robocasa_runtime/docs/use_cases/runtime_api.md)
- 外部 agent skills 设计文档:
  [agent_skills.md](/home/superpku/clawbenchmark/robocasa_runtime/docs/use_cases/agent_skills.md)
- 运行时核心实现:
  [runtime_api.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/runtime_api.py)
- skill 定义:
  [runtime_skills.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/runtime_skills.py)
- 服务端入口:
  [runtime_api_server.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/scripts/runtime_api_server.py)
- CLI client:
  [runtime_api_client.py](/home/superpku/clawbenchmark/robocasa_runtime/robocasa_runtime/scripts/runtime_api_client.py)

当前推荐的理解顺序是：

1. 先读 `runtime_api.md` 理解 session / episode / step 生命周期
2. 再读 `agent_skills.md` 理解对外 skill contract
3. 最后按需读代码实现

如果你后续要自己接 OpenClaw 或其他 agent，建议把 `robocasa_runtime` 当成稳定的仿真后端，而不是直接在 RoboCasa 主仓库里混入某个具体 agent 框架的逻辑。
