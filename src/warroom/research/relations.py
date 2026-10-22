"""Pre-specified, time-aware relation analysis with OOS and stability checks."""

from __future__ import annotations

from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal, Sequence

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, model_validator
from scipy.stats import spearmanr

from .contracts import (
    CheckStatus,
    DerivedMetric,
    MetricPoint,
    ResearchModel,
    Unit,
    ValueStatus,
)


class RelationAnalysisError(ValueError):
    """Raised for an invalid relation specification or unsafe data alignment."""


class RelationPoint(ResearchModel):
    """One transformed input value together with the time it became knowable."""

    series_id: str
    period: date
    available_at: datetime
    value: float
    frequency: Literal["daily", "monthly", "quarterly"]
    fact_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_available_at(self) -> RelationPoint:
        if self.available_at.tzinfo is None or self.available_at.utcoffset() is None:
            raise ValueError("available_at must include a timezone")
        if not np.isfinite(self.value):
            raise ValueError("Relation values must be finite")
        return self


class RelationSpec(ResearchModel):
    """A hypothesis registered before looking for a high correlation."""

    relation_id: str
    x_series_id: str
    y_series_id: str
    economic_hypothesis: str
    x_transform: Literal["difference", "return", "growth", "level"]
    y_transform: Literal["difference", "return", "growth", "level"]
    alignment: Literal["economic_period", "predictive_available_at"]
    lags: tuple[int, ...] = (0,)
    rolling_window: int = Field(default=36, ge=3)
    min_samples: int = Field(default=60, ge=3)
    train_size: int = Field(default=120, ge=3)
    test_size: int = Field(default=24, ge=1)
    bootstrap_samples: int = Field(default=400, ge=100, le=10_000)
    block_length: int = Field(default=6, ge=1)
    seed: int = Field(default=17, ge=0)
    multiple_tests_count: int = Field(default=1, ge=1)
    level_stationarity_reviewed: bool = False

    @model_validator(mode="after")
    def validate_spec(self) -> RelationSpec:
        if not self.lags or min(self.lags) < 0:
            raise ValueError("lags must contain non-negative X_(t-k) lags")
        if "level" in {self.x_transform, self.y_transform} and not self.level_stationarity_reviewed:
            raise ValueError("level relations require an explicit stationarity review")
        return self


class OosComparison(ResearchModel):
    """Time-ordered prediction performance against a naive prior-value baseline."""

    train_samples: int
    test_samples: int
    model_rmse: float
    baseline_rmse: float
    improves_baseline: bool


class RelationResult(ResearchModel):
    """Descriptive and predictive diagnostics without a causal conclusion."""

    relation_id: str
    lag: int
    status: CheckStatus
    sample_count: int = 0
    pearson: float | None = None
    spearman: float | None = None
    slope: float | None = None
    intercept: float | None = None
    bootstrap_ci: tuple[float, float] | None = None
    rolling_sign_stability: float | None = None
    oos: OosComparison | None = None
    input_fact_ids: tuple[str, ...] = ()
    caveats: tuple[str, ...] = ()
    unavailable_reason: str | None = None


