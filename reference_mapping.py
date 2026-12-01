"""Reference mapping module for Carnatic Shruti Practice.

Provides reference data loading, kattai (shruti) mappings,
and mathematical calculations for target frequencies and cents deviation.
Uses a documented fixed-register convention (Madhya Sthayi, octave offset = 0).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional
import numpy as np
import pandas as pd


# Documented fixed register convention: Madhya Sthayi (Middle Octave, offset 0)
DEFAULT_OCTAVE_OFFSET: int = 0

CARNATIC_OCTAVES: Dict[str, int] = {
    "Madhya Sthayi (Middle Octave)": 0,
    "Mandra Sthayi (Lower Octave)": -1,
    "Tara Sthayi (Higher Octave)": 1,
}

CARNATIC_SWARAS_AND_VARIANTS: Dict[str, List[Dict[str, any]]] = {
    "Sa": [
        {"id": "S_madhya", "name": "Shadjam (S)", "ratio": 1.0, "semitones": 0}
    ],
    "Ri": [
        {"id": "R1_madhya", "name": "Shuddha Rishabham (R1)", "ratio": 16 / 15, "semitones": 1},
        {"id": "R2_madhya", "name": "Chatushruti Rishabham (R2)", "ratio": 9 / 8, "semitones": 2},
        {"id": "R3_madhya", "name": "Shatshruti Rishabham (R3)", "ratio": 6 / 5, "semitones": 3},
    ],
    "Ga": [
        {"id": "G2_madhya", "name": "Sadharana Gandharam (G2)", "ratio": 6 / 5, "semitones": 3},
        {"id": "G3_madhya", "name": "Antara Gandharam (G3)", "ratio": 5 / 4, "semitones": 4},
        {"id": "G1_madhya", "name": "Shuddha Gandharam (G1)", "ratio": 9 / 8, "semitones": 2},
    ],
    "Ma": [
        {"id": "M1_madhya", "name": "Shuddha Madhyamam (M1)", "ratio": 4 / 3, "semitones": 5},
        {"id": "M2_madhya", "name": "Prati Madhyamam (M2)", "ratio": 45 / 32, "semitones": 6},
    ],
    "Pa": [
        {"id": "P_madhya", "name": "Panchamam (P)", "ratio": 3 / 2, "semitones": 7}
    ],
    "Dha": [
        {"id": "D1_madhya", "name": "Shuddha Dhaivatam (D1)", "ratio": 8 / 5, "semitones": 8},
        {"id": "D2_madhya", "name": "Chatushruti Dhaivatam (D2)", "ratio": 5 / 3, "semitones": 9},
        {"id": "D3_madhya", "name": "Shatshruti Dhaivatam (D3)", "ratio": 9 / 5, "semitones": 10},
    ],
    "Ni": [
        {"id": "N2_madhya", "name": "Kaishiki Nishadam (N2)", "ratio": 9 / 5, "semitones": 10},
        {"id": "N3_madhya", "name": "Kakali Nishadam (N3)", "ratio": 15 / 8, "semitones": 11},
        {"id": "N1_madhya", "name": "Shuddha Nishadam (N1)", "ratio": 5 / 3, "semitones": 9},
    ],
}

# Standard Carnatic kattai (shruti) tonic frequencies in Hz (sharp notation only)
CARNATIC_KATTAI_MAP: Dict[str, Dict[str, any]] = {
    "1 Kattai (C)": {"kattai": 1.0, "western_note": "C", "frequency_hz": 261.63},
    "1.5 Kattai (C#)": {"kattai": 1.5, "western_note": "C#", "frequency_hz": 277.18},
    "2 Kattai (D)": {"kattai": 2.0, "western_note": "D", "frequency_hz": 293.66},
    "2.5 Kattai (D#)": {"kattai": 2.5, "western_note": "D#", "frequency_hz": 311.13},
    "3 Kattai (E)": {"kattai": 3.0, "western_note": "E", "frequency_hz": 329.63},
    "4 Kattai (F)": {"kattai": 4.0, "western_note": "F", "frequency_hz": 349.23},
    "4.5 Kattai (F#)": {"kattai": 4.5, "western_note": "F#", "frequency_hz": 369.99},
    "5 Kattai (G)": {"kattai": 5.0, "western_note": "G", "frequency_hz": 392.00},
    "5.5 Kattai (G#)": {"kattai": 5.5, "western_note": "G#", "frequency_hz": 415.30},
    "6 Kattai (A)": {"kattai": 6.0, "western_note": "A", "frequency_hz": 440.00},
    "6.5 Kattai (A#)": {"kattai": 6.5, "western_note": "A#", "frequency_hz": 466.16},
    "7 Kattai (B)": {"kattai": 7.0, "western_note": "B", "frequency_hz": 493.88},
}

LEGACY_SHRUTI_ALIASES: Dict[str, str] = {
    "1.5 Kattai (C# / Db)": "1.5 Kattai (C#)",
    "2.5 Kattai (D# / Eb)": "2.5 Kattai (D#)",
    "4.5 Kattai (F# / Gb)": "4.5 Kattai (F#)",
    "5.5 Kattai (G# / Ab)": "5.5 Kattai (G#)",
    "6.5 Kattai (A# / Bb)": "6.5 Kattai (A#)",
}


def normalize_shruti_label(label: Optional[str]) -> str:
    """Map legacy flat-annotated shruti labels to sharp-only canonical keys."""
    if not label:
        return "1 Kattai (C)"
    mapped = LEGACY_SHRUTI_ALIASES.get(str(label).strip(), str(label).strip())
    return mapped if mapped in CARNATIC_KATTAI_MAP else "1 Kattai (C)"


CARNATIC_12_SWARAS = [
    {"semitones": 0, "swara": "Sa", "full_name": "Shadjam (S)"},
    {"semitones": 1, "swara": "R1", "full_name": "Shuddha Rishabham (R1)"},
    {"semitones": 2, "swara": "R2", "full_name": "Chatushruti Rishabham (R2)"},
    {"semitones": 3, "swara": "G2", "full_name": "Sadharana Gandharam (G2)"},
    {"semitones": 4, "swara": "G3", "full_name": "Antara Gandharam (G3)"},
    {"semitones": 5, "swara": "M1", "full_name": "Shuddha Madhyamam (M1)"},
    {"semitones": 6, "swara": "M2", "full_name": "Prati Madhyamam (M2)"},
    {"semitones": 7, "swara": "Pa", "full_name": "Panchamam (P)"},
    {"semitones": 8, "swara": "D1", "full_name": "Shuddha Dhaivatam (D1)"},
    {"semitones": 9, "swara": "D2", "full_name": "Chatushruti Dhaivatam (D2)"},
    {"semitones": 10, "swara": "N2", "full_name": "Kaishiki Nishadam (N2)"},
    {"semitones": 11, "swara": "N3", "full_name": "Kakali Nishadam (N3)"},
]

WESTERN_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def detect_closest_swara_and_note(
    frequency_hz: float,
    tonic_hz: float
) -> tuple[str, str, float]:
    """Identify the closest Carnatic swara and Western musical note for a given pitch.
    
    Args:
        frequency_hz: The detected fundamental frequency in Hz.
        tonic_hz: The base Adhara Shadjam frequency in Hz.
        
    Returns:
        tuple of (closest_swara_label, western_note_name, cents_offset_from_swara)
    """
    if frequency_hz <= 0 or tonic_hz <= 0:
        return ("Unknown", "N/A", 0.0)

    # Semitones relative to tonic: 12 * log2(f / tonic)
    semitones_from_tonic = 12.0 * np.log2(frequency_hz / tonic_hz)
    closest_semitone_int = int(np.round(semitones_from_tonic))
    swara_idx = closest_semitone_int % 12
    closest_swara = CARNATIC_12_SWARAS[swara_idx]["swara"]

    # Cents offset from the exact semitone: 100 * (semitones - closest_semitone_int)
    cents_offset = 100.0 * (semitones_from_tonic - closest_semitone_int)

    # Western note from standard MIDI formula (A4 = 440 Hz = MIDI 69)
    midi_num = 69.0 + 12.0 * np.log2(frequency_hz / 440.0)
    closest_midi = int(np.round(midi_num))
    note_name = WESTERN_NOTE_NAMES[closest_midi % 12]
    octave = (closest_midi // 12) - 1
    western_note = f"{note_name}{octave}"

    return (closest_swara, western_note, round(float(cents_offset), 1))


@dataclass
class SwaraReference:
    """Represents a validated or pending reference entry from swara_references.csv."""
    reference_id: str
    swara_label: str
    ratio_to_tonic: Optional[float]
    octave_offset: int
    tuning_system: str
    source: str
    validation_status: str
    notes: str

    @property
    def is_available_for_analysis(self) -> bool:
        """Determines if this reference has an explicit, validated ratio."""
        return (
            self.ratio_to_tonic is not None
            and not np.isnan(self.ratio_to_tonic)
            and self.ratio_to_tonic > 0
            and self.validation_status in ("validated", "pipeline_test_reference")
        )


def load_swara_references(csv_path: Path) -> List[SwaraReference]:
    """Load reference data from local CSV file.
    
    Raises:
        FileNotFoundError: If the reference CSV does not exist.
        ValueError: If essential columns are missing.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"Reference data file not found at: {path}")

    df = pd.read_csv(path)
    required_columns = [
        "reference_id",
        "swara_label",
        "ratio_to_tonic",
        "octave_offset",
        "tuning_system",
        "source",
        "validation_status",
        "notes",
    ]
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        raise ValueError(f"Reference file is missing required columns: {missing}")

    references: List[SwaraReference] = []
    for _, row in df.iterrows():
        raw_ratio = row["ratio_to_tonic"]
        ratio_val: Optional[float] = None
        if pd.notna(raw_ratio) and str(raw_ratio).strip() != "":
            try:
                ratio_val = float(raw_ratio)
            except (ValueError, TypeError):
                ratio_val = None

        raw_octave = row["octave_offset"]
        octave_val = int(raw_octave) if pd.notna(raw_octave) else DEFAULT_OCTAVE_OFFSET

        references.append(
            SwaraReference(
                reference_id=str(row["reference_id"]),
                swara_label=str(row["swara_label"]),
                ratio_to_tonic=ratio_val,
                octave_offset=octave_val,
                tuning_system=str(row["tuning_system"]),
                source=str(row["source"]),
                validation_status=str(row["validation_status"]),
                notes=str(row["notes"]),
            )
        )
    return references


