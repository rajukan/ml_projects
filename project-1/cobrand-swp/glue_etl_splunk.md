# Complete Interview Narrative
## AI/ML Engineer — Chase Amazon Cobrand Shop With Points


---


```mermaid
flowchart TD
    CM["🕐 Control-M\nEnterprise Job Scheduler\nHourly at :05"]
    SA["🔑 Service Account\nstates:StartExecution only"]
    SF["⚙️ AWS Step Functions\nSingle State Machine\nASL JSON via Terraform"]

    CM -->|triggers via| SA
    SA -->|StartExecution API| SF

    subgraph INGEST["INGEST LAYER — Parallel States"]
        direction LR
        SPL["AWS Glue ETL\nSplunk SDK\nBalance Enquiry &\nRedemption Events\nDedup at query level"]
        OV["AWS Glue ETL\nOneView REST API\nCore & Prime\nOriginations\nrequests library"]
    end

    subgraph LAND["S3 LANDING ZONE"]
        direction LR
        S3SPL["s3://landing/splunk/\ndate=YYYY-MM-DD/\nhour=HH/\nParquet"]
        S3OV["s3://landing/oneview/\ndate=YYYY-MM-DD/\nhour=HH/\nParquet"]
        S3SF["s3://landing/snowflake/\ndate=YYYY-MM-DD/\nParquet"]
    end

    subgraph SNOW["SNOWFLAKE"]
        direction LR
        SM["Customer Master\nCard Type\nAccount Details"]
        PL["Points Ledger\nBalance Snapshots\nTransaction History"]
        REF["Reference Lookup\nProduct → Customer\nUUID Resolution"]
    end

    subgraph DQ1["DATA QUALITY CHECK — Stage 3"]
        DQG["Glue Data Quality\nRow Count\nNull Rate\nValue Range\nSchema Validation"]
    end

    subgraph UNIFY["UNIFICATION LAYER — Stage 4"]
        UJ["AWS Glue ETL\nUnification Job\n\n1. Aggregate Splunk\n   events at customer-hour\n2. Resolve OneView\n   product records to\n   customer UUID via\n   Snowflake reference\n3. Left join all three\n   sources on customer\n   UUID + date + hour\n4. Normalize schema\n5. Write unified\n   feature table"]
    end

    subgraph FEAT["S3 UNIFIED FEATURE TABLE"]
        UFT["s3://features/unified/\ndate=YYYY-MM-DD/\nhour=HH/\nOne row per customer\nper hour\nParquet + Snappy"]
    end

    subgraph EMR["FEATURE ENGINEERING — Stage 5"]
        ES["PySpark on Amazon EMR\nTransient Cluster\nAutoscales during\npeak season\n\nRolling 30/60/90 day\naggregates\nPoints earn velocity\nRedemption history\nSeasonal flags\nEngagement signals"]
    end

    subgraph FT["S3 FEATURE STORE"]
        FS["s3://features/engineered/\ndate=YYYY-MM-DD/\nhour=HH/\nModel-ready\nfeature vectors\nParquet + Snappy"]
    end

    subgraph INF["BATCH ML INFERENCE — Stage 6"]
        MI["PySpark on Amazon EMR\nModel artifact\nloaded from S3\n30,000+ customer\nscores per batch run"]
    end

    subgraph OUT["S3 OUTPUT"]
        OP["s3://output/scores/\ndate=YYYY-MM-DD/\nhour=HH/\nCustomer-level\nfeature scores\nParquet"]
    end

    subgraph VAL["OUTPUT VALIDATION — Stage 7"]
        OV2["AWS Lambda\nRow count check\nNull rate check\nDistribution check\nPSI monitoring"]
    end

    subgraph DS["DOWNSTREAM SYSTEMS"]
        direction LR
        OE["Offer Engine"]
        CRM["CRM System"]
        APP["Chase App\nPersonalization"]
        AMZ["Amazon\nCo-Marketing"]
    end

    subgraph ALERT["ALERTING & MONITORING"]
        direction LR
        SNS["AWS SNS\nOn-call alerts\nPipeline failures\nDQ failures"]
        CW["CloudWatch\nExecution history\nJob duration\nPipeline metrics"]
    end

    subgraph IAC["INFRASTRUCTURE & SECURITY"]
        direction LR
        TF["Terraform\nAll AWS resources\nas code\nPR reviewed"]
        IAM["IAM Roles\nLeast privilege\nper service"]
        SEC["Secrets Manager\nOneView API token\nSnowflake credentials"]
        KMS["KMS Encryption\nAll S3 buckets\nat rest"]
        VPC["VPC\nAll jobs run\nwithin JPMC\nnetwork"]
    end

    SF -->|parallel states| INGEST
    SPL --> S3SPL
    OV --> S3OV
    SNOW --> S3SF
    S3SPL --> DQ1
    S3OV --> DQ1
    S3SF --> DQ1
    DQ1 -->|pass| UNIFY
    DQ1 -->|fail| SNS
    S3SPL --> UJ
    S3OV --> UJ
    S3SF --> UJ
    REF --> UJ
    UJ --> UFT
    UFT --> ES
    ES --> FS
    FS --> MI
    MI --> OP
    OP --> VAL
    VAL -->|pass| DS
    VAL -->|fail| SNS
    SF --> CW
    SF --> ALERT
```
---

