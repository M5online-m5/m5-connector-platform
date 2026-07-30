# M5 VPS — Estrutura Completa e Planejamento

**Data:** 30/07/2026 | **VPS:** 82.29.56.131 | **SO:** Ubuntu 24.04 | **Docker:** Snap

---

## 1. INFRAESTRUTURA ATUAL

### 1.1 Recursos da VPS
| Recurso | Valor | Observação |
|---------|-------|------------|
| CPU | 4 vCPUs (AMD EPYC) | — |
| RAM | 15 GB + 8 GB swap | 10 GB disponível |
| Disco | 193 GB (47 GB livres) | 76% usado |
| Docker | Snap | Restrições de path (/var/snap/docker/common/) |
| Ollama | Rodando local | 5 modelos (qwen2.5:14b, llama3.1, etc) |
| UFW | Ativo | Portas 80, 443 liberadas |

### 1.2 Containers Rodando (36 total)

#### 🔧 NOVOS (criados nesta sessão — 30/07)
| Container | Função | Porta | Rede | Status |
|-----------|--------|-------|------|--------|
| `m5_automation_api` | REST API de automação | 8765 | proxy | ✅ |
| `m5_connector_gateway` | Gateway padronizado /pull/* /push/* | 8766 | proxy | ✅ |
| `m5_shopee_connector` | Conector Shopee Open Platform | 8767 | proxy | ✅ |
| `m5_dashboard` | Dashboard unificado | 8768 | proxy | ✅ |
| `evolution-api` | API WhatsApp | 8080 | proxy_public | ✅ |
| `evolution-postgres` | BD Evolution | — | evolution_net | ✅ |
| `evolution-redis` | Cache Evolution | — | evolution_net | ✅ |
| `chatwoot` | Sistema de suporte | 3003 | proxy | ✅ |
| `chatwoot-postgres` | BD Chatwoot | — | default | ✅ |
| `chatwoot-redis` | Cache Chatwoot | — | default | ✅ |
| `portainer` | Gerenciamento Docker | 9000/9443 | proxy | ✅ |

#### 🏗️ INFRAESTRUTURA
| Container | Função | Rede | Status |
|-----------|--------|------|--------|
| `m5_traefik` | Reverse proxy (17 rotas HTTPS) | proxy/proxy_public | ✅ |
| `omniroute` | Gateway de IA (OmniRouter) | proxy/omniroute_net | ✅ (8d) |
| `omniroute-redis` | Cache OmniRouter | omniroute_net | ✅ (2s) |
| `qdrant` | Vector DB (3 coleções) | proxy_public | ✅ (8d) |
| `minio` | S3-compatible storage | proxy_public | ✅ (8d) |
| `n8n_editor` | Workflow automation | proxy_public | ✅ (8d) |
| `n8n_webhook` | Webhook n8n | proxy_public | ✅ (8d) |
| `n8n_worker` | Worker n8n | digital_network | ✅ (8d) |

#### 🧩 APLICAÇÕES
| Container | Função | Rede | Status |
|-----------|--------|------|--------|
| `m5_hub_next` | Frontend Next.js (Hub) | proxy | ⚠️ UNHEALTHY |
| `m5_hub_app` | Backend (placeholder) | proxy | ✅ (7d) |
| `m5_hub_postgres` | BD Hub | proxy | ✅ (5d) |
| `m5_hub_redis` | Cache Hub | proxy | ✅ (38h) |
| `enigma-app` | Aplicação Enigma | enigma_internal | ✅ (8d) |
| `enigma-nginx` | Proxy Enigma | enigma_internal | ✅ (8d) |
| `enigma-db` | BD Enigma | enigma_internal | ✅ (8d) |
| `enigma-redis` | Cache Enigma | enigma_internal | ✅ (8d) |
| `enigma-worker` | Worker Enigma | enigma_internal | ✅ (2s) |
| `m5_marketplace_connector` | Conector ML (OAuth) | proxy | ✅ (13d) |
| `m5_marketplace_db` | BD Marketplace | proxy | ✅ (19h) |
| `m5_price_monitor` | Monitor de preços | proxy | ✅ (2s) |
| `paperclip` | Agent canvas | lab | ✅ (8d) |
| `paperclip_postgres` | BD Paperclip | lab | ✅ (8d) |
| `openwebui` | Chat IA (WebUI) | proxy_public | ✅ (8d) |
| `whoami` | Teste | proxy | ✅ (8d) |
| `shopee-webhook` | Stub Shopee (desativado) | proxy | ✅ (5d) |
| `sleepy_meninsky` | OpenHands Canvas | — | ✅ (4d) |

### 1.3 Redes Docker
| Rede | Containers | Função |
|------|------------|--------|
| `proxy` | 12 containers | Serviços internos |
| `proxy_public` | 10 containers | Serviços expostos |
| `enigma_enigma_internal` | 5 containers | Enigma isolado |
| `digital_network` | 4 containers | n8n + Enigma |
| `evolution_net` | 4 containers | Evolution isolado |
| `root_omniroute_net` | 2 containers | OmniRouter |
| `paperclip_lab` | 2 containers | Paperclip |
| `chatwoot_default` | 3 containers | Chatwoot |

### 1.4 DNS Cloudflare (32 registros)
```
A: ai, api, connector-api, dashboard, evolution, gateway, hub,
   m5online.com.br, manager, minio, n8n, paperclip, portainer,
   prod, qdrant, s3, shopee-api, whoami
CNAME: chatwoot, connector, cwbot, evoapi, traefik, webhook, www
MX: 5 registros Google
TXT: DMARC, DKIM, SPF, Vercel
```

### 1.5 Volumes Persistentes
```
portainer_data, minio_data, qdrant_storage, n8n_data,
openwebui_data, paperclip_data, paperclip_pgdata,
hub_pg_data, hub_redis_data, marketplace_pg_data,
enigma_pgdata, enigma_redis, evolution_* data,
chatwoot_*, shopee token
```

---

## 2. ARQUITETURA DE CONECTORES

### 2.1 Connector Gateway (:8766)
Contrato padronizado para todos os marketplaces:

```
GET  /pull/ml/orders       → 50 pedidos  ✅
GET  /pull/ml/products     → Via connector ✅
POST /push/ml/pricing      → Pronto ✅
POST /push/ml/status       → Pronto ✅
POST /push/ml/answer       → Pronto ✅
POST /push/ml/stock        → Pronto ✅

GET  /pull/shopee/orders   → 50 pedidos ✅
GET  /pull/shopee/products → 0 (shop sem produtos) ⚠️
POST /push/shopee/pricing  → Pronto ✅
POST /push/shopee/stock    → Pronto ✅
```

### 2.2 ML Connector (:8000)
- **OAuth:** Via redirect + refresh token automático
- **Dados:** Orders, produtos, perguntas
- **Push:** Preço, status, resposta, estoque
- **Token:** Gerenciado pelo connector (refresh automático)

### 2.3 Shopee Connector (:8767)
- **Partner ID:** 2040104 (Live) / 1239273 (Test)
- **API Key:** Configurada no .env
- **Shop ID:** 851299063 ("M5 Online")
- **Token:** Persistente em `/data/token.json` com auto-refresh
- **Status:** Autorizado ✅

### 2.4 Hub Push Client
`/opt/docker/hub/app/app/connector_push_client.py`
```python
async update_price(external_id, price, "ml")     → ML API
async update_status(external_id, status, "ml")   → ML API
async answer_question(question_id, text, "ml")   → ML API
async update_stock(external_id, qty, "shopee")   → Shopee API
async update_price(external_id, price, "shopee") → Shopee API
```

---

## 3. SERVIÇOS DE AUTOMAÇÃO

### 3.1 Micro-serviços em /var/snap/docker/common/m5-automation/

| Serviço | Arquivo | Função |
|---------|---------|--------|
| Image Service | `image_service.py` | Geração de imagens (Pillow) — SEM IA |
| Scraping Engine | `scraping_engine.py` | httpx + BeautifulSoup |
| WhatsApp Service | `whatsapp_service.py` | Notificações via Evolution |
| Scheduler | `automation_scheduler.py` | Orquestrador de tarefas |
| Sync Hub | `sync_to_hub.py` | Conectores → PostgreSQL |
| Automation API | `m5_automation_api.py` | REST API central (:8765) |

### 3.2 Cron Jobs
```
*/5  * * * *  → scheduler automation
*/15 * * * *  → sync conectores → banco
0    */2 * * *  → scraping precos
0    7   * * *  → relatorio diario
0    3   * * *  → limpeza dados
0    */5 * * *  → refresh token ML
*    * * * *    → omnirouter watchdog
```

### 3.3 Dashboard (:8768)
- KPIs em tempo real (pedidos, faturamento)
- Tabela de pedidos ML
- Status conectores
- Auto-refresh a cada 30s
- URL: `https://dashboard.m5online.com.br`