def estimate_relation(
    x_points: Sequence[RelationPoint],
    y_points: Sequence[RelationPoint],
    spec: RelationSpec,
) -> tuple[RelationResult, ...]:
    """Estimate only the registered lags, retaining leakage and sample diagnostics.

    Bootstrap intervals use moving blocks, which preserves short-run serial dependence
    better than an independent-observation resample. They remain uncertainty summaries,
    not causal evidence or p-values.
    """

    x_frequency = _validate_series(x_points, spec.x_series_id)
    y_frequency = _validate_series(y_points, spec.y_series_id)
    if x_frequency != y_frequency:
        raise RelationAnalysisError("Relation inputs must have the same declared frequency")
    x_by_period = {point.period: point for point in x_points}
    ordered_y = sorted(y_points, key=lambda point: point.period)
    results: list[RelationResult] = []
    for lag in spec.lags:
        pairs = _align_pairs(x_by_period, ordered_y, lag, spec.alignment, x_frequency)
        fact_ids = tuple(
            dict.fromkeys(fid for pair in pairs for point in pair for fid in point.fact_ids)
        )
        if len(pairs) < spec.min_samples:
            results.append(
                RelationResult(
                    relation_id=spec.relation_id,
                    lag=lag,
                    status=CheckStatus.UNAVAILABLE,
                    sample_count=len(pairs),
                    input_fact_ids=fact_ids,
                    unavailable_reason=f"requires {spec.min_samples} aligned observations",
                )
            )
            continue
        x = np.asarray([left.value for left, _ in pairs], dtype=float)
        y = np.asarray([right.value for _, right in pairs], dtype=float)
        pearson = float(np.corrcoef(x, y)[0, 1])
        spearman = float(spearmanr(x, y).statistic)
        slope, intercept = _ols(x, y)
        interval = _moving_block_bootstrap_ci(
            x,
            y,
            samples=spec.bootstrap_samples,
            block_length=spec.block_length,
            seed=spec.seed + lag,
        )
        stability = _rolling_sign_stability(x, y, spec.rolling_window)
        oos = _walk_forward_oos(x, y, spec)
        caveats = [
            "관계는 기술적·예측적 진단이며 인과관계나 매매 추천이 아니다.",
            "동시 사건, 공통 충격, 잔차의 시계열 의존성은 별도 검토가 필요하다.",
        ]
        if spec.multiple_tests_count > 1:
            caveats.append(
                f"사전 등록된 탐색 수 {spec.multiple_tests_count}건 중 하나이며 "
                "다중검정 보정이 필요하다."
            )
        if stability is not None and stability < 0.75:
            caveats.append("rolling window의 관계 부호가 불안정하다.")
        if oos is not None and not oos.improves_baseline:
            caveats.append("단순 직전값 기준모형 대비 OOS 개선이 없다.")
        results.append(
            RelationResult(
                relation_id=spec.relation_id,
                lag=lag,
                status=CheckStatus.PASSED,
                sample_count=len(pairs),
                pearson=pearson,
                spearman=spearman,
                slope=slope,
                intercept=intercept,
                bootstrap_ci=interval,
                rolling_sign_stability=stability,
                oos=oos,
                input_fact_ids=fact_ids,
                caveats=tuple(caveats),
            )
        )
    return tuple(results)


