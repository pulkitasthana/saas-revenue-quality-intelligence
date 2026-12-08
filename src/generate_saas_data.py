import os
import numpy as np
import pandas as pd


def generate_saas_bronze_data(out_dir: str = "data/bronze", seed: int = 42) -> None:
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(seed)

    months = pd.date_range("2024-04-01", "2026-03-01", freq="MS")

    plans_df = pd.DataFrame([
        {
            "plan_id": "PLN01",
            "plan_name": "Starter",
            "per_seat_price_usd": 45.0,
            "base_platform_fee_usd": 150.0,
            "gross_margin_pct": 76.0,
        },
        {
            "plan_id": "PLN02",
            "plan_name": "Growth",
            "per_seat_price_usd": 75.0,
            "base_platform_fee_usd": 450.0,
            "gross_margin_pct": 81.5,
        },
        {
            "plan_id": "PLN03",
            "plan_name": "Enterprise",
            "per_seat_price_usd": 115.0,
            "base_platform_fee_usd": 1200.0,
            "gross_margin_pct": 86.0,
        },
    ])
    plans_map = plans_df.set_index("plan_id").to_dict("index")

    segments = ["SMB", "Mid-Market", "Enterprise"]
    segment_probs = [0.55, 0.30, 0.15]
    industries = ["FinTech", "E-Commerce", "HealthTech", "Logistics", "EdTech", "Manufacturing"]
    regions = ["North America", "EMEA", "APAC", "India"]
    region_probs = [0.42, 0.26, 0.17, 0.15]

    noisy_channels = [
        "Inbound Organic", "inbound organic", "Inbound-Organic",
        "Paid Search", "paid_search",
        "Outbound SDR", "outbound sdr",
        "Partner Referral", "Partner"
    ]

    customer_rows = []
    active_state = {}
    cust_counter = 1

    for m_idx, m_date in enumerate(months):
        new_count = int(rng.integers(78, 108) + m_idx * 1.1)
        for _ in range(new_count):
            cust_id = f"CUST{cust_counter:05d}"
            cust_counter += 1

            seg = str(rng.choice(segments, p=segment_probs))
            ind = str(rng.choice(industries))
            reg = str(rng.choice(regions, p=region_probs))
            chan = str(rng.choice(noisy_channels))

            if seg == "SMB":
                plan_id = str(rng.choice(["PLN01", "PLN02"], p=[0.78, 0.22]))
                seats = int(rng.integers(3, 14))
                billing_cycle = str(rng.choice(["Monthly", "Annual"], p=[0.68, 0.32]))
            elif seg == "Mid-Market":
                plan_id = str(rng.choice(["PLN02", "PLN03"], p=[0.75, 0.25]))
                seats = int(rng.integers(15, 48))
                billing_cycle = str(rng.choice(["Monthly", "Annual"], p=[0.32, 0.68]))
            else:
                plan_id = str(rng.choice(["PLN02", "PLN03"], p=[0.20, 0.80]))
                seats = int(rng.integers(50, 145))
                billing_cycle = str(rng.choice(["Monthly", "Annual"], p=[0.10, 0.90]))

            if rng.random() < 0.18:
                discount_pct = round(float(rng.uniform(0.25, 0.38)), 4)
            else:
                discount_pct = round(float(rng.choice([0.0, 0.05, 0.10, 0.15], p=[0.35, 0.25, 0.25, 0.15])), 4)

            customer_rows.append({
                "customer_id": cust_id,
                "company_name": f"Account_{cust_counter:05d}_{ind[:3].upper()}",
                "segment": seg,
                "industry": ind,
                "region": reg,
                "acquisition_channel": chan,
                "billing_cycle": billing_cycle,
                "signup_month": m_date.strftime("%Y-%m-%d"),
            })

            active_state[cust_id] = {
                "segment": seg,
                "billing_cycle": billing_cycle,
                "signup_month": m_date,
                "plan_id": plan_id,
                "seats": seats,
                "discount_pct": discount_pct,
                "status": "active",
                "churned_months": 0,
            }

    customers_df = pd.DataFrame(customer_rows)
    dup_custs = customers_df.sample(n=25, random_state=seed)
    bronze_customers = pd.concat([customers_df, dup_custs], ignore_index=True)

    sub_rows = []
    gtm_rows = []

    for m_date in months:
        m_str = m_date.strftime("%Y-%m-%d")
        new_signups_by_seg = {"SMB": 0, "Mid-Market": 0, "Enterprise": 0}

        for cust_id, st in active_state.items():
            if st["signup_month"] > m_date:
                continue

            seg = st["segment"]
            is_annual = st["billing_cycle"] == "Annual"

            if st["signup_month"] == m_date:
                new_signups_by_seg[seg] += 1
            elif st["status"] == "active":
                if seg == "SMB":
                    churn_prob = 0.019 if is_annual else 0.044
                    exp_prob = 0.09
                    con_prob = 0.06
                elif seg == "Mid-Market":
                    churn_prob = 0.011 if is_annual else 0.025
                    exp_prob = 0.14
                    con_prob = 0.05
                else:
                    churn_prob = 0.006 if is_annual else 0.014
                    exp_prob = 0.18
                    con_prob = 0.04

                roll = rng.random()
                if roll < churn_prob:
                    st["status"] = "churned"
                    st["churned_months"] = 1
                    continue
                elif roll < churn_prob + exp_prob:
                    seat_bump = max(1, int(round(st["seats"] * rng.uniform(0.15, 0.35))))
                    st["seats"] += seat_bump
                    if st["plan_id"] == "PLN01" and st["seats"] >= 15:
                        st["plan_id"] = "PLN02"
                    elif st["plan_id"] == "PLN02" and st["seats"] >= 50:
                        st["plan_id"] = "PLN03"
                elif roll < churn_prob + exp_prob + con_prob:
                    seat_drop = max(1, int(round(st["seats"] * rng.uniform(0.10, 0.25))))
                    st["seats"] = max(1, st["seats"] - seat_drop)
                    if rng.random() < 0.35:
                        st["discount_pct"] = round(min(0.42, st["discount_pct"] + 0.05), 4)
            else:
                st["churned_months"] += 1
                if st["churned_months"] >= 2 and rng.random() < 0.014:
                    st["status"] = "active"
                    st["churned_months"] = 0
                else:
                    continue

            plan_info = plans_map[st["plan_id"]]
            list_mrr = round(
                plan_info["base_platform_fee_usd"] + st["seats"] * plan_info["per_seat_price_usd"],
                2,
            )
            net_mrr = round(list_mrr * (1.0 - st["discount_pct"]), 2)

            usage_score = int(np.clip(
                rng.normal(76 if st["discount_pct"] < 0.20 else 64, 14),
                15, 100
            ))
            support_tickets = int(rng.poisson(1.2 if seg == "SMB" else (2.4 if seg == "Mid-Market" else 3.8)))

            sub_rows.append({
                "snapshot_month": m_str,
                "customer_id": cust_id,
                "plan_id": st["plan_id"],
                "seats": st["seats"],
                "list_mrr_usd": list_mrr,
                "discount_pct": st["discount_pct"],
                "net_mrr_usd": net_mrr,
                "usage_score": usage_score,
                "support_tickets": support_tickets,
            })

        cac_per_logo = {"SMB": 2400.0, "Mid-Market": 9500.0, "Enterprise": 28000.0}
        for seg in segments:
            logos = max(1, new_signups_by_seg[seg])
            total_cac = logos * cac_per_logo[seg] * float(rng.uniform(0.90, 1.12))
            mkt_spend = round(total_cac * 0.45, 2)
            sales_spend = round(total_cac * 0.55, 2)
            cs_spend = round(total_cac * 0.22, 2)
            gtm_rows.append({
                "month_date": m_str,
                "segment": seg,
                "marketing_spend_usd": mkt_spend,
                "sales_spend_usd": sales_spend,
                "cs_support_spend_usd": cs_spend,
            })

    subs_df = pd.DataFrame(sub_rows)
    dup_subs = subs_df.sample(n=45, random_state=seed)
    bronze_subs = pd.concat([subs_df, dup_subs], ignore_index=True)
    gtm_df = pd.DataFrame(gtm_rows)

    plans_df.to_csv(os.path.join(out_dir, "bronze_plans.csv"), index=False)
    bronze_customers.to_csv(os.path.join(out_dir, "bronze_customers.csv"), index=False)
    bronze_subs.to_csv(os.path.join(out_dir, "bronze_subscriptions_monthly.csv"), index=False)
    gtm_df.to_csv(os.path.join(out_dir, "bronze_gtm_spend.csv"), index=False)

    print(f"[OK] Bronze SaaS data generated in '{out_dir}/':")
    print(f"     - bronze_customers.csv: {len(bronze_customers):,} rows (incl. duplicates)")
    print(f"     - bronze_subscriptions_monthly.csv: {len(bronze_subs):,} rows (incl. duplicates)")
    print(f"     - bronze_gtm_spend.csv: {len(gtm_df):,} rows")


if __name__ == "__main__":
    generate_saas_bronze_data()