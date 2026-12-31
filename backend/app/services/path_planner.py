"""学习路径规划器。

当前使用本地模板规划器（不依赖外部 AI，保证未配置模型密钥时也可用）。
规划结果统一经过 ``PathPlan``（Pydantic 校验：3–6 个阶段、每阶段 1–6 个单元、
单元必须带知识点标签与预计时长）后才入库；后续接入 AI 时，只需让模型返回
同一 JSON Schema 并做校验重试，入库逻辑保持不变。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# 结构化输出 Schema（也是未来 AI 生成路径的返回格式）
# ---------------------------------------------------------------------------
class PlanUnit(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    objectives: list[str] = Field(min_length=1, max_length=6)
    knowledge_points: list[str] = Field(min_length=1, max_length=8)
    estimated_minutes: int = Field(ge=10, le=600)


class PlanStage(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    objective: str = Field(min_length=2, max_length=500)
    acceptance_criteria: str = Field(default="", max_length=500)
    estimated_minutes: int = Field(ge=10, le=3000)
    units: list[PlanUnit] = Field(min_length=1, max_length=6)


class PathPlan(BaseModel):
    summary: str = Field(min_length=2, max_length=500)
    stages: list[PlanStage] = Field(min_length=3, max_length=6)


# ---------------------------------------------------------------------------
# 模板定义
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _UnitT:
    title: str
    kps: tuple[str, ...]
    objectives: tuple[str, ...]
    minutes: int


@dataclass(frozen=True)
class _StageT:
    title: str
    objective: str
    acceptance: str
    units: tuple[_UnitT, ...]


def _u(title: str, kps: tuple[str, ...], objectives: tuple[str, ...], minutes: int = 45) -> _UnitT:
    return _UnitT(title=title, kps=kps, objectives=objectives, minutes=minutes)


def _s(title: str, objective: str, acceptance: str, *units: _UnitT) -> _StageT:
    return _StageT(title=title, objective=objective, acceptance=acceptance, units=units)


TEMPLATES: dict[str, tuple[_StageT, ...]] = {
    "data_analysis": (
        _s(
            "Python 编程基础",
            "补齐数据分析所需的 Python 语法与代码能力",
            "能独立编写包含函数、循环和文件读写的小脚本并解释运行结果",
            _u("环境搭建与基础语法", ("Python 环境", "变量与数据类型"), ("完成 Python 环境配置", "掌握变量、数字、字符串等基本类型")),
            _u("流程控制与函数", ("条件与循环", "函数"), ("用条件与循环解决简单问题", "会定义函数并组织代码")),
            _u("列表、字典与推导式", ("列表与字典", "推导式"), ("熟练使用列表和字典存储数据", "能用推导式简化数据处理")),
            _u("文件读写与异常处理", ("文件读写", "异常处理"), ("读写 CSV/TXT 文件", "处理常见运行时错误")),
        ),
        _s(
            "数据处理基础：NumPy 与 Pandas",
            "掌握用 NumPy 和 Pandas 读取、清洗和整理表格数据",
            "能独立读取一份脏数据并完成清洗、筛选、排序与分组聚合",
            _u("NumPy 数组与向量化运算", ("NumPy", "向量化计算"), ("创建与变形数组", "理解向量化运算的优势")),
            _u("Pandas Series 与 DataFrame", ("Pandas", "DataFrame"), ("理解 Series/DataFrame 结构", "完成索引、切片与列操作")),
            _u("数据读取与清洗", ("数据清洗", "缺失值处理"), ("读取 CSV/Excel 数据", "处理缺失值、重复值和类型转换")),
            _u("筛选、排序与分组聚合", ("数据筛选", "分组聚合"), ("按条件筛选与排序", "用 groupby 完成分组统计")),
        ),
        _s(
            "数据分析实战",
            "通过真实数据集完成探索性分析与可视化",
            "能输出一份包含结论、图表和代码的分析报告",
            _u("描述性统计与探索性分析", ("描述性统计", "探索性数据分析"), ("计算常用统计指标", "从分布和相关性中发现数据特征")),
            _u("时间序列与透视表", ("时间序列", "透视表"), ("处理日期时间数据", "用透视表做多维汇总")),
            _u("数据可视化入门", ("Matplotlib", "数据可视化"), ("绘制折线图、柱状图、散点图", "根据数据关系选择合适图表")),
            _u("综合案例：销售数据分析", ("数据分析实战",), ("完成一份端到端分析案例", "从数据中提炼可执行结论"), 60),
        ),
        _s(
            "可视化表达与报告输出",
            "把分析结果用清晰的图表和结构化报告表达出来",
            "能产出一份图文并茂、结论清晰的数据分析报告",
            _u("图表选型与配色原则", ("图表设计", "Seaborn"), ("掌握常见图表适用场景", "用 Seaborn 美化图表")),
            _u("用图表讲好数据故事", ("数据叙事",), ("组织图表顺序与标题", "突出核心结论与异常点")),
            _u("分析报告结构与写作", ("分析报告",), ("掌握「结论先行」的报告结构", "写出可执行的建议"), 40),
        ),
        _s(
            "项目实战与进阶方向",
            "完成一个可展示的端到端项目并规划后续进阶路线",
            "能独立完成并讲解一个数据分析项目，明确下一步学习方向",
            _u("端到端数据分析项目", ("项目实战", "数据清洗", "数据可视化"), ("自选数据集完成完整分析", "整理项目代码与 README"), 90),
            _u("代码组织与结果复现", ("Notebook", "代码规范"), ("把 Notebook 整理为可复现脚本", "固定随机种子与依赖版本")),
            _u("进阶路线：SQL 与机器学习", ("SQL", "机器学习入门"), ("了解 SQL 查询基础", "了解机器学习能解决什么问题"), 40),
        ),
    ),
    "python": (
        _s(
            "开发环境与基础语法",
            "搭建 Python 开发环境，掌握编写程序的基本语法",
            "能独立编写并运行一个包含输入输出和流程控制的 Python 程序",
            _u("环境搭建与第一个程序", ("Python 环境",), ("安装并配置 Python 与编辑器", "运行第一个 Python 程序")),
            _u("变量与数据类型", ("变量与数据类型",), ("理解变量与赋值", "掌握数字、字符串、布尔值")),
            _u("运算符与输入输出", ("运算符", "输入输出"), ("掌握算术与比较运算", "会用 input/print 交互")),
            _u("条件与循环", ("条件语句", "循环语句"), ("用 if/elif/else 做分支", "用 for/while 完成重复任务")),
        ),
        _s(
            "数据结构与函数",
            "掌握 Python 核心数据结构与函数式代码组织方式",
            "能用列表、字典、函数组合解决中等规模的编程问题",
            _u("列表与元组", ("列表", "元组"), ("掌握列表增删改查", "理解可变与不可变对象")),
            _u("字典与集合", ("字典", "集合"), ("用字典建立键值映射", "用集合完成去重与集合运算")),
            _u("函数与参数", ("函数", "参数"), ("定义函数并返回值", "理解位置参数、关键字参数与默认值")),
            _u("模块与包", ("模块", "包"), ("导入和使用标准库", "拆分多文件项目结构")),
        ),
        _s(
            "面向对象与异常处理",
            "理解面向对象思想，能写出健壮、可维护的代码",
            "能设计简单的类并用异常处理保证程序健壮性",
            _u("类与对象", ("类与对象",), ("定义类、属性和方法", "理解实例与类的关系")),
            _u("继承与组合", ("继承", "组合"), ("理解继承的使用场景", "用组合替代过度继承")),
            _u("异常处理", ("异常处理",), ("捕获并处理常见异常", "自定义异常与错误信息")),
            _u("文件与上下文管理", ("文件操作", "上下文管理器"), ("读写文本与 JSON 文件", "使用 with 管理资源")),
        ),
        _s(
            "常用标准库与工程习惯",
            "掌握日常开发常用的标准库和工程实践",
            "能独立搭建项目、管理依赖并编写基础单元测试",
            _u("常用标准库", ("标准库",), ("使用 datetime、collections、pathlib 等", "查阅官方文档解决问题")),
            _u("虚拟环境与依赖管理", ("虚拟环境", "pip"), ("创建并激活虚拟环境", "用 requirements.txt 管理依赖")),
            _u("调试与日志", ("调试", "日志"), ("使用断点与打印定位问题", "用 logging 记录运行信息")),
            _u("单元测试入门", ("单元测试", "pytest"), ("编写 pytest 测试用例", "理解断言与测试组织")),
        ),
        _s(
            "小项目实战",
            "把所学知识串起来完成可运行的小项目",
            "能独立完成一个小项目并复盘代码中的改进点",
            _u("命令行小工具", ("项目实战", "命令行"), ("实现一个可用的命令行工具", "处理参数与错误输入"), 60),
            _u("数据处理小项目", ("项目实战", "文件读写"), ("完成文件批量处理或数据统计", "输出清晰的结果"), 60),
            _u("代码重构与复盘", ("代码规范", "重构"), ("整理项目结构与命名", "总结可复用的经验")),
        ),
    ),
    "backend": (
        _s(
            "Web 基础与 Python 回顾",
            "理解 Web 请求响应模型并补齐后端开发所需的 Python 基础",
            "能说清一次 HTTP 请求的完整过程并写出基础 Python 模块",
            _u("HTTP 与 REST 基础", ("HTTP", "REST"), ("理解请求方法、状态码与请求头", "了解 RESTful 接口设计原则")),
            _u("Python 类型与异步基础", ("Python 类型", "异步编程"), ("掌握类型标注与常用容器", "理解 async/await 的基本用法")),
            _u("虚拟环境与项目结构", ("虚拟环境", "项目结构"), ("创建独立虚拟环境", "规划分层项目目录")),
        ),
        _s(
            "FastAPI 入门",
            "掌握 FastAPI 的路由、参数校验与依赖注入",
            "能独立编写带参数校验和自动文档的接口",
            _u("路由与参数校验", ("FastAPI 路由", "请求参数"), ("定义 GET/POST 路由", "使用路径参数与查询参数")),
            _u("Pydantic 数据模型", ("Pydantic",), ("定义请求与响应模型", "理解字段校验与序列化")),
            _u("依赖注入", ("依赖注入",), ("使用 Depends 组织公共逻辑", "实现鉴权依赖")),
            _u("自动文档与调试", ("OpenAPI", "接口调试"), ("阅读 Swagger 文档", "使用 /docs 调试接口")),
        ),
        _s(
            "数据持久化",
            "掌握关系型数据库建模与 ORM 操作",
            "能设计表结构并实现完整的 CRUD 接口",
            _u("SQL 与 SQLite", ("SQL", "SQLite"), ("编写基础增删改查语句", "理解索引与约束")),
            _u("SQLAlchemy ORM", ("SQLAlchemy", "ORM"), ("定义模型与关系", "用 Session 完成查询与写入")),
            _u("数据库迁移", ("Alembic", "数据库迁移"), ("理解迁移脚本的作用", "完成一次模型变更迁移")),
            _u("CRUD 接口设计", ("CRUD", "接口设计"), ("实现资源的新增、查询、更新、删除", "设计合理的分页与筛选")),
        ),
        _s(
            "认证与工程化",
            "为接口加上认证、错误处理、日志与自动化测试",
            "能实现 JWT 登录保护并通过接口测试覆盖核心流程",
            _u("JWT 认证与权限", ("JWT", "认证"), ("实现注册登录与令牌签发", "保护需要登录的接口")),
            _u("统一错误处理与日志", ("异常处理", "日志"), ("统一错误响应格式", "记录关键请求日志")),
            _u("测试：pytest + TestClient", ("接口测试", "pytest"), ("编写接口测试用例", "使用独立测试数据库")),
            _u("配置管理与部署准备", ("配置管理", "部署"), ("用环境变量管理配置", "了解本地运行与部署差异")),
        ),
        _s(
            "项目实战",
            "完成一个包含认证与数据持久化的后端项目",
            "能独立完成项目需求拆解、接口实现与联调测试",
            _u("需求拆解与接口设计", ("需求分析", "接口设计"), ("列出核心用例", "设计接口与数据模型")),
            _u("实现核心业务接口", ("业务实现", "CRUD"), ("完成核心业务逻辑", "补齐参数校验与错误处理"), 90),
            _u("联调与接口测试", ("联调", "接口测试"), ("用文档或前端联调接口", "补充测试用例并修复问题"), 60),
        ),
    ),
    "frontend": (
        _s(
            "HTML / CSS / JavaScript 基础",
            "掌握网页结构与样式布局，以及 JavaScript 基础语法",
            "能独立完成一个静态页面的结构与响应式布局",
            _u("HTML 语义化", ("HTML",), ("掌握常用标签与语义化结构", "组织表单与列表内容")),
            _u("CSS 布局：Flex 与 Grid", ("CSS", "Flex 布局", "Grid 布局"), ("用 Flex 完成常见排列", "用 Grid 搭建二维布局")),
            _u("JavaScript 基础", ("JavaScript",), ("掌握变量、函数与数组方法", "理解对象与原型基础")),
            _u("DOM 与事件", ("DOM", "事件处理"), ("操作 DOM 节点与样式", "处理点击、输入等事件")),
        ),
        _s(
            "现代 JavaScript 与 TypeScript",
            "掌握模块化、异步编程与 TypeScript 类型系统",
            "能编写带类型标注的异步代码并拆分模块",
            _u("ES6+ 语法", ("ES6",), ("掌握解构、展开与模块导入导出", "使用箭头函数与模板字符串")),
            _u("异步与 Promise", ("Promise", "异步编程"), ("理解事件循环", "用 async/await 处理异步请求")),
            _u("TypeScript 类型基础", ("TypeScript", "类型系统"), ("掌握接口、联合类型与泛型入门", "为函数和数据结构标注类型")),
            _u("模块化与工程组织", ("模块化",), ("按职责拆分文件", "理解依赖与导出关系")),
        ),
        _s(
            "Vue 3 入门",
            "掌握 Vue 3 的响应式、组件化、路由与状态管理",
            "能开发包含多页面和状态共享的中小型应用",
            _u("模板与响应式", ("Vue 模板", "响应式"), ("掌握插值、指令与事件绑定", "理解 ref/reactive 与计算属性")),
            _u("组件与通信", ("组件化", "Props", "事件"), ("拆分可复用组件", "掌握父子组件通信")),
            _u("路由与状态管理", ("Vue Router", "Pinia"), ("配置路由与导航守卫", "用 Pinia 管理全局状态")),
            _u("表单与组件库", ("Element Plus", "表单校验"), ("使用组件库搭建表单", "完成表单校验与反馈")),
        ),
        _s(
            "工程化与前后端联调",
            "掌握构建工具、请求封装与常见调试手段",
            "能独立配置开发代理、封装请求并处理错误",
            _u("Vite 与构建", ("Vite", "构建"), ("理解开发服务器与生产构建", "配置路径别名与环境变量")),
            _u("请求封装与错误处理", ("Axios", "错误处理"), ("封装统一请求实例", "处理令牌与 401 跳转")),
            _u("前端调试", ("调试",), ("使用浏览器开发者工具定位问题", "阅读构建与类型报错")),
            _u("响应式与样式规范", ("响应式设计", "样式规范"), ("适配常见屏幕尺寸", "统一颜色、间距与组件风格")),
        ),
        _s(
            "项目实战",
            "完成一个对接真实接口的前端应用",
            "能独立完成页面搭建、接口联调与构建部署",
            _u("页面结构与组件拆分", ("页面设计", "组件拆分"), ("梳理页面信息结构", "拆分可复用组件"), 60),
            _u("对接后端接口", ("接口联调", "状态管理"), ("完成列表、详情与表单交互", "处理加载、空状态与错误提示"), 90),
            _u("构建与部署", ("构建部署",), ("通过生产构建", "了解静态资源部署方式"), 40),
        ),
    ),
    "ai": (
        _s(
            "数学与 Python 基础",
            "补齐机器学习所需的数学直觉和 Python 科学计算能力",
            "能用 NumPy 完成数据预处理并解释常用统计指标",
            _u("线性代数直觉", ("线性代数",), ("理解向量、矩阵与矩阵乘法", "了解特征值与特征向量的意义")),
            _u("概率与统计基础", ("概率统计",), ("掌握均值、方差与分布", "理解条件概率与贝叶斯公式")),
            _u("NumPy 与数据处理", ("NumPy", "数据处理"), ("熟练使用数组运算", "完成数据标准化与划分")),
            _u("Python 科学计算", ("Python", "Pandas"), ("用 Pandas 处理表格数据", "用 Matplotlib 可视化数据")),
        ),
        _s(
            "机器学习基础",
            "理解常见机器学习算法与模型评估方法",
            "能用 scikit-learn 训练并评估基础模型",
            _u("监督与无监督学习", ("机器学习", "监督学习", "无监督学习"), ("区分分类、回归与聚类任务", "理解训练集与测试集")),
            _u("线性回归与逻辑回归", ("线性回归", "逻辑回归"), ("理解损失函数与梯度下降", "完成回归与二分类任务")),
            _u("决策树与集成学习", ("决策树", "集成学习"), ("理解决策树分裂准则", "了解随机森林与梯度提升")),
            _u("模型评估与交叉验证", ("模型评估", "交叉验证"), ("掌握准确率、精确率、召回率", "使用交叉验证评估模型")),
        ),
        _s(
            "特征工程与实战",
            "掌握特征处理流程并通过完整项目积累经验",
            "能完成一个包含特征工程、模型训练与评估的端到端项目",
            _u("特征处理与选择", ("特征工程",), ("处理缺失值与类别特征", "进行特征缩放与选择")),
            _u("模型调参与流水线", ("模型调参", "Pipeline"), ("使用网格搜索调参", "用 Pipeline 组织流程")),
            _u("scikit-learn 项目实战", ("项目实战",), ("独立完成一个结构化数据项目", "记录实验与结果"), 75),
            _u("误差分析与改进", ("误差分析",), ("分析错误样本", "提出针对性改进方案")),
        ),
        _s(
            "深度学习入门",
            "理解神经网络原理并掌握 PyTorch 基础用法",
            "能训练一个简单的神经网络并解释训练过程",
            _u("神经网络基础", ("神经网络",), ("理解感知机与激活函数", "了解反向传播")),
            _u("PyTorch 入门", ("PyTorch",), ("掌握张量操作", "完成数据加载与训练循环")),
            _u("卷积神经网络", ("CNN", "卷积神经网络"), ("理解卷积与池化", "完成图像分类小任务")),
            _u("训练技巧与调优", ("过拟合", "正则化"), ("识别过拟合与欠拟合", "使用学习率与正则化调优")),
        ),
        _s(
            "进阶与大模型应用",
            "了解迁移学习、NLP 与大模型应用开发",
            "能完成一个小型 AI 应用并清晰说明其局限与改进方向",
            _u("迁移学习", ("迁移学习",), ("理解预训练与微调", "使用预训练模型解决新任务")),
            _u("自然语言处理基础", ("NLP",), ("掌握分词与词向量基础", "了解文本分类流程")),
            _u("大模型应用与提示工程", ("大模型", "提示工程"), ("掌握提示词设计原则", "完成一个调用大模型的简单应用")),
            _u("综合项目", ("项目实战",), ("整合所学完成一个小项目", "撰写项目说明与复盘"), 90),
        ),
    ),
    "english": (
        _s(
            "基础诊断与学习计划",
            "摸清当前英语水平，建立可持续的每日学习节奏",
            "完成一次水平自测并制定出每周可执行的学习计划",
            _u("词汇量自测", ("词汇量",), ("完成一次词汇量测试", "记录当前水平基线")),
            _u("语法薄弱点定位", ("语法",), ("找出高频语法盲区", "整理个人语法问题清单")),
            _u("制定每日学习节奏", ("学习计划",), ("拆分每日 20–30 分钟任务", "设置可衡量的周目标")),
            _u("学习工具与环境", ("学习工具",), ("准备词典与听力材料", "建立生词与错题记录方式")),
        ),
        _s(
            "词汇与语法",
            "扩大核心词汇量并系统梳理重点语法",
            "能掌握核心词根词缀并正确使用重点语法结构",
            _u("高频词根词缀", ("词根词缀", "词汇记忆"), ("掌握常见词根词缀", "用构词法记忆单词")),
            _u("核心语法专题", ("时态", "从句", "非谓语"), ("梳理时态与语态", "掌握从句与非谓语的核心规则")),
            _u("长难句分析", ("长难句",), ("拆分句子主干", "识别修饰成分与逻辑关系")),
            _u("每日词汇复习法", ("间隔复习",), ("制定复习周期", "用间隔重复巩固词汇")),
        ),
        _s(
            "听力与口语",
            "通过精听与跟读提升听力理解和口语表达",
            "能听懂中等语速材料并完成日常场景的口语表达",
            _u("精听训练方法", ("精听",), ("掌握听写与复述步骤", "整理听力中的生词与连读")),
            _u("口语跟读与模仿", ("跟读", "发音"), ("练习语音语调", "完成逐句跟读与录音对比")),
            _u("常见场景表达", ("口语表达",), ("掌握问候、询问、观点表达", "积累场景常用句型")),
            _u("听力真题练习", ("听力理解",), ("完成一套听力练习", "分析错题原因")),
        ),
        _s(
            "阅读与写作",
            "掌握阅读定位技巧与写作结构，提升读写分数",
            "能在规定时间内完成阅读题并写出结构清晰的短文",
            _u("阅读定位与同义替换", ("阅读理解", "同义替换"), ("快速定位关键信息", "识别同义替换")),
            _u("段落主旨与逻辑", ("段落主旨", "逻辑关系"), ("概括段落主旨", "识别因果、转折与举例")),
            _u("写作结构与常用句式", ("写作结构",), ("掌握开头、主体、结尾结构", "积累高分句式")),
            _u("写作批改与改写", ("写作批改",), ("完成一篇习作", "根据反馈改写提升")),
        ),
        _s(
            "综合实战",
            "通过模拟测试与复盘检验学习成果",
            "完成一次完整模拟并明确考前或下一阶段的提升重点",
            _u("真题模拟", ("真题",), ("限时完成一套真题", "记录各题型得分")),
            _u("错题与薄弱项复盘", ("错题复盘",), ("归类错题原因", "制定针对性强化计划")),
            _u("阶段冲刺计划", ("复习计划",), ("按剩余时间倒排计划", "保持每日输入与输出"), 40),
        ),
    ),
    "generic": (
        _s(
            "目标拆解与基础认知",
            "把学习目标拆成可执行的小任务，建立整体认知框架",
            "能用自己的话说明学习目标、验收标准和每周学习安排",
            _u("明确目标与验收标准", ("目标管理",), ("写出可衡量的学习目标", "明确完成标准")),
            _u("梳理核心概念地图", ("知识框架",), ("列出该领域的核心概念", "画出概念之间的关系")),
            _u("收集优质学习资料", ("学习资源",), ("筛选 3–5 份权威资料", "了解不同资料的适用场景")),
            _u("制定每周学习节奏", ("学习计划",), ("按每周可投入时间拆分任务", "预留复习与缓冲时间")),
        ),
        _s(
            "核心知识入门",
            "系统学习该领域的核心概念与基础方法",
            "能准确解释核心概念并完成基础练习",
            _u("核心概念精讲", ("核心概念",), ("逐个理解核心概念", "用自己的例子解释概念")),
            _u("基础技能练习", ("基础练习",), ("完成基础练习题", "记录卡壳的知识点")),
            _u("常见误区辨析", ("常见误区",), ("整理易混淆概念", "对比正确与错误理解")),
            _u("阶段自测与复盘", ("阶段复盘",), ("完成一次自测", "总结薄弱环节")),
        ),
        _s(
            "专项能力提升",
            "针对重点难点做刻意练习，提升解决实际问题的能力",
            "能独立完成中等难度的综合任务并说明思路",
            _u("重点难点突破", ("重点难点",), ("锁定 2–3 个难点", "逐个拆解练习")),
            _u("刻意练习与反馈", ("刻意练习",), ("围绕薄弱点做专项练习", "记录每次练习的反馈")),
            _u("真实案例拆解", ("案例分析",), ("分析一个真实案例", "提炼可迁移的方法")),
            _u("阶段自测与复盘", ("阶段复盘",), ("完成综合自测", "调整下一阶段重点")),
        ),
        _s(
            "实践应用",
            "通过一个小型实践任务把知识用起来",
            "能产出可展示的实践成果并清楚说明过程",
            _u("小型实践任务", ("实践应用",), ("选择贴近目标的小任务", "独立完成并记录过程"), 60),
            _u("综合案例演练", ("综合案例",), ("完成一个综合案例", "对照标准检查成果"), 60),
            _u("成果输出与总结", ("成果总结",), ("整理成果与说明文档", "总结收获与不足"), 40),
        ),
        _s(
            "复盘与进阶",
            "梳理知识体系，规划下一阶段学习方向",
            "能形成个人知识清单并制定下一阶段学习计划",
            _u("知识体系整理", ("知识体系",), ("整理笔记与知识清单", "补充遗漏的知识点")),
            _u("薄弱项强化", ("薄弱项",), ("针对薄弱点做复习", "再次自测验证效果")),
            _u("下一步学习规划", ("学习规划",), ("确定进阶方向", "制定下一阶段计划"), 40),
        ),
    ),
}

LEVEL_LABELS = {"beginner": "零基础", "intermediate": "有一定基础", "advanced": "比较熟练"}

_ASCII_KEYWORD_PATTERNS = {
    "ai": re.compile(r"\b(ai|ml|llm|nlp|gpt)\b", re.IGNORECASE),
    "backend": re.compile(r"\b(fastapi|flask|django|api|rest|backend|sql)\b", re.IGNORECASE),
    "frontend": re.compile(r"\b(vue|react|javascript|typescript|html|css|frontend|vite)\b", re.IGNORECASE),
    "python": re.compile(r"\bpython\b", re.IGNORECASE),
}


def pick_template_key(goal_title: str, goal_description: str, interests: list[str]) -> str:
    """根据目标标题、描述与兴趣选择最合适的路径模板。"""
    text = " ".join([goal_title, goal_description, *interests]).lower()
    if any(k in text for k in ("数据分析", "数据可视化", "pandas", "numpy", "matplotlib", "可视化")):
        return "data_analysis"
    if any(k in text for k in ("后端", "服务端", "接口开发", "web 后端")) or _ASCII_KEYWORD_PATTERNS["backend"].search(text):
        return "backend"
    if any(k in text for k in ("前端", "网页开发", "页面开发")) or _ASCII_KEYWORD_PATTERNS["frontend"].search(text):
        return "frontend"
    if any(k in text for k in ("人工智能", "机器学习", "深度学习", "神经网络", "大模型")) or _ASCII_KEYWORD_PATTERNS["ai"].search(text):
        return "ai"
    if any(k in text for k in ("英语", "雅思", "托福", "四级", "六级", "口语", "单词")):
        return "english"
    if any(k in text for k in ("python", "编程", "写代码", "代码入门")) or _ASCII_KEYWORD_PATTERNS["python"].search(text):
        return "python"
    return "generic"


def _estimate_weeks(target_date: date | None, today: date) -> int:
    if target_date is None:
        return 8
    days = (target_date - today).days
    if days <= 0:
        return 2
    return max(1, min(52, math.ceil(days / 7)))


def _select_stages(template_key: str, level: str) -> list[_StageT]:
    stages = list(TEMPLATES[template_key])
    if template_key == "generic":
        return stages
    if level == "intermediate" and len(stages) > 3:
        return stages[1:]
    if level == "advanced" and len(stages) > 3:
        return stages[-3:]
    return stages


def _review_stage(weak_kps: list[str], factor: float) -> PlanStage | None:
    """针对薄弱知识点生成复习阶段（最多 6 个知识点、2 个复习单元）。"""
    cleaned: list[str] = []
    for kp in weak_kps:
        if kp and kp not in cleaned:
            cleaned.append(kp)
    cleaned = cleaned[:6]
    if not cleaned:
        return None

    units: list[PlanUnit] = []
    for index in range(0, len(cleaned), 3):
        chunk = cleaned[index : index + 3]
        minutes = max(20, round((30 + 10 * len(chunk)) * min(max(factor, 0.5), 2.0) / 5) * 5)
        units.append(
            PlanUnit(
                title="复习巩固：" + "、".join(chunk),
                objectives=[
                    f"回顾并用自己的话解释：{'、'.join(chunk)}",
                    "完成对应的基础练习，确认不再犯同类错误",
                ],
                knowledge_points=chunk,
                estimated_minutes=minutes,
            )
        )
    return PlanStage(
        title="复习与补基础",
        objective="针对掌握度较低的知识点安排复习和基础练习，补齐薄弱环节",
        acceptance_criteria="能独立完成薄弱知识点的基础练习，并清楚解释核心概念",
        estimated_minutes=sum(unit.estimated_minutes for unit in units),
        units=units,
    )


def build_path_plan(
    *,
    goal_title: str,
    goal_description: str = "",
    level: str = "beginner",
    weekly_hours: float = 5.0,
    interests: list[str] | None = None,
    target_date: date | None = None,
    today: date | None = None,
    weak_kps: list[str] | None = None,
) -> tuple[PathPlan, str]:
    """生成并校验学习路径草案，返回 (PathPlan, 使用的模板标识)。"""
    interests = interests or []
    today = today or date.today()
    template_key = pick_template_key(goal_title, goal_description, interests)
    stage_templates = _select_stages(template_key, level)

    total_base = sum(u.minutes for st in stage_templates for u in st.units)
    weeks = _estimate_weeks(target_date, today)
    budget = weeks * max(weekly_hours, 1.0) * 60
    factor = budget / total_base if total_base else 1.0
    factor = min(max(factor, 0.5), 3.0)

    def scale(minutes: int) -> int:
        return max(15, round(minutes * factor / 5) * 5)

    stages: list[PlanStage] = []
    review = _review_stage(weak_kps or [], factor)
    if review is not None:
        stages.append(review)

    for st in stage_templates:
        units = [
            PlanUnit(
                title=u.title,
                objectives=list(u.objectives),
                knowledge_points=list(u.kps),
                estimated_minutes=scale(u.minutes),
            )
            for u in st.units
        ]
        stages.append(
            PlanStage(
                title=st.title,
                objective=st.objective,
                acceptance_criteria=st.acceptance,
                estimated_minutes=sum(unit.estimated_minutes for unit in units),
                units=units,
            )
        )

    # 最多 6 个阶段：超出时保留复习阶段与靠后的阶段
    if len(stages) > 6:
        stages = stages[:6]

    total_units = sum(len(stage.units) for stage in stages)
    total_minutes = sum(stage.estimated_minutes for stage in stages)
    hours_text = f"{total_minutes / 60:.1f}".rstrip("0").rstrip(".")
    summary = (
        f"围绕目标「{goal_title}」，结合你当前{LEVEL_LABELS.get(level, '零基础')}水平和"
        f"每周约 {weekly_hours:g} 小时的学习投入，规划了 {len(stages)} 个阶段、"
        f"{total_units} 个学习单元，预计总时长约 {hours_text} 小时。"
    )
    plan = PathPlan(summary=summary, stages=stages)
    return plan, template_key