---

## 4. BANCO DE DADOS — HUB (PostgreSQL)

### 4.1 Tabelas Ativas (36 tabelas)
```
marketplace_channels (7), channel_accounts (4),
credentials_registry (0 — vazio), channel_listings (91),
ml_orders (101 registros), ml_listings (0),
products, orders, approvals, agent_logs,
hub_conversations, hub_messages, ...
```

### 4.2 Dados Sincronizados
```
ML:     51 orders (R$ 1.863,04)
Shopee: 50 orders (total_amount pendente)
Total:  101 pedidos
```

### 4.3 Marketplaces Configurados
| Canal | Code | Status |
|-------|------|--------|
| Mercado Livre | meli | ✅ Conector ativo |
| Shopee | shopee | ✅ Conector ativo |
| Amazon | amazon | ❌ Sem conector |
| Magalu | magalu | ❌ Sem conector |
| TikTok | tiktok | ❌ Sem conector |
| B2B | b2b | ❌ Sem conector |
| B2C | b2c | ❌ Sem conector |

---

## 5. TRAEFIK — ROTAS HTTPS

### 5.1 Rotas Ativas (17)
| Domínio | Serviço | Backend |
|---------|---------|---------|
| ai.m5online.com.br | openwebui | openwebui:8080 |
| api.m5online.com.br | m5-automation | m5_automation_api:8765 |
| chatwoot.m5online.com.br | chatwoot | chatwoot:3000 |
| connector-api.m5online.com.br | connector-api | m5_connector_gateway:8766 |
| connector.m5online.com.br | connector | m5_marketplace_connector:8000 |
| dashboard.m5online.com.br | dashboard | m5_dashboard:8768 |
| evolution.m5online.com.br | evolution | evolution-api:8080 |
| gateway.m5online.com.br | omniroute | omniroute:20128 |
| hub.m5online.com.br | hub-frontend | m5_hub_next:3000 |
| minio.m5online.com.br | minio-console | minio:9001 |
| n8n.m5online.com.br | n8n-editor | n8n_editor:5678 |
| paperclip.m5online.com.br | paperclip | paperclip:3100 |
| portainer.m5online.com.br | portainer | portainer:9000 |
| prod.m5online.com.br | enigma | enigma-nginx:3001 |
| qdrant.m5online.com.br | qdrant | qdrant:6333 |
| s3.m5online.com.br | minio-api | minio:9000 |
| shopee-api.m5online.com.br | shopee-api | m5_shopee_connector:8767 |
| webhook.m5online.com.br | n8n-webhook | n8n_webhook:5678 |
| whoami.m5online.com.br | whoami | whoami:80 |

