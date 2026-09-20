Let me build this systematically — one component at a time, in pipeline order.

---

# Code Snippets — Chase Cobrand Shop With Points Pipeline

---

## 1. Splunk Ingestion — Glue Python Job

```python
import sys
import boto3
import json
from datetime import datetime, timedelta
from splunklib import client, results
from awsglue.utils import getResolvedOptions
from awsglue.context import GlueContext
from awsglue.job import Job
from pyspark.context import SparkContext
from pyspark.sql import Row
from pyspark.sql.functions import col, lit

# --------------------------------------------------------
# INIT GLUE CONTEXT
# --------------------------------------------------------
args = getResolvedOptions(sys.argv, [
    'JOB_NAME',
    'batch_date',
    'batch_hour',
    'splunk_host',
    'splunk_port',
    's3_output_path',
    'secret_name'
])

sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

batch_date = args['batch_date']   # e.g. 2024-07-16
batch_hour = args['batch_hour']   # e.g. 14

# --------------------------------------------------------
# FETCH SPLUNK CREDENTIALS FROM SECRETS MANAGER
# --------------------------------------------------------
secrets_client = boto3.client('secretsmanager')

secret = secrets_client.get_secret_value(
    SecretId=args['secret_name']
)
credentials = json.loads(secret['SecretString'])
splunk_token = credentials['splunk_token']

# --------------------------------------------------------
# CONNECT TO SPLUNK VIA SDK
# --------------------------------------------------------
splunk_service = client.connect(
    host=args['splunk_host'],
    port=int(args['splunk_port']),
    splunkToken=splunk_token
)

# --------------------------------------------------------
# BUILD SPLUNK QUERY
# Runs 5 minutes past the hour
# Processes previous full hour window
# Dedup at query level on transaction_id
# --------------------------------------------------------
earliest = f"{batch_date}T{batch_hour}:00:00"
latest   = f"{batch_date}T{batch_hour}:59:59"

splunk_query = f"""
    search index=cobrand_swp sourcetype=shop_with_points
    earliest="{earliest}" latest="{latest}"
    (event_type="balance_enquiry" OR event_type="redemption")
    | dedup transaction_id
    | fields 
        customer_uuid,
        event_type,
        transaction_id,
        points_balance,
        redemption_amount,
        session_id,
        event_timestamp
"""

# --------------------------------------------------------
# EXECUTE SPLUNK QUERY
# --------------------------------------------------------
search_results = splunk_service.jobs.oneshot(
    splunk_query,
    output_mode='json',
    count=0
)

parsed = results.JSONResultsReader(search_results)

# --------------------------------------------------------
# PARSE RESULTS INTO ROWS
# --------------------------------------------------------
records = []
for result in parsed:
    if isinstance(result, dict):
        records.append(Row(
            customer_uuid    = result.get('customer_uuid', None),
            event_type       = result.get('event_type', None),
            transaction_id   = result.get('transaction_id', None),
            points_balance   = float(result.get('points_balance', 0) or 0),
            redemption_amount= float(result.get('redemption_amount', 0) or 0),
            session_id       = result.get('session_id', None),
            event_timestamp  = result.get('event_timestamp', None),
            batch_date       = batch_date,
            batch_hour       = int(batch_hour)
        ))

# --------------------------------------------------------
# VALIDATE — FAIL FAST IF NO RECORDS
# --------------------------------------------------------
if len(records) == 0:
    raise Exception(
        f"No Splunk records returned for "
        f"{batch_date} hour {batch_hour} — "
        f"possible Splunk index issue"
    )

# --------------------------------------------------------
# CREATE SPARK DATAFRAME
# --------------------------------------------------------
df = spark.createDataFrame(records)

print(f"Splunk records extracted: {df.count()}")
print(f"Null customer_uuid count: "
      f"{df.filter(col('customer_uuid').isNull()).count()}")

# --------------------------------------------------------
# WRITE TO S3 LANDING ZONE
# Partitioned by date and hour
# --------------------------------------------------------
output_path = (
    f"{args['s3_output_path']}"
    f"/date={batch_date}"
    f"/hour={batch_hour}"
)

df.write \
  .mode('overwrite') \
  .parquet(output_path)

print(f"Written to S3: {output_path}")
print(f"Row count: {df.count()}")

# --------------------------------------------------------
# COMMIT BOOKMARK
# Only commits on successful completion
# Failed runs do not update bookmark
# Safe reruns guaranteed
# --------------------------------------------------------
job.commit()
```

---

## 2. OneView REST API Ingestion — Glue Python Job