## Opening Statement
*Use this when asked "tell me about yourself" or "walk me through your experience"*

> "I am an Applied ML Engineer in the Site Reliability division at JPMorgan Chase, where I work on the Chase Amazon cobrand Shop with Points program. My primary focus is data and feature engineering — specifically building and enhancing the batch ML pipeline that powers personalized redemption targeting for Chase Amazon cobrand cardmembers during high-value shopping windows like Prime Day, Black Friday, and the Holiday season. I own everything from raw data ingestion through feature engineering and pipeline orchestration — ensuring clean, reliable, timely data reaches the model at inference time."

---

## 1. Business Objective
*Use when asked "what business problem were you solving?"*

> "Chase Amazon cobrand cardmembers — holders of the Prime Visa and Amazon Visa — earn points on every Amazon purchase and can redeem those points directly at Amazon checkout through the Shop with Points program. The business challenge was identifying, ahead of each peak season window, which cobrand customers were most likely to engage with Shop with Points — so the marketing and offer teams could deliver personalized redemption nudges through the Chase app, email campaigns, and Amazon co-marketing channels at exactly the right time."

> "The business objective had three layers. 
> First, increase Shop with Points activation among cobrand customers who had sufficient points balance but had never redeemed or had lapsed since a prior Prime Day. 
> Second, deliver personalized redemption offers to high-propensity customers early enough to influence their purchase behavior before and during the peak window. 
> "Without this pipeline, targeting was rule-based and segment-level — the same offer went to broad customer groups regardless of individual behavior. The ML pipeline moved Chase from segment-level to individual-level scoring at scale."


---