---

## 6. PENDÊNCIAS — PRIORIZADAS

### 🔴 PRIORIDADE ALTA

#### P1: m5_hub_next UNHEALTHY
**Problema:** O container Next.js do Hub está com status unhealthy devido a erro de autenticação.
```
[auth][error] UnknownAction: Cannot parse action at /api/auth/status
Error: Failed to find Server Action
```
**Impacto:** `hub.m5online.com.br` não funciona (login dá erro).
**Solução:** Rebuild do frontend ou corrigir configuração de autenticação.

#### P2: Shopee total_amount zerado
**Problema:** Os 50 pedidos Shopee estão com `total_amount = 0.00` porque o campo `escrow_amount` retorna vazio para esses pedidos.
**Investigação:** Verificar campo correto (ex: `total_amount` da response, ou `item_list` dentro do order_detail).
**Solução:** Ajustar o parser em `shopee-connector/main.py → pull_orders()`.

#### P3: Sincronizar cron jobs do sync
**Problema:** O cron job do sync está no crontab mas pode não estar funcionando corretamente (depende de container Docker para rodar).
**Solução:** Verificar logs em `/var/log/m5-sync.log` e ajustar se necessário.

### 🟡 PRIORIDADE MÉDIA

#### P4: n8n scraping workflows
**Tarefa:** Criar workflows de scraping de preços no n8n (que tem melhor capacidade de lidar com bloqueios de sites).
**Workflows existentes:** `ag11-bot`, `ag11-minimal`, `ag11-minimal-v2` (em `/opt/docker/n8n-workflows/`).
**Ação:** Configurar webhooks no n8n que chamam a Automation API ou o Gateway.

#### P5: ML API search bloqueado (403)
**Problema:** A API pública de busca do ML retorna 403 para o IP da VPS.
**Solução:** Usar o token OAuth do marketplace connector (já tem as credenciais).
**Alternativa:** Usar n8n como proxy de scraping.

