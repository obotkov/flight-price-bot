#!/usr/bin/env bash
#
# AviaBot — интерактивная установка в одну строку:
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/obotkov/flight-price-bot/main/install.sh)
#
# Скрипт спросит по шагам: токен бота, токен цен (опционально), период проверок,
# сам создаст .env (править руками не нужно), поставит зависимости и, если
# доступен systemd, оформит всё как сервис с автозапуском.
#
# Неинтерактивный режим (для автоматизации):
#   BOT_TOKEN=xxx TRAVELPAYOUTS_TOKEN=yyy bash install.sh --yes
#
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/obotkov/flight-price-bot.git}"
BRANCH="${BRANCH:-main}"

INSTALL_DIR="${INSTALL_DIR:-$HOME/avia-bot}"
BOT_TOKEN=""
TP_TOKEN=""
CHECK_INTERVAL=""
CURRENCY=""
ASSUME_YES=0
NO_SERVICE=0

# ---------- аргументы ----------
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir)        INSTALL_DIR="$2"; shift 2 ;;
    --bot-token)  BOT_TOKEN="$2"; shift 2 ;;
    --tp-token)   TP_TOKEN="$2"; shift 2 ;;
    --interval)   CHECK_INTERVAL="$2"; shift 2 ;;
    --currency)   CURRENCY="$2"; shift 2 ;;
    --no-service) NO_SERVICE=1; shift ;;
    --yes|-y)     ASSUME_YES=1; shift ;;
    -h|--help)
      sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "Неизвестный аргумент: $1" >&2; exit 1 ;;
  esac
done

