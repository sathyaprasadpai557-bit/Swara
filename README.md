# SwaraSadhana: Carnatic Swara Pitch Accuracy Platform

A personalized, beautiful, and distraction-free Carnatic music learning platform designed to evaluate and train the pitch accuracy and stability of sustained Carnatic swaras relative to a chosen shruti (Adhara Shadjam).

---

## 1. Quickstart & Run Commands

### Prerequisites
- Python 3.10+ (Tested and verified on Python 3.14)
- Modern web browser (Chrome, Edge, Firefox) with microphone permissions enabled

### Installation
From the project directory:
```bash
cd "c:\Users\sathy\Desktop\mini project"
```

Activate the project-local virtual environment:
- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **Windows (Command Prompt):**
  ```cmd
  .\.venv\Scripts\activate.bat
  ```

Install dependencies:
```bash
pip install -r requirements.txt
```

### Running the Application
Launch the Streamlit web server:
```bash
streamlit run app.py
```
Open your browser at **`http://localhost:8501`**.

### Running Automated Tests
Run the 58-test unit and end-to-end integration suite:
```bash
pytest -v
```

---

## 2. Platform Architecture & Features

### 1. Authentication & Security (`auth_ui.py`, `database.py`)
- **Branding:** Styled as **SwaraSadhana** with warm ivory background, deep navy blue typography, indigo/purple accents, subtle gold highlights, and Indian classical music motifs (Veena/Tambura emblem).
- **Secure Password Storage:** Zero plain-text passwords. Implements salted PBKDF2-HMAC-SHA256 password hashing with unique 16-byte cryptographically secure random salts.
- **User Flows:**
  - **Login:** Email and password authentication with immediate redirection to personal dashboard.
  - **Create Account:** Name, Email, Password, and Preferred Shruti setting.
  - **Forgot Password:** In-app secure password reset.
  - **Tenant Isolation:** Every query for practice sessions, stats, or progress is strictly scoped to the authenticated `user_id`.

### 2. Personal Dashboard (`dashboard_ui.py`)
- **Greeting:** Personalized `"Namaste, [User Name]"` with subtitle `"Continue your swara practice"`.
- **5 Performance Metric Cards:**
  1. **Average Accuracy:** Average score across all completed takes.
  2. **Best Score:** Highest personal accuracy achievement.
  3. **Practice Streak:** Active daily streak counter (`🔥 X days`).
  4. **Total Sessions:** Number of completed practice takes.
  5. **Practice Time:** Cumulative voiced singing time.
- **Prominent CTA Button:** `[🎙️ Start Swara Practice]` button seamlessly launches the practice module.
- **Recent Practice Section:** Displays latest 5 sessions with intonation badge, deviation, timestamp, and instant audio playback.

### 3. Interactive Swara Practice Page (`app.py`, `components/mic_recorder/`)
- **Target Swara & Variant Selection:** Sa, Ri ($R_1, R_2, R_3$), Ga ($G_1, G_2, G_3$), Ma ($M_1, M_2$), Pa, Dha ($D_1, D_2, D_3$), Ni ($N_1, N_2, N_3$), or Free Practice (Auto-Detect Note).
- **Octave / Sthayi:** Madhya (Middle, 0), Mandra (Lower, -1), or Tara (Higher, +1).
- **Audio Controls & Pre-Attempt Tone Preview:**
  - Target info panel displaying Target, Shruti, and calculated Target Hz.
  - 2-second reference tone generated via Web Audio API with smooth 0.25s fade-in and 0.35s fade-out.
  - Visual pre-attempt count-in (`3` → `2` → `1` → `Start!`) with audio cue beeps.
  - Isolated microphone capture: mic tracks activate only after count-in completes, preventing audio bleed.
- **Acoustic Preprocessing & Evaluation:** DC offset subtraction, 50-2400 Hz Butterworth bandpass filtering, peak normalization, pYIN pitch estimation with YIN fallback, separate input-validation check, and blended practice scoring.
- **Automatic Session Persistence:** Completed valid practice sessions are automatically stored in the user's private database history.

### 4. Practice History Page (`history_ui.py`)
- Complete historical audit log filtered by `user_id`.
- Filter by target swara or search by note/shruti.
- Detailed metrics: Target Hz, Detected Hz, Signed Cents Deviation, Stability, Duration, Result Grade.
- In-browser audio replay of saved takes.
- Safe session deletion with ownership verification.

### 5. Progress Analytics & Swara Mastery (`progress_ui.py`)
- **Accuracy Improvement Over Time:** Interactive Plotly graph showing session-by-session intonation trajectory against target reference bands (90-100% Excellent, 75-90% Good).
- **Weekly & Monthly Trends:** Aggregated performance bar charts.
- **Swara Mastery Breakdown:**
  - **Swaras Mastered:** Swaras consistently sustained at $\ge 85\%$ accuracy.
  - **Swaras Needing Focus:** Swaras with intonation $< 75\%$ accuracy.
