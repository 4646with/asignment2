# 作业2：基于 LangChain 和 RAG 的学业预警知识问答

这是一个面向课程作业的精简版实现，保留了 `LangChain + RAG + FastAPI` 的核心要求，同时尽量减少依赖和环境风险。

## 当前实现

- 使用 `PyPDFLoader` 读取项目目录中的学业预警 PDF
- 使用 `RecursiveCharacterTextSplitter` 切分文档
- 使用 `BM25Retriever` 做检索
- 使用本地 `Ollama` 中的 `qwen3:0.6b` 生成回答
- 提供简单的 Web 页面和 `/api/chat` 接口

## 环境准备

1. 安装并启动 [Ollama](https://ollama.com/)
2. 拉取模型：

```bash
ollama pull qwen3:0.6b
```

## 启动方式

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -U pip
pip install -r requirements.txt
python main.py
```

启动后访问 [http://127.0.0.1:8000](http://127.0.0.1:8000)

## 示例问题

- 学业预警工作由谁负责？
- 什么情况下会收到黄色预警？
- 红色预警的条件是什么？