def rolling_relation_metrics(
    x_points: Sequence[RelationPoint],
    y_points: Sequence[RelationPoint],
    spec: RelationSpec,
    *,
    calculated_at: datetime | None = None,
) -> tuple[DerivedMetric, ...]:
    """Create chart-ready rolling-correlation metrics from the registered relation only."""

    x_frequency = _validate_series(x_points, spec.x_series_id)
    y_frequency = _validate_series(y_points, spec.y_series_id)
    if x_frequency != y_frequency:
        raise RelationAnalysisError("Relation inputs must have the same declared frequency")
    x_by_period = {point.period: point for point in x_points}
    ordered_y = sorted(y_points, key=lambda point: point.period)
    now = calculated_at or datetime.now(UTC)
    metrics: list[DerivedMetric] = []
    for lag in spec.lags:
        pairs = _align_pairs(x_by_period, ordered_y, lag, spec.alignment, x_frequency)
        all_fact_ids = tuple(
            dict.fromkeys(fact_id for pair in pairs for point in pair for fact_id in point.fact_ids)
        )
        if len(pairs) < spec.rolling_window:
            metrics.append(
                DerivedMetric(
                    metric_id=f"relation:{spec.relation_id}:lag{lag}:rolling_correlation",
                    entity_id=f"relation:{spec.relation_id}",
                    input_entity_ids=(f"relation:{spec.relation_id}",),
                    unit=Unit.RATIO,
                    value_status=ValueStatus.UNKNOWN,
                    input_fact_ids=all_fact_ids or (f"relation:{spec.relation_id}:no_input",),
                    formula_version="s4-relation-v1",
                    calculated_at=now,
                    name=f"{spec.relation_id} rolling correlation (lag {lag})",
                    transformation="rolling_correlation",
                    sample_count=len(pairs),
                    window=spec.rolling_window,
                    check_status=CheckStatus.UNAVAILABLE,
                    unavailable_reason=(
                        "insufficient aligned observations for rolling relation chart"
                    ),
                )
            )
            continue
        points: list[MetricPoint] = []
        for index in range(spec.rolling_window, len(pairs) + 1):
            window_pairs = pairs[index - spec.rolling_window : index]
            x = np.asarray([left.value for left, _ in window_pairs], dtype=float)
            y = np.asarray([right.value for _, right in window_pairs], dtype=float)
            if np.std(x) == 0 or np.std(y) == 0:
                points.append(
                    MetricPoint(
                        period=window_pairs[-1][1].period,
                        value_status=ValueStatus.UNKNOWN,
                        input_fact_ids=tuple(
                            dict.fromkeys(
                                fact_id
                                for pair in window_pairs
                                for point in pair
                                for fact_id in point.fact_ids
                            )
                        ),
                    )
                )
                continue
            points.append(
                MetricPoint(
                    period=window_pairs[-1][1].period,
                    value=Decimal(str(float(np.corrcoef(x, y)[0, 1]))),
                    value_status=ValueStatus.OBSERVED,
                    input_fact_ids=tuple(
                        dict.fromkeys(
                            fact_id
                            for pair in window_pairs
                            for point in pair
                            for fact_id in point.fact_ids
                        )
                    ),
                )
            )
        observed = [point.value for point in points if point.value is not None]
        if not observed:
            metrics.append(
                DerivedMetric(
                    metric_id=f"relation:{spec.relation_id}:lag{lag}:rolling_correlation",
                    entity_id=f"relation:{spec.relation_id}",
                    input_entity_ids=(f"relation:{spec.relation_id}",),
                    unit=Unit.RATIO,
                    value_status=ValueStatus.UNKNOWN,
                    input_fact_ids=all_fact_ids,
                    formula_version="s4-relation-v1",
                    calculated_at=now,
                    name=f"{spec.relation_id} rolling correlation (lag {lag})",
                    transformation="rolling_correlation",
                    points=tuple(points),
                    sample_count=len(pairs),
                    window=spec.rolling_window,
                    check_status=CheckStatus.UNAVAILABLE,
                    unavailable_reason="all rolling windows have zero variance",
                )
            )
            continue
        metrics.append(
            DerivedMetric(
                metric_id=f"relation:{spec.relation_id}:lag{lag}:rolling_correlation",
                entity_id=f"relation:{spec.relation_id}",
                input_entity_ids=(f"relation:{spec.relation_id}",),
                value=observed[-1],
                unit=Unit.RATIO,
                value_status=ValueStatus.OBSERVED,
                input_fact_ids=all_fact_ids,
                formula_version="s4-relation-v1",
                calculated_at=now,
                name=f"{spec.relation_id} rolling correlation (lag {lag})",
                transformation="rolling_correlation",
                points=tuple(points),
                sample_count=len(pairs),
                window=spec.rolling_window,
                check_status=CheckStatus.PASSED,
            )
        )
    return tuple(metrics)


def _validate_series(
    points: Sequence[RelationPoint], series_id: str
) -> Literal["daily", "monthly", "quarterly"]:
    if not points:
        raise RelationAnalysisError(f"{series_id} has no points")
    if any(point.series_id != series_id for point in points):
        raise RelationAnalysisError("Relation points do not match their declared series")
    periods = [point.period for point in points]
    if len(periods) != len(set(periods)):
        raise RelationAnalysisError(
            "A relation series may have only one selected vintage per period"
        )
    frequencies = {point.frequency for point in points}
    if len(frequencies) != 1:
        raise RelationAnalysisError("A relation series must have one declared frequency")
    return next(iter(frequencies))