```
Control-M (Enterprise Scheduler)
Hourly at :05
        |
        v
Service Account
states:StartExecution only
        |
        v
AWS Step Functions (Single State Machine)
ASL JSON provisioned via Terraform
        |
        |-----------------------------------------------|
        v                                               v
Glue ETL — Splunk Ingestion              Glue ETL — OneView Ingestion
Splunk SDK query                         requests library
Dedup at query level                     Flatten nested JSON
Volume & redemption amounts              Core & Prime originations
        |                                               |
        v                                               v
S3 Landing Zone                          S3 Landing Zone
s3://landing/splunk/                     s3://landing/oneview/
date=YYYY-MM-DD/hour=HH/                 date=YYYY-MM-DD/hour=HH/
Parquet                                  Parquet
        |                                               |
        |-----------------------------------------------|
                            |
                            | + Snowflake (existing connector)
                            | s3://landing/snowflake/
                            | Customer master, points ledger
                            | reference lookup
                            v
                Glue Data Quality Check
                Row count | Null rate
                Value range | Schema validation
                [FAIL] --> SNS Alert --> Halt
                [PASS] --> Continue
                            |
                            v
                Glue ETL — Unification Job
                Step 1 — Aggregate Splunk events
                         at customer UUID + date + hour
                         balance_enquiry_count
                         total_redemption_amount
                         session_count
                Step 2 — Resolve OneView product-level
                         records to customer UUID
                         via Snowflake reference lookup
                Step 3 — Left join all three sources
                         on customer UUID + date + hour
                Step 4 — Normalize schema
                         resolve field conflicts
                         fill nulls per business rules
                            |
                            v
                S3 Unified Feature Table
                s3://features/unified/
                date=YYYY-MM-DD/hour=HH/
                One row per customer per hour
                Parquet + Snappy
                Glue Data Catalog registered
                            |
                            v
                PySpark on Amazon EMR
                Transient cluster
                Autoscales 2-3x during peak season
                Rolling 30/60/90 day aggregates
                Points earn velocity
                Shop with Points activation history
                Seasonal engagement flags
                Prime Day week indicator
                            |
                            v
                PSI Monitoring
                Feature distribution vs rolling baseline
                [DRIFT] --> SNS Alert
                [STABLE] --> Continue
                            |
                            v
                Batch ML Inference
                PySpark on Amazon EMR
                Model artifact loaded from S3
                30,000+ customer feature scores
                per batch run
                            |
                            v
                Output Validation
                Row count | Null rate
                Distribution check
                [FAIL] --> SNS Alert
                [PASS] --> Continue
                            |
                            v
                S3 Output
                s3://output/scores/
                date=YYYY-MM-DD/hour=HH/
                Parquet
                            |
        |-----------------------|-----------------------|
        v                       v                       v
Offer Engine              Chase App              Amazon Co-Marketing
CRM System                Personalization        Channels

MONITORING & SECURITY
----------------------
CloudWatch    — Execution history, job duration, pipeline metrics
SNS           — On-call alerts, pipeline failures, DQ failures
Glue Bookmark — Idempotent hourly runs, safe reruns
Terraform     — All AWS resources as code, PR reviewed
IAM           — Least privilege per service
Secrets Manager — OneView API token, Snowflake credentials
KMS           — All S3 buckets encrypted at rest
VPC           — All jobs isolated within JPMC network
Service Acct  — Single permission, StartExecution only
```


---

## 2. My Specific Contribution
*Use when asked "what exactly did you build?"*

> "The batch ML pipeline already existed when I joined. My specific contribution was a significant enhancement — incorporating two new data sources into the pipeline that were not previously connected: Splunk, which captured real-time Shop with Points balance enquiry and redemption events, and the OneView REST API, which provided Core and Prime cobrand customer origination data. I built both ingestion components from scratch and extended the downstream unification Glue job to incorporate these new sources alongside the existing Snowflake data."

---

## 3. Data Sources
*Use when asked "where did your data come from?"*

> "The pipeline ingested data from three heterogeneous sources, each with fundamentally different characteristics."

> "Splunk captured real-time Shop with Points events — specifically balance enquiry and redemption activity for Chase cobrand customers on an hourly basis. Within any given hour, a single customer could appear multiple times — checking their points balance several times, or checking their balance and then completing a redemption within the same hour. I used the Splunk SDK to query raw log data, applying deduplication at the query level using Splunk's native dedup command, and extracted two key signals — balance enquiry volume and redemption amounts per customer."

> "The OneView REST API was an internal JPMorgan Chase service that provided origination data for Core and Prime cobrand customers — but with an important complexity. OneView records were not purely customer-centric. Some records were tied to a customer UUID directly, but others were product-level records tied to a points account ID, a balance record, or a loan origination rather than a specific customer. This meant I had to build a resolution layer that used Snowflake as a reference lookup to bridge product-level OneView records back to a customer UUID before they could be joined to the rest of the pipeline."

> "Snowflake served as the customer master and historical transaction layer — providing account-level details, card type information distinguishing Prime Visa from Amazon Visa from standard Ultimate Rewards cards, and historical points ledger data."

---

