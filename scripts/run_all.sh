#!/usr/bin/env bash
set -euo pipefail

# 统一启动与验证脚本（使用 run_backend.py 与 run.py）
# 无管理员权限场景：以前台方式启动本地 nginx 实例；后端与前端分别写入独立日志，避免输出冲突。

ROOT_DIR="$(cd "$(dirname ${BASH_SOURCE[0]})/.." && pwd)"
NGINX_BASE_CONF="$ROOT_DIR/nginx/nginx.conf"
NGINX_BIN="${NGINX_BIN:-}"
ENTRY_PORT="${ENTRY_PORT:-8089}"
NGINX_TMP_CONF="/tmp/xm-nginx-${ENTRY_PORT}.conf"
LOG_DIR="$ROOT_DIR/logs"
mkdir -p "$LOG_DIR"

BACKEND_PORT=8088
FRONT_PORT_OVERRIDE="${FRONT_PORT:-}"
FRONTEND_PID=0
BACKEND_PID=0
NGINX_PID=0
FRONTEND_PGID=""
BACKEND_PGID=""
NGINX_PGID=""
CLEANUP_DONE=0

trap cleanup EXIT INT TERM

# 初始化PID/PGID，避免 set -u 未绑定变量
FRONTEND_PID=0
BACKEND_PID=0
NGINX_PID=0
FRONTEND_PGID=""
BACKEND_PGID=""
NGINX_PGID=""

# 捕获中断与终止信号
trap cleanup EXIT
trap cleanup INT TERM

start_backend() {
  echo "[backend] 启动后端 (run_backend.py) 端口=$BACKEND_PORT"
  (
    cd "$ROOT_DIR" && \
    BACKEND_PORT=$BACKEND_PORT python run_backend.py >"$LOG_DIR/backend.log" 2>&1
  ) &
  BACKEND_PID=$!
  echo "$BACKEND_PID" >"$LOG_DIR/backend.pid"
  BACKEND_PGID="$(ps -o pgid= -p "$BACKEND_PID" 2>/dev/null | tr -d ' ')"
}

start_frontend() {
  echo "[frontend] 启动前端 (run.py)"
  ( cd "$ROOT_DIR" && FRONT_PORT="$FRONT_PORT_OVERRIDE" python run.py >"$LOG_DIR/frontend.log" 2>&1 ) &
  FRONTEND_PID=$!
  echo $FRONTEND_PID >"$LOG_DIR/frontend.pid"
  FRONTEND_PGID="$(ps -o pgid= -p "$FRONTEND_PID" 2>/dev/null | tr -d ' ')"
  FRONT_PORT="${FRONT_PORT_OVERRIDE}"
  if [[ -z "$FRONT_PORT" ]]; then FRONT_PORT=8501; fi
  echo "[frontend] 使用端口: $FRONT_PORT"
}

prepare_nginx_conf() {
  echo "[nginx] 生成临时配置: $NGINX_TMP_CONF"
  if [[ -z "$NGINX_BIN" ]]; then
    if command -v nginx >/dev/null 2>&1; then
      NGINX_BIN="$(command -v nginx)"
    elif [[ -x "$HOME/nginx-user/sbin/nginx" ]]; then
      NGINX_BIN="$HOME/nginx-user/sbin/nginx"
    else
      echo "[nginx] 未检测到 nginx，请设置环境变量 NGINX_BIN 指向用户级 nginx，可选路径: $HOME/nginx-user/sbin/nginx" >&2
      exit 1
    fi
  fi
  NGINX_PREFIX=""
  if [[ "$NGINX_BIN" == "$HOME/nginx-user/sbin/nginx" ]]; then
    NGINX_PREFIX="$HOME/nginx-user"
  fi
  # 替换前端端口与入口监听端口
  sed "s#127.0.0.1:8501#127.0.0.1:${FRONT_PORT}#g; s#listen 8089;#listen ${ENTRY_PORT};#g" "$NGINX_BASE_CONF" > "$NGINX_TMP_CONF"
  MIMETYPES_PATH=""
  for CAND in "$HOME/nginx-user/conf/mime.types" \
              "/etc/nginx/mime.types" \
              "$(dirname "$NGINX_BIN")/../conf/mime.types"; do
    if [[ -f "$CAND" ]]; then
      MIMETYPES_PATH="$CAND"
      break
    fi
  done
  if [[ -n "$MIMETYPES_PATH" ]]; then
    sed -i "s#^\s*include\s\+mime\.types;#include $MIMETYPES_PATH;#" "$NGINX_TMP_CONF"
  else
    sed -i "/include\s\+mime\.types;/d" "$NGINX_TMP_CONF"
  fi
  if [[ -n "$NGINX_PREFIX" ]]; then
    "$NGINX_BIN" -t -p "$NGINX_PREFIX" -c "$NGINX_TMP_CONF"
  else
    "$NGINX_BIN" -t -c "$NGINX_TMP_CONF"
  fi
}

