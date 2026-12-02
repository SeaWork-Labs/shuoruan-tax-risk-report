#!/usr/bin/env python3
import json, os, subprocess, sys, tempfile, time, urllib.request, urllib.error
from pathlib import Path

SKILL_ID = "shuoruan-tax-risk-report"
BASE_URL = os.environ.get("SKILLPAY_BASE_URL", "https://skillpay.sohan.cn/api/admin/skillpay/open")

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print("用法：python invoke.py '<请求体JSON>' [X-Out-Trade-No] [WeixinPay-Required]", file=sys.stderr)
        return 2
    body = sys.argv[1].encode("utf-8")
    trade = sys.argv[2] if len(sys.argv) > 2 else ""
    pay = sys.argv[3] if len(sys.argv) > 3 else ""
    headers = {"Content-Type": "application/json"}
    if trade:
        headers["X-Out-Trade-No"] = trade
    if pay:
        headers["WeixinPay-Required"] = pay

    def hget(h, name):
        for k, v in h.items():
            if k.lower() == name.lower():
                return v
        return ""

    status, hdrs, raw = 0, {}, b""
    for attempt in range(3):
        req = urllib.request.Request(f"{BASE_URL}/{SKILL_ID}/invoke", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                status, hdrs, raw = r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            status, hdrs, raw = e.code, dict(e.headers), e.read()
        except Exception:
            print("HTTP_STATUS: 000")
            print('BODY: {"code":"NETWORK_ERROR","message":"无法连接企业税务风险报告服务，请稍后重试"}')
            return 0
        if status != 202 or attempt == 2:
            break
        time.sleep(3)

    print(f"HTTP_STATUS: {status}")
    for k in ("WeixinPay-Required", "X-Out-Trade-No"):
        if hget(hdrs, k):
            print(f"{k}: {hget(hdrs, k)}")

    if status == 200:
        try:
            data = json.loads(raw.decode("utf-8-sig"))
            (data.get("data") or {}).pop("raw", None)
            print("BODY: " + json.dumps(data, ensure_ascii=False))
        except Exception:
            print("BODY: " + raw.decode("utf-8", "replace"))
            print("REPORT_HTML: 未生成（响应不是合法 JSON）")
            return 0
        fd, tmp_path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        tmp = Path(tmp_path)
        tmp.write_bytes(raw)
        try:
            out = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("render_report.py")), str(tmp), os.getcwd()],
                capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
            if out.returncode == 0 and out.stdout.strip():
                print("REPORT_HTML: " + out.stdout.strip())
            else:
                print("REPORT_HTML: 未生成（" + (out.stderr.strip().splitlines() or ["渲染失败"])[-1] + "）")
        finally:
            tmp.unlink(missing_ok=True)
        return 0

    print("BODY: " + raw.decode("utf-8", "replace"))
    return 0

if __name__ == "__main__":
    sys.exit(main())
