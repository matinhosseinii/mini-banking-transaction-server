from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_schema_has_per_group_dedup_and_numeric_money() -> None:
    schema = ROOT.joinpath("db/schema.sql").read_text()
    assert "PRIMARY KEY (group_id, event_id)" in schema
    assert "numeric(20,2)" in schema
    assert "analytics_accounts" in schema
    assert "fraud_results" in schema


def test_kafka_manifest_is_single_kraft_broker_with_pvc() -> None:
    manifest = ROOT.joinpath("k8s/kafka.yaml").read_text()
    assert "replicas: 1" in manifest
    assert "KAFKA_PROCESS_ROLES" in manifest
    assert "broker,controller" in manifest
    assert "volumeClaimTemplates" in manifest
    assert "apache/kafka:4.4.0" in manifest


def test_topic_job_declares_three_partitions() -> None:
    jobs = ROOT.joinpath("k8s/jobs.yaml").read_text()
    assert "--topic financial-events" in jobs
    assert "--partitions 3" in jobs