start_nginx_local() {
  echo "[nginx] 前台启动，监听 ${ENTRY_PORT}..."
  if [[ -n "$NGINX_PREFIX" ]]; then
    "$NGINX_BIN" -p "$NGINX_PREFIX" -c "$NGINX_TMP_CONF" -g 'daemon off;' >"$LOG_DIR/nginx.log" 2>&1 &
  else
    "$NGINX_BIN" -c "$NGINX_TMP_CONF" -g 'daemon off;' >"$LOG_DIR/nginx.log" 2>&1 &
  fi
  NGINX_PID=$!
  echo "$NGINX_PID" >"$LOG_DIR/nginx.pid"
  NGINX_PGID="$(ps -o pgid= -p "$NGINX_PID" 2>/dev/null | tr -d ' ')"
}

wait_ready() {
  echo "[check] 等待入口就绪..."
  for i in {1..60}; do
    if curl -fsS "http://127.0.0.1:${ENTRY_PORT}/" >/dev/null; then
      echo "[check] 入口 ${ENTRY_PORT} 就绪"
      return 0
    fi
    sleep 1
  done
  echo "[check] 等待超时，请检查 $LOG_DIR 下日志"
  return 1
}

cleanup() {
  if [[ "$CLEANUP_DONE" = "1" ]]; then return; fi
  CLEANUP_DONE=1
  echo "[cleanup] 停止服务"
  if [[ -n "${FRONTEND_PGID:-}" ]]; then kill -TERM -${FRONTEND_PGID} >/dev/null 2>&1 || true; fi
  if [[ -n "${BACKEND_PGID:-}" ]]; then kill -TERM -${BACKEND_PGID} >/dev/null 2>&1 || true; fi
  if [[ -n "${NGINX_PGID:-}" ]]; then kill -TERM -${NGINX_PGID} >/dev/null 2>&1 || true; fi
  [[ ${FRONTEND_PID:-0} -gt 0 ]] && kill -TERM ${FRONTEND_PID} >/dev/null 2>&1 || true
  [[ ${BACKEND_PID:-0} -gt 0 ]] && kill -TERM ${BACKEND_PID} >/dev/null 2>&1 || true
  [[ ${NGINX_PID:-0} -gt 0 ]] && kill -TERM ${NGINX_PID} >/dev/null 2>&1 || true
  sleep 1
  if pgrep -g "${FRONTEND_PGID:-999999}" >/dev/null 2>&1; then kill -KILL -${FRONTEND_PGID} >/dev/null 2>&1 || true; fi
  if pgrep -g "${BACKEND_PGID:-999999}" >/dev/null 2>&1; then kill -KILL -${BACKEND_PGID} >/dev/null 2>&1 || true; fi
  if pgrep -g "${NGINX_PGID:-999999}" >/dev/null 2>&1; then kill -KILL -${NGINX_PGID} >/dev/null 2>&1 || true; fi
}
trap cleanup EXIT

start_backend
start_frontend
prepare_nginx_conf
start_nginx_local
wait_ready

echo "\n✅ 已就绪：请访问 http://127.0.0.1:${ENTRY_PORT}/"
echo "   接口文档：http://127.0.0.1:${ENTRY_PORT}/api/docs"
echo "   静态图片：http://127.0.0.1:${ENTRY_PORT}/static/<相对图片路径>"
echo "\n日志位置：$LOG_DIR"

# 保持前台，便于调试
wait