#### P6: Shopee products retornando 0
**Problema:** `get_item_list` retorna `product.error_unknown` para a loja.
**Causa possível:** Loja FBS (Fulfillment by Shopee) sem produtos ativos cadastrados, ou API scope incorreto.
**Ação:** Verificar no Shopee Seller Center se há produtos ativos.

### 🟢 PRIORIDADE BAIXA

#### P7: Amazon Connector
**Tarefa:** Implementar conector Amazon seguindo o mesmo padrão `/pull/* /push/*`.
**Amazon API:** SP-API (Selling Partner API) — requer OAuth + role ARN.
**Canal já configurado no banco:** `amazon` (code: amazon).

#### P8: Magalu Connector
**Tarefa:** Implementar conector Magazine Luiza.
**Canal já configurado no banco:** `magalu` (code: magalu).

#### P9: TikTok Connector
**Tarefa:** Implementar conector TikTok Shop.
**Canal já configurado no banco:** `tiktok` (code: tiktok).

#### P10: Webhooks Shopee
**Tarefa:** Configurar Push Mechanism da Shopee para receber pedidos em tempo real.
**Endpoint:** `https://shopee-api.m5online.com.br/shopee/webhook`
**Ação:** Configurar no Shopee Open Platform console.

---

## 7. PRÓXIMOS PASSOS (ROADMAP)

```
SESSÃO 1 (atual) ─── Completamos:
├── Portainer, Evolution, Chatwoot reinstalados
├── Connector Gateway (ML + Shopee PULL/PUSH)
├── Automation API + Dashboard
├── Sync Hub (cron */15)
├── DNS limpo + Traefik configurado
└── Handoff documentado

SESSÃO 2 ─── Prioridade Alta:
├── P1: Corrigir m5_hub_next unhealthy
├── P2: Ajustar Shopee total_amount
├── P3: Verificar cron sync
├── P4: n8n scraping workflows
└── P5: ML API search (via connector token)

SESSÃO 3 ─── Prioridade Média:
├── P6: Shopee products - investigar
├── P7: Amazon Connector
├── P8: Magalu Connector
└── P10: Webhooks Shopee

SESSÃO 4 ─── Prioridade Baixa:
├── P9: TikTok Connector
├── Dashboard avançado (gráficos, filtros)
└── Testes de estresse nos conectores
```

---

## 8. COMANDOS RÁPIDOS

```bash
# Verificar saúde geral
docker ps | grep -E "m5_|evolution|chatwoot|portainer"

# Logs de serviços novos
docker logs m5_shopee_connector --tail 20
docker logs m5_connector_gateway --tail 20
docker logs m5_automation_api --tail 20

# Testar conectores
curl localhost:8767/pull/orders?limit=5 -H "X-API-Key: $(cat /run/secrets/marketplace_service_key)"
curl localhost:8766/pull/ml/orders?limit=5 -H "X-API-Key: $(cat /run/secrets/marketplace_service_key)"
curl localhost:8768/

# Sincronizar manualmente
python3 /var/snap/docker/common/m5-automation/services/sync_to_hub.py

# Ver dados no banco
docker exec m5_hub_postgres psql -U m5hub -d m5hub -c "SELECT marketplace, status, count(*), sum(total_amount)::numeric(10,2) FROM ml_orders GROUP BY marketplace, status ORDER BY marketplace, status;"

# Restartar Traefik (após alterar rotas)
docker restart m5_traefik

# Ver cron
crontab -l

# Ver espaço
df -h /
```

---

## 9. OBSERVAÇÕES TÉCNICAS

### Docker Snap
O Docker roda via snap, o que causa restrições de path. Volumes precisam estar em `/var/snap/docker/common/`. Paths como `/opt/` não são acessíveis diretamente. Sempre copiar arquivos para `/var/snap/docker/common/` antes de montar.

### OmniRouter
Gateway de IA rodando em `gateway.m5online.com.br:20128`. Usado pelo Open WebUI e pelo Claude Client do Hub. Consome tokens externos — usar apenas para estratégia.

### Ollama
Modelos de IA locais disponíveis (não consomem tokens externos):
- `nomic-embed-text` (274MB) — embeddings
- `qwen2.5:7b` (4.7GB) — processamento leve
- `qwen2.5:14b` (9GB) — análise pesada
- `llama3.1` (4.9GB) — geral

### Segurança
- Service Key para comunicação entre serviços: **NÃO versionar**
- Credenciais ML/Shopee: apenas no .env do container
- Token Shopee: persistido em `/data/token.json`
- Cloudflare API Key: em `/root/.secrets/cloudflare/purge.env`
- Hub DB: acesso via rede interna Docker apenas