```python
import sys
import boto3
import json
import requests
from awsglue.utils import getResolvedOptions
from awsglue.context import GlueContext
from awsglue.job import Job
from pyspark.context import SparkContext
from pyspark.sql import Row
from pyspark.sql.functions import col, lit
import time

# --------------------------------------------------------
# INIT GLUE CONTEXT
# --------------------------------------------------------
args = getResolvedOptions(sys.argv, [
    'JOB_NAME',
    'batch_date',
    'batch_hour',
    'oneview_base_url',
    's3_output_path',
    'secret_name'
])

sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

batch_date = args['batch_date']
batch_hour = args['batch_hour']

# --------------------------------------------------------
# FETCH ONEVIEW API TOKEN FROM SECRETS MANAGER
# --------------------------------------------------------
secrets_client = boto3.client('secretsmanager')

secret = secrets_client.get_secret_value(
    SecretId=args['secret_name']
)
credentials = json.loads(secret['SecretString'])
api_token = credentials['oneview_api_token']

headers = {
    'Authorization': f'Bearer {api_token}',
    'Content-Type': 'application/json',
    'Accept': 'application/json'
}

# --------------------------------------------------------
# CALL ONEVIEW REST API
# With retry logic and exponential backoff
# --------------------------------------------------------
def call_oneview_api(url, headers, max_retries=3):
    """
    Calls OneView REST API with exponential backoff retry.
    Returns parsed JSON response.
    Raises exception if all retries exhausted.
    """
    for attempt in range(max_retries):
        try:
            response = requests.get(
                url,
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            return response.json()

        except requests.exceptions.HTTPError as e:
            if response.status_code == 429:
                # Rate limited — wait longer
                wait_time = (2 ** attempt) * 10
                print(f"Rate limited. Waiting {wait_time}s")
                time.sleep(wait_time)
            else:
                raise e

        except requests.exceptions.ConnectionError as e:
            wait_time = 2 ** attempt
            print(f"Connection error attempt {attempt+1}. "
                  f"Waiting {wait_time}s. Error: {e}")
            time.sleep(wait_time)

        except Exception as e:
            if attempt == max_retries - 1:
                raise Exception(
                    f"OneView API failed after "
                    f"{max_retries} attempts: {e}"
                )

# --------------------------------------------------------
# FETCH ORIGINATIONS FOR BATCH HOUR
# Core and Prime cobrand customers
# --------------------------------------------------------
url = (
    f"{args['oneview_base_url']}"
    f"/originations"
    f"?date={batch_date}"
    f"&hour={batch_hour}"
    f"&product_type=CORE,PRIME"
)

response_data = call_oneview_api(url, headers)

# --------------------------------------------------------
# VALIDATE API RESPONSE SCHEMA
# Fail fast if expected fields missing
# --------------------------------------------------------
required_fields = ['originations', 'metadata']
for field in required_fields:
    if field not in response_data:
        raise Exception(
            f"OneView API response missing "
            f"required field: {field}"
        )

# --------------------------------------------------------
# FLATTEN NESTED JSON RESPONSE
# OneView returns nested structure:
# {
#   "originations": [
#     {
#       "date": "2024-07-16",
#       "hour": "14",
#       "entity_type": "customer|points|loan",
#       "customer": {
#         "uuid": "xxx",
#         "product_type": "PRIME|CORE"
#       },
#       "origination": {
#         "type": "NEW|UPGRADE|REACTIVATION",
#         "channel": "ONLINE|BRANCH|MAIL"
#       }
#     }
#   ]
# }
# --------------------------------------------------------
records = []
for item in response_data['originations']:
    records.append(Row(
        batch_date        = item.get('date', batch_date),
        batch_hour        = int(item.get('hour', batch_hour)),
        entity_type       = item.get('entity_type', None),
        customer_uuid     = item.get('customer', {})
                               .get('uuid', None),
        product_type      = item.get('customer', {})
                               .get('product_type', None),
        origination_type  = item.get('origination', {})
                               .get('type', None),
        origination_channel = item.get('origination', {})
                               .get('channel', None),
        points_account_id = item.get('points_account_id', None),
        loan_id           = item.get('loan_id', None)
    ))

# --------------------------------------------------------
# VALIDATE — FAIL FAST IF NO RECORDS
# --------------------------------------------------------
if len(records) == 0:
    raise Exception(
        f"No OneView records returned for "
        f"{batch_date} hour {batch_hour}"
    )

# --------------------------------------------------------
# CREATE SPARK DATAFRAME
# --------------------------------------------------------
df = spark.createDataFrame(records)

print(f"OneView records extracted: {df.count()}")
print(f"Entity type distribution:")
df.groupBy('entity_type').count().show()

# --------------------------------------------------------
# WRITE TO SEPARATE S3 LANDING ZONE
# Different location from Splunk — different schema
# --------------------------------------------------------
output_path = (
    f"{args['s3_output_path']}"
    f"/date={batch_date}"
    f"/hour={batch_hour}"
)

df.write \
  .mode('overwrite') \
  .parquet(output_path)

print(f"Written to S3: {output_path}")

# --------------------------------------------------------
# COMMIT BOOKMARK
# --------------------------------------------------------
job.commit()
```