## 4. Pipeline Architecture
*Use when asked "walk me through your pipeline architecture"*

> "The pipeline was orchestrated end-to-end by a single AWS Step Functions state machine, triggered hourly by Control-M — JPMorgan Chase's enterprise job scheduler. Control-M used a dedicated service account with a single permission — calling the AWS StartExecution API on our specific Step Functions state machine. This two-layer identity model separated the scheduling identity from the execution identity, following least privilege principles required in a JPMorgan Chase production environment."

> "The Step Functions state machine sequenced seven stages. In the first stage, the Splunk and OneView ingestion Glue jobs ran as parallel states simultaneously — cutting ingestion wall clock time almost in half compared to sequential execution. The Splunk job ran at five minutes past the hour, processing the previous full hour window — for example the 2:05pm run processed all events from 1:00pm to 1:59pm. The five minute offset was intentional — giving Splunk real-time events enough time to fully flush into the index and the OneView API response time to complete before the Glue jobs attempted to read data."

> "Each ingestion job landed its output to a separate S3 location — Splunk data to its own landing zone partition, OneView data to its own — both partitioned by date and hour. Keeping them separate maintained clear data lineage, allowed independent reprocessing if one source failed, and reflected the fact that they had completely different schemas."

> "Following ingestion, a data quality check state validated row counts, null rates, and value ranges on both landing zones before any further processing. If any check failed, the pipeline halted immediately and sent an SNS alert to the on-call engineer — a fail fast pattern that prevented bad data from propagating downstream to the model."

> "The third stage was the downstream unification Glue job — the most complex transformation in the pipeline. This job read from all three S3 landing zones, aggregated Splunk events at the customer-hour level before joining — computing balance enquiry count, total redemption amount, and session count per customer per hour — resolved OneView product-level records to customer UUIDs via Snowflake reference lookup, and joined all three sources into a single unified customer feature table written to S3 partitioned by date and hour."

> "The fourth stage was PySpark on Amazon EMR — reading the unified feature table and computing higher-order behavioral features including rolling 30, 60, and 90 day aggregates, points earn velocity, Shop with Points activation history, and seasonal engagement signals. The full pipeline completed in 15 minutes per hourly run under normal volume conditions."

> "During Prime Day, Black Friday, and Holiday peak seasons, transaction event volume in Splunk spiked 2 to 3 times normal levels. The pipeline handled this through EMR autoscaling — task nodes were added automatically when input data volume exceeded a configured threshold, with no code changes or manual intervention required."

---

## 5. Infrastructure and Engineering Practices
*Use when asked about engineering practices, IaC, or security*

> "The entire pipeline infrastructure was provisioned and managed via Terraform — Glue jobs, Step Functions state machine, EMR cluster configuration, S3 buckets, IAM roles, SNS topics, and CloudWatch alarms were all defined as code. We used AWS Workflow Studio to visually design and validate the Step Functions state machine flow, exported the generated ASL JSON, and embedded it in our Terraform aws_sfn_state_machine resource definition. Every infrastructure change went through a pull request review process before being applied — consistent with JPMorgan Chase's change management and audit requirements."

> "Security followed least privilege throughout. The Control-M service account had exactly one permission — StartExecution on our specific Step Functions ARN. Step Functions operated under its own IAM execution role scoped to only the Glue jobs, EMR cluster, and S3 buckets in our pipeline. Customer identifiers were tokenized at ingestion — no raw account numbers ever entered the pipeline. All S3 buckets were KMS encrypted at rest. OneView API credentials and Snowflake connection strings were stored in AWS Secrets Manager, never hardcoded. All Glue and EMR jobs ran within JPMorgan Chase's VPC."

> "Glue job bookmarks made every hourly run idempotent — each job committed a bookmark on successful completion recording which S3 partitions had been processed. If a job failed mid-run, the rerun automatically picked up only the unprocessed hour without duplicating previously landed data. The bookmark only committed on job.commit() — so partial runs never left stale checkpoints."

---

## 6. Data Quality and Lineage
*Use when asked about data quality, monitoring, or root cause analysis*

