# Data and assumptions

The brief for Project 5 allows "task-duration estimates you define and justify". No external dataset is
used. All inputs live in `data/raw/` and are described below.

## Project being modelled
A 5-person student team building a campus event-management web app (registration, login, online payment,
admin dashboard). Durations are in **working days**; costs are in **INR**.

## Task network (12 tasks)

```
T01 Requirements -> T02 Design -> T03 DB schema -> T04 Backend API -> T06 Auth ----\
                              \                                  \-> T07 Payment ---> T08 Integration -> T09 Testing -> T10 Bug fixing -> T12 Deployment
                               \-> T05 Frontend UI ------------------------------/                  \-> T11 Documentation -------------/
```

| Task | a | m | b | Distribution | Daily cost (INR) | Justification |
|---|---|---|---|---|---|---|
| T01 Requirements gathering | 4 | 6 | 10 | Triangular | 9,000 | 2 analysts; client meetings can slip |
| T02 System design | 5 | 8 | 14 | Triangular | 12,000 | Architecture + UI wireframes |
| T03 Database schema | 3 | 5 | 9 | Triangular | 10,000 | About 11 tables; based on DBMS lab timings |
| T04 Backend API | 10 | 15 | 25 | Lognormal | 15,000 | Largest coding task; past projects overran by up to 70%, so right-skewed |
| T05 Frontend UI | 8 | 12 | 20 | Lognormal | 14,000 | Same reasoning as T04 |
| T06 Authentication | 3 | 4 | 8 | Triangular | 12,000 | Library-based login; given in weeks in raw file |
| T07 Payment gateway | 4 | 6 | 12 | Triangular | 13,000 | Depends on vendor sandbox; long right tail |
| T08 Integration | 4 | 6 | 10 | Triangular | 15,000 | Whole team involved |
| T09 Testing and QA | 5 | 8 | 15 | Triangular | 11,000 | About 120 test cases |
| T10 Bug fixing | 2 | 6 | 10 | Normal (PERT) | 12,000 | Symmetric around historical defect rate |
| T11 Documentation | 2 | 3 | 5.2 | Triangular | 7,000 | Pessimistic value imputed (see data-quality log) |
| T12 Deployment | 1 | 2 | 4 | Triangular | 10,000 | DevOps checklist |

## How the three numbers become a distribution
* **Triangular(a, m, b):** mean \( (a+m+b)/3 \). Used when only min / most likely / max are known.
* **Lognormal:** median = m and 95th percentile = b, so \( \mu = \ln m \), \( \sigma = \ln(b/m)/1.645 \).
  Its 5th percentile lands close to a, which is a consistency check on the estimates.
* **Normal (PERT):** mean \( (a+4m+b)/6 \), sd \( (b-a)/6 \), clipped at 0.

## Risk events (compound Poisson)
| Event | Rate per project | Delay per event | Justification |
|---|---|---|---|
| R01 Scope change request | 1.2 | Lognormal, median 3 d, sigma 0.5 | 0-3 requests seen in past projects |
| R02 Key member unavailable | 0.4 | Lognormal, median 5 d, sigma 0.4 | Illness / exam weeks |
| R03 Third-party API outage | 0.6 | Lognormal, median 2 d, sigma 0.6 | Payment gateway sandbox status history |

Number of events ~ Poisson(rate) because events are rare and roughly independent in time. Each delay is
added to the project end and costs the overhead rate (15,000 INR/day).

## Scenarios
| ID | Name | Changes |
|---|---|---|
| S1 | Baseline | none |
| S2 | Mitigated | T04 duration x0.8, T04 daily cost x1.5 (extra developer); R01 rate x0.4 (scope freeze) |
| S3 | Stress | every duration x1.1, every risk rate x2 |

Deadline = 85 working days, budget = 15 lakh INR, fixed cost = 1.5 lakh INR (licences, hosting, devices).

## Key assumptions (limitations)
1. Task durations are independent of each other.
2. Estimates are expert judgements, not measured data.
3. Risk delays are added at the end of the project rather than to a specific task.
4. Tasks are paid for every day they run, whether or not they are on the critical path.

If you change any number in `data/raw/`, just re-run `python -m src.main`; everything is recalculated.