def _align_pairs(
    x_by_period: dict[date, RelationPoint],
    ordered_y: Sequence[RelationPoint],
    lag: int,
    alignment: str,
    frequency: Literal["daily", "monthly", "quarterly"],
) -> list[tuple[RelationPoint, RelationPoint]]:
    pairs: list[tuple[RelationPoint, RelationPoint]] = []
    for y in ordered_y:
        x = x_by_period.get(_shift_period(y.period, -lag, frequency))
        if x is None:
            continue
        if alignment == "predictive_available_at" and x.available_at > y.available_at:
            continue
        pairs.append((x, y))
    return pairs


def _shift_period(
    value: date,
    periods: int,
    frequency: Literal["daily", "monthly", "quarterly"],
) -> date:
    if frequency == "daily":
        return value + timedelta(days=periods)
    months = periods if frequency == "monthly" else periods * 3
    month_index = value.year * 12 + value.month - 1 + months
    year, month = divmod(month_index, 12)
    actual_month = month + 1
    return date(year, actual_month, min(value.day, monthrange(year, actual_month)[1]))


def _ols(x: NDArray[np.float64], y: NDArray[np.float64]) -> tuple[float, float]:
    design = np.column_stack((np.ones(len(x)), x))
    intercept, slope = np.linalg.lstsq(design, y, rcond=None)[0]
    return float(slope), float(intercept)


def _moving_block_bootstrap_ci(
    x: NDArray[np.float64],
    y: NDArray[np.float64],
    *,
    samples: int,
    block_length: int,
    seed: int,
) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    length = len(x)
    block = min(block_length, length)
    starts = np.arange(0, length - block + 1)
    correlations: list[float] = []
    for _ in range(samples):
        indexes: list[int] = []
        while len(indexes) < length:
            start = int(rng.choice(starts))
            indexes.extend(range(start, start + block))
        selected = np.asarray(indexes[:length])
        candidate_x, candidate_y = x[selected], y[selected]
        if np.std(candidate_x) == 0 or np.std(candidate_y) == 0:
            continue
        correlations.append(float(np.corrcoef(candidate_x, candidate_y)[0, 1]))
    if not correlations:
        raise RelationAnalysisError("Block bootstrap has no non-degenerate resample")
    low, high = np.quantile(np.asarray(correlations), [0.025, 0.975])
    return float(low), float(high)


def _rolling_sign_stability(
    x: NDArray[np.float64], y: NDArray[np.float64], window: int
) -> float | None:
    if len(x) < window:
        return None
    correlations = [
        float(np.corrcoef(x[index - window : index], y[index - window : index])[0, 1])
        for index in range(window, len(x) + 1)
    ]
    nonzero = [value for value in correlations if value != 0 and np.isfinite(value)]
    if not nonzero:
        return None
    overall = np.sign(float(np.corrcoef(x, y)[0, 1]))
    return float(sum(np.sign(value) == overall for value in nonzero) / len(nonzero))


def _walk_forward_oos(
    x: NDArray[np.float64], y: NDArray[np.float64], spec: RelationSpec
) -> OosComparison | None:
    required = spec.train_size + spec.test_size + 1
    if len(x) < required:
        return None
    train_x, train_y = x[: spec.train_size], y[: spec.train_size]
    slope, intercept = _ols(train_x, train_y)
    test_x = x[spec.train_size : spec.train_size + spec.test_size]
    test_y = y[spec.train_size : spec.train_size + spec.test_size]
    model = intercept + slope * test_x
    baseline = y[spec.train_size - 1 : spec.train_size + spec.test_size - 1]
    model_rmse = float(np.sqrt(np.mean((model - test_y) ** 2)))
    baseline_rmse = float(np.sqrt(np.mean((baseline - test_y) ** 2)))
    return OosComparison(
        train_samples=spec.train_size,
        test_samples=spec.test_size,
        model_rmse=model_rmse,
        baseline_rmse=baseline_rmse,
        improves_baseline=model_rmse < baseline_rmse,
    )