---

## 3. Glue Data Quality Check

```python
import sys
import boto3
from awsglue.utils import getResolvedOptions
from awsglue.context import GlueContext
from awsglue.job import Job
from pyspark.context import SparkContext
from pyspark.sql.functions import col, count, isnan, when

# --------------------------------------------------------
# INIT
# --------------------------------------------------------
args = getResolvedOptions(sys.argv, [
    'JOB_NAME',
    'batch_date',
    'batch_hour',
    's3_splunk_path',
    's3_oneview_path',
    'sns_topic_arn',
    'row_count_threshold'
])

sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

batch_date  = args['batch_date']
batch_hour  = args['batch_hour']
sns_client  = boto3.client('sns')
dq_failures = []

# --------------------------------------------------------
# HELPER — PUBLISH SNS ALERT
# --------------------------------------------------------
def publish_alert(message):
    sns_client.publish(
        TopicArn=args['sns_topic_arn'],
        Subject=f"DQ FAILURE — {batch_date} hour {batch_hour}",
        Message=message
    )

# --------------------------------------------------------
# HELPER — CHECK NULL RATE
# --------------------------------------------------------
def check_null_rate(df, column, threshold=0.05):
    total      = df.count()
    null_count = df.filter(
        col(column).isNull()
    ).count()
    null_rate  = null_count / total if total > 0 else 1.0
    return null_rate, null_rate > threshold

# --------------------------------------------------------
# LOAD SPLUNK LANDING DATA
# --------------------------------------------------------
splunk_path = (
    f"{args['s3_splunk_path']}"
    f"/date={batch_date}"
    f"/hour={batch_hour}"
)
splunk_df = spark.read.parquet(splunk_path)
splunk_count = splunk_df.count()

print(f"Splunk row count: {splunk_count}")

# CHECK 1 — Splunk row count above minimum threshold
min_rows = int(args['row_count_threshold'])
if splunk_count < min_rows:
    msg = (
        f"Splunk row count {splunk_count} "
        f"below threshold {min_rows} "
        f"for {batch_date} hour {batch_hour}"
    )
    dq_failures.append(msg)

# CHECK 2 — Null rate on customer_uuid
null_rate, failed = check_null_rate(
    splunk_df, 'customer_uuid', threshold=0.05
)
if failed:
    msg = (
        f"Splunk customer_uuid null rate "
        f"{null_rate:.2%} exceeds 5% threshold"
    )
    dq_failures.append(msg)

# CHECK 3 — Redemption amounts non negative
negative_redemptions = splunk_df.filter(
    col('redemption_amount') < 0
).count()
if negative_redemptions > 0:
    msg = (
        f"Splunk has {negative_redemptions} "
        f"negative redemption amounts"
    )
    dq_failures.append(msg)

# --------------------------------------------------------
# LOAD ONEVIEW LANDING DATA
# --------------------------------------------------------
oneview_path = (
    f"{args['s3_oneview_path']}"
    f"/date={batch_date}"
    f"/hour={batch_hour}"
)
oneview_df = spark.read.parquet(oneview_path)
oneview_count = oneview_df.count()

print(f"OneView row count: {oneview_count}")

# CHECK 4 — OneView row count above minimum
if oneview_count < 1:
    msg = (
        f"OneView returned zero records "
        f"for {batch_date} hour {batch_hour}"
    )
    dq_failures.append(msg)

# CHECK 5 — Valid entity types only
valid_entity_types = ['customer', 'points', 'loan']
invalid_entities = oneview_df.filter(
    ~col('entity_type').isin(valid_entity_types)
).count()
if invalid_entities > 0:
    msg = (
        f"OneView has {invalid_entities} "
        f"records with invalid entity_type"
    )
    dq_failures.append(msg)

# --------------------------------------------------------
# FAIL FAST — PUBLISH ALERTS AND RAISE EXCEPTION
# --------------------------------------------------------
if dq_failures:
    full_message = "\n".join(dq_failures)
    publish_alert(full_message)
    raise Exception(
        f"Data quality checks failed:\n{full_message}"
    )

print("All data quality checks passed")
job.commit()
```

---

## 4. Unification Glue Job

