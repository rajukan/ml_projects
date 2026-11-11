# SREMap and FlowLens — Agentic Observability Platform
## Senior AI/ML Engineer / Architect Interview Preparation

# 1. Executive Summary

I worked on an agentic observability platform designed to streamline the Production Transition (PTX) process for applications moving into production.

Traditionally, Site Reliability Engineering (SRE) teams manually review application repositories to determine whether services meet enterprise non-functional requirements (NFRs) and are adequately instrumented for production operations.

This includes examining logging standards, error handling, circuit breakers, API endpoints, downstream dependencies, monitoring configurations, service-level indicators (SLIs), service-level objectives (SLOs), and dashboard requirements.

Depending on application complexity, this process could take three to five days or, in some cases, several weeks.

The platform addresses this operational bottleneck through two complementary capabilities:

- **SREMap:** Analyzes individual service repositories to identify endpoints, dependencies, observability configurations, NFR compliance, SLIs, SLOs, and instrumentation recommendations.
- **FlowLens:** Extends the analysis across repositories to discover end-to-end service journeys, identify critical-path services, and calculate journey-level SLO recommendations.

The architecture uses a code-orchestrated specialist multi-agent workflow. Specialized LLM agents perform bounded contextual analysis, while deterministic Python components handle scanning, calculations, aggregation, query construction, and artifact generation.

The goal is to reduce repetitive SRE analysis, improve consistency, and accelerate production onboarding while retaining human oversight.

---

# 2. Business Problem and Opportunity

## Existing PTX process

When an application development team prepares to move an application into production, the SRE team performs a Production Transition review.

The SRE team needs to establish whether the application is operationally ready and whether the required reliability and observability controls are present.

The review includes:

1. **Logging and error handling:** Verify logging standards, error handling, exception management, and resilience patterns such as circuit breakers.
2. **Observability:** Identify whether metrics, distributed tracing, and monitoring configurations are available.
3. **Service dependencies:** Identify API endpoints, outbound HTTP calls, and downstream dependencies.
4. **NFR compliance:** Assess application code against enterprise non-functional requirements.
5. **SLI/SLO readiness:** Determine measurable service-health indicators and appropriate service-level objectives.
6. **Dashboard readiness:** Establish the critical endpoints and metrics required for operational monitoring.

Much of this process was manual and required SRE engineers to navigate multiple repositories, configuration files, and documentation sources.

## Business challenges

| Challenge | Business consequence |
|---|---|
| Manual repository reviews | High SRE engineering effort |
| Inconsistent NFR assessments | Variability in production-readiness reviews |
| Manual endpoint and dependency discovery | Slower understanding of service architecture |
| Manual SLI/SLO identification | Delayed reliability planning |
| Manual dashboard configuration | Increased monitoring setup effort |
| Limited standardization | Difficulties scaling the PTX process across teams |

## Why introduce agentic AI?

Traditional scripts work well when the requirements and input structures are predictable. However, application repositories contain different frameworks, programming languages, configurations, and implementation patterns.

Identifying whether an application actually implements a particular NFR often requires interpreting code and understanding its context.

The opportunity was to use LLMs for contextual repository analysis while retaining deterministic automation for repeatable checks and calculations.

The objective was not to replace SRE engineers. It was to move them away from repetitive discovery and toward reviewing evidence, validating recommendations, and making operational decisions.

---

# 3. Solution Overview

## SREMap

SREMap focuses on individual service-level analysis.

Its major capabilities are:

### A. NFR assessment

- Performs a deterministic pre-scan of the source repository.
- Uses an NFR LLM agent to examine code-detectable enterprise requirements.
- Produces structured compliance findings and supporting evidence.
- Optionally invokes a separate validation agent for selected findings marked compliant.
- Provides findings that SREs can review and developers can use with NFR skills to address gaps.

Examples include logging patterns, error handling, and resilience-related requirements.

### B. Service observability and SLI/SLO recommendations

