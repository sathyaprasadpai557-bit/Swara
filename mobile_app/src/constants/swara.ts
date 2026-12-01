export interface SwaraVariant {
  id: string;
  name: string;
  ratio: number;
  semitones: number;
}

export interface KattaiInfo {
  kattai: number;
  westernNote: string;
  frequencyHz: number;
}

export interface SwaraGridItem {
  id: string;
  swara: string;
  symbol: string;
  semitones: number;
  frequency: number;
  westernNote: string;
  isTarget: boolean;
}

export const FREE_PRACTICE_OPTION = "Free Practice (Auto-Detect Note)";

// Sharp notation only, matching reference_mapping.py
export const CARNATIC_KATTAI_MAP: Record<string, KattaiInfo> = {
  "1 Kattai (C)": { kattai: 1.0, westernNote: "C", frequencyHz: 261.63 },
  "1.5 Kattai (C#)": { kattai: 1.5, westernNote: "C#", frequencyHz: 277.18 },
  "2 Kattai (D)": { kattai: 2.0, westernNote: "D", frequencyHz: 293.66 },
  "2.5 Kattai (D#)": { kattai: 2.5, westernNote: "D#", frequencyHz: 311.13 },
  "3 Kattai (E)": { kattai: 3.0, westernNote: "E", frequencyHz: 329.63 },
  "4 Kattai (F)": { kattai: 4.0, westernNote: "F", frequencyHz: 349.23 },
  "4.5 Kattai (F#)": { kattai: 4.5, westernNote: "F#", frequencyHz: 369.99 },
  "5 Kattai (G)": { kattai: 5.0, westernNote: "G", frequencyHz: 392.0 },
  "5.5 Kattai (G#)": { kattai: 5.5, westernNote: "G#", frequencyHz: 415.3 },
  "6 Kattai (A)": { kattai: 6.0, westernNote: "A", frequencyHz: 440.0 },
  "6.5 Kattai (A#)": { kattai: 6.5, westernNote: "A#", frequencyHz: 466.16 },
  "7 Kattai (B)": { kattai: 7.0, westernNote: "B", frequencyHz: 493.88 },
};

const LEGACY_SHRUTI_ALIASES: Record<string, string> = {
  "1.5 Kattai (C# / Db)": "1.5 Kattai (C#)",
  "2.5 Kattai (D# / Eb)": "2.5 Kattai (D#)",
  "4.5 Kattai (F# / Gb)": "4.5 Kattai (F#)",
  "5.5 Kattai (G# / Ab)": "5.5 Kattai (G#)",
  "6.5 Kattai (A# / Bb)": "6.5 Kattai (A#)",
};

export function normalizeShrutiLabel(label?: string | null): string {
  if (!label) return "1 Kattai (C)";
  const trimmed = label.trim();
  const mapped = LEGACY_SHRUTI_ALIASES[trimmed] ?? trimmed;
  return mapped in CARNATIC_KATTAI_MAP ? mapped : "1 Kattai (C)";
}

export const CARNATIC_SWARAS_AND_VARIANTS: Record<string, SwaraVariant[]> = {
  Sa: [{ id: "S_madhya", name: "Shadjam (S)", ratio: 1.0, semitones: 0 }],
  Ri: [
    { id: "R1_madhya", name: "Shuddha Rishabham (R1)", ratio: 16 / 15, semitones: 1 },
    { id: "R2_madhya", name: "Chatushruti Rishabham (R2)", ratio: 9 / 8, semitones: 2 },
    { id: "R3_madhya", name: "Shatshruti Rishabham (R3)", ratio: 6 / 5, semitones: 3 },
  ],
  Ga: [
    { id: "G2_madhya", name: "Sadharana Gandharam (G2)", ratio: 6 / 5, semitones: 3 },
    { id: "G3_madhya", name: "Antara Gandharam (G3)", ratio: 5 / 4, semitones: 4 },
    { id: "G1_madhya", name: "Shuddha Gandharam (G1)", ratio: 9 / 8, semitones: 2 },
  ],
  Ma: [
    { id: "M1_madhya", name: "Shuddha Madhyamam (M1)", ratio: 4 / 3, semitones: 5 },
    { id: "M2_madhya", name: "Prati Madhyamam (M2)", ratio: 45 / 32, semitones: 6 },
  ],
  Pa: [{ id: "P_madhya", name: "Panchamam (P)", ratio: 3 / 2, semitones: 7 }],
  Dha: [
    { id: "D1_madhya", name: "Shuddha Dhaivatam (D1)", ratio: 8 / 5, semitones: 8 },
    { id: "D2_madhya", name: "Chatushruti Dhaivatam (D2)", ratio: 5 / 3, semitones: 9 },
    { id: "D3_madhya", name: "Shatshruti Dhaivatam (D3)", ratio: 9 / 5, semitones: 10 },
  ],
  Ni: [
    { id: "N2_madhya", name: "Kaishiki Nishadam (N2)", ratio: 9 / 5, semitones: 10 },
    { id: "N3_madhya", name: "Kakali Nishadam (N3)", ratio: 15 / 8, semitones: 11 },
    { id: "N1_madhya", name: "Shuddha Nishadam (N1)", ratio: 5 / 3, semitones: 9 },
  ],
};

