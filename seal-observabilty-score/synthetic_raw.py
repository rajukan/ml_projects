import numpy as np
import pandas as pd
# Set random seed for reproducibility
np.random.seed(42)
n_seals = 1000

# Generate sample data
seal_ids = [f"SEAL_{i:06d}" for i in range(1000, 2000)]

data = {
    'seal_id': seal_ids,

    # Incidents
    'p1_count_30d': np.random.poisson(0.2, n_seals),
    'p2_count_30d': np.random.poisson(0.5, n_seals),
    'p3_p4_count_30d': np.random.poisson(3, n_seals),

    # Downtime (minutes)
    'total_downtime_minutes_30d': np.random.exponential(30, n_seals).astype(int),
    'max_downtime_single_incident': np.random.exponential(15, n_seals).astype(int),

    # Customer Impact
    'total_customer_impact_30d': np.random.poisson(100, n_seals),
    'total_financial_loss_30d': np.random.exponential(10000, n_seals).astype(int),
    'has_financial_impact': np.random.binomial(1, 0.3, n_seals),

    # SLO
    'slo_count': np.random.poisson(5, n_seals),
    'slo_breaches_30d': np.random.poisson(0.8, n_seals),
    'critical_slo_breaches': np.random.poisson(0.2, n_seals),

    # APM
    'apm_onboarded': np.random.binomial(1, 0.7, n_seals),
    'services_instrumented': np.random.poisson(3, n_seals),
    'apm_alerts_30d': np.random.poisson(10, n_seals),

    # Farm Breaks
    'v1_count_30d': np.random.poisson(0.1, n_seals),
    'v2_count_30d': np.random.poisson(0.3, n_seals),
    'v3_count_30d': np.random.poisson(0.5, n_seals),
    'v4_v5_count_30d': np.random.poisson(2, n_seals),
    'open_vulnerabilities_total': np.random.poisson(5, n_seals),

    # Application
    'app_count': np.random.poisson(8, n_seals) + 1,
    'mission_critical': np.random.binomial(1, 0.4, n_seals),
    'customer_facing_pct': np.random.uniform(0, 1, n_seals),

    # Repo
    'repo_count': np.random.poisson(10, n_seals) + 1,

    # Cloud
    'hosting_public': np.random.binomial(1, 0.3, n_seals),
    'hosting_private': np.random.binomial(1, 0.5, n_seals),
    'hosting_hybrid': np.random.binomial(1, 0.2, n_seals),

    # Onboarding
    'days_since_onboarded': np.random.randint(30, 1095, n_seals),
    'activity_in_last_30d': np.random.binomial(1, 0.8, n_seals),
}

df = pd.DataFrame(data)

df.to_csv("seal_raw.csv",index=False)
