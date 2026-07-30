# M5 Connector Platform — Handoff

**Data:** 30/07/2026
**Repo:** github.com/M5online-m5/m5-connector-platform

## Resumo
- 36 containers rodando na VPS (82.29.56.131)
- 100 pedidos sincronizados (50 ML + 50 Shopee)
- Gateway roteando ML + Shopee com PULL/PUSH
- Dashboard, Automation, Portainer, Evolution, Chatwoot

## Pendências
1. m5_hub_next unhealthy
2. Shopee total_amount zerado
3. Shopee products 0
4. ML API search bloqueado
5. n8n scraping nao configurado
6. Amazon Connector nao implementado

## Comandos uteis
- docker logs m5_shopee_connector --tail 20
- curl localhost:8767/pull/orders?limit=5 -H "X-API-Key: $SERVICE_KEY"
- curl localhost:8766/pull/ml/orders?limit=5 -H "X-API-Key: $SERVICE_KEY"
- python3 /var/snap/docker/common/m5-automation/services/sync_to_hub.py
- docker exec m5_hub_postgres psql -U m5hub -d m5hub -c "SELECT count(*), marketplace FROM ml_orders GROUP BY marketplace;"