- Identifies application endpoints.
- Examines existing logging, monitoring, and metrics configurations.
- Identifies outbound HTTP dependencies.
- Uses service context and existing analysis findings to propose SLIs.
- Derives SLO recommendations from SLI output.
- Identifies instrumentation requirements.

The SLI agent proposes measurement boundaries; deterministic Python code constructs many of the associated queries. The SLO and instrumentation stages build on the preceding context.

### C. Dashboard generation

The dashboard-generation functionality uses a deterministic Python implementation.

It constructs Dynatrace dashboard JSON from predefined dictionary templates containing dashboard metadata, metric queries, aggregations, visual configurations, and tiles.

The output can be returned through an HTTP endpoint or exported to a file.

**Important implementation distinction:** This is not an LLM dashboard-generation agent. The current implementation does not guarantee that the generated dashboard is accepted by Dynatrace or that every metric has the semantics implied by its display name.

## FlowLens

FlowLens extends the analysis from individual services to end-to-end customer journeys.

Its capabilities include:

- Discovering service journeys across multiple repositories.
- Grouping related journeys.
- Identifying services on the critical path.
- Calculating journey-level service targets and error/latency budgets.
- Recommending instrumentation coverage.
- Generating journey diagrams and Gherkin scenarios.

It combines LLM-based journey discovery and residual grouping with deterministic graph operations, calculations, and templates.

---

# 4. Architecture and Design Decisions

## Architectural pattern

The platform follows a **code-orchestrated specialist multi-agent architecture**.

It is not an autonomous supervisor that dynamically creates and delegates work to recursively spawned agents.

Python controls:

- Agent selection and invocation.
- Execution dependencies.
- Conditional execution.
- Parallel execution of independent tasks.
- Structured context transfer.
- Output aggregation.
- Timeout and partial-failure handling.

Each agent has a bounded task and a defined output contract.

## High-level architecture

### SREMap

1. Repository acquisition
2. Discovery
3. Core endpoint and observability analysis
4. NFR analysis and conditional validation
5. SRE analysis
6. Deterministic result assembly
7. Analysis report and supporting artifacts

### FlowLens

1. Repository and service graph acquisition
2. Journey path construction
3. Deterministic journey grouping
4. LLM grouping of residual paths
5. Critical-path classification
6. Journey SLO calculation
7. Instrumentation recommendations
8. Journey diagrams and Gherkin generation

## SREMap execution graph

### Phase 1 — Discovery

The Discovery agent examines the repository and identifies the project type, technology stack, and relevant context.

Its classification determines which downstream analysis branches are applicable.

### Phase 2 — Core analysis

Two agents run concurrently:

- Endpoint Agent: Identifies controllers, routes, APIs, and other endpoint definitions.
- Observability Agent: Identifies monitoring configurations, logging, metrics, and related integrations.

Deterministic dependency extraction subsequently enriches the dependency findings.

### Phase 3 — NFR analysis

- Python performs an initial deterministic NFR pre-scan.
- The NFR agent examines the relevant source code and produces structured findings.
- An optional CCB scan runs as deterministic processing.
- The NFR Validation agent runs afterward only when eligible findings exist.

The validation agent examines selected findings marked compliant to determine whether the apparent implementation is actually wired into live code paths.

### Phase 4 — SRE analysis

Three streams execute concurrently:

1. Trace Agent
2. SLI → SLO → Instrumentation
3. Component Metrics Agent

The first stream follows outbound HTTP calls using endpoint context.

The second stream derives service measurement boundaries, recommends SLOs, and identifies instrumentation requirements.

The third stream augments the component metric catalog.

The outputs are merged through deterministic processing.

## Invocation count

For the specific full microservice execution path analyzed in the source code:

| Agent | Invocations |
|---|---:|
| Discovery | 1 |
| Endpoint | 1 |
| Observability | 1 |
| NFR | 1 |
| NFR Validation | 1, conditional |
| Trace | 1 |
| SLI | 1 |
| SLO | 1 |
| Instrumentation | 1 |
| Component Metrics | 1 |
| Total | 10 with validation; 9 without |

