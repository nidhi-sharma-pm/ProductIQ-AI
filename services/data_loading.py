"""Cached read-only access to the separate processed datasets."""
from dataclasses import dataclass
from pathlib import Path
import pandas as pd
import streamlit as st
from services.preprocessing import CFPB_OUTPUT, BANKING_OUTPUT, load_cfpb_cleaned, load_banking77_cleaned
from services.runtime_config import ROOT,data_mode


@dataclass(frozen=True)
class DatasetSpec:
    name: str
    path: Path
    source: str
    description: str
    is_synthetic: bool = False


DATASETS = {
    "cfpb": DatasetSpec("CFPB complaints", CFPB_OUTPUT, "Consumer Financial Protection Bureau", "Observed consumer complaints about financial products."),
    "banking77": DatasetSpec("BANKING77 queries", BANKING_OUTPUT, "BANKING77 labelled training dataset", "Labelled banking queries for intent classification; counts are training coverage, not market demand."),
}
DEMO_DATASETS = {
    'cfpb': DatasetSpec('Synthetic Complaint Demo',ROOT/'demo_data/complaints_cleaned.csv','Hand-authored fictional examples; CFPB-compatible schema','Demonstration only. Not CFPB records or market evidence.',True),
    'banking77': DatasetSpec('Synthetic Query Demo',ROOT/'demo_data/queries_cleaned.csv','Hand-authored fictional examples; BANKING77-compatible intent labels','Demonstration only. Not the real BANKING77 training dataset.',True),
}


@dataclass
class DatasetResult:
    spec: DatasetSpec
    frame: pd.DataFrame | None
    status: str
    message: str = ""


@st.cache_data(show_spinner=False, max_entries=8)
def _read_processed(dataset, path, file_version):
    # File metadata participates in the key, so changed files invalidate the cache.
    loader = load_cfpb_cleaned if dataset == "cfpb" else load_banking77_cleaned
    frame = loader(Path(path))
    required = {"date_received", "company", "issue", "sub_issue", "complaint_status", "company_response_to_consumer", "timely_response_standardized", "is_potentially_incomplete_month"} if dataset == "cfpb" else {"text", "category", "query_id", "business_category"}
    if required - set(frame.columns):
        raise ValueError("Processed schema is missing required columns.")
    return frame


def load_dataset(dataset, path=None):
    if dataset not in DATASETS:
        raise ValueError(f"Unknown dataset: {dataset}")
    original = DATASETS[dataset] if path is not None or data_mode()=='local' else DEMO_DATASETS[dataset]
    target = Path(path) if path is not None else original.path
    spec = DatasetSpec(original.name, target, original.source, original.description,original.is_synthetic)
    try:
        stat = target.stat()
        frame = _read_processed(dataset, str(target.resolve()), (stat.st_mtime_ns, stat.st_size))
        if frame.empty:
            return DatasetResult(spec, frame, "Empty", "The processed dataset contains no records.")
        return DatasetResult(spec, frame, "Available")
    except FileNotFoundError:
        message='A bundled synthetic demo file is missing. Restore demo_data/ from the repository or run python -m services.demo_data.' if spec.is_synthetic else 'The processed dataset is not available locally. Run the preprocessing pipeline to create it.'
        return DatasetResult(spec, None, "Missing", message)
    except pd.errors.EmptyDataError:
        return DatasetResult(spec, None, "Empty", "The processed file has no readable records or column headers.")
    except (ValueError, KeyError, OSError, pd.errors.ParserError, TypeError):
        return DatasetResult(spec, None, "Needs attention", "The processed file could not be read with the expected schema. Check the file or rerun preprocessing.")


def clear_data_cache():
    """Refresh reads only; never regenerate or write datasets."""
    _read_processed.clear()