> "Data quality was built into every stage of the pipeline, not bolted on afterward. At the ingestion layer, Glue Data Quality rules validated row counts, null rates on critical fields, and value ranges on redemption amounts before data moved downstream. At the unification layer, a PySpark validation job checked customer coverage — ensuring the expected number of cobrand customers appeared in the unified feature table — and ran consistency checks confirming that the sum of hourly redemption events matched the balance delta in the Snowflake ledger."

> "For data lineage, every S3 object in the pipeline was tagged with source system, Glue job run ID, Step Functions execution ARN, batch date, and row count. This meant any data artifact could be traced back to its origin using a single execution ARN — critical for root cause analysis and compliance audits in a JPMorgan Chase environment. Each Glue and EMR job also wrote a metadata sidecar JSON file alongside its output recording input paths, output paths, row counts, and job duration."

> "During peak season we ran heightened monitoring — PSI scores on key features were computed after every hourly run comparing the current distribution to a rolling baseline. A PSI score exceeding 0.2 on any critical feature triggered an SNS alert before data reached the model, catching upstream data issues before they impacted model behavior. We also activated an on-call rotation during Prime Day week with a defined escalation path for pipeline failures."

---

## 7. Collaboration With Data Scientists
*Use when asked about cross-functional collaboration*

> "My collaboration with the data science team centered on three things — feature specification, validation, and documentation. Before any feature went into production, the data science team and I jointly defined the computation logic, confirmed the business definition, and agreed on null handling rules and expected value ranges. I maintained a feature documentation register for every feature in the unified table — recording business definition, data source, computation logic, null handling rule, expected value range, and update cadence."

> "The most critical engineering decision from a collaboration perspective was training-serving consistency. The feature computation logic in the unification Glue job was the single source of truth used at both training time and inference time — the same code path, the same null handling, the same aggregation windows. This eliminated training-serving skew as a potential source of model performance degradation in production. Any change to feature logic required joint sign-off between my team and the data science team before deployment."

---

## 8. EDA and Data Discovery
*Use when asked about exploratory analysis*

> "Before writing any pipeline code I conducted data discovery across all three source systems to understand what data existed, its quality, its completeness, and its relevance to the Shop with Points use case. In Splunk I profiled balance enquiry and redemption event volume by hour and day of week — this confirmed the 2 to 3 times volume spike during Prime Day week and directly informed our EMR autoscaling configuration and the decision to use a 5 minute offset for the hourly trigger. In OneView I discovered that origination records were not purely customer-centric — some were product-level records tied to points accounts or loan originations rather than a customer UUID. This finding changed the unification join design entirely, adding the Snowflake reference resolution layer. In Snowflake I identified that approximately 15 to 20 percent of cobrand customers had zero Amazon transactions in the trailing 90 days — a cold start problem I flagged to the data science team as a potential model challenge requiring special handling for that customer segment."

---

## 9. MLOps Responsibility
*Use when asked about MLOps or model lifecycle*

> "While model training and deployment was owned by the data science team, my MLOps responsibility covered the data contract between the pipeline and the model. I ensured the feature table schema, null handling rules, and value ranges matched exactly what the model expected at inference time. Any model version change triggered a feature compatibility review between my team and the data science team before the new model went to production — confirming that no breaking schema changes had been introduced and that all features the new model expected were available in the pipeline."

> "From a monitoring perspective, I owned the upstream data health layer — feature distribution monitoring via PSI scores, pipeline operational metrics in CloudWatch, and on-call escalation procedures during peak season windows. The data science team owned prediction quality monitoring downstream. Together this formed a complete monitoring chain from raw source data through to model output."

---

## 10. Resume Bullet — Final Version
*What is on your resume*

> "Enhanced a batch ML pipeline for the Chase Amazon cobrand Shop with Points program, unifying heterogeneous data sources — Splunk via SDK, OneView REST API, and Snowflake — through AWS Glue ETL and PySpark on Amazon EMR, orchestrated via AWS Step Functions with elastic autoscaling across hourly and peak season volume."