These are invocation counts, not the number of simultaneously executing agents.

The four phases execute sequentially. Endpoint and Observability run concurrently in Phase 2. Phase 4 has three concurrent streams, one of which contains three sequential agent invocations.

The count changes based on project type, selected sections, empty results, and conditional execution.

---

# 5. Why a Hybrid Agentic Architecture?

One of the most important architectural decisions is determining which operations need an LLM and which should remain deterministic.

| Operation | Implementation approach | Reason |
|---|---|---|
| Project classification | LLM with deterministic overrides | Requires contextual understanding |
| Endpoint discovery | LLM with repository-reading tools | Source patterns vary by framework |
| Observability discovery | LLM with repository-reading tools | Requires interpreting configuration and code |
| NFR pre-scan | Deterministic Python | Known patterns can be detected efficiently |
| NFR assessment | LLM | Requires contextual code interpretation |
| NFR validation | Conditional LLM | Requires checking whether detected patterns are actually wired into execution |
| Dependency enrichment | Deterministic Python | Predictable extraction and merging |
| SLI recommendation | LLM | Requires understanding user-visible measurement boundaries |
| SLO calculation | Agent recommendations plus deterministic processing | Business calculations should be repeatable |
| Dashboard JSON | Python templates | Fixed dashboard structures and metric definitions |

### Why not use one large LLM agent?

A single agent would have to handle repository discovery, endpoint analysis, NFR assessment, SLO recommendations, and monitoring requirements in one broad task.

That creates several challenges:

- Large and potentially noisy context.
- Less clearly defined responsibilities.
- More difficult output validation.
- Harder error isolation.
- Less control over independent execution.

Specialized agents allow us to establish explicit task boundaries and output contracts.

### Why not use Python scripts for everything?

Python is appropriate for deterministic checks, but source repositories are heterogeneous.

For example, identifying whether error handling is correctly implemented may require understanding the relationship between exception handlers, middleware, service methods, and actual execution paths.

An LLM can interpret those contextual relationships, while deterministic code performs predictable checks and post-processing.

The resulting architecture combines contextual reasoning with deterministic control.

---

# 6. Code-Level Interview Preparation

The following are illustrative excerpts showing the architectural patterns. They are not claimed to be verbatim copies of the implementation.

## A. Phase-based orchestration

The actual phase dependencies are established in `AgenticAnalyzer.analyze_async`.

A simplified representation:

```python
async def analyze_async(repository):

    # Phase 1: Discovery
    discovery = await discovery_phase.execute(repository)

    # Phase 2: Independent core analysis
    endpoints, observability = await asyncio.gather(
        endpoint_phase.execute(repository, discovery),
        observability_phase.execute(repository, discovery)
    )

    # Phase 3: NFR analysis
    nfr = await nfr_phase.execute(
        repository,
        discovery
    )

    # Phase 4: SRE analysis
    sre = await sre_phase.execute(
        repository,
        discovery,
        endpoints,
        observability,
        nfr
    )

    return assemble_results(
        discovery,
        endpoints,
        observability,
        nfr,
        sre
    )
```

**Interview explanation:**

The orchestrator enforces phase boundaries. It parallelizes independent work within a phase but waits for required upstream context before starting dependent agents.

## B. Parallel execution within Phase 2

The actual implementation uses `asyncio.gather` in `Phase2Endpoints.execute`.

```python
endpoints, observability = await asyncio.gather(
    endpoint_agent.run_async(endpoint_task),
    observability_agent.run_async(observability_task)
)
```

**Interview explanation:**

Endpoint discovery and observability discovery are independent after Discovery completes, so they can run concurrently and reduce total analysis time.

## C. Sequential SLI/SLO/Instrumentation workflow

