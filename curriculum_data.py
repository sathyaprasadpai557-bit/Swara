"""Authentic Carnatic Music Curriculum, Ragas, Lessons, Resources, and Reference Audio Synthesis."""

import io
import math
import wave
from typing import Any, Dict, List, Optional
import numpy as np

from reference_mapping import CARNATIC_SWARAS_AND_VARIANTS


# Canonical ratio lookup for individual Carnatic swara notations (12-sthana + octave markers)
SWARA_TOKEN_RATIOS: Dict[str, float] = {
    "S.": 0.5,
    "R1.": 16 / 30,
    "R2.": 9 / 16,
    "G2.": 6 / 10,
    "G3.": 5 / 8,
    "M1.": 2 / 3,
    "M2.": 45 / 64,
    "P.": 0.75,
    "D1.": 4 / 5,
    "D2.": 5 / 6,
    "N2.": 9 / 10,
    "N3.": 15 / 16,
    "S": 1.0,
    "R1": 16 / 15,
    "R2": 9 / 8,
    "R3": 6 / 5,
    "G1": 9 / 8,
    "G2": 6 / 5,
    "G3": 5 / 4,
    "M1": 4 / 3,
    "M2": 45 / 32,
    "P": 1.5,
    "D1": 8 / 5,
    "D2": 5 / 3,
    "D3": 9 / 5,
    "N1": 5 / 3,
    "N2": 9 / 5,
    "N3": 15 / 8,
    "S'": 2.0,
    "R1'": 32 / 15,
    "R2'": 9 / 4,
    "G2'": 12 / 5,
    "G3'": 5 / 2,
    "M1'": 8 / 3,
    "P'": 3.0,
}

TOKEN_TO_BASE_SWARA: Dict[str, str] = {
    "S": "Sa",
    "R": "Ri",
    "G": "Ga",
    "M": "Ma",
    "P": "Pa",
    "D": "Dha",
    "N": "Ni",
}


