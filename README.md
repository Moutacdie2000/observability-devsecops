# 🔭 Observabilité & DevSecOps

*Une stack SRE complète — métriques, logs, traces, SLO et alerting — couplée à un pipeline CI/CD durci par cinq scanners de sécurité, le tout lançable en local en une commande.*

![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-F46800?logo=grafana&logoColor=white)
![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-000000?logo=opentelemetry&logoColor=white)
![Trivy](https://img.shields.io/badge/Trivy-1904DA?logo=aqua&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

> **Contexte** — Ce dépôt de démonstration illustre la **culture SRE** (les 3 piliers de l'observabilité + SLO/budget d'erreur + alerting par burn-rate) et la **sécurité automatisée** (« shift-left ») dans la chaîne CI/CD. Il s'adresse à un poste d'ingénieur DevOps / AWS Solutions Architect et privilégie des choix réalistes et transposables en production (notamment sur les services managés AWS).

---

## 📋 Sommaire

1. [🎯 Contexte & objectif](#-contexte--objectif)
2. [🏗️ Architecture](#️-architecture)
3. [🧱 Stack technique](#-stack-technique)
4. [📁 Structure du dépôt](#-structure-du-dépôt)
5. [✅ Prérequis](#-prérequis)
6. [🚀 Démarrage rapide](#-démarrage-rapide)
7. [🔑 Points clés d'implémentation](#-points-clés-dimplémentation)
8. [📊 Observabilité](#-observabilité)
9. [🔐 Sécurité (DevSecOps)](#-sécurité-devsecops)
10. [💰 Coûts & teardown](#-coûts--teardown)
11. [🧪 Tests & validation](#-tests--validation)
12. [🗺️ Roadmap](#️-roadmap)
13. [🎓 Ce que ce projet démontre](#-ce-que-ce-projet-démontre)
14. [📄 Licence](#-licence)

---

## 🎯 Contexte & objectif

L'observabilité ne se résume pas à « avoir des dashboards ». L'objectif de ce
projet est de démontrer une approche **opérationnelle** de la fiabilité :

- instrumenter une application avec les **3 piliers** (métriques, logs, traces)
  de façon **corrélée** (on suit une même requête d'un signal à l'autre) ;
- définir des **SLI/SLO** et un **budget d'erreur**, puis alerter sur la
  **vitesse de consommation** de ce budget (*burn-rate*) plutôt que sur des
  seuils arbitraires ;
- **industrialiser la sécurité** en l'intégrant au plus tôt dans la CI/CD
  (« shift-left ») : secrets, IaC, dépendances, images, code applicatif.

Le tout est **reproductible en local** via `docker-compose`, sans dépendance
cloud, et conçu pour être transposé vers des services managés (Amazon Managed
Service for Prometheus, Amazon Managed Grafana, AWS X-Ray).

---

## 🏗️ Architecture

L'application n'émet qu'un seul protocole (**OTLP**) vers l'**OpenTelemetry
Collector**, qui route ensuite chaque signal vers son backend dédié. Grafana
unifie la visualisation et permet la corrélation **trace ↔ logs ↔ métriques**.

```mermaid
flowchart LR
    A["sample-app\n(Flask + OpenTelemetry)"] -- "OTLP :4317" --> OC["OTel Collector"]
    A -. "stdout JSON" .-> PT["Promtail"]

    OC -- "métriques" --> PR["Prometheus"]
    OC -- "logs" --> LO["Loki"]
    OC -- "traces" --> TE["Tempo"]
    PT -- "push" --> LO
    TE -- "span metrics" --> PR

    PR --> GR["Grafana"]
    LO --> GR
    TE --> GR

    PR -- "burn-rate / alertes" --> AM["Alertmanager"]
    AM -- "webhook / Slack" --> ON["On-call"]
```

### Les 3 piliers

| Pilier | Répond à… | Outil |
|--------|-----------|-------|
| **Métriques** | *Que se passe-t-il ?* | Prometheus (RED) |
| **Logs** | *Pourquoi ?* | Loki + Promtail (JSON structuré) |
| **Traces** | *Où le temps part-il ?* | Tempo (spans imbriqués) |

### DevSecOps

À chaque `push`/PR, GitHub Actions exécute **gitleaks** (secrets),
**tfsec + Checkov** (IaC), **Trivy** (filesystem + image) et **Semgrep** (SAST).
Tous les résultats remontent en **SARIF** dans l'onglet *Security* du dépôt.

> Diagramme détaillé et explications dans [`docs/architecture.md`](docs/architecture.md).

---

## 🧱 Stack technique

| Composant | Rôle | Pourquoi |
|-----------|------|----------|
| **Application Flask** | App exemple instrumentée (`/`, `/health`, `/work`, `/error`) | Génère des signaux réalistes (latence, erreurs) pour alimenter la stack |
| **OpenTelemetry Collector** | Point de collecte unique (OTLP → backends) | Découple l'app des backends ; traitements centralisés ([ADR 0002](docs/adr/0002-otel-collector.md)) |
| **Prometheus** | Métriques + évaluation des règles | Standard de fait, requêtes PromQL, recording rules pour les SLO |
| **Loki** | Agrégation de logs | Indexation par labels, économique, intégration native Grafana |
| **Promtail** | Collecte des logs des conteneurs | Découverte Docker + parsing JSON + corrélation `trace_id` |
| **Tempo** | Stockage de traces | Léger, stockage objet, génère span metrics + service graph |
| **Grafana** | Visualisation & corrélation | Datasources provisionnées, navigation trace ↔ logs ↔ métriques |
| **Alertmanager** | Routage des alertes | Déduplication, inhibition, routage par sévérité (Slack/webhook) |
| **GitHub Actions** | CI/CD + DevSecOps | Exécute build/tests et les 5 scanners, publie le SARIF |
| **gitleaks / tfsec / Checkov / Trivy / Semgrep** | Scanners de sécurité | Couvrent secrets, IaC, dépendances, images et code |

---

## 📁 Structure du dépôt

```text
05-observability-devsecops/
├── README.md
├── Makefile                         # up / down / logs / generate-load / security-scan
├── LICENSE                          # MIT
├── .gitignore
├── docs/
│   ├── architecture.md              # Diagrammes Mermaid + 3 piliers + DevSecOps
│   └── adr/
│       ├── 0001-strategie-slo.md    # ADR : SLI/SLO + budget d'erreur
│       └── 0002-otel-collector.md   # ADR : Collector comme point unique
├── app/                             # Application exemple instrumentée
│   ├── app.py                       # Flask + OTel (traces/métriques) + logs JSON
│   ├── requirements.txt
│   └── Dockerfile                   # Multi-stage, non-root, healthcheck
├── observability/
│   ├── docker-compose.yml           # Stack complète + réseau + volumes
│   ├── otel/collector-config.yaml   # receivers / processors / exporters
│   ├── prometheus/
│   │   ├── prometheus.yml
│   │   └── rules/
│   │       ├── alerts.yml           # Taux d'erreur, latence p99, cible down, burn-rate
│   │       └── slo.yml              # Recording rules SLI/SLO + burn-rate
│   ├── loki/loki-config.yaml
│   ├── promtail/promtail-config.yaml
│   ├── tempo/tempo-config.yaml
│   ├── alertmanager/alertmanager.yml
│   └── grafana/
│       ├── provisioning/
│       │   ├── datasources/datasources.yaml   # Prometheus, Loki, Tempo + corrélation
│       │   └── dashboards/dashboards.yaml
│       └── dashboards/
│           ├── app-overview.json    # RED + logs
│           └── slo-dashboard.json   # SLO + budget + burn-rate
├── slo/
│   └── slo-definitions.yaml         # SLO lisibles (OpenSLO)
└── .github/workflows/
    ├── ci.yml                       # build + test + push image
    └── devsecops.yml                # gitleaks + tfsec + checkov + trivy + semgrep → SARIF
```

---

## ✅ Prérequis

- **Docker** ≥ 24 et **Docker Compose v2** (`docker compose`)
- **make** (GNU Make)
- **curl** (utilisé par `make generate-load`)
- ~2 Go de RAM disponibles pour les conteneurs

> Aucune dépendance cloud n'est requise : tout tourne en local.

---

## 🚀 Démarrage rapide

```bash
# Depuis la racine du projet (05-observability-devsecops/)
make up
```

`make up` construit l'image de l'application et démarre toute la stack en
arrière-plan, puis affiche les URLs d'accès.

| Service | URL | Identifiants |
|---------|-----|--------------|
| **Grafana** | <http://localhost:3000> | `admin` / `admin` |
| Prometheus | <http://localhost:9090> | — |
| Alertmanager | <http://localhost:9093> | — |
| Application | <http://localhost:8080> | — |

**Générer de la charge** (pour remplir les dashboards et déclencher des
alertes) :

```bash
make generate-load                 # 500 requêtes /work + ~50 requêtes /error
make generate-load LOAD_REQUESTS=2000
```

Ouvrez ensuite Grafana → dossier **Observabilité** → dashboards
*Application — Vue d'ensemble* et *SLO & Budget d'erreur*.

Autres cibles utiles :

```bash
make ps        # état des conteneurs
make logs      # suit les logs de la stack
make down      # arrête tout et supprime les volumes
```

---

## 🔑 Points clés d'implémentation

### Les 3 piliers, corrélés

L'application émet ses **métriques** (RED), ses **logs** JSON et ses **traces**.
Les logs contiennent le `trace_id`/`span_id` de la requête : depuis une trace
dans Grafana on saute aux logs correspondants (et inversement via un champ
dérivé Loki → Tempo). Les exemplars Prometheus relient un point de métrique à sa
trace.

### OTel Collector — point de collecte unique

L'app ne parle qu'**OTLP** vers un seul endpoint. Le Collector applique
`memory_limiter` (contre-pression, en premier), `resource` (enrichissement) puis
`batch`, et exporte vers Tempo, Prometheus et Loki. Changer de backend ne touche
pas le code — voir [ADR 0002](docs/adr/0002-otel-collector.md).

### SLO & burn-rate

- **SLO** : disponibilité **99,9 %**, latence **95 %** des requêtes < 250 ms,
  sur 30 jours.
- **Budget d'erreur** : `0,1 %` ≈ **43,2 min/mois** d'indisponibilité tolérées.
- **Recording rules** (`rules/slo.yml`) calculent SLI, burn-rate par fenêtre et
  budget restant — voir [ADR 0001](docs/adr/0001-strategie-slo.md).

### Alerting

Alertes **symptôme** (RED) : `HighErrorRate`, `HighLatencyP99`, `TargetDown`,
plus des alertes **burn-rate multi-fenêtres** (`ErrorBudgetFastBurn` 14,4x →
critique ; `ErrorBudgetSlowBurn` 6x → warning). Alertmanager déduplique, inhibe
les warnings quand un critique est actif, et route par sévérité.

---

## 📊 Observabilité

Deux dashboards sont provisionnés automatiquement (dossier **Observabilité**) :

### `Application — Vue d'ensemble` (RED + logs)

- **Rate** : débit par endpoint.
- **Errors** : taux d'erreur 5xx (stat coloré par seuil) + disponibilité 5 min.
- **Duration** : latence p50 / p95 / p99.
- **Statuts** : répartition des réponses par code HTTP.
- **Logs** : flux de logs `sample-app` (avec lien `trace_id` → Tempo) et volume
  par niveau de gravité.

### `SLO & Budget d'erreur`

- SLI disponibilité 30 j (jauge) vs objectif 99,9 %.
- Budget d'erreur **restant** (jauge).
- **Burn-rate** 5 min / 1 h / 6 h avec seuils 6x et 14,4x matérialisés.
- SLI latence (% < 250 ms) + p50/p99.

### RED vs USE

Ce projet applique **RED** (*Rate, Errors, Duration*), adaptée aux services
**orientés requêtes** (vue côté utilisateur). La méthode **USE**
(*Utilization, Saturation, Errors*) vise plutôt les **ressources** (CPU,
mémoire, disque) : elle est complémentaire et servirait au diagnostic *cause* —
volontairement laissée hors paging ici (voir [ADR 0001](docs/adr/0001-strategie-slo.md)).

---

## 🔐 Sécurité (DevSecOps)

Le pipeline [`devsecops.yml`](.github/workflows/devsecops.yml) applique le
principe du **« shift-left »** : on déplace les contrôles de sécurité au plus
tôt (à chaque `push`/PR), là où corriger coûte le moins cher, plutôt qu'en fin
de chaîne. Chaque outil publie un rapport **SARIF** agrégé dans l'onglet
*Security* (Code scanning) de GitHub.

| Scanner | Cible | Ce qu'il détecte |
|---------|-------|------------------|
| **gitleaks** | Historique Git & fichiers | Secrets commités : clés API, tokens, mots de passe, clés privées |
| **tfsec** | IaC (Terraform) | Mauvaises configurations de sécurité (chiffrement, exposition réseau, IAM permissif) |
| **Checkov** | IaC, Dockerfile, workflows | Centaines de *policies* (bonnes pratiques cloud, durcissement conteneur) |
| **Trivy (filesystem)** | Dépendances du dépôt | CVE des paquets (ex. `requirements.txt`) |
| **Trivy (image)** | Image Docker construite | CVE des couches OS et des libs embarquées dans l'image |
| **Semgrep** | Code applicatif (SAST) | Failles dans le code : injections, mauvaises pratiques, patterns dangereux |

**Pourquoi « shift-left » ?** Détecter un secret ou une CVE *avant* le merge
évite qu'ils n'atteignent un registre ou un environnement de production. Le coût
de remédiation augmente fortement à chaque étape franchie ; les contrôles
automatisés en PR rendent la sécurité **continue** et **non négociable**, sans
dépendre d'une revue manuelle.

> Astuce : `make security-scan` rejoue **localement** les mêmes scanners (via
> leurs images Docker officielles) pour un retour immédiat avant de pousser.

---

## 💰 Coûts & teardown

**En local : 0 €.** Toute la stack tourne dans Docker sur votre machine, sans
ressource cloud facturée.

```bash
make down      # arrête la stack ET supprime les volumes (état remis à zéro)
```

**Si déployé sur AWS** (transposition production), l'ordre de grandeur des coûts
provient des services managés équivalents :

- **Amazon Managed Service for Prometheus** — facturé à l'ingestion d'échantillons,
  au stockage et aux requêtes.
- **Amazon Managed Grafana** — facturé par utilisateur actif et par mois.
- **AWS X-Ray / OpenTelemetry (ADOT)** — facturé aux traces enregistrées/scannées.

> Bonnes pratiques de maîtrise des coûts : échantillonnage des traces côté
> Collector, rétention adaptée, agrégation via recording rules, et budgets
> AWS Budgets + alertes. Aucun de ces coûts ne s'applique au mode local de ce
> dépôt.

---

## 🧪 Tests & validation

### Déclencher une alerte

```bash
make up
make generate-load LOAD_REQUESTS=3000
```

Comme `/work` injecte ~10 % de requêtes lentes (> 400 ms) et que la charge
appelle `/error` (HTTP 500), vous observerez :

1. la montée du **taux d'erreur** et de la **latence p99** dans le dashboard
   *Application* ;
2. le **burn-rate** franchir les seuils dans le dashboard *SLO* ;
3. l'apparition d'alertes dans **Prometheus → Alerts** (<http://localhost:9090/alerts>)
   puis leur routage dans **Alertmanager** (<http://localhost:9093>).

> Les alertes `HighErrorRate` / `HighLatencyP99` ont un `for:` de 5 minutes :
> maintenez la charge le temps que la condition se confirme.

### Voir une trace de bout en bout

1. Grafana → **Explore** → datasource **Tempo** → *Search* (service `sample-app`).
2. Ouvrez une trace `/work` : vous verrez les spans imbriqués
   `business-work → db-query → render-response` avec leurs durées.
3. Depuis un span, cliquez **« Logs for this span »** : Grafana bascule sur Loki
   et affiche les logs corrélés par `trace_id`.
4. Inversement, dans le panneau de logs du dashboard *Application*, cliquez sur
   le champ **`trace_id`** d'une ligne pour ouvrir la trace correspondante.

---

## 🗺️ Roadmap

- [ ] Ajouter un second service pour illustrer le **tracing distribué** inter-services.
- [ ] **Échantillonnage** des traces (tail-based sampling) côté Collector.
- [ ] **Recording/alerting rules Loki** (alertes basées sur les logs).
- [ ] Provisionner les **politiques d'alerte Grafana** unifiées (en plus d'Alertmanager).
- [ ] Module **Terraform** déployant la stack sur **AMP + Amazon Managed Grafana**.
- [ ] **Synthetic monitoring** (sondes de disponibilité externes) pour un SLI black-box.
- [ ] **Signature d'image** (cosign) et génération de **SBOM** dans la CI.

---

## 🎓 Ce que ce projet démontre

**Compétences SRE**

- Maîtrise des **3 piliers** et de leur **corrélation** (métriques/logs/traces).
- Définition de **SLI/SLO**, **budget d'erreur** et **alerting par burn-rate**
  (SRE Workbook) — alertes actionnables, peu bruyantes.
- Méthodes **RED / USE** et conception de dashboards orientés décision.

**Compétences DevSecOps**

- **Sécurité « shift-left »** intégrée à la CI/CD : secrets, IaC, dépendances,
  images, SAST.
- Centralisation des résultats en **SARIF** (Code scanning) et reproductibilité
  locale des scans.

**Compétences AWS / Cloud**

- Architecture **découplée** via OpenTelemetry, transposable vers **Amazon
  Managed Prometheus**, **Amazon Managed Grafana** et **AWS X-Ray (ADOT)**.
- Conscience des **coûts** managés et des leviers d'optimisation.
- Documentation par **ADR** et **diagrammes** — communication d'architecture.

---

## 📄 Licence

Distribué sous licence **MIT**. Voir le fichier [`LICENSE`](LICENSE).