export const CARNATIC_12_SWARAS = [
  "Sa",
  "R1",
  "R2",
  "G2",
  "G3",
  "M1",
  "M2",
  "Pa",
  "D1",
  "D2",
  "N2",
  "N3",
];

export const WESTERN_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

// Madhya Sthayi internal default register (octaveOffset = 0)
export function calculateTargetFrequency(tonicHz: number, ratioToTonic: number, octaveOffset = 0): number {
  if (tonicHz <= 0 || ratioToTonic <= 0) return 0;
  return tonicHz * ratioToTonic * Math.pow(2, octaveOffset);
}

export function freqToWesternNote(freq: number): string {
  if (!freq || freq <= 0) return "N/A";
  const midi = 69 + 12 * Math.log2(freq / 440.0);
  const closestMidi = Math.round(midi);
  const note = WESTERN_NOTE_NAMES[((closestMidi % 12) + 12) % 12];
  const oct = Math.floor(closestMidi / 12) - 1;
  return `${note}${oct}`;
}

export function detectClosestSwaraAndNote(
  frequencyHz: number,
  tonicHz: number
): { swara: string; westernNote: string; centsOffset: number } {
  if (frequencyHz <= 0 || tonicHz <= 0) {
    return { swara: "Unknown", westernNote: "N/A", centsOffset: 0 };
  }
  const semitonesFromTonic = 12.0 * Math.log2(frequencyHz / tonicHz);
  const closestInt = Math.round(semitonesFromTonic);
  const idx = ((closestInt % 12) + 12) % 12;
  const centsOffset = Math.round(100.0 * (semitonesFromTonic - closestInt) * 10) / 10;
  return {
    swara: CARNATIC_12_SWARAS[idx],
    westernNote: freqToWesternNote(frequencyHz),
    centsOffset,
  };
}

export function getCarnaticSwaraGrid(
  tonicHz: number,
  selectedSwara: string,
  targetHz: number | null
): SwaraGridItem[] {
  const baseRatios: Array<{ swara: string; ratio: number; semitones: number }> = [
    { swara: "Sa", ratio: 1.0, semitones: 0 },
    { swara: "Ri", ratio: 9 / 8, semitones: 2 },
    { swara: "Ga", ratio: 5 / 4, semitones: 4 },
    { swara: "Ma", ratio: 4 / 3, semitones: 5 },
    { swara: "Pa", ratio: 1.5, semitones: 7 },
    { swara: "Dha", ratio: 5 / 3, semitones: 9 },
    { swara: "Ni", ratio: 15 / 8, semitones: 11 },
  ];

  // Apply chosen variant ratio if non-standard variant was selected
  const items: SwaraGridItem[] = [];
  const octaves = [
    { offset: -1, prefix: "", suffix: "." },
    { offset: 0, prefix: "", suffix: "" },
    { offset: 1, prefix: "̇", suffix: "" },
  ];

  for (const oct of octaves) {
    for (const base of baseRatios) {
      if (oct.offset === 1 && base.semitones > 7) continue;
      let ratio = base.ratio;
      let semitones = base.semitones + oct.offset * 12;
      let isTarget = false;

      if (targetHz && targetHz > 0 && base.swara === selectedSwara && oct.offset === 0) {
        ratio = targetHz / tonicHz;
        semitones = 12 * Math.log2(ratio);
        isTarget = true;
      }

      const frequency = tonicHz * ratio * Math.pow(2, oct.offset);
      const symbol =
        oct.offset === 1
          ? `${base.swara}'`
          : oct.offset === -1
          ? `${base.swara}.`
          : base.swara;

      items.push({
        id: `${base.swara}_${oct.offset}`,
        swara: base.swara,
        symbol,
        semitones,
        frequency,
        westernNote: freqToWesternNote(frequency),
        isTarget,
      });
    }
  }
  return items;
}
