# LangGraph 项目文档生成 — Prompt 总方案

## 方案概述

本方案为 LangGraph 开源项目设计了一套完整的 Prompt 体系，用于指导大模型阅读项目代码并生成三类专业文档。

## 执行策略

### 推荐模型
- **代码注释**: Claude 3.5 Sonnet / GPT-4o（需要精确理解代码语义）
- **接口文档**: Claude 3.5 Sonnet / GPT-4o（需要结构化输出能力）
- **架构文档**: Claude 3.5 Sonnet（需要强大的系统性思维和图表生成能力）

### 上下文管理策略

由于 LangGraph 是大型 monorepo（核心库 `pregel/main.py` 单文件 3670 行），需要分批喂入代码：

#### 批次 1: 类型与接口层（约 5K tokens）
```
langgraph/types.py
langgraph/constants.py
langgraph/errors.py
langgraph/config.py
```

#### 批次 2: 图构建层（约 8K tokens）
```
langgraph/graph/__init__.py
langgraph/graph/state.py（前 500 行：StateGraph 类定义）
langgraph/graph/message.py
```

#### 批次 3: 函数式 API（约 4K tokens）
```
langgraph/func/__init__.py
```

#### 批次 4: 执行引擎（约 10K tokens）
```
langgraph/pregel/protocol.py
langgraph/pregel/main.py（关键方法：invoke, stream, get_state）
langgraph/pregel/_runner.py
```

#### 批次 5: 状态管理（约 5K tokens）
```
langgraph/channels/base.py
langgraph/channels/last_value.py
langgraph/channels/binop.py
langgraph/channels/topic.py
langgraph/runtime.py
```

#### 批次 6: 持久化层（约 6K tokens）
```
checkpoint/base/__init__.py
checkpoint/memory/__init__.py
```

#### 批次 7: 预构建组件（约 8K tokens）
```
prebuilt/chat_agent_executor.py
prebuilt/tool_node.py
```

---

## 三阶段 Prompt 文件

| 阶段 | 文件 | 目标 |
|------|------|------|
| Phase 1 | [`phase1_code_comments.md`](./phase1_code_comments.md) | 代码注释：Google Style docstring + 行内注释 |
| Phase 2 | [`phase2_api_documentation.md`](./phase2_api_documentation.md) | 接口文档：21 个公开 API 的完整文档 |
| Phase 3 | [`phase3_architecture_design.md`](./phase3_architecture_design.md) | 架构文档：6 大类架构图和调用链路图 |

---

## 使用方法

### 方法一：单次对话（推荐用于 Phase 1 和 Phase 2）

```
1. 将对应 Phase 的 Prompt 文件内容作为 System Prompt
2. 按批次将代码文件内容作为 User Message 发送
3. 收集模型输出，合并为完整文档
```

### 方法二：多轮对话（推荐用于 Phase 3）

```
1. 第一轮：发送 Phase 3 Prompt + 批次 1-3 的代码
   → 生成整体架构图和构建流程图
2. 第二轮：发送批次 4-5 的代码
   → 生成执行引擎架构图和调用链路图
3. 第三轮：发送批次 6-7 的代码
   → 生成持久化数据流图和部署架构图
4. 第四轮：要求整合所有图表
   → 生成完整的架构设计文档
```

### 方法三：自动化脚本

可以编写脚本自动化执行：
```python
# 伪代码示例
for phase in [phase1, phase2, phase3]:
    for batch in phase.batches:
        code_content = read_files(batch.files)
        prompt = phase.system_prompt + code_content
        result = llm.generate(prompt)
        save_output(result, phase.output_file)
```

---

## 输出文件结构

```
docs/
├── code_comments/           # Phase 1 输出
│   ├── types_comments.md
│   ├── graph_comments.md
│   ├── pregel_comments.md
│   └── ...
├── api_reference/           # Phase 2 输出
│   ├── graph_api.md
│   ├── functional_api.md
│   ├── types_api.md
│   ├── checkpoint_api.md
│   ├── prebuilt_api.md
│   └── runtime_api.md
└── architecture/            # Phase 3 输出
    ├── system_architecture.md
    ├── execution_engine.md
    ├── call_chains.md
    ├── data_flow.md
    ├── design_patterns.md
    └── deployment.md
```

---

## 质量检查清单

### Phase 1 检查项
- [ ] 所有公开类和函数都有 docstring
- [ ] docstring 遵循 Google Style
- [ ] 关键算法有行内注释说明设计意图
- [ ] 使用单反引号（非 Sphinx 双反引号）
- [ ] 保留了原有的高质量注释

### Phase 2 检查项
- [ ] 21 个公开 API 全部覆盖
- [ ] 每个 API 都有可运行的代码示例
- [ ] 参数表完整（类型、必选、默认值、描述）
- [ ] 异常和边界情况有说明
- [ ] API 之间有交叉引用

### Phase 3 检查项
- [ ] 所有 Mermaid 图表语法正确可渲染
- [ ] 分层架构图覆盖所有层次
- [ ] invoke() 调用链路完整（12 步）
- [ ] interrupt/resume 流程清晰
- [ ] 5 种 Agent 模式都有架构图
- [ ] 每张图有说明文字