def calculate_target_frequency(
    tonic_hz: float,
    ratio_to_tonic: float,
    octave_offset: int = DEFAULT_OCTAVE_OFFSET
) -> float:
    """Calculate the expected target frequency in Hz.
    
    Formula:
        target_hz = tonic_hz * ratio_to_tonic * (2 ** octave_offset)
        
    Convention:
        Default octave_offset is 0 (Madhya Sthayi).
        Octave errors are not folded: pitches in higher/lower octaves
        will correctly result in ~+1200 / -1200 cents deviation.
        
    Args:
        tonic_hz: The base shruti frequency in Hz (must be > 0).
        ratio_to_tonic: The swara ratio relative to tonic (must be > 0).
        octave_offset: Relative octave shift (default 0 for Madhya Sthayi).
        
    Returns:
        Computed target frequency in Hz rounded to 4 decimal places.
        
    Raises:
        ValueError: If tonic_hz or ratio_to_tonic are <= 0.
    """
    if tonic_hz <= 0:
        raise ValueError(f"Tonic frequency must be positive, got {tonic_hz}")
    if ratio_to_tonic <= 0:
        raise ValueError(f"Ratio to tonic must be positive, got {ratio_to_tonic}")

    target_hz = tonic_hz * ratio_to_tonic * (2.0 ** octave_offset)
    return float(np.round(target_hz, 4))