---

## JD Coverage Checklist

| JD Requirement | Your Evidence | Strength |
|---|---|---|
| Hands-on AWS ETL pipeline experience | Glue, EMR, Step Functions, S3, Terraform, Control-M | ✅ Strong |
| Design, develop, optimize complex pipelines | Three source architecture, parallel states, bookmarks, 15 min completion | ✅ Strong |
| Robust MLOps pipeline | Feature compatibility review, PSI monitoring, training-serving consistency | ✅ Strong |
| Integrate and maintain, proactive DQ | Glue DQ rules, PSI alerts, fail fast pattern, sidecar metadata | ✅ Strong |
| Collaborate with data scientists | Feature register, joint sign-off, training-serving consistency | ✅ Strong |
| EDA on raw data sources | Splunk volume profiling, OneView entity discovery, Snowflake cold start finding | ✅ Strong |
| Track data lineage and root cause analysis | Execution ARN tagging, sidecar files, Glue Data Catalog versioning | ✅ Strong |
| Partner with stakeholders | Control-M team, OneView team, data science team, compliance team | ✅ Strong |
| Model monitoring scripts and alert investigation | PSI monitoring, CloudWatch alarms, SNS alerting, on-call rotation | ✅ Strong |
| SME on cross-functional teams | Feature engineering standards, pipeline architecture reviews, peak season readiness | ✅ Strong |
| 6+ years data and ML engineering | JPMorgan Chase production pipeline plus prior experience | ✅ Strong |
| 3+ years AWS ETL | Glue, EMR, Step Functions, S3 in production | ✅ Strong |
| Python and ML frameworks | PySpark, Splunk SDK, requests library, Glue Python jobs | ✅ Strong |
| Software engineering principles | Terraform IaC, least privilege IAM, Secrets Manager, Git PR process | ✅ Strong |
| MDLC knowledge | Owned data and feature layer of full MDLC | ✅ Strong |
| End-to-end ML pipeline architecture | Full pipeline from raw ingestion to model inference output | ✅ Strong |

---

## Few Questions You Must Be Ready For

**Question 1 — "What was the hardest engineering challenge you faced?"**
> "The hardest challenge was discovering during data discovery that OneView records were not customer-centric — some were tied to product-level entities like points accounts and loan originations rather than a customer UUID. This meant a simple three-way join on customer UUID would have dropped a significant portion of OneView records silently, without any error. I had to design a resolution layer that separated OneView records by entity type and used Snowflake as a reference bridge to resolve product-level records back to a customer UUID before the unification join. Catching this during data discovery rather than after the pipeline was in production saved significant rework."

**Question 2 — "How did you handle peak season volume increases?"**
> "Peak season was handled at two layers. At the EMR layer, an autoscaling policy added task nodes automatically when input data volume exceeded a configured threshold — no manual intervention or code changes needed. At the operational layer, we shifted pipeline monitoring from standard to heightened — PSI checks ran after every hourly batch, the on-call rotation was activated for the Prime Day week, and we had a documented runbook with escalation paths for every failure scenario. The pipeline architecture was designed from the start to handle 2 to 3 times normal volume elastically — so Prime Day was an operational exercise rather than an engineering scramble."

**Question 3 — "How did you ensure data quality in a production pipeline?"**
> "Data quality was a first-class concern built into every stage — not a post-processing check. At ingestion, Glue Data Quality rules validated row counts, null rates, and value ranges before data moved downstream. Between ingestion and unification, a dedicated DQ check state in Step Functions ran row count comparisons against prior hour baselines — a greater than 10 percent drop triggered an immediate alert and halted the pipeline before the unification job ran. At the feature layer, PSI scores on critical features detected distribution shifts that might indicate upstream data issues. And at the output layer, a final validation job checked prediction row counts and null rates before results were released to the downstream offer engine. The fail fast pattern throughout meant bad data never silently propagated — it was caught and escalated at the earliest possible stage."

**Question 4 — "Why hourly grain instead of daily or event-level?"**

