# ADR 0002 — OpenTelemetry Collector comme point de collecte unique

- **Statut** : Accepté
- **Date** : 2026-06-03
- **Décideurs** : Équipe Platform / SRE
- **Contexte technique** : application instrumentée, backends Prometheus / Loki
  / Tempo.

## Contexte

L'application produit les trois signaux (métriques, logs, traces). Plusieurs
stratégies d'export sont possibles :

1. l'application exporte **directement** vers chaque backend (un SDK/exporter
   par backend) ;
2. l'application exporte vers un **agent/collecteur intermédiaire** qui route
   ensuite vers chaque backend.

L'option (1) couple fortement le code applicatif à la topologie d'observabilité
(endpoints, protocoles, formats). Changer un backend, ajouter de
l'échantillonnage ou enrichir les attributs imposerait de modifier et
redéployer l'application.

## Décision

Nous adoptons l'**OpenTelemetry Collector** (distribution `contrib`) comme
**point de collecte unique**. L'application ne parle qu'**OTLP** vers un seul
endpoint (`otel-collector:4317`). Le Collector applique des *processors* puis
exporte vers chaque backend.

```
app --(OTLP)--> [ receivers -> processors -> exporters ] --> Prometheus / Loki / Tempo
```

### Pipeline retenu

- **Receivers** : `otlp` (gRPC `:4317` + HTTP `:4318`).
- **Processors** (ordre important) :
  - `memory_limiter` **en premier** — applique une contre-pression avant que le
    batching n'accumule de la donnée et ne provoque un OOM ;
  - `resource` — enrichit chaque signal d'attributs communs ;
  - `batch` — regroupe les envois pour l'efficacité réseau.
- **Exporters** :
  - traces → `otlp/tempo` ;
  - métriques → `prometheus` (exposées sur `:8889`, scrutées par Prometheus) ;
  - logs → `otlphttp/loki`.

Configuration : `observability/otel/collector-config.yaml`.

## Conséquences

**Positives**

- **Découplage** : changer de backend (p. ex. Tempo → AWS X-Ray, ou Prometheus
  → Amazon Managed Prometheus) ne touche pas le code de l'application — seule la
  config du Collector change.
- **Traitements centralisés** : échantillonnage, filtrage, enrichissement,
  redaction de données sensibles, agrégation — au même endroit pour tous les
  services.
- **Résilience** : `memory_limiter` + `batch` protègent les backends des pics et
  lissent la charge.
- **Standard ouvert** : OTLP évite le verrouillage propriétaire.

**Négatives / limites**

- Un **composant supplémentaire** à exploiter et à superviser (le Collector
  expose lui-même ses métriques sur `:8888` et un `health_check` sur `:13133`).
- Un **point de passage** unique : en production, on le déploie en plusieurs
  instances (DaemonSet + Gateway) pour la haute disponibilité ; ici une seule
  instance suffit pour la démo locale.

## Alternatives écartées

- **Export direct depuis l'app** : couplage fort, multiplie les exporters dans
  le code, complique les changements de backend.
- **Agents propriétaires par signal** (un agent métriques + un agent logs +
  un agent traces) : trois configurations à maintenir, pas de traitement
  unifié, risque de verrouillage fournisseur.
- **Sidecar par service** uniquement : pertinent à grande échelle (isolation
  par pod) mais surdimensionné pour une stack de démonstration mono-hôte.
