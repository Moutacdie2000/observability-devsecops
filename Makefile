# Makefile — pilote la stack d'observabilité et les scans de sécurité.
# Usage : `make <cible>`. `make help` liste les cibles disponibles.

COMPOSE_DIR := observability
COMPOSE     := docker compose -f $(COMPOSE_DIR)/docker-compose.yml
APP_URL     := http://localhost:8080
GRAFANA_URL := http://localhost:3000

# Nombre de requêtes pour la génération de charge.
LOAD_REQUESTS ?= 500

.DEFAULT_GOAL := help
.PHONY: help up down restart logs ps generate-load security-scan \
        scan-secrets scan-iac scan-image scan-sast urls clean

help: ## Affiche cette aide
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

up: ## Démarre toute la stack (build + détaché)
	$(COMPOSE) up -d --build
	@$(MAKE) --no-print-directory urls

down: ## Arrête la stack et supprime les volumes
	$(COMPOSE) down -v

restart: ## Redémarre la stack
	$(COMPOSE) restart

logs: ## Suit les logs de tous les services (Ctrl-C pour quitter)
	$(COMPOSE) logs -f --tail=100

ps: ## Liste l'état des conteneurs
	$(COMPOSE) ps

urls: ## Affiche les URLs et identifiants d'accès
	@echo ""
	@echo "  Grafana       : $(GRAFANA_URL)   (admin / admin)"
	@echo "  Prometheus    : http://localhost:9090"
	@echo "  Alertmanager  : http://localhost:9093"
	@echo "  Application   : $(APP_URL)"
	@echo "  Tempo (API)   : http://localhost:3200"
	@echo "  Loki (API)    : http://localhost:3100"
	@echo ""

generate-load: ## Génère du trafic vers /work et /error (LOAD_REQUESTS=500)
	@echo "Génération de $(LOAD_REQUESTS) requêtes vers $(APP_URL) ..."
	@i=0; while [ $$i -lt $(LOAD_REQUESTS) ]; do \
		curl -s -o /dev/null $(APP_URL)/work; \
		if [ $$(( i % 10 )) -eq 0 ]; then \
			curl -s -o /dev/null $(APP_URL)/error; \
		fi; \
		i=$$(( i + 1 )); \
	done; \
	echo "Charge terminée : $(LOAD_REQUESTS) appels /work + ~$$(( LOAD_REQUESTS / 10 )) appels /error."

# --------------------------------------------------------------------------- #
# Sécurité (DevSecOps) — réplique localement les scans de la CI.
# Chaque cible utilise l'image officielle de l'outil via Docker (aucune
# installation requise).
# --------------------------------------------------------------------------- #
security-scan: scan-secrets scan-iac scan-image scan-sast ## Lance tous les scans de sécurité

scan-secrets: ## gitleaks — détection de secrets
	docker run --rm -v "$(PWD):/repo" zricethezav/gitleaks:latest \
		detect --source=/repo --no-banner --verbose

scan-iac: ## Checkov — analyse statique de l'IaC
	docker run --rm -v "$(PWD):/repo" bridgecrew/checkov:latest \
		-d /repo --framework terraform,dockerfile,github_actions --compact --quiet

scan-image: ## Trivy — vulnérabilités de l'image applicative
	$(COMPOSE) build sample-app
	docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
		aquasec/trivy:latest image --severity HIGH,CRITICAL --ignore-unfixed \
		observability-demo/sample-app:latest

scan-sast: ## Semgrep — analyse statique du code (SAST)
	docker run --rm -v "$(PWD):/src" semgrep/semgrep:latest \
		semgrep scan --config=p/default --config=p/security-audit --error

clean: down ## Arrête la stack et nettoie les ressources Docker dangling
	docker image prune -f
