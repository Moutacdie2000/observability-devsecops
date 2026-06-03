# Architecture

Ce document décrit l'architecture de la plateforme d'observabilité, le flux des
données de télémétrie (les **3 piliers**) et la chaîne **DevSecOps** intégrée à
la CI/CD.

## Vue d'ensemble du flux de télémétrie

```mermaid
flowchart LR
    subgraph App["Application instrumentée"]
        A["sample-app\n(Flask + OpenTelemetry)\nRED metrics · logs JSON · traces"]
    end

    subgraph Collect["Collecte unique"]
        OC["OTel Collector\nreceivers · processors · exporters"]
    end

    subgraph Stores["Stockage par signal"]
        PR["Prometheus\n(métriques + règles)"]
        LO["Loki\n(logs)"]
        TE["Tempo\n(traces)"]
    end

    subgraph Viz["Visualisation & alerting"]
        GR["Grafana\n(dashboards + corrélation)"]
        AM["Alertmanager\n(routage des alertes)"]
    end

    PT["Promtail\n(tail des logs Docker)"]

    A -- "OTLP gRPC :4317\ntraces + métriques + logs" --> OC
    A -. "stdout JSON" .-> PT
    PT -- "push" --> LO

    OC -- "métriques (scrape :8889)" --> PR
    OC -- "logs (OTLP)" --> LO
    OC -- "traces (OTLP)" --> TE

    TE -- "remote_write\nspan metrics" --> PR

    PR --> GR
    LO --> GR
    TE --> GR

    PR -- "règles d'alerte\n+ burn-rate" --> AM
    AM -- "webhook / Slack" --> NOTIF["Notification\n(on-call)"]

    GR -. "trace_id ↔ logs ↔ métriques\n(corrélation)" .-> Stores
```

> Note : l'application envoie l'intégralité de sa télémétrie en **OTLP** au
> Collector. En parallèle, **Promtail** récupère les logs JSON écrits sur
> `stdout` par les conteneurs Docker. Les deux chemins de logs sont
> volontairement présentés pour illustrer une approche « agent » (Promtail) et
> une approche « push natif » (OTLP), au choix selon le contexte.

## Les 3 piliers de l'observabilité

| Pilier | Question à laquelle il répond | Outil | Signal produit par l'app |
|--------|-------------------------------|-------|--------------------------|
| **Métriques** | *Que se passe-t-il ?* (agrégats, tendances) | Prometheus | Compteurs + histogrammes RED sur `/metrics` |
| **Logs** | *Pourquoi cela se passe-t-il ?* (détail d'un événement) | Loki + Promtail | Logs structurés JSON sur `stdout` |
| **Traces** | *Où le temps est-il passé ?* (chemin d'une requête) | Tempo | Spans OTLP (requête → DB → rendu) |

### Métriques (RED)

L'application expose des métriques selon la méthode **RED** :

- **R**ate — débit de requêtes (`app_http_requests_total`),
- **E**rrors — taux d'erreur 5xx (même compteur, filtré par `status_code`),
- **D**uration — latence (`app_http_request_duration_seconds`, histogramme).

Ces trois familles suffisent à dériver les SLI de disponibilité et de latence,
puis les SLO et le budget d'erreur (voir
[ADR 0001](adr/0001-strategie-slo.md)).

### Logs (structurés et corrélés)

Chaque ligne de log est un objet JSON contenant `level`, `message`, `service`,
ainsi que `trace_id` / `span_id`. Cette corrélation permet, depuis une trace
dans Grafana, de sauter directement aux logs de la requête concernée — et
inversement (champ dérivé Loki → Tempo).

### Traces (distribuées)

Chaque requête `/work` génère une trace composée de spans imbriqués
(`business-work` → `db-query` → `render-response`). Tempo génère également des
**span metrics** et un **service graph** qu'il pousse vers Prometheus via
`remote_write`, alimentant la vue « Service Graph » de Grafana.

## Pourquoi un Collector unique ?

Le **OpenTelemetry Collector** est le point de collecte unique : l'application
ne connaît qu'un seul protocole (OTLP) et un seul endpoint. Le Collector se
charge de router chaque signal vers le bon backend. On peut changer de backend
(p. ex. Tempo → un service managé) sans toucher au code applicatif. Détails et
alternatives dans l'[ADR 0002](adr/0002-otel-collector.md).

## Flux DevSecOps (« shift-left »)

La sécurité est intégrée **au plus tôt** dans le cycle de vie : les contrôles
s'exécutent à chaque `push` et chaque *pull request*, avant tout déploiement.

```mermaid
flowchart LR
    DEV["Développeur\ncommit / push"] --> PR["Pull Request"]
    PR --> CI{"GitHub Actions"}

    CI --> S1["gitleaks\nsecrets"]
    CI --> S2["tfsec + Checkov\nIaC"]
    CI --> S3["Trivy\nfilesystem + image"]
    CI --> S4["Semgrep\nSAST"]

    S1 --> SARIF["Rapports SARIF"]
    S2 --> SARIF
    S3 --> SARIF
    S4 --> SARIF

    SARIF --> SEC["Onglet Security\n(Code scanning)"]
    SEC --> GATE{"Revue / blocage\navant merge"}
    GATE --> MAIN["main → build & push image"]
```

Chaque scanner remonte ses résultats au format **SARIF**, agrégés dans l'onglet
*Security* du dépôt. Le détail de chaque outil est documenté dans le
[README, section Sécurité](../README.md#-sécurité-devsecops).

## Ports exposés (en local)

| Service | Port | Usage |
|---------|------|-------|
| sample-app | 8080 | Endpoints applicatifs + `/metrics` |
| Grafana | 3000 | Interface de visualisation |
| Prometheus | 9090 | UI + API de requêtes |
| Alertmanager | 9093 | UI de gestion des alertes |
| Tempo | 3200 | API HTTP (datasource Grafana) |
| Loki | 3100 | API HTTP (push + requêtes) |
| OTel Collector | 4317 / 4318 / 8889 | OTLP gRPC / OTLP HTTP / export Prometheus |
