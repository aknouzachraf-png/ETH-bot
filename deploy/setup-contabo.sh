#!/bin/bash
set -e

# ============================================================
#  ETH-bot Contabo Deployment Script
#  Run this on your Contabo VPS as root or with sudo
# ============================================================

DOMAIN="${1:?Usage: ./setup-contabo.sh YOUR_DOMAIN}"
BOT_USER="achraf"
BOT_DIR="/home/$BOT_USER/ETH-bot"

echo "=== 1. System packages ==="
apt update && apt install -y python3 python3-venv python3-pip nginx certbot python3-certbot-nginx git ufw

echo "=== 2. Firewall ==="
ufw allow OpenSSH
ufw allow 'Nginx Full'
ufw --force enable

echo "=== 3. Clone repo ==="
if [ ! -d "$BOT_DIR" ]; then
    sudo -u $BOT_USER git clone https://github.com/aknouzachraf-png/ETH-bot.git "$BOT_DIR"
fi
cd "$BOT_DIR"

echo "=== 4. Python venv ==="
sudo -u $BOT_USER python3 -m venv venv
sudo -u $BOT_USER venv/bin/pip install -r requirements.txt

echo "=== 5. Create .env (if missing) ==="
if [ ! -f .env ]; then
    cat > .env << 'ENVEOF'
# Binance
BINANCE_API_KEY=your_key_here
BINANCE_API_SECRET=your_secret_here
BINANCE_DEMO_MODE=True

# Telegram
TELEGRAM_BOT_TOKEN=your_token_here
TELEGRAM_USER_ID=your_id_here

# Trading
TRADING_SYMBOL=ETHUSDT
INITIAL_BALANCE=10000
POSITION_SIZE_PERCENT=0.5
STOP_LOSS_PERCENT=0.03
TAKE_PROFIT_PERCENT=0.06
DAILY_LOSS_LIMIT_PERCENT=0.06

# API auth — generate a random key:  python3 -c "import secrets; print(secrets.token_hex(32))"
API_SECRET_KEY=CHANGE_ME

# CORS — your Vercel domain
CORS_ORIGINS=https://your-app.vercel.app,http://localhost:3000
ENVEOF
    chown $BOT_USER:$BOT_USER .env
    chmod 600 .env
    echo ">>> EDIT .env with your real credentials before starting! <<<"
fi

echo "=== 6. Create data dir ==="
sudo -u $BOT_USER mkdir -p data logs

echo "=== 7. Install systemd services ==="
cp deploy/ethbot-api.service /etc/systemd/system/
cp deploy/ethbot-bot.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable ethbot-api ethbot-bot

echo "=== 8. Nginx config ==="
sed "s/YOUR_DOMAIN/$DOMAIN/g" deploy/nginx-ethbot.conf > /etc/nginx/sites-available/ethbot
ln -sf /etc/nginx/sites-available/ethbot /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

echo "=== 9. SSL certificate ==="
certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "achraf@$DOMAIN" || {
    echo "Certbot failed — make sure DNS A record for $DOMAIN points to this server IP"
    echo "You can run manually later: certbot --nginx -d $DOMAIN"
}

echo "=== 10. Start services ==="
echo ">>> FIRST: edit /home/$BOT_USER/ETH-bot/.env with your real credentials!"
echo ""
echo "Then run:"
echo "  sudo systemctl start ethbot-api"
echo "  sudo systemctl start ethbot-bot"
echo ""
echo "Check status:"
echo "  sudo systemctl status ethbot-api"
echo "  sudo systemctl status ethbot-bot"
echo "  sudo journalctl -u ethbot-api -f"
echo "  sudo journalctl -u ethbot-bot -f"
echo ""
echo "=== DONE ==="
echo "Backend will be at: https://$DOMAIN"
echo ""
echo "On Vercel, set these environment variables:"
echo "  NEXT_PUBLIC_API_URL = https://$DOMAIN"
echo "  NEXT_PUBLIC_API_KEY = (same value as API_SECRET_KEY in .env)"
