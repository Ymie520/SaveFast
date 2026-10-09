"""阿里云百炼（DashScope）OpenAI 兼容接口的薄客户端。

为什么不直接用官方 openai SDK
------------------------------
1. 本项目只需要一次 chat/completions 调用，不需要 SDK 的 agent、批处理等能力。
2. 项目已依赖 `curl_cffi`（抖音直链下载在用），它自带流式响应与逐行解析。
3. 少一个依赖就少一份版本维护成本，符合 `AGENTS.md` 中的依赖锁定约束。

调用方式参考阿里云官方文档
--------------------------
- 端点：`{base_url}/chat/completions`，`base_url` 形如
  `https://dashscope.aliyuncs.com/compatible-mode/v1`
- 流式：请求体带 `stream: true`，响应为 SSE
- 结束：最后一行是 `data: [DONE]`

一个必须处理的坑
----------------
开启 `stream_options: {"include_usage": true}` 后，服务端会在最后额外发送一个
**`choices` 为空数组、只带 usage 统计**的帧。若代码无条件读取 `choices[0]`，
就会抛 IndexError 把一次成功的调用变成失败。本模块按官方示例的做法显式跳过它。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Optional

from curl_cffi import requests

from .config import settings

logger = logging.getLogger(__name__)

# 单次请求的总超时（秒）。流式生成可能持续数分钟，因此给足预算。
_DEFAULT_TIMEOUT = 300


class LLMError(Exception):
    """大模型调用失败，message 可直接展示给用户。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class LLMCancelled(Exception):
    """调用被主动取消。

    与 LLMError 分开，因为取消不是错误：上层应把任务标记为「已取消」而不是「失败」，
    也不该给用户弹出错误提示。
    """


@dataclass
class LLMReply:
    """一次调用的结果。"""

    text: str
    # 'stop' 表示正常结束；'length' 表示被输出上限截断，调用方必须据此提示用户
    finish_reason: Optional[str] = None
    usage: dict[str, Any] = field(default_factory=dict)


def is_configured() -> bool:
    """是否已配置 API Key。用于在创建任务前给出可读提示，而不是等调用失败。"""
    return bool((settings.dashscope_api_key or "").strip())


def _endpoint() -> str:
    base = (settings.llm_base_url or "").rstrip("/")
    if not base:
        raise LLMError("未配置大模型服务地址，请检查 LLM_BASE_URL")
    return f"{base}/chat/completions"


def _humanize_http_error(status: int, body: str) -> str:
    """把 HTTP 错误转成可读中文提示。

    百炼的 API Key 与地域绑定，跨地域调用会返回 401 且原文是
    "Incorrect API key provided"，很容易被误判成 Key 失效，因此这里单独说明。
    """
    snippet = (body or "").strip().replace("\n", " ")[:200]

    if status == 401:
        return "大模型鉴权失败：API Key 不正确，或该 Key 与所调用的地域不匹配（请确认 Key 与 LLM_BASE_URL 属于同一地域）"
    if status == 403:
        return "大模型拒绝访问：请确认该 API Key 已开通对应模型的权限"
    if status == 404:
        return "大模型接口地址或模型名不存在：请检查 LLM_BASE_URL 与 LLM_MODEL"
    if status == 429:
        return "大模型调用频率或额度超限，请稍后重试"
    if status >= 500:
        return f"大模型服务暂时不可用（HTTP {status}）{f'：{snippet}' if snippet else ''}"
    return f"大模型调用失败（HTTP {status}）{f'：{snippet}' if snippet else ''}"


def _iter_sse_payloads(response: Any) -> Iterator[dict[str, Any]]:
    """逐行解析 SSE，产出每个数据帧的 JSON 对象。

    SSE 的格式是若干行 `data: <内容>`，空行分隔。这里只关心 data 行，
    并跳过结束标记 `[DONE]` 与无法解析的行（注释、心跳）。
    """
    for raw_line in response.iter_lines():
        if raw_line is None:
            continue
        line = raw_line.decode("utf-8", errors="ignore") if isinstance(raw_line, bytes) else raw_line
        line = line.strip()
        if not line or not line.startswith("data:"):
            continue

        payload = line[len("data:") :].strip()
        if not payload or payload == "[DONE]":
            continue

        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            logger.debug("跳过无法解析的 SSE 数据行：%s", payload[:120])
            continue

        if isinstance(parsed, dict):
            yield parsed