def calculate_cents_error(measured_hz: float, target_hz: float) -> float:
    """Calculate signed pitch deviation in cents.
    
    Formula:
        cents_error = 1200 * log2(measured_hz / target_hz)
        
    Properties:
        - 0.0 cents: Exact match (measured == target)
        - +1200.0 cents: Measured frequency is exactly one octave higher (2x)
        - -1200.0 cents: Measured frequency is exactly one octave lower (0.5x)
        - Positive value: Note is sharp (above target pitch)
        - Negative value: Note is flat (below target pitch)
        
    Raises:
        ValueError: If measured_hz or target_hz are non-positive.
    """
    if measured_hz <= 0:
        raise ValueError(f"Measured frequency must be positive, got {measured_hz}")
    if target_hz <= 0:
        raise ValueError(f"Target frequency must be positive, got {target_hz}")

    cents = 1200.0 * np.log2(measured_hz / target_hz)
    return float(cents)


def get_carnatic_swara_grid(
    tonic_hz: float,
    selected_swara: str = "Sa",
    selected_variant_name: Optional[str] = None,
    target_hz: Optional[float] = None,
) -> List[Dict[str, any]]:
    """Build a comprehensive Carnatic swara grid across Mandra, Madhya, and Tara Sthayis.
    
    Calculates reference frequencies using the selected shruti (tonic) and exact
    Carnatic swara interval ratios. Highlights the active target swara.
    
    Args:
        tonic_hz: Fundamental frequency of Adhara Shadjam (Sa) in Hz.
        selected_swara: Basic swara name ('Sa', 'Ri', 'Ga', 'Ma', 'Pa', 'Dha', 'Ni').
        selected_variant_name: Optional specific variant name (e.g. 'Chatushruti Rishabham (R2)').
        target_hz: Exact target frequency to match and highlight.
        
    Returns:
        List of swara dictionary descriptors sorted by frequency from low to high.
    """
    if tonic_hz <= 0:
        tonic_hz = 261.63  # Default to 1 Kattai (C)

    # Base ratios for the 7 swaras in Madhya Sthayi (defaults: Shankarabharanam scale)
    base_swaras = {
        "Sa": {"name": "Shadjam (S)", "ratio": 1.0, "semitones": 0.0, "symbol": "Sa"},
        "Ri": {"name": "Chatushruti Rishabham (R2)", "ratio": 9 / 8, "semitones": 2.0, "symbol": "Ri"},
        "Ga": {"name": "Antara Gandharam (G3)", "ratio": 5 / 4, "semitones": 4.0, "symbol": "Ga"},
        "Ma": {"name": "Shuddha Madhyamam (M1)", "ratio": 4 / 3, "semitones": 5.0, "symbol": "Ma"},
        "Pa": {"name": "Panchamam (P)", "ratio": 3 / 2, "semitones": 7.0, "symbol": "Pa"},
        "Dha": {"name": "Chatushruti Dhaivatam (D2)", "ratio": 5 / 3, "semitones": 9.0, "symbol": "Dha"},
        "Ni": {"name": "Kakali Nishadam (N3)", "ratio": 15 / 8, "semitones": 11.0, "symbol": "Ni"},
    }

    # Override active swara if a specific variant was selected
    clean_sel = selected_swara.strip()
    if clean_sel in CARNATIC_SWARAS_AND_VARIANTS:
        variants = CARNATIC_SWARAS_AND_VARIANTS[clean_sel]
        chosen = variants[0]
        if selected_variant_name:
            for v in variants:
                if v["name"].lower() == selected_variant_name.lower():
                    chosen = v
                    break
        base_swaras[clean_sel] = {
            "name": chosen["name"],
            "ratio": chosen["ratio"],
            "semitones": float(chosen["semitones"]),
            "symbol": clean_sel,
        }

    octaves = [
        {"name": "mandra", "prefix": "Mandra ", "symbol_suffix": "̣", "ascii_suffix": ".", "multiplier": 0.5, "st_offset": -12.0},
        {"name": "madhya", "prefix": "Madhya ", "symbol_suffix": "", "ascii_suffix": "", "multiplier": 1.0, "st_offset": 0.0},
        {"name": "tara", "prefix": "Tara ", "symbol_suffix": "̇", "ascii_suffix": "'", "multiplier": 2.0, "st_offset": 12.0},
    ]

    grid: List[Dict[str, any]] = []

    for oct_info in octaves:
        mult = oct_info["multiplier"]
        st_off = oct_info["st_offset"]
        oct_name = oct_info["name"]

        for swara_key in ["Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni"]:
            info = base_swaras[swara_key]
            freq = float(np.round(tonic_hz * info["ratio"] * mult, 2))
            semitones = float(np.round(st_off + info["semitones"], 2))
            
            # Form clean symbols: e.g. Sa., Ri., Ga. (Mandra) | Sa, Ri, Ga (Madhya) | Ṡa, Ṙi or Sa' (Tara)
            if oct_name == "mandra":
                symbol = f"{swara_key}."
            elif oct_name == "tara":
                symbol = f"Ṡa" if swara_key == "Sa" else f"{swara_key}'"
            else:
                symbol = swara_key

            # Determine Western note
            if freq > 0:
                midi_num = 69.0 + 12.0 * np.log2(freq / 440.0)
                closest_midi = int(np.round(midi_num))
                western_note = f"{WESTERN_NOTE_NAMES[closest_midi % 12]}{(closest_midi // 12) - 1}"
            else:
                western_note = "--"

            grid.append({
                "id": f"{swara_key.lower()}_{oct_name}",
                "swara": swara_key,
                "octave": oct_name,
                "symbol": symbol,
                "full_label": f"{oct_info['prefix']}{swara_key} ({info['name']})",
                "frequency": freq,
                "ratio": float(np.round(info["ratio"] * mult, 4)),
                "semitones": semitones,
                "western_note": western_note,
                "is_target": False,
            })

    # Sort grid by frequency ascending
    grid.sort(key=lambda item: item["frequency"])

    # Highlight target swara
    if target_hz is not None and target_hz > 0:
        # Find closest frequency in grid
        closest_item = min(grid, key=lambda item: abs(item["frequency"] - target_hz))
        if abs(closest_item["frequency"] - target_hz) <= 2.0:
            closest_item["is_target"] = True
        else:
            # Explicit target entry if out of standard grid
            semitones = float(np.round(12.0 * np.log2(target_hz / tonic_hz), 2))
            grid.append({
                "id": f"target_custom",
                "swara": selected_swara,
                "octave": "madhya",
                "symbol": selected_swara,
                "full_label": f"Target: {selected_swara}",
                "frequency": float(np.round(target_hz, 2)),
                "ratio": float(np.round(target_hz / tonic_hz, 4)),
                "semitones": semitones,
                "western_note": detect_closest_swara_and_note(target_hz, tonic_hz)[1],
                "is_target": True,
            })
            grid.sort(key=lambda item: item["frequency"])
    else:
        # Default highlight Madhya Sa
        for item in grid:
            if item["swara"] == "Sa" and item["octave"] == "madhya":
                item["is_target"] = True
                break

    return grid
