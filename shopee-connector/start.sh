#!/bin/sh
export CONNECTOR_SERVICE_KEY=$(cat /run/secrets/shopee_service_key)
export SHOPEE_PARTNER_ID=$(cat /run/secrets/shopee_partner_id)
export SHOPEE_API_KEY=$(cat /run/secrets/shopee_api_key)
export SHOPEE_SHOP_ID=$(cat /run/secrets/shopee_shop_id)
exec python main.py