```python
import sys
import boto3
from awsglue.utils import getResolvedOptions
from awsglue.context import GlueContext
from awsglue.job import Job
from pyspark.context import SparkContext
from pyspark.sql.functions import (
    col, count, sum, max, countDistinct,
    coalesce, lit, when
)

# --------------------------------------------------------
# INIT
# --------------------------------------------------------
args = getResolvedOptions(sys.argv, [
    'JOB_NAME',
    'batch_date',
    'batch_hour',
    's3_splunk_path',
    's3_oneview_path',
    's3_snowflake_path',
    's3_output_path'
])

sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

batch_date = args['batch_date']
batch_hour = int(args['batch_hour'])

# --------------------------------------------------------
# STEP 1 — READ ALL THREE SOURCES
# --------------------------------------------------------

# Splunk — balance enquiry and redemption events
splunk_df = spark.read.parquet(
    f"{args['s3_splunk_path']}"
    f"/date={batch_date}/hour={batch_hour}"
)

# OneView — Core and Prime originations
oneview_df = spark.read.parquet(
    f"{args['s3_oneview_path']}"
    f"/date={batch_date}/hour={batch_hour}"
)

# Snowflake — customer master and reference lookup
snowflake_df = spark.read.parquet(
    f"{args['s3_snowflake_path']}"
    f"/date={batch_date}"
)

# --------------------------------------------------------
# STEP 2 — AGGREGATE SPLUNK EVENTS
# Multiple events per customer per hour
# Aggregate to one row per customer per hour
# --------------------------------------------------------
splunk_aggregated = splunk_df \
    .groupBy('customer_uuid', 'batch_date', 'batch_hour') \
    .agg(
        count(
            when(col('event_type') == 'balance_enquiry', 1)
        ).alias('balance_enquiry_count'),
        count(
            when(col('event_type') == 'redemption', 1)
        ).alias('redemption_count'),
        sum('redemption_amount')
         .alias('total_redemption_amount'),
        max('redemption_amount')
         .alias('max_redemption_amount'),
        countDistinct('session_id')
         .alias('session_count'),
        max('points_balance')
         .alias('latest_points_balance')
    )

print(f"Splunk aggregated rows: {splunk_aggregated.count()}")

# --------------------------------------------------------
# STEP 3 — RESOLVE ONEVIEW PRODUCT LEVEL RECORDS
# Some OneView records have no customer_uuid
# Resolve via Snowflake reference lookup
# --------------------------------------------------------

# Separate customer-centric vs product-centric records
oneview_customer = oneview_df.filter(
    col('entity_type') == 'customer'
).select(
    'customer_uuid',
    'product_type',
    'origination_type',
    'origination_channel',
    'batch_date',
    'batch_hour'
)

oneview_points = oneview_df.filter(
    col('entity_type') == 'points'
).select(
    'points_account_id',
    'origination_type',
    'origination_channel',
    'batch_date',
    'batch_hour'
)

oneview_loan = oneview_df.filter(
    col('entity_type') == 'loan'
).select(
    'loan_id',
    'origination_type',
    'origination_channel',
    'batch_date',
    'batch_hour'
)

# Snowflake reference table — maps product IDs to customer UUID
reference_df = snowflake_df.select(
    'customer_uuid',
    'points_account_id',
    'loan_id',
    'product_type'
)

# Resolve points records to customer UUID
oneview_points_resolved = oneview_points \
    .join(
        reference_df.select(
            'customer_uuid',
            'points_account_id',
            'product_type'
        ),
        on='points_account_id',
        how='left'
    ) \
    .select(
        'customer_uuid',
        'product_type',
        'origination_type',
        'origination_channel',
        'batch_date',
        'batch_hour'
    )

# Resolve loan records to customer UUID
oneview_loan_resolved = oneview_loan \
    .join(
        reference_df.select(
            'customer_uuid',
            'loan_id',
            'product_type'
        ),
        on='loan_id',
        how='left'
    ) \
    .select(
        'customer_uuid',
        'product_type',
        'origination_type',
        'origination_channel',
        'batch_date',
        'batch_hour'
    )

# Union all resolved OneView records
oneview_resolved = oneview_customer \
    .union(oneview_points_resolved) \
    .union(oneview_loan_resolved) \
    .filter(col('customer_uuid').isNotNull())

print(f"OneView resolved rows: {oneview_resolved.count()}")

# --------------------------------------------------------
# STEP 4 — JOIN ALL THREE SOURCES
# Left join — preserve all Splunk customers
# even if no OneView or Snowflake match
# --------------------------------------------------------

# Customer master from Snowflake
customer_master = snowflake_df.select(
    'customer_uuid',
    'card_type',
    'prime_member_flag',
    'account_open_date',
    'points_balance_snapshot',
    'trailing_90d_amazon_spend',
    'trailing_90d_amazon_orders'
)

unified_df = splunk_aggregated \
    .join(
        oneview_resolved,
        on=['customer_uuid', 'batch_date', 'batch_hour'],
        how='left'
    ) \
    .join(
        customer_master,
        on='customer_uuid',
        how='left'
    )

# --------------------------------------------------------
# STEP 5 — NORMALIZE SCHEMA
# Fill nulls per business rules
# Customers with no OneView record get defaults
# --------------------------------------------------------
unified_df = unified_df \
    .withColumn(
        'product_type',
        coalesce(col('product_type'), lit('UNKNOWN'))
    ) \
    .withColumn(
        'origination_type',
        coalesce(col('origination_type'), lit('UNKNOWN'))
    ) \
    .withColumn(
        'total_redemption_amount',
        coalesce(col('total_redemption_amount'), lit(0.0))
    ) \
    .withColumn(
        'balance_enquiry_count',
        coalesce(col('balance_enquiry_count'), lit(0))
    ) \
    .withColumn(
        'trailing_90d_amazon_spend',
        coalesce(col('trailing_90d_amazon_spend'), lit(0.0))
    )

print(f"Unified feature table rows: {unified_df.count()}")

# --------------------------------------------------------
# STEP 6 — WRITE UNIFIED FEATURE TABLE TO S3
# --------------------------------------------------------
output_path = (
    f"{args['s3_output_path']}"
    f"/date={batch_date}"
    f"/hour={batch_hour}"
)

unified_df \
    .coalesce(10) \
    .write \
    .mode('overwrite') \
    .parquet(output_path)

print(f"Unified feature table written to: {output_path}")

job.commit()
```