def synthesize_swara_sequence_wav(
    swara_tokens: List[str],
    tonic_hz: float = 261.63,
    note_duration: float = 0.62,
    sample_rate: int = 22050,
) -> bytes:
    """Synthesize a clean, resonant WAV audio example of a Carnatic swara phrase."""
    segments: List[np.ndarray] = []
    n_samples = max(1, int(sample_rate * note_duration))
    t = np.linspace(0.0, note_duration, n_samples, endpoint=False)

    # Smooth ADSR envelope to prevent clicks
    attack = max(1, int(sample_rate * 0.04))
    release = max(1, int(sample_rate * 0.09))
    env = np.ones(n_samples, dtype=np.float32)
    env[:attack] = np.linspace(0.0, 1.0, attack, dtype=np.float32)
    env[-release:] = np.linspace(1.0, 0.0, release, dtype=np.float32)

    for tok in swara_tokens:
        clean = tok.strip()
        ratio = SWARA_TOKEN_RATIOS.get(clean, 1.0)
        freq = float(tonic_hz) * ratio
        tone = (
            0.65 * np.sin(2.0 * math.pi * freq * t)
            + 0.22 * np.sin(2.0 * math.pi * (freq * 2.0) * t)
            + 0.08 * np.sin(2.0 * math.pi * (freq * 3.0) * t)
        ).astype(np.float32)
        segments.append(tone * env * 0.45)

    if not segments:
        segments.append(np.zeros(int(sample_rate * 0.5), dtype=np.float32))

    waveform = np.concatenate(segments)
    pcm = np.clip(waveform * 32767.0, -32768, 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


RAGAS_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "mayamalavagowla",
        "name": "Mayamalavagowla",
        "melakartha": "15th Melakartha",
        "level": "Beginner",
        "arohanam": ["S", "R1", "G3", "M1", "P", "D1", "N3", "S'"],
        "avarohanam": ["S'", "N3", "D1", "P", "M1", "G3", "R1", "S"],
        "swaras_summary": "S R1 G3 M1 P D1 N3 S",
        "focus_swaras": ["Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni"],
        "mood": "Devotional, foundational symmetry across both tetrachords",
        "guidance": "Keep R1 and D1 steady without pulling sharp; emphasize clean separation between G3 and M1.",
    },
    {
        "id": "mohanam",
        "name": "Mohanam",
        "melakartha": "28th Melakartha Janya (Audava)",
        "level": "Beginner",
        "arohanam": ["S", "R2", "G3", "P", "D2", "S'"],
        "avarohanam": ["S'", "D2", "P", "G3", "R2", "S"],
        "swaras_summary": "S R2 G3 P D2 S",
        "focus_swaras": ["Sa", "Ri", "Ga", "Pa", "Dha"],
        "mood": "Luminous, uplifting pentatonic symmetry",
        "guidance": "Center Chatushruti Ri (R2) and Antara Ga (G3) clearly before gliding smoothly up to Panchamam (Pa).",
    },
    {
        "id": "hamsadhwani",
        "name": "Hamsadhwani",
        "melakartha": "29th Melakartha Janya (Audava)",
        "level": "Beginner",
        "arohanam": ["S", "R2", "G3", "P", "N3", "S'"],
        "avarohanam": ["S'", "N3", "P", "G3", "R2", "S"],
        "swaras_summary": "S R2 G3 P N3 S",
        "focus_swaras": ["Sa", "Ri", "Ga", "Pa", "Ni"],
        "mood": "Auspicious, bright invocation raga",
        "guidance": "Hold Kakali Nishadam (N3) bright and centered just a semitone below Tara Shadjam.",
    },
    {
        "id": "shankarabharanam",
        "name": "Shankarabharanam",
        "melakartha": "29th Melakartha",
        "level": "Intermediate",
        "arohanam": ["S", "R2", "G3", "M1", "P", "D2", "N3", "S'"],
        "avarohanam": ["S'", "N3", "D2", "P", "M1", "G3", "R2", "S"],
        "swaras_summary": "S R2 G3 M1 P D2 N3 S",
        "focus_swaras": ["Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni"],
        "mood": "Majestic, balanced classical major scale",
        "guidance": "Balance the upper tetrachord (P D2 N3 S) with clean breath control and steady N3.",
    },
    {
        "id": "kalyani",
        "name": "Kalyani",
        "melakartha": "65th Melakartha",
        "level": "Intermediate",
        "arohanam": ["S", "R2", "G3", "M2", "P", "D2", "N3", "S'"],
        "avarohanam": ["S'", "N3", "D2", "P", "M2", "G3", "R2", "S"],
        "swaras_summary": "S R2 G3 M2 P D2 N3 S",
        "focus_swaras": ["Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni"],
        "mood": "Expansive, radiant evening raga",
        "guidance": "Pay close attention to Prati Madhyamam (M2); avoid sliding down toward M1.",
    },
    {
        "id": "kharaharapriya",
        "name": "Kharaharapriya",
        "melakartha": "22nd Melakartha",
        "level": "Advanced",
        "arohanam": ["S", "R2", "G2", "M1", "P", "D2", "N2", "S'"],
        "avarohanam": ["S'", "N2", "D2", "P", "M1", "G2", "R2", "S"],
        "swaras_summary": "S R2 G2 M1 P D2 N2 S",
        "focus_swaras": ["Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni"],
        "mood": "Deep, contemplative classic with gentle gamakas",
        "guidance": "Keep Sadharana Gandharam (G2) and Kaisiki Nishadam (N2) soft and accurate without overshooting.",
    },
    {
        "id": "bhairavi",
        "name": "Bhairavi",
        "melakartha": "20th Melakartha Janya (Bhashanga)",
        "level": "Advanced",
        "arohanam": ["S", "R2", "G2", "M1", "P", "D2", "N2", "S'"],
        "avarohanam": ["S'", "N2", "D1", "P", "M1", "G2", "R2", "S"],
        "swaras_summary": "Aro: D2 | Ava: D1",
        "focus_swaras": ["Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni"],
        "mood": "Soulful, richly ornamented rakti raga",
        "guidance": "Distinguish Chatushruti Dha (D2) in ascent from Shuddha Dha (D1) in descent cleanly.",
    },
]