# ---------- helpers ----------
log()  { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m warn:\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m error:\033[0m %s\n' "$*" >&2; exit 1; }

# Читаем ответ с /dev/tty, даже когда скрипт запущен через curl | bash
_have_tty() { [[ -t 0 ]] || [[ -r /dev/tty ]]; }

ask() {
  # ask "Вопрос" [по умолчанию] [переменная_результата]
  local prompt="$1" default="${2:-}" __out="${3:-__ask_answer}"
  local answer=""
  if _have_tty; then
    if [[ -n "$default" ]]; then
      read -r -p "$prompt [$default]: " answer < /dev/tty || true
    else
      read -r -p "$prompt: " answer < /dev/tty || true
    fi
  elif [[ "$ASSUME_YES" != "1" ]]; then
    die "Нет интерактивного терминала. Запустите с аргументами --bot-token/--tp-token/--interval или переменными окружения BOT_TOKEN=... TRAVELPAYOUTS_TOKEN=... bash install.sh --yes"
  fi
  [[ -z "$answer" ]] && answer="$default"
  eval "$__out=\"\$answer\""
}

ask_secret() {
  local prompt="$1" __out="${2:-__ask_answer}"
  local answer=""
  if _have_tty; then
    read -r -s -p "$prompt: " answer < /dev/tty || true
    echo < /dev/tty || true
  elif [[ "$ASSUME_YES" != "1" ]]; then
    die "Нет интерактивного терминала. Передайте токен через --bot-token или BOT_TOKEN=..."
  fi
  eval "$__out=\"\$answer\""
}

confirm() {
  # confirm "Вопрос" -> 0 если да
  local answer="y"
  if [[ "$ASSUME_YES" == "1" ]]; then return 0; fi
  if [[ -r /dev/tty ]]; then
    read -r -p "$1 [Y/n]: " answer < /dev/tty || true
  fi
  [[ -z "$answer" || "$answer" =~ ^[YyДд] ]]
}

# ---------- 1. клонируем/обновляем репозиторий ----------
if [[ ! -d "$INSTALL_DIR/.git" ]]; then
  log "Клонирую репозиторий в $INSTALL_DIR"
  [[ -d "$INSTALL_DIR" && -n "$(ls -A "$INSTALL_DIR" 2>/dev/null)" ]] \
    && die "Каталог $INSTALL_DIR не пуст и не является репозиторием."
  mkdir -p "$INSTALL_DIR"
  git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$INSTALL_DIR" \
    || die "Не удалось склонировать $REPO_URL"
else
  log "Обновляю существующий репозиторий в $INSTALL_DIR"
  git -C "$INSTALL_DIR" pull --ff-only || warn "git pull не удался, продолжаю с текущей версией"
fi
cd "$INSTALL_DIR"

# ---------- 2. проверяем python ----------
command -v python3 >/dev/null || die "Нужен python3 (установите: sudo apt install python3 python3-venv)"
python3 -m venv --help >/dev/null 2>&1 \
  || die "Не найден модуль venv (установите: sudo apt install python3-venv)"
command -v git >/dev/null || die "Нужен git"

# ---------- 3. спрашиваем детали по шагам ----------
echo
log "Настройка AviaBot (можно пропускать шаги и изменить потом в $INSTALL_DIR/.env)"
echo

if [[ -z "$BOT_TOKEN" ]]; then
  ask "Шаг 1/3. Токен бота от @BotFather (обязательно)" "" BOT_TOKEN
fi
while [[ -z "$BOT_TOKEN" ]]; do
  warn "Токен бота обязателен. Создайте бота: https://t.me/BotFather -> /newbot"
  ask_secret "Введите токен бота" BOT_TOKEN
done
[[ "$BOT_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] \
  || warn "Токен выглядит нестандартно — убедитесь, что скопировали его целиком."

if [[ -z "$TP_TOKEN" ]]; then
  ask "Шаг 2/3. Токен цен Aviasales/Travelpayouts (Enter — пропустить, будет демо-режим)" "" TP_TOKEN
fi

if [[ -z "$CHECK_INTERVAL" ]]; then
  ask "Шаг 3/3. Как часто проверять цены, часов? (по умолчанию 3)" "3" CHECK_INTERVAL
fi
[[ "$CHECK_INTERVAL" =~ ^[0-9]+$ ]] && [[ "$CHECK_INTERVAL" -ge 1 ]] \
  || { warn "Некорректный интервал, использую 3"; CHECK_INTERVAL=3; }

if [[ -z "$CURRENCY" ]]; then
  CURRENCY="rub"
fi

# ---------- 4. пишем .env ----------
ENV_FILE="$INSTALL_DIR/.env"
if [[ -f "$ENV_FILE" ]] && [[ "$ASSUME_YES" != "1" ]]; then
  if confirm "Файл .env уже существует. Перезаписать его новыми значениями?"; then
    :
  else
    log "Оставляю существующий .env без изменений."
    # перечитываем интервал из существующего конфига
    CHECK_INTERVAL="$(grep -E '^CHECK_INTERVAL_HOURS=' "$ENV_FILE" | cut -d= -f2 || true)"
    [[ "$CHECK_INTERVAL" =~ ^[0-9]+$ ]] || CHECK_INTERVAL=3
  fi
fi

if [[ ! -f "$ENV_FILE" || "$ASSUME_YES" == "1" ]]; then
  cat > "$ENV_FILE" <<EOF
# Создано установщиком AviaBot $(date +%F\ %T)
BOT_TOKEN=$BOT_TOKEN
TRAVELPAYOUTS_TOKEN=$TP_TOKEN
DB_PATH=data/bot.db
CURRENCY=$CURRENCY
CHECK_INTERVAL_HOURS=$CHECK_INTERVAL
MAX_REQUESTS_PER_WATCH=9
PRICE_DROP_PERCENT=10
EOF
  chmod 600 "$ENV_FILE"
  log ".env записан: $ENV_FILE (права 600)"
fi

# ---------- 5. зависимости ----------
log "Создаю виртуальное окружение и ставлю зависимости"
python3 -m venv .venv
./.venv/bin/pip install --quiet --upgrade pip
./.venv/bin/pip install --quiet -r requirements.txt

# ---------- 6. автозапуск ----------
start_manual_hint() {
  cat <<EOF

Готово! Запуск вручную:
  cd $INSTALL_DIR && ./.venv/bin/python -m bot.main

Или в фоне:
  cd $INSTALL_DIR && nohup ./.venv/bin/python -m bot.main >> bot.log 2>&1 &
EOF
}

if [[ "$NO_SERVICE" == "1" ]]; then
  start_manual_hint
  exit 0
fi

if ! command -v systemctl >/dev/null 2>&1; then
  warn "systemd не найден — автозапуск не настроен."
  start_manual_hint
  exit 0
fi

SERVICE_NAME="avia-bot"
RUN_USER="${SUDO_USER:-$(whoami)}"
UNIT_FILE="/etc/systemd/system/$SERVICE_NAME.service"

SUDO=""
if [[ "$(id -u)" != "0" ]]; then
  command -v sudo >/dev/null 2>&1 || { warn "Нет sudo — автозапуск не настроен."; start_manual_hint; exit 0; }
  SUDO="sudo"
  $SUDO -n true 2>/dev/null || {
    warn "Нужен sudo для установки службы. Введите пароль, когда спросит."
  }
fi

log "Создаю systemd-службу $SERVICE_NAME (пользователь $RUN_USER)"
$SUDO tee "$UNIT_FILE" > /dev/null <<EOF
[Unit]
Description=AviaBot - трекер цен на авиабилеты
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$RUN_USER
WorkingDirectory=$INSTALL_DIR
ExecStart=$INSTALL_DIR/.venv/bin/python -m bot.main
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

$SUDO systemctl daemon-reload
$SUDO systemctl enable --now "$SERVICE_NAME"

echo
log "Служба установлена и запущена: systemctl status $SERVICE_NAME"
echo "Полезное:"
echo "  логи:        journalctl -u $SERVICE_NAME -f"
echo "  перезапуск:  sudo systemctl restart $SERVICE_NAME"
echo "  конфиг:      $ENV_FILE (после правки — перезапустите службу)"
echo
echo "Откройте бота в Telegram и нажмите /start 🚀"