```python
async def run_sre_flow(context):

    sli = await sli_agent.run_async(
        build_sli_task(context)
    )

    slo = await slo_agent.run_async(
        build_slo_task(context, sli)
    )

    instrumentation = await instrumentation_agent.run_async(
        build_instrumentation_task(context, sli, slo)
    )

    return {
        "sli": sli,
        "slo": slo,
        "instrumentation": instrumentation
    }
```

**Interview explanation:**

SLO recommendations depend on the measurement boundaries established by SLI analysis. Instrumentation recommendations then build on the SLI/SLO context. Running these tasks concurrently would break the dependency chain.

## D. Structured agent output

The actual implementation uses Pydantic output models and validates agent responses.

Illustrative example:

```python
from pydantic import BaseModel
from typing import List

class NFRFinding(BaseModel):
    requirement: str
    status: str
    evidence: List[str]
    explanation: str

class NFRComplianceOutput(BaseModel):
    findings: List[NFRFinding]
    summary: str
```

**Interview explanation:**

Structured output contracts make agent results predictable for downstream processing. However, schema validation only establishes structural validity, not whether the model's interpretation of the source code is correct.

## E. Deterministic dashboard generation

The actual dashboard generator uses Python dictionary templates.

Simplified representation:

```python
def generate_dashboard(service_name, num_tiles=8):

    dashboard = {
        "dashboardMetadata": {
            "name": f"{service_name} Dashboard"
        },
        "tiles": []
    }

    tile_builders = [
        build_availability_tile,
        build_response_time_tile,
        build_error_rate_tile,
        build_throughput_tile,
    ]

    for builder in tile_builders[:num_tiles]:
        dashboard["tiles"].append(builder())

    return dashboard
```

The HTTP route serializes the resulting dictionary using Flask `jsonify`. File export uses `json.dump`.

**Interview explanation:**

Dashboard generation is a deterministic templating operation, not an LLM agent. JSON serialization ensures syntactic correctness, but does not establish that Dynatrace will accept the dashboard or that the metric queries are semantically correct.

A particularly important example in the current implementation is the tile labeled Response Time (P95), which uses an AVG aggregation. The label alone does not establish that a P95 percentile is calculated.

---

# 7. FlowLens: Code-Level Design and Interview Examples

## A. Journey discovery and residual grouping

FlowLens first constructs candidate journey paths.

It applies deterministic grouping layers to identify related journeys. Only paths that remain ungrouped are sent to the residual LLM grouping agent.

Illustrative representation:

```python
auto_groups = deterministic_grouping(paths)

singletons = [
    path for path in paths
    if path not in grouped_paths
]

if singletons:
    residual_groups = await cuj_grouper_agent.run_async(
        build_grouping_task(singletons, auto_groups)
    )
```

**Why this design?**

Deterministic grouping handles obvious relationships. The LLM is reserved for ambiguous cases that require contextual reasoning. This can reduce unnecessary model calls.

## B. Journey SLO calculation

The workflow invokes a critical-path classification agent and then uses a deterministic calculator.

Illustrative representation:

```python
critical_path = await classify_critical_path(journey)

journey_slo = JourneySLOCalculator.calculate(
    journey=journey,
    critical_path=critical_path
)

instrumentation = await analyze_instrumentation(
    journey,
    journey_slo
)
```

**Interview explanation:**

The LLM helps identify which services contribute to the critical path. The actual target and budget calculations are handled by deterministic code so that the results are repeatable and auditable.

---

# 8. Quality, Evaluation, and Reliability

A senior architect should be able to explain how the platform's outputs are evaluated, not just how agents are invoked.

## Implemented reliability mechanisms identified in the source

- Pydantic structured output validation.
- Repository-grounded analysis using code-reading tools.
- Deterministic pre-scans and post-processing.
- Conditional NFR semantic validation.
- Isolated agent sessions.
- Model retry handling.
- Token and execution telemetry.
- Configurable analysis timeout.
- Partial-result handling for selected agent failures.
- OpenTelemetry root tracing where configured.

These reduce operational and output-format risks, but do not prove semantic accuracy.