---

## 5. PySpark Feature Engineering — EMR Job

```python
import sys
from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    col, avg, sum, count, max, min,
    datediff, current_date, lit,
    when, coalesce, lag, stddev
)
from pyspark.sql.window import Window
import argparse

# --------------------------------------------------------
# INIT SPARK SESSION
# Reads Glue Data Catalog
# --------------------------------------------------------
spark = SparkSession.builder \
    .appName("cobrand-feature-engineering") \
    .config(
        "hive.metastore.client.factory.class",
        "com.amazonaws.glue.catalog.metastore"
        ".AWSGlueDataCatalogHiveClientFactory"
    ) \
    .enableHiveSupport() \
    .getOrCreate()

parser = argparse.ArgumentParser()
parser.add_argument('--batch_date')
parser.add_argument('--batch_hour')
parser.add_argument('--s3_unified_path')
parser.add_argument('--s3_output_path')
parser.add_argument('--lookback_days', default=90)
args = parser.parse_args()

batch_date    = args.batch_date
batch_hour    = int(args.batch_hour)
lookback_days = int(args.lookback_days)

# --------------------------------------------------------
# READ UNIFIED FEATURE TABLE
# Current hour partition
# --------------------------------------------------------
unified_df = spark.read.parquet(
    f"{args.s3_unified_path}"
    f"/date={batch_date}"
    f"/hour={batch_hour}"
)

# --------------------------------------------------------
# READ HISTORICAL DATA FOR ROLLING FEATURES
# Last 90 days of unified feature table
# --------------------------------------------------------
historical_df = spark.read.parquet(
    args.s3_unified_path
).filter(
    datediff(
        lit(batch_date).cast('date'),
        col('batch_date').cast('date')
    ).between(0, lookback_days)
)

# --------------------------------------------------------
# FEATURE 1 — ROLLING REDEMPTION AGGREGATES
# 30, 60, 90 day windows
# --------------------------------------------------------
rolling_features = historical_df \
    .groupBy('customer_uuid') \
    .agg(
        # 30 day redemption features
        sum(
            when(
                datediff(
                    lit(batch_date).cast('date'),
                    col('batch_date').cast('date')
                ) <= 30,
                col('total_redemption_amount')
            )
        ).alias('redemption_amount_30d'),

        count(
            when(
                datediff(
                    lit(batch_date).cast('date'),
                    col('batch_date').cast('date')
                ) <= 30,
                col('redemption_count')
            )
        ).alias('redemption_count_30d'),

        # 60 day redemption features
        sum(
            when(
                datediff(
                    lit(batch_date).cast('date'),
                    col('batch_date').cast('date')
                ) <= 60,
                col('total_redemption_amount')
            )
        ).alias('redemption_amount_60d'),

        # 90 day redemption features
        sum('total_redemption_amount')
         .alias('redemption_amount_90d'),
        count('redemption_count')
         .alias('redemption_count_90d'),

        # Balance enquiry features
        sum('balance_enquiry_count')
         .alias('balance_enquiry_count_90d'),
        avg('balance_enquiry_count')
         .alias('avg_hourly_balance_enquiry_90d'),

        # Points earn velocity
        avg('latest_points_balance')
         .alias('avg_points_balance_90d'),
        max('latest_points_balance')
         .alias('max_points_balance_90d'),

        # Amazon spend features
        sum('trailing_90d_amazon_spend')
         .alias('amazon_spend_90d'),
        avg('trailing_90d_amazon_orders')
         .alias('avg_amazon_orders_90d')
    )

# --------------------------------------------------------
# FEATURE 2 — RECENCY FEATURES
# Days since last redemption
# Days since last balance enquiry
# --------------------------------------------------------
recency_features = historical_df \
    .filter(col('redemption_count') > 0) \
    .groupBy('customer_uuid') \
    .agg(
        min(
            datediff(
                lit(batch_date).cast('date'),
                col('batch_date').cast('date')
            )
        ).alias('days_since_last_redemption')
    )

enquiry_recency = historical_df \
    .filter(col('balance_enquiry_count') > 0) \
    .groupBy('customer_uuid') \
    .agg(
        min(
            datediff(
                lit(batch_date).cast('date'),
                col('batch_date').cast('date')
            )
        ).alias('days_since_last_balance_enquiry')
    )

# --------------------------------------------------------
# FEATURE 3 — ACTIVATION STATUS FLAGS
# Never activated vs lapsed vs active
# --------------------------------------------------------
activation_features = historical_df \
    .groupBy('customer_uuid') \
    .agg(
        max('redemption_count').alias('ever_redeemed'),
        sum('redemption_count').alias('total_redemptions_90d')
    ) \
    .withColumn(
        'activation_status',
        when(col('ever_redeemed') == 0, 'NEVER_ACTIVATED')
        .when(col('total_redemptions_90d') == 0, 'LAPSED')
        .otherwise('ACTIVE')
    )

# --------------------------------------------------------
# FEATURE 4 — SEASONAL FLAG
# Is this batch running during peak season
# Prime Day, Black Friday, Holiday window
# --------------------------------------------------------
peak_season_dates = [
    '2024-07-16', '2024-07-17',  # Prime Day
    '2024-11-29', '2024-12-02',  # Black Friday / Cyber Monday
]
is_peak_season = 1 if batch_date in peak_season_dates else 0

# --------------------------------------------------------
# JOIN ALL FEATURES TO CURRENT HOUR BASE
# --------------------------------------------------------
feature_df = unified_df \
    .join(rolling_features,  on='customer_uuid', how='left') \
    .join(recency_features,  on='customer_uuid', how='left') \
    .join(enquiry_recency,   on='customer_uuid', how='left') \
    .join(activation_features, on='customer_uuid', how='left') \
    .withColumn('is_peak_season', lit(is_peak_season)) \
    .withColumn('batch_date', lit(batch_date)) \
    .withColumn('batch_hour', lit(batch_hour))

# --------------------------------------------------------
# FILL NULLS — COLD START CUSTOMERS
# Customers with no historical activity
# --------------------------------------------------------
feature_df = feature_df \
    .fillna(0, subset=[
        'redemption_amount_30d',
        'redemption_amount_60d',
        'redemption_amount_90d',
        'redemption_count_30d',
        'redemption_count_90d',
        'balance_enquiry_count_90d',
        'amazon_spend_90d'
    ]) \
    .fillna(-1, subset=[
        'days_since_last_redemption',
        'days_since_last_balance_enquiry'
    ]) \
    .fillna('NEVER_ACTIVATED', subset=['activation_status'])

print(f"Final feature table rows: {feature_df.count()}")
print(f"Peak season flag: {is_peak_season}")

# --------------------------------------------------------
# WRITE ENGINEERED FEATURE TABLE TO S3
# --------------------------------------------------------
output_path = (
    f"{args.s3_output_path}"
    f"/date={batch_date}"
    f"/hour={batch_hour}"
)

feature_df \
    .coalesce(10) \
    .write \
    .mode('overwrite') \
    .parquet(output_path)

print(f"Feature table written to: {output_path}")

spark.stop()
```