- **Empty State:** For new learners with zero takes, shows an inviting empty state: *"Your swara journey starts here."* with a quick-launch practice button.

### 6. User Profile & Preferences (`profile_ui.py`)
- User avatar selection (🎵, 🪕, 🎼, 🎙️, 🪘, 🌸, ✨, 🕉️).
- Edit Full Name and default Preferred Shruti.
- Practice preferences: Enable/disable pre-attempt count-in and sound beeps by default, set default octave.
- Quick stats snapshot and secure Logout button.

### 7. Dual Navigation System
- **Desktop Sidebar:** Brand header, user profile chip, page navigation buttons (Dashboard, Practice, History, Progress, Profile), and Logout.
- **Mobile Top Pill Bar:** Responsive navigation bar that allows single-tap switching between all views on smartphones and tablets.
   - For invalid or silent recordings:
     - Displays a clear, actionable message (e.g. *"No sustained vocal pitch found. Background sounds or ambient noise were detected instead of singing."*)
     - Suppresses accuracy score and circular SVG indicator completely without showing fake scores.

---

## 3. Project File Structure & Responsibilities

| File / Folder | Role & Description |
| :--- | :--- |
| `app.py` | Single-screen Streamlit user interface; displays Shruti/Swara selectors, embeds the central microphone component, handles WAV/MP3 uploads, triggers automatic analysis, and renders metrics/graphs. |
| `components/mic_recorder/` | Bi-directional HTML5 Web Audio component. Manages real `getUserMedia` microphone access, permission prompts, active recording timer (`00:01`), stop action, track release, 15s safety limit, and client-side WAV encoding. |
| `input_validation.py` | Separate input-validation module. Distinguishes sustained singing from silence, background noise, brief spoken words, and multi-syllable speech using continuous segment length, pitch inflection rate, and coverage. |
| `pitch_estimation.py` | Real fundamental frequency (F0) tracking powered by `librosa.pyin`; handles sample rates, frame-level voicing flags, probability thresholds, and NaN preservation for unvoiced regions. |
| `evaluation.py` | Calculates the unvalidated practice score ($\text{pitch\_score} = 100 \times \max(0, 1 - E / C)$), mean absolute error $E$, signed median deviation, pitch stability, and constructive feedback. |
| `audio_processing.py` | Ingests WAV and MP3 files via `SoundFile`, downmixes stereo to mono, checks for silence and clipping, and extracts duration. |
| `reference_mapping.py` | Carnatic kattai mapping, fixed-register calculation ($f_{\text{target}} = f_{\text{tonic}} \times \text{ratio}$), cents error conversion ($1200 \times \log_2(f_0 / f_{\text{target}})$), and reference CSV parsing. |
| `data/swara_references.csv` | Transparent local reference table defining swara labels, ratios, tuning systems, and validation status. |
| `config/evaluation.json` | Central configuration storing scoring parameters ($C = 100\text{ cents}$) and validation thresholds. |
| `.streamlit/config.toml` | UI theme configuration: warm ivory background, deep-indigo text, teal buttons. |
| `tests/` | Automated unit test suite (35 tests) covering validation outcomes, speech rejection, wrong-note acceptance, octave preservation, audio decoding, and scoring formulas. |

---

## 4. Input Validation & Suitability Rules (`input_validation.py`)

To prevent displaying misleading accuracy percentages when the user is silent or speaking, audio passes through a dedicated heuristic suitability check:

### Validation Outcomes & Messages
1. **`valid_sustained_attempt`**: Continuous sustained voiced segment $\ge 0.50\text{s}$ with steady pitch continuity. Proceeds to accuracy evaluation.
2. **`silence_or_no_usable_voice`**: Energy below $-40\text{ dBFS}$ or peak $< 0.005$.
   *Message:* **“No usable voice detected. Please check your microphone and try again.”**
3. **`insufficient_audio`**: Total voiced time $< 0.40\text{s}$ or recording $< 0.30\text{s}$.
   *Message:* **“Could not confirm a sustained note. Please hold one swara and record again.”**
4. **`unsuitable_or_likely_speech`**: Fragmented voiced bursts (longest continuous segment $< 0.50\text{s}$) or rapid pitch inflection jumps ($> 30\text{ semitones/s}$ with wide register spread).
   *Message:* **“Please sing one sustained swara instead of speaking, then try again.”**
5. **`uncertain`**: Borderline or low voiced coverage ($< 18\%$).
   *Message:* **“Could not confirm a sustained note. Please hold one swara and record again.”**

