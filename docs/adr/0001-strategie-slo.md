# ADR 0001 — Stratégie SLI/SLO et budget d'erreur

- **Statut** : Accepté
- **Date** : 2026-06-03
- **Décideurs** : Équipe Platform / SRE
- **Contexte technique** : application `sample-app` instrumentée, métriques RED
  dans Prometheus.

## Contexte

Pour piloter la fiabilité de manière objective (et non au ressenti), il faut
définir des **indicateurs** (SLI), des **objectifs** (SLO) et un **budget
d'erreur** dérivé. Sans ces éléments, l'alerting devient soit trop bruyant
(chaque pic d'erreur réveille l'astreinte), soit trop laxiste (les
dégradations lentes passent inaperçues). On souhaite des alertes basées sur les
**symptômes** perçus par l'utilisateur, et non sur des causes (CPU, mémoire).

## Décision

### 1. SLI retenus

Deux SLI fondés sur la méthode RED, mesurés côté serveur :

| SLI | Définition | Source |
|-----|------------|--------|
| **Disponibilité** | requêtes non-5xx / requêtes totales | `app_http_requests_total` |
| **Latence** | requêtes servies < 250 ms / requêtes totales | `app_http_request_duration_seconds_bucket` |

### 2. SLO et fenêtre

| SLO | Objectif | Fenêtre |
|-----|----------|---------|
| Disponibilité | **99,9 %** | 30 jours glissants |
| Latence | **95 %** des requêtes < 250 ms | 30 jours glissants |

### 3. Budget d'erreur

Pour la disponibilité, le budget d'erreur est `1 - 0,999 = 0,1 %`. Sur 30 jours,
cela représente environ **43,2 minutes** d'indisponibilité tolérées par mois.

Le budget d'erreur est un **contrat** entre fiabilité et vélocité :

- budget **disponible** → on peut livrer de nouvelles fonctionnalités ;
- budget **épuisé** → gel des changements risqués, priorité à la stabilité.

### 4. Alerting par burn-rate multi-fenêtres

Plutôt que d'alerter sur un seuil d'erreur fixe, on alerte sur la **vitesse de
consommation** du budget d'erreur (*burn-rate*), selon le SRE Workbook de
Google. Un burn-rate de `1x` consomme exactement le budget sur la fenêtre du
SLO ; au-delà, le budget s'épuise plus vite.

| Politique | Fenêtre courte | Fenêtre longue | Seuil | Sévérité | Conséquence |
|-----------|----------------|----------------|-------|----------|-------------|
| Fast-burn | 5 min | 1 h | **14,4x** | critique | Page immédiat (budget épuisé en ~2 j) |
| Slow-burn | 30 min | 6 h | **6x** | warning | Ticket / investigation |

La **double fenêtre** (courte ET longue) évite les faux positifs : un pic
transitoire qui retombe ne déclenche pas, car la fenêtre longue ne franchit pas
le seuil.

## Implémentation

- **Recording rules** : `observability/prometheus/rules/slo.yml` calcule les SLI,
  les burn-rates par fenêtre et le budget restant.
- **Alertes** : `observability/prometheus/rules/alerts.yml` (`ErrorBudgetFastBurn`,
  `ErrorBudgetSlowBurn`).
- **Définitions lisibles** : `slo/slo-definitions.yaml` (format OpenSLO).
- **Dashboard** : `observability/grafana/dashboards/slo-dashboard.json`.

## Conséquences

**Positives**

- Alerting actionnable et peu bruyant (basé sur l'impact utilisateur).
- Arbitrage objectif vélocité / fiabilité via le budget d'erreur.
- Recording rules → requêtes de dashboard rapides et cohérentes.

**Négatives / limites**

- En environnement de démo, le faible volume de trafic rend les ratios
  sensibles ; d'où l'usage de `clamp_min(..., 1e-9)` pour éviter les divisions
  par zéro.
- Le calcul sur 30 jours suppose une rétention Prometheus suffisante (configurée
  à 15 jours ici pour la démo ; à augmenter en production ou à déléguer à un
  stockage longue durée).

## Alternatives écartées

- **Seuil d'erreur fixe** (`erreurs > 5 % pendant 5 min`) : simple mais bruyant
  et déconnecté de l'objectif mensuel.
- **Alerting sur causes** (CPU, mémoire) : ne reflète pas l'expérience
  utilisateur ; conservé uniquement comme signal de diagnostic, pas de paging.