LESSONS_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "sarali_1",
        "category": "Sarali Varisai",
        "level": "Beginner",
        "raga": "Mayamalavagowla",
        "title": "Sarali Varisai 1 — Complete Scale Alignment",
        "tala": "Adi Tala (8 beats)",
        "notation": "S R1 G3 M1 | P D1 | N3 S' || S' N3 D1 P | M1 G3 | R1 S ||",
        "tokens": ["S", "R1", "G3", "M1", "P", "D1", "N3", "S'", "S'", "N3", "D1", "P", "M1", "G3", "R1", "S"],
        "practice_swara": "Sa",
        "description": "Foundational full-octave ascent and descent anchoring Adhara Shadjam and Tara Shadjam.",
    },
    {
        "id": "sarali_2",
        "category": "Sarali Varisai",
        "level": "Beginner",
        "raga": "Mayamalavagowla",
        "title": "Sarali Varisai 2 — Ri & Ga Pitch Anchoring",
        "tala": "Adi Tala (8 beats)",
        "notation": "S R1 S R1 | S R1 | G3 M1 || S R1 G3 M1 | P D1 | N3 S' ||",
        "tokens": ["S", "R1", "S", "R1", "S", "R1", "G3", "M1", "S", "R1", "G3", "M1", "P", "D1", "N3", "S'"],
        "practice_swara": "Ri",
        "description": "Builds crisp pitch memory for Shuddha Rishabham (R1) returning accurately to Sa.",
    },
    {
        "id": "jantai_1",
        "category": "Jantai Varisai",
        "level": "Beginner",
        "raga": "Mayamalavagowla",
        "title": "Jantai Varisai 1 — Twin-Swara Pulse",
        "tala": "Adi Tala (8 beats)",
        "notation": "S S R1 R1 | G3 G3 | M1 M1 || P P D1 D1 | N3 N3 | S' S' ||",
        "tokens": ["S", "S", "R1", "R1", "G3", "G3", "M1", "M1", "P", "P", "D1", "D1", "N3", "N3", "S'", "S'"],
        "practice_swara": "Ga",
        "description": "Develops clean consonant articulation and pitch stability across repeated double swaras.",
    },
    {
        "id": "alankaram_1",
        "category": "Alankaram",
        "level": "Intermediate",
        "raga": "Mayamalavagowla",
        "title": "Rupaka Tala Alankaram",
        "tala": "Rupaka Tala (6 beats)",
        "notation": "S R1 | S R1 G3 M1 | R1 G3 | R1 G3 M1 P ||",
        "tokens": ["S", "R1", "S", "R1", "G3", "M1", "R1", "G3", "R1", "G3", "M1", "P"],
        "practice_swara": "Ma",
        "description": "Symmetric 6-beat rhythmic pattern sharpening interval transitions from Sa through Pa.",
    },
    {
        "id": "alankaram_2",
        "category": "Alankaram",
        "level": "Intermediate",
        "raga": "Shankarabharanam",
        "title": "Triputa Tala Alankaram",
        "tala": "Triputa Tala (7 beats)",
        "notation": "S R2 G3 | R2 G3 | M1 P || G3 M1 P | D2 N3 | S' ||",
        "tokens": ["S", "R2", "G3", "R2", "G3", "M1", "P", "G3", "M1", "P", "D2", "N3", "S'"],
        "practice_swara": "Pa",
        "description": "Seven-beat rhythmic symmetry building natural control of Chatushruti Ri and Kakali Ni.",
    },
    {
        "id": "raga_lesson_mohanam",
        "category": "Raga Lessons",
        "level": "Beginner",
        "raga": "Mohanam",
        "title": "Mohanam Arohanam & Sanchara Drill",
        "tala": "Adi Tala",
        "notation": "S R2 G3 P | D2 S' | D2 P || G3 P D2 S' | D2 P | G3 R2 S ||",
        "tokens": ["S", "R2", "G3", "P", "D2", "S'", "D2", "P", "G3", "P", "D2", "S'", "D2", "P", "G3", "R2", "S"],
        "practice_swara": "Dha",
        "description": "Pentatonic flow emphasizing the bright leap from Antara Gandharam (G3) to Panchamam (P).",
    },
    {
        "id": "varnam_mohanam",
        "category": "Varnams",
        "level": "Intermediate",
        "raga": "Mohanam",
        "title": "Ninnukori — Pallavi Opening Phrase",
        "tala": "Adi Tala",
        "notation": "G3 G3 R2 , | S S R2 , | G3 R2 S R2 | G3 P D2 P ||",
        "tokens": ["G3", "G3", "R2", "S", "S", "R2", "G3", "R2", "S", "R2", "G3", "P", "D2", "P"],
        "practice_swara": "Ga",
        "description": "Classic Adi Tala Varnam opening phrase training brisk gamaka clarity in Mohanam.",
    },
    {
        "id": "kriti_hamsadhwani",
        "category": "Kritis",
        "level": "Advanced",
        "raga": "Hamsadhwani",
        "title": "Vatapi Ganapatim — Pallavi Contour",
        "tala": "Adi Tala",
        "notation": "P G3 R2 S | R2 G3 P N3 | S' N3 P G3 | R2 S ||",
        "tokens": ["P", "G3", "R2", "S", "R2", "G3", "P", "N3", "S'", "N3", "P", "G3", "R2", "S"],
        "practice_swara": "Ni",
        "description": "Signature phrase from Muthuswami Dikshitar's composition mastering N3-to-S' poise.",
    },
]