### Important Acoustic Guarantees
- **Target Independence:** Closeness to target swara is **NEVER** used to decide if audio is singing. A sustained wrong note (e.g. singing Panchamam 392 Hz when target is Sa 261 Hz) is **valid singing**; it receives a calculated score (e.g. 0%), NOT a speech rejection!
- **Octave Errors:** Singing in the higher octave (Tara Sthayi 523 Hz) is **valid singing** and evaluated against the fixed Madhya register (octave errors are not folded).
- **Acoustic Limitation:** Acoustically, a sustained spoken vowel (e.g. holding *"aaah"*) has physical harmonic properties similar to a sung vowel and will be accepted for intonation evaluation.

---

## 5. Practice Scoring Formula (`evaluation.py`)

For valid sustained attempts with a selected target swara, pitch accuracy is calculated using a blended formula that balances average pitch deviation and stability:
- Let $E$ be the **mean absolute cents error** across eligible voiced frames in the candidate sustained segment:
  $$E = \frac{1}{N} \sum_{i=1}^N |\text{cents\_error}_i|$$
- Let $\sigma$ be the **pitch stability standard deviation** in cents across the sustained segment.
- Blended Formula:
  $$\text{Accuracy (\%)} = \max\left(0,\, 100 - (E \times 0.8) - (\sigma \times 0.2)\right)$$

### Benchmark Examples
- $E = 0\text{ cents},\, \sigma = 0\text{ cents} \rightarrow 100.0\%$
- $E = 25\text{ cents},\, \sigma = 10\text{ cents} \rightarrow 78.0\%$
- $E = 50\text{ cents},\, \sigma = 15\text{ cents} \rightarrow 57.0\%$
- High deviations clamp at $0.0\%$.

In **Free Practice (Auto-Detect Note)** mode, the system evaluates note detection confidence ($\ge 85\%$ for clear sustained singing) and pitch stability ($\sigma$) rather than forcing target comparison.

> **Disclaimer:** *“Pitch accuracy is a practice score based on average absolute pitch deviation and stability. Its scoring scale has not yet been validated against instructor ratings.”*

---

## 6. Test Suite & Verification Report

The automated test suite in `tests/` contains **58 unit and end-to-end integration tests**, all passing:
- **Authentication UI & Emblem Rendering (2 tests in `test_auth_ui.py`):** Standalone SVG emblem asset integrity, valid XML parsing, and base64 data URI encoding without markdown code block leaks.
- **Authentication & Database Isolation (5 tests in `test_database.py`):** Salted PBKDF2 password hashing & verification, duplicate email rejection, password reset flow, practice session persistence & cross-tenant security isolation, aggregated dashboard stats and daily streak calculations.
- **End-to-End User Journey (2 tests in `test_e2e_platform.py`):** Full lifecycle from registration through practice session, automatic database saving, dashboard metric synchronization, and user preference updates.
- **Audio Processing (6 tests):** Valid WAV, valid MP3, stereo-to-mono downmix, silence detection, clipping detection, empty file rejection.
- **Input Validation (8 tests):** Silence rejection, background noise rejection, brief spoken swara name rejection (<0.5s), ordinary fragmented speech rejection, sustained correct note acceptance, sustained wrong note acceptance (verified valid singing!), octave error acceptance, imperfect beginner singing acceptance, held vowel acceptance.
- **Noise & Voice Scenarios (9 tests):** Clear sustained voice, quiet voice, background conversation, fan noise, uploaded Sa WAV, detuned Sa, silence, background speech, and short recording rejections.
- **Pitch Estimation & Intonation (5 tests):** F0 tracking on 261.63 Hz sine tone, silent audio handling, in-tune evaluation, sharp pitch detection, flat pitch detection, octave shift preservation.
- **Reference Mapping & Target Selection (12 tests):** Fundamental Sa target frequency, octave error preservation (+1200c), cents exact match, octave up (+1200c), octave down (-1200c), negative input handling, CSV reference loading, target frequency scaling with shruti, swara variant ratios ($R_1, R_2, P$), octave offsets (Mandra/Tara), and user voice vs target cents calculation (+10 cents example).
- **Scoring Formulas (5 tests):** $E=0 \rightarrow 100\%$, $E=25$, blended penalty with stability, zero clamping, invalid attempt score suppression.
- **State Reset (2 tests):** Target fingerprint invalidation on Shruti or Swara change.
- **Visualization (2 tests):** Plotly pitch contour generation for valid frames and all-NaN frames.

### Manual Browser Verification
- Streamlit web server tested live on `http://localhost:8501`.
- HTML5 MediaRecorder bi-directional component verified with Web Audio API PCM capture and client-side WAV encoding.
- WAV and MP3 decoders verified with `SoundFile`.
