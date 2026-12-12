#!/usr/bin/env python3
"""Plot the reaction time of every perturbation event in an EDF recording.

Reaction time is measured from a left/right perturbation onset (Status event
1111 or 1121) to the corresponding lane-correction completion (event 4312).

python plot_all_reaction_time_from_edf.py "input.EDF" --output-dir results --max-reaction-time 20
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mne
import numpy as np


PERTURBATION_EVENTS = {1111: "left", 1121: "right"}
CORRECTION_COMPLETE_EVENT = 4312
DEFAULT_DISPLAY_LIMIT_SECONDS = 20.0


@dataclass(frozen=True)
class StatusEvent:
    """One event decoded from a transition in the EDF Status channel."""

    event_index: int
    sample: int
    experiment_time_sec: float
    raw_status_value: int
    status_code: int


@dataclass(frozen=True)
class ReactionTimeRecord:
    """Pairing result for one perturbation-onset event."""

    event_index: int
    perturbation_event_code: int
    perturbation_direction: str
    perturbation_sample: int
    perturbation_time_sec: float
    completion_event_code: int | None
    completion_sample: int | None
    completion_time_sec: float | None
    reaction_time_sec: float | None
    display_reaction_time_sec: float | None
    exceeds_display_limit: bool | None
    match_status: str


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "讀取 EDF 的 Status channel，畫出 EDF 裡每一個擾動 event 的 "
            "reaction time（1111/1121 到 4312）。"
        )
    )
    parser.add_argument("edf_path", type=Path, help="輸入的 .EDF 檔案")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("results"),
        help="輸出資料夾（預設：目前目錄下的 results）",
    )
    parser.add_argument(
        "--status-channel",
        default="Status",
        help="Status channel 名稱，不分大小寫（預設：Status）",
    )
    parser.add_argument(
        "--max-reaction-time",
        type=float,
        default=DEFAULT_DISPLAY_LIMIT_SECONDS,
        help="圖表的 reaction-time 顯示上限，單位為秒（預設：20）",
    )
    parser.add_argument(
        "--status-mask",
        default="auto",
        help=(
            "Status 位元遮罩：auto、none 或整數（例如 0xffff）。"
            "預設 auto 會選擇最能辨識 1111、1121、4312 的方式。"
        ),
    )
    parser.add_argument(
        "--baseline-code",
        default="auto",
        help=(
            "Status 的無事件基準值：auto 或整數。"
            "預設 auto 使用 Status channel 中出現次數最多的值。"
        ),
    )
    return parser


def resolve_status_channel(ch_names: Sequence[str], requested: str) -> str:
    """Resolve a Status channel name case-insensitively."""

    exact_matches = [name for name in ch_names if name.casefold() == requested.casefold()]
    if len(exact_matches) == 1:
        return exact_matches[0]
    if len(exact_matches) > 1:
        raise ValueError(
            f"找到多個名稱符合 {requested!r} 的 channels：{exact_matches}。"
        )

    status_like = [
        name
        for name in ch_names
        if "status" in name.casefold()
        or "trigger" in name.casefold()
        or "stim" in name.casefold()
    ]
    if len(status_like) == 1:
        return status_like[0]

    available = ", ".join(ch_names)
    if status_like:
        raise ValueError(
            "無法唯一決定 Status channel。候選為："
            f"{status_like}。請使用 --status-channel 指定。"
        )
    raise ValueError(
        f"找不到 Status channel。EDF 中的 channels 為：{available}"
    )


def status_unit_scale(original_unit: str | None) -> float | None:
    """Return the multiplier from an EDF physical unit to its integer code."""

    if not original_unit:
        return None
    normalized = original_unit.strip().replace("μ", "µ").casefold()
    unit_scales = {
        "v": 1.0,
        "mv": 1e3,
        "µv": 1e6,
        "uv": 1e6,
        "nv": 1e9,
    }
    return unit_scales.get(normalized)


def choose_physical_to_code_scale(
    status_data: np.ndarray, original_unit: str | None
) -> tuple[np.ndarray, float]:
    """Convert physical Status values back to integer event codes.

    EDF stores physical values using a digital-to-physical calibration. Reading a
    Status channel directly as a stim channel can truncate values such as
    4311.96 to 4311, which collapses event 4312 into event 4311. Reading it as a
    normal channel and rounding in its original physical unit preserves the two
    event codes.
    """

    if not np.all(np.isfinite(status_data)):
        raise ValueError("Status channel 含有非有限數值。")

    preferred_scale = status_unit_scale(original_unit)
    scales: list[float] = []
    for candidate in [preferred_scale, 1.0, 1e3, 1e6, 1e9]:
        if candidate is not None and candidate not in scales:
            scales.append(candidate)

    target_codes = set(PERTURBATION_EVENTS) | {CORRECTION_COMPLETE_EVENT}
    best_values: np.ndarray | None = None
    best_scale = scales[0]
    best_score = -1

    for scale in scales:
        scaled = status_data * scale
        if np.max(np.abs(scaled)) > np.iinfo(np.int64).max:
            continue
        rounded = np.rint(scaled).astype(np.int64)
        score = 0
        for mask in [None, 0xFFFF, 0xFFFFFF]:
            decoded = apply_mask(rounded, mask)
            codes_at_transitions = decoded[transition_indices(decoded)]
            candidate_score = sum(
                int(np.count_nonzero(codes_at_transitions == code))
                for code in target_codes
            )
            score = max(score, candidate_score)
        if score > best_score:
            best_values = rounded
            best_scale = scale
            best_score = score

    if best_values is None:
        raise ValueError("無法將 Status channel 轉換成整數 event codes。")
    return best_values, best_scale


def read_status_channel(edf_path: Path, requested_channel: str) -> tuple[np.ndarray, float, str]:
    """Read the selected Status channel and convert it to integer event codes."""

    # Keep the channel as a regular EDF signal. MNE's stim-channel conversion
    # casts calibrated values to integers too early and can merge adjacent codes.
    raw = mne.io.read_raw_edf(
        edf_path,
        preload=False,
        stim_channel=None,
        verbose="ERROR",
    )
    try:
        status_channel = resolve_status_channel(raw.ch_names, requested_channel)
        sampling_frequency = float(raw.info["sfreq"])
        status_data = raw.get_data(picks=[status_channel])[0]
        original_unit = getattr(raw, "_orig_units", {}).get(status_channel)
    finally:
        raw.close()

    if status_data.size == 0:
        raise ValueError(f"Status channel {status_channel!r} 沒有資料。")
    integer_codes, _ = choose_physical_to_code_scale(status_data, original_unit)
    return integer_codes, sampling_frequency, status_channel


def parse_optional_integer(value: str, option_name: str) -> int | None:
    """Parse an integer CLI option while accepting decimal and 0x-prefixed input."""

    if value.casefold() == "none":
        return None
    try:
        return int(value, 0)
    except ValueError as exc:
        raise ValueError(
            f"{option_name} 必須是 auto、none 或整數，目前為 {value!r}。"
        ) from exc


def apply_mask(values: np.ndarray, mask: int | None) -> np.ndarray:
    if mask is None:
        return values.copy()
    return np.bitwise_and(values, mask)


def transition_indices(values: np.ndarray) -> np.ndarray:
    """Return indices at which the Status value changes, including sample zero."""

    if values.size == 0:
        return np.array([], dtype=np.int64)
    return np.flatnonzero(np.r_[True, values[1:] != values[:-1]])


def choose_status_mask(raw_values: np.ndarray, requested: str) -> tuple[int | None, str]:
    """Select a trigger mask, preferring the representation with known events."""

    requested_lower = requested.casefold()
    if requested_lower != "auto":
        mask = parse_optional_integer(requested, "--status-mask")
        label = "none" if mask is None else hex(mask)
        return mask, label

    target_codes = set(PERTURBATION_EVENTS) | {CORRECTION_COMPLETE_EVENT}
    candidates: list[int | None] = [None, 0xFFFF, 0xFFFFFF]
    best_mask: int | None = None
    best_score = -1

    for mask in candidates:
        decoded = apply_mask(raw_values, mask)
        codes_at_transitions = decoded[transition_indices(decoded)]
        score = sum(int(np.count_nonzero(codes_at_transitions == code)) for code in target_codes)
        if score > best_score:
            best_score = score
            best_mask = mask

    label = "none" if best_mask is None else hex(best_mask)
    return best_mask, label


def choose_baseline_code(decoded_values: np.ndarray, requested: str) -> int:
    """Determine which Status value represents no event."""

    if requested.casefold() != "auto":
        parsed = parse_optional_integer(requested, "--baseline-code")
        if parsed is None:
            return 0
        return parsed

    values, counts = np.unique(decoded_values, return_counts=True)
    return int(values[int(np.argmax(counts))])


def extract_status_events(
    raw_status_values: np.ndarray,
    sampling_frequency: float,
    mask: int | None,
    baseline_code: int,
) -> list[StatusEvent]:
    """Extract non-baseline Status transitions as timestamped events."""

    if sampling_frequency <= 0:
        raise ValueError("Sampling frequency 必須大於 0。")

    decoded = apply_mask(raw_status_values, mask)
    changes = transition_indices(decoded)
    events: list[StatusEvent] = []

    for sample in changes:
        code = int(decoded[sample])
        if code == baseline_code or code == 0:
            continue
        events.append(
            StatusEvent(
                event_index=len(events) + 1,
                sample=int(sample),
                experiment_time_sec=float(sample / sampling_frequency),
                raw_status_value=int(raw_status_values[sample]),
                status_code=code,
            )
        )

    return events


def pair_reaction_times(
    events: Sequence[StatusEvent], display_limit_seconds: float
) -> list[ReactionTimeRecord]:
    """Pair each perturbation onset with one later correction-completion event.

    A completion must occur before the next perturbation onset. This prevents one
    completion event from being assigned across two different perturbations.
    """

    if display_limit_seconds <= 0:
        raise ValueError("Reaction-time 顯示上限必須大於 0 秒。")

    perturbations = [event for event in events if event.status_code in PERTURBATION_EVENTS]
    completions = [
        event for event in events if event.status_code == CORRECTION_COMPLETE_EVENT
    ]
    records: list[ReactionTimeRecord] = []
    completion_cursor = 0

    for index, perturbation in enumerate(perturbations):
        next_perturbation_sample = (
            perturbations[index + 1].sample
            if index + 1 < len(perturbations)
            else np.iinfo(np.int64).max
        )

        while (
            completion_cursor < len(completions)
            and completions[completion_cursor].sample <= perturbation.sample
        ):
            completion_cursor += 1

        completion: StatusEvent | None = None
        if completion_cursor < len(completions):
            candidate = completions[completion_cursor]
            if candidate.sample < next_perturbation_sample:
                completion = candidate
                completion_cursor += 1

        if completion is None:
            records.append(
                ReactionTimeRecord(
                    event_index=index + 1,
                    perturbation_event_code=perturbation.status_code,
                    perturbation_direction=PERTURBATION_EVENTS[perturbation.status_code],
                    perturbation_sample=perturbation.sample,
                    perturbation_time_sec=perturbation.experiment_time_sec,
                    completion_event_code=None,
                    completion_sample=None,
                    completion_time_sec=None,
                    reaction_time_sec=None,
                    display_reaction_time_sec=None,
                    exceeds_display_limit=None,
                    match_status="unmatched",
                )
            )
            continue

        reaction_time = completion.experiment_time_sec - perturbation.experiment_time_sec
        exceeds_limit = reaction_time > display_limit_seconds
        records.append(
            ReactionTimeRecord(
                event_index=index + 1,
                perturbation_event_code=perturbation.status_code,
                perturbation_direction=PERTURBATION_EVENTS[perturbation.status_code],
                perturbation_sample=perturbation.sample,
                perturbation_time_sec=perturbation.experiment_time_sec,
                completion_event_code=completion.status_code,
                completion_sample=completion.sample,
                completion_time_sec=completion.experiment_time_sec,
                reaction_time_sec=reaction_time,
                display_reaction_time_sec=min(reaction_time, display_limit_seconds),
                exceeds_display_limit=exceeds_limit,
                match_status="matched",
            )
        )

    return records


def format_float(value: float | None) -> str:
    return "" if value is None else f"{value:.6f}"


def write_status_events_csv(path: Path, events: Sequence[StatusEvent]) -> None:
    fieldnames = [
        "event_index",
        "sample",
        "experiment_time_sec",
        "raw_status_value",
        "status_code",
    ]
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for event in events:
            writer.writerow(
                {
                    "event_index": event.event_index,
                    "sample": event.sample,
                    "experiment_time_sec": format_float(event.experiment_time_sec),
                    "raw_status_value": event.raw_status_value,
                    "status_code": event.status_code,
                }
            )


def write_reaction_times_csv(
    path: Path, records: Sequence[ReactionTimeRecord]
) -> None:
    fieldnames = [
        "event_index",
        "perturbation_event_code",
        "perturbation_direction",
        "perturbation_sample",
        "perturbation_time_sec",
        "completion_event_code",
        "completion_sample",
        "completion_time_sec",
        "reaction_time_sec",
        "display_reaction_time_sec",
        "exceeds_display_limit",
        "match_status",
    ]
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    "event_index": record.event_index,
                    "perturbation_event_code": record.perturbation_event_code,
                    "perturbation_direction": record.perturbation_direction,
                    "perturbation_sample": record.perturbation_sample,
                    "perturbation_time_sec": format_float(record.perturbation_time_sec),
                    "completion_event_code": record.completion_event_code or "",
                    "completion_sample": (
                        "" if record.completion_sample is None else record.completion_sample
                    ),
                    "completion_time_sec": format_float(record.completion_time_sec),
                    "reaction_time_sec": format_float(record.reaction_time_sec),
                    "display_reaction_time_sec": format_float(
                        record.display_reaction_time_sec
                    ),
                    "exceeds_display_limit": (
                        ""
                        if record.exceeds_display_limit is None
                        else str(record.exceeds_display_limit).lower()
                    ),
                    "match_status": record.match_status,
                }
            )


def plot_reaction_times(
    path: Path,
    records: Sequence[ReactionTimeRecord],
    display_limit_seconds: float,
    experiment_duration_seconds: float,
) -> None:
    """Create a stem/scatter plot similar to the supplied reaction-time example."""

    within_limit = [
        record
        for record in records
        if record.reaction_time_sec is not None
        and record.reaction_time_sec <= display_limit_seconds
    ]
    over_limit = [
        record
        for record in records
        if record.reaction_time_sec is not None
        and record.reaction_time_sec > display_limit_seconds
    ]
    unmatched = [record for record in records if record.reaction_time_sec is None]

    fig, axis = plt.subplots(figsize=(16, 7))

    matched = within_limit + over_limit
    if matched:
        x_values = [record.perturbation_time_sec for record in matched]
        y_values = [
            min(float(record.reaction_time_sec), display_limit_seconds)
            for record in matched
        ]
        axis.vlines(
            x_values,
            0,
            y_values,
            color="#bdbdbd",
            alpha=0.75,
            linewidth=0.8,
            zorder=1,
        )

    if within_limit:
        axis.scatter(
            [record.perturbation_time_sec for record in within_limit],
            [record.reaction_time_sec for record in within_limit],
            s=22,
            color="#4a4a4a",
            edgecolors="white",
            linewidths=0.35,
            alpha=0.85,
            label="Reaction Time",
            zorder=3,
        )

    if over_limit:
        axis.scatter(
            [record.perturbation_time_sec for record in over_limit],
            [display_limit_seconds] * len(over_limit),
            marker="^",
            s=55,
            color="#222222",
            label=f">{display_limit_seconds:g} seconds",
            zorder=4,
        )

    if unmatched:
        axis.scatter(
            [record.perturbation_time_sec for record in unmatched],
            [display_limit_seconds] * len(unmatched),
            marker="x",
            s=48,
            color="#c62828",
            linewidths=1.5,
            label="No matching 4312 event",
            zorder=5,
        )

    axis.axhline(
        display_limit_seconds,
        color="#6b6b6b",
        linestyle="--",
        linewidth=0.8,
        alpha=0.5,
        zorder=0,
    )
    axis.set_xlim(left=0, right=max(experiment_duration_seconds, 1.0))
    axis.set_ylim(0, display_limit_seconds * 1.08)
    axis.set_xlabel("Experiment Time (Seconds)")
    axis.set_ylabel("Reaction Time (Seconds)")
    axis.set_title("Reaction Time Across Experiment")
    axis.grid(axis="y", linestyle=":", alpha=0.35)

    handles, labels = axis.get_legend_handles_labels()
    if handles:
        axis.legend(handles, labels, loc="upper right", framealpha=1.0)

    axis.text(
        1.005,
        display_limit_seconds,
        f">{display_limit_seconds:g}",
        transform=axis.get_yaxis_transform(),
        ha="left",
        va="center",
        fontsize=9,
    )
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def validate_required_events(events: Sequence[StatusEvent]) -> None:
    observed_codes = {event.status_code for event in events}
    observed_starts = sorted(observed_codes & set(PERTURBATION_EVENTS))
    if not observed_starts:
        preview = ", ".join(str(code) for code in sorted(observed_codes)[:30])
        raise ValueError(
            "Status channel 中找不到擾動開始事件 1111 或 1121。"
            f"目前辨識到的 event codes：{preview or '無'}"
        )
    if CORRECTION_COMPLETE_EVENT not in observed_codes:
        print(
            "警告：Status channel 中沒有 4312；所有擾動事件都會標記為 unmatched。",
            file=sys.stderr,
        )


def run(args: argparse.Namespace) -> tuple[Path, Path, Path]:
    edf_path = args.edf_path.expanduser().resolve()
    if not edf_path.is_file():
        raise FileNotFoundError(f"找不到 EDF 檔案：{edf_path}")
    if edf_path.suffix.casefold() != ".edf":
        raise ValueError(f"輸入檔案必須是 .EDF：{edf_path}")
    if args.max_reaction_time <= 0:
        raise ValueError("--max-reaction-time 必須大於 0 秒。")

    raw_status, sampling_frequency, status_channel = read_status_channel(
        edf_path, args.status_channel
    )
    mask, mask_label = choose_status_mask(raw_status, args.status_mask)
    decoded_status = apply_mask(raw_status, mask)
    baseline_code = choose_baseline_code(decoded_status, args.baseline_code)
    status_events = extract_status_events(
        raw_status,
        sampling_frequency,
        mask,
        baseline_code,
    )
    validate_required_events(status_events)

    reaction_records = pair_reaction_times(
        status_events, display_limit_seconds=args.max_reaction_time
    )
    experiment_duration_seconds = raw_status.size / sampling_frequency

    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    output_stem = edf_path.stem
    reaction_csv = output_dir / f"{output_stem}_reaction_time.csv"
    status_csv = output_dir / f"{output_stem}_status_events.csv"
    plot_path = output_dir / f"{output_stem}_reaction_time.png"

    write_reaction_times_csv(reaction_csv, reaction_records)
    write_status_events_csv(status_csv, status_events)
    plot_reaction_times(
        plot_path,
        reaction_records,
        display_limit_seconds=args.max_reaction_time,
        experiment_duration_seconds=experiment_duration_seconds,
    )

    matched_count = sum(record.match_status == "matched" for record in reaction_records)
    over_limit_count = sum(
        record.exceeds_display_limit is True for record in reaction_records
    )
    unmatched_count = len(reaction_records) - matched_count

    print(f"EDF：{edf_path}")
    print(f"Status channel：{status_channel}")
    print(f"Sampling frequency：{sampling_frequency:g} Hz")
    print(f"Status mask：{mask_label}")
    print(f"Baseline code：{baseline_code}")
    print(f"擾動事件：{len(reaction_records)}")
    print(f"成功配對：{matched_count}")
    print(f"超過 {args.max_reaction_time:g} 秒：{over_limit_count}")
    print(f"未配對：{unmatched_count}")
    print(f"Reaction-time CSV：{reaction_csv}")
    print(f"Status-events CSV：{status_csv}")
    print(f"Reaction-time 圖：{plot_path}")

    return reaction_csv, status_csv, plot_path


def main() -> int:
    parser = build_argument_parser()
    args = parser.parse_args()
    try:
        run(args)
    except Exception as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