def _extract_delta(payload: dict[str, Any]) -> str:
    """从一个流式帧里取出增量文本。

    注意 `choices` 可能为空数组（usage 终结帧），此时必须返回空串而不是报错。
    """
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""

    first = choices[0]
    if not isinstance(first, dict):
        return ""

    delta = first.get("delta")
    if isinstance(delta, dict):
        content = delta.get("content")
        if isinstance(content, str):
            return content
        return ""

    # 个别兼容实现把内容放在 message 里
    message = first.get("message")
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, str):
            return content
    return ""


def _extract_finish_reason(payload: dict[str, Any]) -> Optional[str]:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return None
    first = choices[0]
    if not isinstance(first, dict):
        return None
    reason = first.get("finish_reason")
    return reason if isinstance(reason, str) else None


def chat(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.3,
    max_tokens: int = 8192,
    timeout: Optional[int] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    on_delta: Optional[Callable[[str], None]] = None,
    json_mode: bool = False,
) -> LLMReply:
    """调用 chat/completions，聚合流式响应后返回完整文本。

    `json_mode=True` 时请求体带 `response_format: {"type": "json_object"}`，
    让模型只输出合法 JSON。若服务端不认这个参数（HTTP 400），自动去掉它重发一次，
    退回到纯提示词约束的老行为，不会因为接口差异让整次调用失败。

    统一走流式而不是非流式：长文本生成的耗时较长，流式能持续收到数据，
    避免网关因长期无响应而断开；同时也能让上层按需上报进度。

    `should_cancel` 会在每个数据帧之间被检查。用户取消后应立即停止，
    而不是等整段生成完才把任务标成已取消——那既浪费时间也白花 token。

    `on_delta` 在每个增量片段到达时被调用一次，用于把内容实时推给前端。
    它只在**当前调用线程**里同步执行，回调实现不能阻塞（问答链路会在里面
    往 `queue.Queue` 投递，由事件循环取出后再下发给浏览器）。
    总结链路不传它，行为与从前完全一致（一次性聚合返回）。
    """
    if not is_configured():
        raise LLMError("尚未配置大模型 API Key，请在 .env 中设置 VIDGRAB_DASHSCOPE_API_KEY 后重启后端")

    if should_cancel and should_cancel():
        raise LLMCancelled()

    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
        # 让服务端在最后一个帧里附带 token 用量，便于排查与成本统计
        "stream_options": {"include_usage": True},
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {settings.dashscope_api_key}",
        "Content-Type": "application/json",
    }

    response = None
    try:
        response = requests.post(
            _endpoint(),
            headers=headers,
            json=payload,
            timeout=timeout or getattr(settings, "llm_timeout", _DEFAULT_TIMEOUT),
            stream=True,
        )

        if response.status_code == 400 and json_mode:
            # 部分模型或兼容网关不支持 response_format，去掉后按纯提示词模式重发
            logger.warning(
                "接口拒绝 response_format，回退为纯提示词模式 model=%s body=%s",
                settings.llm_model,
                (response.text or "")[:200],
            )
            return chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout,
                should_cancel=should_cancel,
                on_delta=on_delta,
                json_mode=False,
            )

        if response.status_code != 200:
            raise LLMError(_humanize_http_error(response.status_code, response.text))

        chunks: list[str] = []
        finish_reason: Optional[str] = None
        usage: dict[str, Any] = {}

        for frame in _iter_sse_payloads(response):
            # 每个帧都检查一次取消：用户取消后立即中断，不再继续消耗额度
            if should_cancel and should_cancel():
                raise LLMCancelled()
            if isinstance(frame.get("usage"), dict):
                usage = frame["usage"]
            delta = _extract_delta(frame)
            if delta:
                chunks.append(delta)
                if on_delta is not None:
                    try:
                        on_delta(delta)
                    except Exception:  # noqa: BLE001 - 回调异常不能毁掉整次调用
                        logger.exception("增量回调执行失败，已忽略该次推送")
            reason = _extract_finish_reason(frame)
            if reason:
                finish_reason = reason

        text = "".join(chunks).strip()
        if not text:
            raise LLMError("大模型返回了空内容，请稍后重试")

        if finish_reason == "length":
            logger.warning("模型输出被上限截断 model=%s", settings.llm_model)

        return LLMReply(text=text, finish_reason=finish_reason, usage=usage)

    except (LLMError, LLMCancelled):
        # 取消不是错误，原样抛给上层去标记「已取消」
        raise
    except Exception as exc:  # noqa: BLE001 - 网络层异常统一转成可读提示
        logger.exception("调用大模型失败 model=%s", settings.llm_model)
        raise LLMError(f"调用大模型失败：{exc}") from exc
    finally:
        # curl_cffi 的 Response 不是上下文管理器，必须显式关闭，否则连接泄漏
        if response is not None:
            try:
                response.close()
            except Exception:  # noqa: BLE001
                pass