## Recommended evaluation framework

| Component | Suggested evaluation |
|---|---|
| Discovery | Project-type classification accuracy |
| Endpoint Agent | Endpoint precision and recall |
| Observability Agent | Finding accuracy against expert-reviewed repositories |
| NFR Agent | Precision, recall, false-compliance rate |
| NFR Validation | Accuracy in detecting incorrectly classified compliant findings |
| Trace Agent | Correctness of outbound HTTP dependency identification |
| SLI Agent | Expert agreement on measurement boundaries |
| SLO Agent | Validity against service expectations and historical telemetry |
| Instrumentation | Coverage of required measurements |
| Dashboard generator | Schema validity, metric correctness, successful Dynatrace import |
| FlowLens | Journey discovery accuracy and grouping quality |
| Journey SLO | Correctness of critical-path and budget calculations |

### Important evaluation metrics

For classification-oriented NFR checks:

- Precision = TP / (TP + FP)
- Recall = TP / (TP + FN)
- False-compliance rate = requirements incorrectly classified as compliant / all requirements classified as compliant.

The false-compliance rate is particularly important because an incorrect compliant finding could allow an operational gap to go unnoticed.

For journey discovery, measure the quality of discovered paths and grouping against expert-reviewed reference journeys.

For dashboards, test the actual generated configuration against the target Dynatrace API and verify the metric semantics, not merely JSON syntax.

---

# 9. Infrastructure and External Integration Boundaries

The architecture has several distinct execution and integration boundaries.

| Area | Technology / implementation |
|---|---|
| Model inference | Sonnet through AWS Bedrock for most agents |
| NFR model | GPT through the configured gateway |
| Agent execution | Smart SDK LMAgent and LocalRunner |
| Repository acquisition | GitPython, uploaded repositories, S3 staging, optional Sourcegraph |
| Orchestration | Python asyncio |
| Job queue | SQS in worker deployments |
| Job metadata and heartbeat | DynamoDB |
| Result storage | Profile-dependent local storage or S3 |
| Dashboard output | Python dictionaries, Flask JSON serialization, JSON file export |
| Observability | OpenTelemetry where configured |
| Dynatrace integration | Authenticated REST client for supported external operations |

### MCP distinction

The reviewed application code does not implement runtime MCP server/client integration.

The code-reading tools are Smart SDK tools, not MCP tools.

If asked why MCP was used, do not claim it was used in this implementation. Explain that MCP could be a future integration option if standardized tool discovery and interoperability across independent agent systems were required.

---

# 10. Business KPIs and Value Measurement

The strongest business story will connect technical automation to measurable operational outcomes.

The historical PTX baseline you described is three to five days, sometimes several weeks. That provides a starting point, but we need before-and-after data before claiming a measured improvement.

## Primary business KPIs

| KPI | Definition | Business value |
|---|---|---|
| PTX turnaround time | Time from SRE review initiation to completed review | Faster production onboarding |
| SRE effort per application | Active SRE hours spent on assessment | Reduced operational toil |
| NFR assessment coverage | Requirements assessed / requirements in scope | More consistent reviews |
| NFR false-compliance rate | Incorrectly compliant findings / compliant findings | Lower risk of missing operational gaps |
| First-pass readiness rate | Applications passing review without major remediation | Improved development readiness |
| Dashboard setup time | Time to create and configure monitoring dashboards | Faster monitoring enablement |
| Endpoint discovery coverage | Correctly identified endpoints / reference endpoints | Improved monitoring completeness |
| SLI/SLO review time | Time spent establishing and validating service objectives | Faster reliability planning |
| Rework rate | Reviews requiring repeated assessment due to missed or incorrect findings | Reduced wasted engineering effort |
| Agent analysis cost | Model and infrastructure cost per analysis | Cost-efficient automation |

## Proposed KPI targets

These are example targets for a pilot, not measured results from the current implementation.

