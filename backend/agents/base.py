"""
Base agent — LangChain ChatOpenAI（兼容 DeepSeek OpenAI-compatible API）
"""
import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate

load_dotenv()

DS_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DS_URL = "https://api.deepseek.com/v1"
DS_MODEL = os.environ.get("DS_MODEL", "deepseek-chat")


def get_llm(temperature: float = 0.3) -> ChatOpenAI:
    """返回配置好的 LLM 实例（DeepSeek 兼容 OpenAI API）"""
    return ChatOpenAI(
        model=DS_MODEL,
        api_key=DS_KEY,
        base_url=DS_URL,
        temperature=temperature,
        max_tokens=2000,
        timeout=120,
        max_retries=2,
    )


# 共享的 JSON 输出解析器
json_parser = JsonOutputParser()

def call_deepseek(prompt: str, temperature: float = 0.3) -> str:
    """直接调用 DeepSeek 并返回文本结果（兼容旧接口）"""
    llm = get_llm(temperature=temperature)
    from langchain_core.messages import HumanMessage
    msg = llm.invoke([HumanMessage(content=prompt)])
    return msg.content
