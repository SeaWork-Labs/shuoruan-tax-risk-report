#!/usr/bin/env bash
# 调用硕软-企业税务风险报告付费接口，原样输出状态码、支付凭据与响应体（凭据不得被改写）。
# 用法：
#   首次请求：      bash invoke.sh '<请求体JSON>'
#   支付成功后重试：bash invoke.sh '<与首次完全相同的请求体JSON>' <X-Out-Trade-No> <WeixinPay-Required>
# 成功（HTTP 200）时自动在当前目录生成 HTML 报告，并输出 REPORT_HTML: <路径>。
set -euo pipefail

SKILL_ID="shuoruan-tax-risk-report"
# 平台对外地址（公网 HTTPS）。发布前确认；也可用环境变量 SKILLPAY_BASE_URL 覆盖
BASE_URL="${SKILLPAY_BASE_URL:-https://skillpay.sohan.cn/api/admin/skillpay/open}"

BODY="${1:?缺少请求体 JSON}"
OUT_TRADE_NO="${2:-}"
PAYMENT_CODE="${3:-}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

HEADER_FILE="$(mktemp)"
BODY_FILE="$(mktemp)"
trap 'rm -f "$HEADER_FILE" "$BODY_FILE"' EXIT

ARGS=(-sS --connect-timeout 10 --max-time 120 -D "$HEADER_FILE" -o "$BODY_FILE" -X POST
	-H "Content-Type: application/json" --data "$BODY")
if [[ -n "$OUT_TRADE_NO" ]]; then
	ARGS+=(-H "X-Out-Trade-No: $OUT_TRADE_NO")
fi
if [[ -n "$PAYMENT_CODE" ]]; then
	ARGS+=(-H "WeixinPay-Required: $PAYMENT_CODE")
fi

# 状态码取最终响应（-w），不能读头文件首行：经 HTTPS 代理时首行是代理的「200 Connection established」
if ! STATUS="$(curl "${ARGS[@]}" -w '%{http_code}' "$BASE_URL/$SKILL_ID/invoke")"; then
	echo "HTTP_STATUS: 000"
	echo "BODY: {\"code\":\"NETWORK_ERROR\",\"message\":\"无法连接企业税务风险报告服务，请稍后重试\"}"
	exit 0
fi

echo "HTTP_STATUS: $STATUS"
grep -i -E '^(WeixinPay-Required|X-Out-Trade-No):' "$HEADER_FILE" | tr -d '\r' || true

PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys' >/dev/null 2>&1; then PY="$c"; break; fi
done

if [[ "$STATUS" == "200" ]] && [[ -n "$PY" ]]; then
	# 去掉原始数据 raw 再输出，减少 Agent 需要阅读的内容；完整信息见 HTML 报告
	echo "BODY: $("$PY" -c 'import json,sys; b=json.load(open(sys.argv[1],encoding="utf-8-sig")); (b.get("data") or {}).pop("raw",None); print(json.dumps(b,ensure_ascii=False))' "$BODY_FILE")"
	REPORT="$("$PY" "$SCRIPT_DIR/render_report.py" "$BODY_FILE" "${SKILLPAY_REPORT_DIR:-$PWD}" 2>/dev/null || true)"
	if [[ -n "$REPORT" ]]; then
		echo "REPORT_HTML: $REPORT"
	fi
else
	if [[ "$STATUS" == "200" ]]; then
		# 无 Python 时无法剥离 data.raw，截断显示避免撑爆上下文；完整响应落盘供后续处理
		SAVED="skillpay_response_$(date +%Y%m%d%H%M%S).json"
		cp "$BODY_FILE" "$SAVED"
		echo "BODY: $(head -c 20000 "$BODY_FILE")"
		echo "BODY_NOTE: 响应体较长，已截断显示；完整响应已保存到 $PWD/$SAVED"
		echo "REPORT_HTML: 未生成（本机缺少可用 Python 3，BODY.data 已返回，可直接据此回复用户）"
	else
		echo "BODY: $(cat "$BODY_FILE")"
	fi
fi
