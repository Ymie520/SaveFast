"""大模型客户端回归测试。

用本地起的假 SSE 服务替代真实百炼接口，因此不需要 API Key 也不需要联网。
覆盖重点：流式增量聚合、`choices` 为空的 usage 终结帧、错误状态码的可读提示。

运行：.venv\\Scripts\\python.exe scripts/llm_client_test.py
"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import llm_client  # noqa: E402
from backend.config import settings  # noqa: E402

failures: list[str] = []
checks = 0


def check(condition: bool, label: str) -> None:
    global checks
    checks += 1
    if not condition:
        failures.append(label)
        print(f"  [失败] {label}")
    else:
        print(f"  [通过] {label}")


# --------------------------------------------------------------------------
# 假服务端
# --------------------------------------------------------------------------

# 服务端行为由这个变量控制，每个用例修改它
scenario: dict = {}


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - 标准库要求的命名
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        scenario["received"] = {"path": self.path, "body": body, "headers": dict(self.headers)}
        scenario.setdefault("history", []).append(body)

        status = scenario.get("status", 200)
        # 模拟不支持 response_format 的网关：带这个字段就返回 400
        if scenario.get("reject_response_format") and "response_format" in body:
            status = 400
            scenario["error_body"] = "response_format is not supported"
        if status != 200:
            payload = json.dumps(
                {"error": {"message": scenario.get("error_body", "boom")}}
            ).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for line in scenario.get("frames", []):
            self.wfile.write(f"{line}\n\n".encode())
            self.wfile.flush()

    def log_message(self, *args) -> None:  # 静音，避免污染测试输出
        return


def _frame(delta: str | None = None, *, finish: str | None = None, usage: dict | None = None) -> str:
    """构造一条 SSE 数据行。"""
    payload: dict = {"id": "chatcmpl-test", "object": "chat.completion.chunk", "choices": []}
    if delta is not None or finish is not None:
        choice: dict = {"index": 0, "delta": {}}
        if delta is not None:
            choice["delta"] = {"content": delta}
        if finish is not None:
            choice["finish_reason"] = finish
        payload["choices"] = [choice]
    if usage is not None:
        payload["usage"] = usage
    return f"data: {json.dumps(payload, ensure_ascii=False)}"


def start_server() -> tuple[HTTPServer, str]:
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}/v1"


# --------------------------------------------------------------------------
# 用例
# --------------------------------------------------------------------------


def test_streaming_aggregation() -> None:
    print("\n一、流式增量聚合")
    scenario.clear()
    scenario["frames"] = [
        _frame("你好"),
        _frame("，这是"),
        _frame("一段总结。"),
        _frame(finish="stop"),
        _frame(usage={"prompt_tokens": 10, "completion_tokens": 7, "total_tokens": 17}),
        "data: [DONE]",
    ]
    reply = llm_client.chat([{"role": "user", "content": "hi"}])
    check(reply.text == "你好，这是一段总结。", f"增量被正确拼接（得到 {reply.text!r}）")
    check(reply.finish_reason == "stop", "识别出正常结束 finish_reason=stop")
    check(reply.usage.get("total_tokens") == 17, "解析出 token 用量")


def test_usage_frame_without_choices() -> None:
    print("\n二、choices 为空的 usage 终结帧（最易踩的坑）")
    scenario.clear()
    # 真实百炼开启 stream_options.include_usage 后，最后一帧的 choices 是空数组。
    # 若代码无条件读 choices[0]，这里就会 IndexError，把成功调用变成失败。
    scenario["frames"] = [
        _frame("正文"),
        _frame(finish="stop"),
        json.dumps(
            {
                "id": "chatcmpl-test",
                "choices": [],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
            }
        ).join(["data: ", ""]),
        "data: [DONE]",
    ]
    reply = llm_client.chat([{"role": "user", "content": "hi"}])
    check(reply.text == "正文", "choices 为空的帧不会导致解析失败")
    check(reply.usage.get("total_tokens") == 7, "仍能取到终结帧里的用量")


def test_noisy_stream() -> None:
    print("\n三、脏数据容错")
    scenario.clear()
    scenario["frames"] = [
        ": 这是心跳注释行",
        "data: 这不是合法 JSON",
        "event: ping",
        _frame("有效"),
        "",
        _frame(finish="stop"),
        "data: [DONE]",
    ]
    reply = llm_client.chat([{"role": "user", "content": "hi"}])
    check(reply.text == "有效", "注释行、非 JSON 行、event 行都被安全跳过")


def test_length_truncation() -> None:
    print("\n四、输出被截断的识别")
    scenario.clear()
    scenario["frames"] = [_frame("未写完的内容"), _frame(finish="length"), "data: [DONE]"]
    reply = llm_client.chat([{"role": "user", "content": "hi"}])
    check(reply.finish_reason == "length", "识别出 finish_reason=length，供上层提示用户")


def test_request_shape() -> None:
    print("\n五、请求体与鉴权头")
    scenario.clear()
    scenario["frames"] = [_frame("ok"), _frame(finish="stop"), "data: [DONE]"]
    llm_client.chat([{"role": "user", "content": "hi"}], max_tokens=1234)
    received = scenario.get("received") or {}
    body = received.get("body") or {}
    headers = received.get("headers") or {}
    check(body.get("stream") is True, "请求使用流式")
    check(body.get("max_tokens") == 1234, "max_tokens 参数被透传")
    check(
        body.get("stream_options", {}).get("include_usage") is True,
        "开启 include_usage 以获取用量",
    )
    check(
        str(headers.get("Authorization", "")).startswith("Bearer "),
        "携带 Bearer 鉴权头",
    )
    check(str(received.get("path", "")).endswith("/chat/completions"), "命中 chat/completions 端点")


def test_http_errors() -> None:
    print("\n六、错误状态码的可读提示")
    cases = [
        (401, "鉴权"),
        (403, "权限"),
        (404, "地址"),
        (429, "超限"),
        (500, "不可用"),
    ]
    for status, keyword in cases:
        scenario.clear()
        scenario["status"] = status
        scenario["error_body"] = "Incorrect API key provided"
        try:
            llm_client.chat([{"role": "user", "content": "hi"}])
            check(False, f"HTTP {status} 应抛错")
        except llm_client.LLMError as exc:
            check(
                keyword in exc.message,
                f"HTTP {status} 给出中文提示：{exc.message[:44]}",
            )


def test_empty_content() -> None:
    print("\n七、空响应处理")
    scenario.clear()
    scenario["frames"] = [_frame(finish="stop"), "data: [DONE]"]
    try:
        llm_client.chat([{"role": "user", "content": "hi"}])
        check(False, "空内容应抛错")
    except llm_client.LLMError as exc:
        check("空内容" in exc.message, f"空响应给出可读提示：{exc.message}")


def test_network_failure() -> None:
    print("\n八、网络不可达")
    original = settings.llm_base_url
    try:
        # 指向一个必然无人监听的端口
        settings.llm_base_url = "http://127.0.0.1:9/v1"
        try:
            llm_client.chat([{"role": "user", "content": "hi"}])
            check(False, "网络失败应抛错")
        except llm_client.LLMError as exc:
            check("调用大模型失败" in exc.message, f"网络异常转成可读提示：{exc.message[:44]}")
    finally:
        settings.llm_base_url = original


def test_missing_key() -> None:
    print("\n九、未配置 API Key")
    original = settings.dashscope_api_key
    try:
        settings.dashscope_api_key = None
        check(llm_client.is_configured() is False, "未配置时 is_configured 为假")
        try:
            llm_client.chat([{"role": "user", "content": "hi"}])
            check(False, "未配置 Key 应抛错")
        except llm_client.LLMError as exc:
            check("VIDGRAB_DASHSCOPE_API_KEY" in exc.message, f"提示明确指出要配置的变量：{exc.message[:60]}")
    finally:
        settings.dashscope_api_key = original


def test_json_mode() -> None:
    print("\n十、JSON 输出模式与不兼容时的回退")

    # 默认不带 response_format，保持问答等链路的原有行为
    scenario.clear()
    scenario["frames"] = [_frame("ok"), _frame(finish="stop"), "data: [DONE]"]
    llm_client.chat([{"role": "user", "content": "hi"}])
    check("response_format" not in scenario["received"]["body"], "默认不带 response_format")

    # json_mode=True 时带上
    scenario.clear()
    scenario["frames"] = [_frame('{"a":1}'), _frame(finish="stop"), "data: [DONE]"]
    reply = llm_client.chat([{"role": "user", "content": "hi"}], json_mode=True)
    check(
        scenario["received"]["body"].get("response_format") == {"type": "json_object"},
        "json_mode 请求体带 response_format=json_object",
    )
    check(reply.text == '{"a":1}', "支持时直接返回结果")
    check(len(scenario["history"]) == 1, "支持时只发一次请求")

    # 服务端拒绝 response_format（HTTP 400）→ 去掉后重发一次，调用方无感知
    scenario.clear()
    scenario["reject_response_format"] = True
    scenario["frames"] = [_frame("回退成功"), _frame(finish="stop"), "data: [DONE]"]
    reply = llm_client.chat([{"role": "user", "content": "hi"}], json_mode=True)
    history = scenario["history"]
    check(reply.text == "回退成功", "服务端拒绝 response_format 后自动回退并成功")
    check(len(history) == 2, f"先带参数请求、被拒后重发一次（共 {len(history)} 次）")
    check("response_format" in history[0] and "response_format" not in history[1], "重发的请求已去掉 response_format")

    # 非 json_mode 下的 400 仍按普通错误处理，不会无限重发
    scenario.clear()
    scenario["status"] = 400
    scenario["error_body"] = "bad request"
    try:
        llm_client.chat([{"role": "user", "content": "hi"}])
        check(False, "普通 400 应抛错")
    except llm_client.LLMError:
        check(len(scenario["history"]) == 1, "非 JSON 模式的 400 不重发")


def main() -> int:
    print("大模型客户端回归测试（本地假服务端，无需联网）")

    server, base_url = start_server()
    original_base = settings.llm_base_url
    original_key = settings.dashscope_api_key
    settings.llm_base_url = base_url
    settings.dashscope_api_key = "sk-test-key"

    try:
        test_streaming_aggregation()
        test_usage_frame_without_choices()
        test_noisy_stream()
        test_length_truncation()
        test_request_shape()
        test_http_errors()
        test_empty_content()
        test_network_failure()
        test_missing_key()
        test_json_mode()
    finally:
        settings.llm_base_url = original_base
        settings.dashscope_api_key = original_key
        server.shutdown()

    print(f"\n共 {checks} 项检查，失败 {len(failures)} 项")
    if failures:
        print("失败项：")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())