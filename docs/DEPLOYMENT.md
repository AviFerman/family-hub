# Deployment on aviserver (Ubuntu 24.04)

The stack runs in `~/project/family-hub`, fully separate from `~/project/agent-screener`
(own Compose project name, network, volumes, ports 8510/8511, systemd unit).

## 1. One-time server setup
```bash
# Docker is already installed (agent-screener uses it). Check:
docker --version && docker compose version

# Tailscale (skip if installed)
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
tailscale ip -4          # note this IP → BIND_ADDR

# Check our ports are free (8504 = agent-screener)
ss -ltnp | grep -E ':(8510|8511)\b' || echo "8510/8511 free"
```

## 2. Get the code
```bash
mkdir -p ~/project && cd ~/project
git clone git@github.com:AviFerman/family-hub.git
cd family-hub
```
(Use a read-only GitHub **deploy key** on the server: `ssh-keygen -t ed25519 -f ~/.ssh/family_hub_deploy`,
then add the public key in GitHub → repo → Settings → Deploy keys, *without* write access.)

## 3. Configure secrets
```bash
cp deploy/.env.example deploy/.env
chmod 600 deploy/.env
# generate keys:
python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"   # MASTER_KEY
python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"   # HEALTH_KEY
openssl rand -hex 24                                                                      # POSTGRES_PASSWORD, SMS_WEBHOOK_SECRET
nano deploy/.env   # fill BIND_ADDR (Tailscale IP), ANTHROPIC_API_KEY, keys above
```

## 4. Start
```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps
curl -s http://$(tailscale ip -4):8511/health
```
Open `http://<tailscale-ip>:8510` from any device on your tailnet.

## 5. Start on boot (systemd)
```bash
sudo cp deploy/systemd/family-hub.service /etc/systemd/system/
sudo sed -i "s#__USER__#$USER#g; s#__DIR__#$HOME/project/family-hub#g" /etc/systemd/system/family-hub.service
sudo systemctl daemon-reload
sudo systemctl enable --now family-hub.service
systemctl status family-hub.service
```

## 6. Nightly backups
```bash
sudo apt install -y restic
# set RESTIC_REPOSITORY and RESTIC_PASSWORD in deploy/.env (off-server target: e.g. Backblaze B2 / another disk)
sudo cp deploy/systemd/family-hub-backup.{service,timer} /etc/systemd/system/
sudo sed -i "s#__USER__#$USER#g; s#__DIR__#$HOME/project/family-hub#g" /etc/systemd/system/family-hub-backup.service
sudo systemctl daemon-reload && sudo systemctl enable --now family-hub-backup.timer
```

## 7. Updating (only after a PR is merged)
```bash
cd ~/project/family-hub && ./deploy/deploy.sh
```
`deploy.sh` refuses to run unless the checkout is on `main` with no local changes.

## 8. Verify agent-screener is untouched
```bash
docker ps --format '{{.Names}}\t{{.Ports}}' | grep -E '8504|8510|8511'
```

## Per-phase manual checks
- [ ] Phase 0: `/health` returns `{"status":"ok"}` with db and redis ok; dashboard shows the Hebrew shell.
- [ ] Phase 1: a card run that asks for OTP shows `skipped_otp_required`; an uploaded Hapoalim file imports with correct totals.
- [ ] Phase 2: a test WhatsApp reminder arrives, ✅ stops the ladder; un-acked reminder escalates to email.
- [ ] Phase 4: a test OTP SMS never appears in DB, logs or dashboard.
- [ ] Phase 7: health details never appear in WhatsApp/email; health page asks for the second unlock.
