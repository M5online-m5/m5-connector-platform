# M5 Connector Platform

API Gateway padronizado para conectores de marketplace + automação zero-LLM.

## Arquitetura

```
┌─────────┐   ┌─────────┐   ┌──────────────┐   ┌──────┐
│ ML API  │◄─►│ Connector│◄─►│    Gateway   │◄─►│ Hub  │
│ Shopee  │   │  Bridge  │   │  /pull /push │   │  M5  │
│ Outros  │   │          │   │   :8766      │   │      │
└─────────┘   └─────────┘   └──────────────┘   └──────┘
```

## Estrutura

```
connector-gateway/       # API Gateway — contrato /pull/* /push/*
  ├── main.py            # FastAPI com endpoints padronizados
  └── docker-compose.yml

automation/              # Serviços de automação zero-LLM
  ├── image_service.py   # Geração de imagens (Pillow)
  ├── scraping_engine.py # Coleta de dados (httpx + BS4)
  ├── whatsapp_service.py# Notificações (Evolution API)
  ├── m5_automation_api.py # REST API central (:8765)
  └── scripts/           # Scripts agendados (cron)

hub-client/              # Clientes do Hub M5 para conectores
  └── connector_push_client.py  # Hub → Conectores

traefik/                 # Configuração Traefik
  ├── dynamic.yml        # Rotas dos serviços
  └── traefik.yml        # Configuração principal
```

## Princípios

- **Zero LLM no operacional** — automação com Python, regex, Pillow, estatística
- **LLM só para estratégia** — pricing, análise de concorrência (via OmniRouter/Ollama)
- **Conectores padronizados** — mesmo contrato `/pull/*` e `/push/*` para ML, Shopee, etc.
- **Hub cego para API externa** — só fala com o Gateway, nunca com APIs externas