> "The hourly grain was chosen because it matched the operational decision cycle and kept the feature table useful without exploding complexity. This was a business and engineering tradeoff: event-level data was too granular for the downstream model, while daily aggregation was too coarse for near-real-time customer or service behavior. Hourly gave enough temporal sensitivity for trend detection and operational alerts, while still being practical for a Glue + PySpark pipeline to join, deduplicate, and validate reliably. In the Shop with Points use case, the business needed actionable signals at a frequent cadence without paying the cost of extremely fine-grained joins or massive data skew."

> "It was also the right level for the product use case — we were building features for hourly behavior windows and rolling historical aggregates. That meant the ingestion and unification logic could be designed once, and then derived features like 30/60/90-day windows could be computed from a stable hourly base table. That gives both fast enough decision-making and manageable ETL complexity, which is exactly why the pipeline was built at the customer-hour or SEAL-window grain rather than raw event or daily-only level."

**Question 5 — "What happens on a Glue Data Quality Check failure — does the pipeline just halt for that hour, or is there backfill/replay?"**

> "The pipeline is designed to fail fast. If a Glue Data Quality or validation check fails, the Step Functions flow stops immediately before downstream jobs are allowed to run for that hour. That prevents bad data from silently propagating into the unified feature table or downstream model. In this architecture, the failure triggers an SNS alert and on-call workflow so the data issue is investigated and fixed before the next run."

> "Recovery is handled through the Glue bookmark model and idempotent reruns. Each hour is treated as a separate partition or checkpoint, so once the root cause is fixed, the job can be rerun for the same hour without duplicating completed data. In normal operations, this means a targeted rerun of the failed partition rather than a full backfill of the entire dataset. If a historical issue genuinely requires replay, that is done intentionally and explicitly — but day-to-day production recovery is a safe rerun of the affected hour, not a broad reprocessing cycle."

**Question 6 — "How did you build a reusable PySpark framework that worked across multiple APM data sources with different schemas and grains?"**

> "The real challenge was not building a PySpark job for one APM source — it was making one downstream feature layer work across sources that were fundamentally different at the data-model level. Splunk is event-level and semi-structured, Snowflake is relational and entity-oriented, and Dynatrace is topology/entity-centric. None of them share a common grain, key, or update cadence. A naive join would fail because the same 'problem' is represented differently in each system — a raw log event in Splunk, a business entity record in Snowflake, and a monitored entity or alert in Dynatrace."

> "The design change I made was to standardize on a common target grain: SEAL + time window. That matches how leadership makes decisions — they care about the health of a SEAL over a rolling 30-day period, not about the raw event or a tool-specific object. I then built a source-specific resolution layer for each system. Splunk events were aggregated up from raw logs into problem counts or service-level signals per SEAL and time window. Dynatrace entities were resolved from host/service/process level back up to the owning SEAL through topology or CMDB mapping. Snowflake already had SEAL-level keys, so it became the anchor and join reference for the final feature table."

> "Once each source was mapped to the same grain, I normalized the signal semantics into a standard feature schema. Instead of a raw Splunk alert, a Dynatrace problem, or a Snowflake record all staying in their own custom shapes, I converted them into the same downstream model features — for example onboarded: bool, problem_count, services_instrumented, and other comparable metrics. That meant a new APM source could be plugged into the pipeline without redesigning the entire downstream model. The framework became reusable because every source had to conform to the same target grain and the same feature contract, not because every source had the same schema to begin with."

> "This mattered because it removed a huge amount of repeated reconciliation work. Without this abstraction, every new model that needed APM data would have to rediscover schema mismatches, resolve source-specific keys, and reimplement the same join logic from scratch. That is exactly the kind of data-model design work that turns a 4-week integration into a 1-week reusable pattern — and it is a clear, concrete answer to what changed in the data model and why it was necessary."

1)
# Flow When You Introduce a New Column in Glue + PySpark

The safe pattern is:

## 1. Define the Contract First

* Business/Data Science team confirms:

  * Meaning
  * Null handling
  * Expected range
  * Update cadence