| KPI | Illustrative target |
|---|---:|
| PTX turnaround time | 30% reduction |
| SRE manual assessment hours | 40% reduction |
| NFR assessment coverage | 95% or higher |
| NFR false-compliance rate | Below 5% |
| Dashboard setup time | 50% reduction |
| Endpoint discovery precision | 95% or higher |
| Rework rate | 25% reduction |

Targets should be calibrated against the baseline and the risk tolerance of the SRE organization.

## KPI calculations

**1. PTX turnaround-time reduction**

```text
(Baseline PTX time - New PTX time)
---------------------------------- × 100
          Baseline PTX time
```

**2. SRE effort reduction**

```text
(Baseline SRE hours - New SRE hours)
------------------------------------ × 100
          Baseline SRE hours
```

**3. NFR assessment coverage**

```text
Number of requirements assessed
-------------------------------- × 100
    Total requirements in scope
```

**4. False-compliance rate**

```text
Incorrectly compliant findings
-------------------------------- × 100
     All compliant findings
```

## How to measure impact credibly

I would establish a baseline from historical PTX tickets and time records, then compare it with a pilot using SREMap.

A reasonable measurement approach:

1. Select comparable applications by project type and complexity.
2. Record baseline SRE review time, dashboard setup time, and remediation effort.
3. Run the new workflow on the same application categories.
4. Record active human effort separately from total elapsed processing time.
5. Have SRE reviewers assess output correctness against a reference checklist.
6. Track rework and false-compliance findings.
7. Compare outcomes across a sufficiently representative sample.

Do not measure only how quickly the agents finish. The business KPI is whether the entire PTX process becomes faster without reducing the quality of production-readiness decisions.

---

# 11. Senior AI/ML Architect Interview Questions

## Business and strategy

**Q1. What business problem were you solving?**

We were addressing the manual effort involved in reviewing applications for production readiness. SRE teams needed to examine repositories, assess NFRs, identify dependencies, establish observability requirements, and prepare monitoring artifacts. The process could take days or weeks. We introduced agentic analysis and deterministic automation to reduce repetitive work and standardize the assessment.

**Q2. Why use GenAI for observability?**

Because application repositories are heterogeneous. Identifying whether an application implements an NFR or has the correct operational patterns often requires contextual understanding of code and configuration. LLMs help interpret that context, while deterministic processing handles predictable checks and calculations.

**Q3. What business impact did it deliver?**

Explain the baseline PTX time and the operational bottlenecks. Then provide actual before-and-after measurements if available. If you do not have those measurements, describe the intended impact and the KPIs you would use rather than inventing a percentage.

## Architecture

**Q4. Is this a supervisor-subagent architecture?**

It is a code-orchestrated specialist multi-agent architecture. Python controls execution, dependencies, and parallelism. Agents perform bounded analysis tasks; they do not recursively spawn their own autonomous agent teams.

**Q5. Why not use a single agent?**

Specialized agents provide clearer task boundaries, independent output contracts, and more manageable failure handling. The architecture also enables parallel execution of independent analysis tasks.

**Q6. Why not execute all agents concurrently?**

There are dependencies. Trace needs endpoint context, SLO requires SLI output, and NFR validation requires findings from the initial NFR agent. We parallelize independent operations while preserving these dependencies.

**Q7. How many agents run?**

For the specific full microservice path, there can be ten LLM invocations with conditional NFR validation or nine without it. They execute across four sequential phases, not simultaneously.

## Quality

**Q8. How do you prevent hallucinations?**

Repository-grounded analysis, structured outputs, deterministic scans, evidence requirements, conditional NFR validation, and human review. Pydantic helps enforce output structure, but it does not guarantee semantic correctness.

**Q9. How do you evaluate the NFR agent?**

Use a manually reviewed reference set of repository requirements and compare the agent's findings against it. Measure precision, recall, and especially false-compliance rate.

**Q10. What happens when an agent fails?**

The system has phase-specific error handling. Some individual failures are tolerated, allowing partial results to be assembled. A configurable timeout limits the overall analysis duration.