---

## 6. PSI Monitoring — Post Feature Engineering

Population Stability Index (PSI) is a statistical metric used to detect feature/data drift
PSI
KL divergence
Jensen-Shannon divergence
Wasserstein distance
categorical distribution changes

```python
import sys
import boto3
import numpy as np
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, lit, count
import json

spark = SparkSession.builder \
    .appName("psi-feature-monitoring") \
    .getOrCreate()

sns_client = boto3.client('sns')

# --------------------------------------------------------
# LOAD CURRENT AND BASELINE FEATURE TABLES
# --------------------------------------------------------
current_df  = spark.read.parquet(
    f"s3://features/engineered/date={batch_date}/hour={batch_hour}"
)
baseline_df = spark.read.parquet(
    f"s3://features/engineered/baseline/"
)

# --------------------------------------------------------
# PSI CALCULATION
# Compares current vs baseline distribution
# PSI < 0.1  — no significant change
# PSI 0.1-0.2 — moderate change, monitor
# PSI > 0.2  — significant change, alert
# --------------------------------------------------------
def compute_psi(current, baseline, column, bins=10):
    """
    Computes Population Stability Index
    between current and baseline distributions
    for a given numeric column.
    """
    current_vals  = [
        row[column] for row in
        current.select(column)
               .filter(col(column).isNotNull())
               .collect()
    ]
    baseline_vals = [
        row[column] for row in
        baseline.select(column)
                .filter(col(column).isNotNull())
                .collect()
    ]

    # Compute bin edges from baseline
    bin_edges = np.percentile(
        baseline_vals,
        np.linspace(0, 100, bins + 1)
    )
    bin_edges[0]  = -np.inf
    bin_edges[-1] =  np.inf

    # Compute distributions
    baseline_counts, _ = np.histogram(baseline_vals, bin_edges)
    current_counts, _  = np.histogram(current_vals,  bin_edges)

    # Convert to proportions
    baseline_pct = baseline_counts / len(baseline_vals)
    current_pct  = current_counts  / len(current_vals)

    # Avoid division by zero
    baseline_pct = np.where(baseline_pct == 0, 0.0001, baseline_pct)
    current_pct  = np.where(current_pct  == 0, 0.0001, current_pct)

    # PSI formula
    psi = np.sum(
        (current_pct - baseline_pct) *
        np.log(current_pct / baseline_pct)
    )
    return round(float(psi), 4)

# --------------------------------------------------------
# MONITOR KEY FEATURES
# --------------------------------------------------------
monitored_features = [
    'total_redemption_amount',
    'balance_enquiry_count',
    'redemption_amount_30d',
    'redemption_amount_90d',
    'latest_points_balance',
    'days_since_last_redemption',
    'amazon_spend_90d'
]

PSI_THRESHOLD = 0.2
alerts = []

for feature in monitored_features:
    psi = compute_psi(
        current_df,
        baseline_df,
        feature
    )
    print(f"PSI {feature}: {psi}")

    if psi > PSI_THRESHOLD:
        alerts.append(
            f"PSI ALERT — {feature}: "
            f"{psi} exceeds threshold {PSI_THRESHOLD}"
        )

# --------------------------------------------------------
# PUBLISH ALERTS IF ANY FEATURES DRIFTED
# --------------------------------------------------------
if alerts:
    sns_client.publish(
        TopicArn='arn:aws:sns:us-east-1:123:pipeline-alerts',
        Subject=f"Feature Drift Detected — {batch_date} {batch_hour}",
        Message="\n".join(alerts)
    )
    print(f"PSI alerts published: {len(alerts)}")
else:
    print("All PSI checks passed — no significant drift detected")

spark.stop()
```