RAGA_JOURNEY_PATH: List[Dict[str, Any]] = [
    {
        "node_id": "journey_1_foundation",
        "level": "Beginner",
        "step": 1,
        "title": "Adhara Shadjam & Mayamalavagowla",
        "raga_id": "mayamalavagowla",
        "lesson_ids": ["sarali_1", "sarali_2", "jantai_1"],
        "target_swara": "Sa",
        "unlock_min_sessions": 0,
        "unlock_min_accuracy": 0.0,
        "milestone_reward": "Shruti Anchor Established",
        "summary": "Master steady breath support on Sa, symmetrical R1/D1 placement, and twin-swara jantai clarity.",
    },
    {
        "node_id": "journey_2_pentatonic",
        "level": "Beginner",
        "step": 2,
        "title": "Mohanam & Hamsadhwani Glow",
        "raga_id": "mohanam",
        "lesson_ids": ["raga_lesson_mohanam"],
        "target_swara": "Ga",
        "unlock_min_sessions": 1,
        "unlock_min_accuracy": 65.0,
        "milestone_reward": "Audava Phrase Control",
        "summary": "Transition cleanly across R2-G3-P leaps and stabilize bright pentatonic phrasing.",
    },
    {
        "node_id": "journey_3_alankaram",
        "level": "Intermediate",
        "step": 3,
        "title": "Sapta Tala Alankarams & Shankarabharanam",
        "raga_id": "shankarabharanam",
        "lesson_ids": ["alankaram_1", "alankaram_2"],
        "target_swara": "Pa",
        "unlock_min_sessions": 3,
        "unlock_min_accuracy": 75.0,
        "milestone_reward": "Rhythmic Intonation Precision",
        "summary": "Lock pitch accuracy inside 6-beat Rupaka and 7-beat Triputa metric patterns.",
    },
    {
        "node_id": "journey_4_kalyani_varnam",
        "level": "Intermediate",
        "step": 4,
        "title": "Kalyani Prati Ma & Mohanam Varnam",
        "raga_id": "kalyani",
        "lesson_ids": ["varnam_mohanam"],
        "target_swara": "Ma",
        "unlock_min_sessions": 5,
        "unlock_min_accuracy": 80.0,
        "milestone_reward": "Varnam Performer",
        "summary": "Hold Prati Madhyamam (M2) cleanly and phrase classic adi-tala varnam motifs.",
    },
    {
        "node_id": "journey_5_rakti_kriti",
        "level": "Advanced",
        "step": 5,
        "title": "Kharaharapriya, Bhairavi & Kritis",
        "raga_id": "bhairavi",
        "lesson_ids": ["kriti_hamsadhwani"],
        "target_swara": "Ni",
        "unlock_min_sessions": 8,
        "unlock_min_accuracy": 85.0,
        "milestone_reward": "Concert Raga Sadhaka",
        "summary": "Distinguish subtle Sadharana Ga, Kaisiki Ni, and Bhashanga Dha shades in concert compositions.",
    },
]


