# Guia de Implantação em Produção — VM CTIC/UFPA

Este roteiro resume os passos na VM Linux do CTIC assim que os chamados da **Onda 1, 2 e 3** forem concluídos.

## 1. Pré-requisitos na VM Debian/Ubuntu
```bash
sudo apt update && sudo apt install -y git curl ca-certificates
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
```
*(Faça logout e login novamente no SSH após adicionar o usuário ao grupo `docker`.)*

## 2. Clonar o repositório e preparar certificados
```bash
sudo mkdir -p /opt/osce && sudo chown "$USER":"$USER" /opt/osce
git clone <URL_DO_REPOSITORIO_GIT> /opt/osce
cd /opt/osce
mkdir -p nginx/certs backups
```
Copie os arquivos emitidos pelo CTIC para `nginx/certs/`:
- `nginx/certs/osce.famed.ufpa.br.crt`
- `nginx/certs/osce.famed.ufpa.br.key` (`chmod 600 nginx/certs/osce.famed.ufpa.br.key`)

## 3. Configurar `.env` de produção
Copie `.env.example` para `.env` e ajuste:
- `ENVIRONMENT=production`
- `POSTGRES_PASSWORD=<senha_forte_unica>` (atualizar também dentro de `DATABASE_URL`)
- `JWT_SECRET_KEY=<chave_aleatoria_com_64_caracteres>` (ex.: `openssl rand -hex 32`)
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS=true` (conforme credenciais entregues pelo CTIC)
- `ADMIN_SEED_EMAIL=<email_institucional_admin>`
- `CORS_ORIGINS=https://osce.famed.ufpa.br`

## 4. Subir a aplicação em produção
```bash
docker compose -f docker-compose.prod.yml up -d --build
```
Acompanhe os logs iniciais para confirmar migrações Alembic e criação do admin inicial:
```bash
docker compose -f docker-compose.prod.yml logs -f backend
```

## 5. Ativar backup automático diário (PostgreSQL)
```bash
chmod +x /opt/osce/scripts/backup_postgres.sh /opt/osce/scripts/restore_postgres.sh
(crontab -l 2>/dev/null; echo "0 2 * * * /opt/osce/scripts/backup_postgres.sh >> /var/log/osce_backup.log 2>&1") | crontab -
```

## 6. Validação final pós-deploy
1. Acessar `https://osce.famed.ufpa.br` pelo computador e pelo celular (no 4G/5G e Wi-Fi da UFPA).
2. Confirmar cadeado HTTPS válido e instalação do PWA (*Adicionar à tela inicial*).
3. Testar login sem senha (OTP) verificando a entrega real pelo SMTP da UFPA.
4. Testar uma simulação de prova no modo offline do celular e confirmar sincronização.