---

## 7. Terraform — Step Functions State Machine

```hcl
# --------------------------------------------------------
# STEP FUNCTIONS STATE MACHINE
# Cobrand Shop With Points hourly pipeline
# --------------------------------------------------------
resource "aws_sfn_state_machine" "cobrand_pipeline" {
  name     = "cobrand-shop-with-points-pipeline"
  role_arn = aws_iam_role.step_functions_role.arn

  definition = jsonencode({
    Comment = "Chase cobrand Shop with Points hourly pipeline"
    StartAt = "IngestInParallel"
    States = {

      # PARALLEL — Splunk and OneView run simultaneously
      IngestInParallel = {
        Type = "Parallel"
        Branches = [
          {
            StartAt = "RunSplunkGlueJob"
            States = {
              RunSplunkGlueJob = {
                Type     = "Task"
                Resource = "arn:aws:states:::glue:startJobRun.sync"
                Parameters = {
                  JobName = "splunk-shop-with-points-ingestion"
                  Arguments = {
                    "--batch_date.$" = "$.batch_date"
                    "--batch_hour.$" = "$.batch_hour"
                  }
                }
                Retry = [{
                  ErrorEquals   = ["States.ALL"]
                  IntervalSeconds = 30
                  MaxAttempts   = 3
                  BackoffRate   = 2
                }]
                Catch = [{
                  ErrorEquals = ["States.ALL"]
                  Next        = "AlertOnFailure"
                }]
                End = true
              }
            }
          },
          {
            StartAt = "RunOneViewGlueJob"
            States = {
              RunOneViewGlueJob = {
                Type     = "Task"
                Resource = "arn:aws:states:::glue:startJobRun.sync"
                Parameters = {
                  JobName = "oneview-originations-ingestion"
                  Arguments = {
                    "--batch_date.$" = "$.batch_date"
                    "--batch_hour.$" = "$.batch_hour"
                  }
                }
                Retry = [{
                  ErrorEquals     = ["States.ALL"]
                  IntervalSeconds = 30
                  MaxAttempts     = 3
                  BackoffRate     = 2
                }]
                Catch = [{
                  ErrorEquals = ["States.ALL"]
                  Next        = "AlertOnFailure"
                }]
                End = true
              }
            }
          }
        ]
        Next = "RunDataQualityCheck"
      }

      # DQ CHECK — validates landing zone before unification
      RunDataQualityCheck = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName = "dq-check-ingestion-layer"
          Arguments = {
            "--batch_date.$" = "$.batch_date"
            "--batch_hour.$" = "$.batch_hour"
          }
        }
        Retry = [{
          ErrorEquals     = ["States.ALL"]
          IntervalSeconds = 15
          MaxAttempts     = 1
        }]
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "AlertOnFailure"
        }]
        Next = "RunUnificationGlueJob"
      }

      # UNIFICATION — joins all three sources
      RunUnificationGlueJob = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName = "cobrand-unification-feature-table"
          Arguments = {
            "--batch_date.$" = "$.batch_date"
            "--batch_hour.$" = "$.batch_hour"
          }
        }
        Retry = [{
          ErrorEquals     = ["States.ALL"]
          IntervalSeconds = 30
          MaxAttempts     = 3
          BackoffRate     = 2
        }]
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "AlertOnFailure"
        }]
        Next = "RunEMRFeatureEngineering"
      }

      # EMR — PySpark feature engineering
      RunEMRFeatureEngineering = {
        Type     = "Task"
        Resource = "arn:aws:states:::emr:addStep.sync"
        Parameters = {
          ClusterId."$" = "$.emr_cluster_id"
          Step = {
            Name            = "cobrand-feature-engineering"
            ActionOnFailure = "CONTINUE"
            HadoopJarStep = {
              Jar  = "command-runner.jar"
              Args = [
                "spark-submit",
                "--deploy-mode", "cluster",
                "s3://scripts/emr/feature_engineering.py",
                "--batch_date", "$.batch_date",
                "--batch_hour", "$.batch_hour"
              ]
            }
          }
        }
        Retry = [{
          ErrorEquals     = ["States.ALL"]
          IntervalSeconds = 60
          MaxAttempts     = 2
          BackoffRate     = 2
        }]
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "AlertOnFailure"
        }]
        Next = "ValidateOutput"
      }

      # OUTPUT VALIDATION
      ValidateOutput = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName = "output-validation-psi-check"
          Arguments = {
            "--batch_date.$" = "$.batch_date"
            "--batch_hour.$" = "$.batch_hour"
          }
        }
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "AlertOnFailure"
        }]
        Next = "NotifyDownstream"
      }

      # NOTIFY DOWNSTREAM SYSTEMS
      NotifyDownstream = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = "arn:aws:sns:us-east-1:123:pipeline-complete"
          Message  = "Cobrand pipeline completed — scores ready"
        }
        End = true
      }

      # ALERT ON ANY FAILURE
      AlertOnFailure = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = "arn:aws:sns:us-east-1:123:pipeline-alerts"
          Message  = "Cobrand pipeline FAILED — check CloudWatch"
        }
        End = true
      }
    }
  })

  tags = {
    Project     = "cobrand-shop-with-points"
    Environment = "production"
    Owner       = "ml-engineering"
    ManagedBy   = "terraform"
  }
}

# --------------------------------------------------------
# IAM ROLE — STEP FUNCTIONS EXECUTION
# Least privilege — only what pipeline needs
# --------------------------------------------------------
resource "aws_iam_role" "step_functions_role" {
  name = "cobrand-step-functions-execution-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "states.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "step_functions_policy" {
  name = "cobrand-step-functions-policy"
  role = aws_iam_role.step_functions_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["glue:StartJobRun", "glue:GetJobRun"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["emr:AddJobFlowSteps", "emr:DescribeStep"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["sns:Publish"]
        Resource = [
          "arn:aws:sns:us-east-1:123:pipeline-complete",
          "arn:aws:sns:us-east-1:123:pipeline-alerts"
        ]
      }
    ]
  })
}
```

---

## Summary — What Each Snippet Covers

| Snippet | File | What It Demonstrates |
|---|---|---|
| 1 | `splunk_ingestion.py` | Splunk SDK, dedup, S3 landing, bookmark |
| 2 | `oneview_ingestion.py` | REST API, retry logic, nested JSON flattening, S3 landing |
| 3 | `dq_check.py` | Row count, null rate, value range, SNS alerting, fail fast |
| 4 | `unification_job.py` | Aggregation, UUID resolution, three-way join, null fill |
| 5 | `feature_engineering.py` | Rolling windows, recency, activation status, cold start |
| 6 | `psi_monitoring.py` | Distribution monitoring, drift detection, SNS alerting |
| 7 | `main.tf` | Terraform state machine, parallel states, IAM least privilege |

---

Ready for your next prompt.