RESOURCES_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "res_swara_table",
        "category": "Swara Reference",
        "title": "12-Sthana Carnatic Swara Ratios (Just Intonation)",
        "summary": "Exact harmonic ratios relative to Adhara Shadjam (Sa = 1.0) across all 12 swarasthanas.",
        "body": (
            "Carnatic intonation relies on pure harmonic ratios rather than 12-tone equal temperament. "
            "For example, Panchamam (Pa) sits at an exact 3/2 ratio (+702 cents), while Shuddha Madhyamam (Ma1) "
            "sits at 4/3 (+498 cents) and Antara Gandharam (Ga3) at 5/4 (+386 cents)."
        ),
        "tokens": ["S", "R2", "G3", "M1", "P", "D2", "N3", "S'"],
    },
    {
        "id": "res_raga_mayamalava",
        "category": "Raga Notes",
        "title": "Mayamalavagowla (15th Melakartha) Reference Notes",
        "summary": "Arohanam: S R1 G3 M1 P D1 N3 S' | Avarohanam: S' N3 D1 P M1 G3 R1 S",
        "body": (
            "Chosen by Purandara Dasa as the foundational teaching scale because its lower tetrachord (S R1 G3 M1) "
            "mirrors its upper tetrachord (P D1 N3 S') identically, allowing beginners to learn wide semitone leaps cleanly."
        ),
        "tokens": ["S", "R1", "G3", "M1", "P", "D1", "N3", "S'"],
    },
    {
        "id": "res_raga_mohanam",
        "category": "Raga Notes",
        "title": "Mohanam & Hamsadhwani Comparison Guide",
        "summary": "Two beloved pentatonic (audava) ragas differing only between Dha2 and Ni3.",
        "body": (
            "Mohanam uses S R2 G3 P D2 S', giving a warm, meditative resolution through Dha2. "
            "Hamsadhwani replaces Dha2 with Kakali Nishadam (N3): S R2 G3 P N3 S', giving an energetic upward pull toward Tara Sa."
        ),
        "tokens": ["S", "R2", "G3", "P", "D2", "S'", "N3", "S'"],
    },
    {
        "id": "res_audio_sa_pa_sa",
        "category": "Audio Samples",
        "title": "Tonic-Fifth Calibration Sample (Sa – Pa – Sa')",
        "summary": "Pure resonant reference sample for aligning your Adhara Shadjam and consonant Panchamam.",
        "body": "Listen twice before recording. Aim for zero beats between your voice and the stable Panchamam overtone.",
        "tokens": ["S", "P", "S'", "P", "S"],
    },
    {
        "id": "res_guide_breath",
        "category": "Practice Guides",
        "title": "Akaara Sadhana: Steady Breath & Onset Guide",
        "summary": "How to eliminate flat starts and late pitch drift during long sustained holds.",
        "body": (
            "1. Hear the target swara mentally for 2 full seconds before inhaling.\n"
            "2. Take a calm abdominal breath without lifting your shoulders.\n"
            "3. Begin the 'Aa' vowel softly right at center pitch instead of scooping up from below."
        ),
        "tokens": ["S", "S", "S"],
    },
    {
        "id": "res_material_tala",
        "category": "Learning Materials",
        "title": "Sapta Tala & Adi Tala Counting Reference",
        "summary": "Laghu (4 beats) + Dhrutam (2) + Dhrutam (2) = 8-beat Chatusra Jati Triputa (Adi) Tala.",
        "body": (
            "Consistent rhythm stabilizes breath pacing. Count 1 clap + 3 finger taps (Laghu), "
            "followed by clap-wave, clap-wave (two Dhrutams) while practicing Sarali and Jantai Varisais."
        ),
        "tokens": ["S", "R1", "G3", "M1", "P", "D1", "N3", "S'"],
    },
]