* Capture this in the **feature register / schema contract**, not just in code.

## 2. Add the Field in the Source Ingestion Layer

* If it is an extracted source signal:

  * Add it to the **landing/raw schema**
  * Update the S3 partition/schema
  * Update Glue Catalog metadata
* If the source is already in Snowflake/Glue:

  * Update the **Data Catalog table definition**
  * Update the ETL schema mapping

## 3. Transform It in the PySpark Job

* Read the landing data.
* Create the derived column using:

  * `withColumn`
  * Casts
  * `coalesce`
  * Business rules

Example:

```python
df = df.withColumn(
    "new_feature",
    F.coalesce(F.col("raw_col"), F.lit(0))
)
```

* Keep the feature nullable where appropriate, but enforce allowed types and defaults.

## 4. Write to the Unified Feature Table

* Add the column to the downstream feature schema at the same grain:

  * Customer-hour
  * SEAL-window
  * Depending on the use case
* Write as a new Parquet/S3 partition and register/update the Glue table metadata.

## 5. Validate Before Release

* DQ checks:

  * Row count
  * Null rate
  * Value-range checks
  * Coverage checks
* Data contract validation against expected distribution/PSI if it is model-critical.
* Training-serving consistency check:

  * Ensure the new field is available in the same shape at training and inference.
* Breaking schema changes require a review/sign-off before release.

### Schema Commit Point

* The **schema commit** is effectively:

  * Glue Data Catalog
  * Table metadata
  * Source code
  * Terraform/IaC definitions
* In production, you don't just change code; you update the data contract and the table definition so every downstream job sees the same contract.
* If it's a breaking change, it should be versioned and approved.
* Otherwise, it is treated as a nullable additive field.

---

# 2. What Happens on a Glue Data Quality Check Failure?

The pattern in this project is **fail-fast, not silent continuation**.

* The Step Functions pipeline stops at the DQ state immediately.
* No downstream job runs for that hour:

  * Unification
  * Feature generation
  * Model scoring
* An SNS/CloudWatch alert is raised.
* This is by design: **bad data is not allowed to propagate.**

### Recovery

* Because the pipeline uses Glue bookmarks and idempotent hourly runs, rerunning the failed hour is safe.
* Once the source issue is fixed, the job reprocesses the affected partition/hour without duplicating already successful data.
* So it is not **"backfill everything"**; it is usually a targeted rerun of the failed hour/partition.
* If the issue is historical, you would backfill the affected historical partitions deliberately.

The normal production behavior is:

**Halt → Alert → Repair → Rerun Same Hour Safely**

---

# 3. How Did You Build a Reusable PySpark Framework Across APM Sources With Different Schemas and Grains?

The key was:

> **Don't try to make all source schemas identical. Make all sources conform to one common target grain and feature contract.**

The design pattern was:

## Define a Common Target Grain

* Example:

  * SEAL + time window
  * Customer + hour
  * Depending on the business problem
* This is the level where decisions are actually made.

## Build Source-Specific Adapters

* **Splunk**

  * Raw event-level logs aggregated to service/problem counts per SEAL-window.
* **Dynatrace**

  * Entity or host/service signals mapped up to SEAL via topology/CMDB lookup.
* **Snowflake**

  * Already keyed by the business entity, so it acts as the join anchor.

## Normalize the Signals

* Each source emits a common standardized **feature row**, regardless of its native schema.
* Example fields:

  * `onboarded`
  * `problem_count`
  * `services_instrumented`
  * `alert_flag`
* Convert raw source semantics into one common downstream schema.

## Use a Common PySpark Transformation Layer

Use the same pattern for each source:

**Read → Resolve Keys → Aggregate → Normalize → Join → Validate → Write**

Only the adapter logic differs; the core pipeline is reused.

## Why This Mattered

* Without this abstraction, every new APM source would require fresh key reconciliation and custom joins.
* This pattern reduces 4-week custom integrations into a reusable 1-week-or-less source-onboarding flow.
* In other words:

> **The framework is reusable because the contract is standardized, not because the raw data sources are the same.**