## Engineering trade-offs

**Q11. Why use deterministic Python for dashboard generation?**

Dashboard structures and tile definitions are known and repeatable. Templates are easier to test and govern than asking an LLM to generate configuration. However, API acceptance and metric semantics still need explicit validation.

**Q12. Why use MCP?**

The reviewed application code does not implement runtime MCP. The local repository tools are Smart SDK tools. I would consider MCP if there were a requirement for standardized tool interoperability across independent applications or agent systems.

**Q13. How would you improve this architecture?**

I would prioritize:

- Automated semantic evaluation against expert-reviewed repositories.
- Dynatrace dashboard API validation and metric verification.
- Stronger versioned schemas for generated artifacts.
- Centralized model latency, cost, and concurrency monitoring across workers.
- More explicit provenance linking each finding to source files and code evidence.
- Feedback collection from SRE reviewers to improve prompts, evaluation datasets, and agent behavior.

---

# 12. Final 90-Second Interview Narrative

I worked on an agentic observability platform designed to streamline the Production Transition process for applications moving into production.

Traditionally, SRE teams manually reviewed application repositories for non-functional requirements, logging, error handling, endpoints, downstream dependencies, monitoring configurations, and service-level objectives. Depending on application complexity, this could take three to five days or even several weeks.

We addressed this through SREMap, which performs repository-level analysis, and FlowLens, which extends that analysis across repositories to discover end-to-end service journeys.

Architecturally, we use a code-orchestrated specialist multi-agent workflow. Python controls the execution graph, agent dependencies, conditional execution, and parallelism. Specialized LLM agents handle tasks such as endpoint discovery, observability analysis, NFR assessment, trace analysis, and SLI/SLO recommendations.

We deliberately use a hybrid architecture. LLMs handle contextual code interpretation, while deterministic Python components handle static scanning, dependency extraction, scoring, SLO calculations, query construction, and dashboard generation.

For example, the SRE analysis phase runs trace analysis, the SLI/SLO/instrumentation workflow, and component-metrics augmentation as separate concurrent streams. Within the SLI/SLO workflow, execution remains sequential because each stage depends on the previous output.

We also use structured output contracts, repository evidence, conditional validation, and partial-failure handling to improve reliability. The outputs support SRE review rather than replacing operational approval.

From a business perspective, the goal is to reduce manual SRE effort, improve consistency in production-readiness assessments, and accelerate onboarding. I would measure that through PTX turnaround time, SRE hours per application, NFR assessment accuracy, dashboard setup time, and rework rate.

The key architectural principle is combining LLM reasoning where contextual understanding is necessary with deterministic engineering where predictable, repeatable behavior is preferable.

---

# 13. Final Preparation Checklist

Before the interview, be prepared to explain:

- [ ] The original PTX problem and why it was expensive.
- [ ] The difference between SREMap and FlowLens.
- [ ] Why the architecture is code-orchestrated rather than an autonomous supervisor.
- [ ] The four SREMap execution phases.
- [ ] Why there are up to ten invocations on the specified full microservice path.
- [ ] Which tasks run concurrently and which are sequential.
- [ ] How structured outputs and Pydantic validation work.
- [ ] How NFR semantic validation works.
- [ ] Why dashboard generation is deterministic, not LLM-driven.
- [ ] Why the reviewed implementation does not use runtime MCP.
- [ ] How journey-level SLO calculations combine LLM classification and deterministic mathematics.
- [ ] How you would evaluate precision, recall, false-compliance rate, and output quality.
- [ ] How you would measure PTX time savings and SRE productivity.
- [ ] Which parts you personally designed, implemented, or influenced.

**The most important thing:** Be precise about your own contribution. Separate what you personally built or influenced from the platform's existing capabilities. A strong Senior Architect interview answer demonstrates not just familiarity with the architecture, but the ability to defend its trade-offs, identify its limitations, and propose measurable improvements.
