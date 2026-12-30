# limpieza-de-video Specification

## Purpose

Define cómo el modo `clean` mejora la calidad de un video usando solo filtros de ffmpeg en CPU: desentrelazado, reducción de ruido, nitidez y estabilización opcional, conservando el resto del archivo.

## Requirements

### Requirement: Clean stage applies only to videos
The `clean` stage SHALL accept video inputs and SHALL reject images.

#### Scenario: Video input
- **WHEN** the input is a video
- **THEN** the stage accepts it and produces an `.mp4` output

#### Scenario: Image input
- **WHEN** the input is an image
- **THEN** the stage does not accept it

### Requirement: Single-pass enhancement
Without stabilization, the stage SHALL denoise and sharpen the video in one encode pass, writing a complete output without modifying the source.

#### Scenario: Default run
- **WHEN** a video is processed with the default options
- **THEN** a single output file exists, is playable, and the source file is unchanged

### Requirement: Deinterlace only interlaced sources
The stage MUST deinterlace the video when the source is interlaced and MUST NOT apply deinterlacing to progressive sources.

#### Scenario: Interlaced source
- **WHEN** the input is interlaced
- **THEN** the output is progressive

#### Scenario: Progressive source
- **WHEN** the input is progressive
- **THEN** no deinterlacing is applied and frame count and timing are unchanged

### Requirement: Preset controls cleaning intensity
The `--preset` option SHALL select the denoise and sharpen intensity: `light` the gentlest and fastest, `medium` the default, `strong` the most aggressive and slowest.

#### Scenario: Preset given
- **WHEN** the user passes `--preset strong`
- **THEN** the video is processed with stronger denoising and sharpening than with `medium`

#### Scenario: Preset omitted
- **WHEN** no preset is given
- **THEN** `medium` is used

### Requirement: Optional stabilization in two passes
With `--estabilizar` (or its alias `--stabilize`), the stage SHALL analyze camera motion in a first pass and then apply the correction of the chosen strength together with the cleaning in a second pass. Without the option, no stabilization SHALL be applied.

#### Scenario: Stabilize enabled
- **WHEN** the user passes `--estabilizar suave`
- **THEN** the output exists and has the same resolution as the input

#### Scenario: Legacy alias
- **WHEN** the user passes `--stabilize`
- **THEN** the stabilization runs with the `normal` strength

#### Scenario: Stabilize disabled
- **WHEN** the option is omitted
- **THEN** only one pass runs and no motion analysis is performed

### Requirement: Stabilization resumes from saved analysis
If the motion analysis from a previous run exists in the stage's work folder, the stage SHALL reuse it and skip the analysis pass.

#### Scenario: Resume after interruption
- **WHEN** a run is repeated and the analysis file is already in the work folder
- **THEN** only the correction pass runs and the output is produced

### Requirement: Missing stabilization support is reported clearly
If ffmpeg lacks stabilization support, the stage SHALL fail with a Spanish message that explains the cause and suggests running the doctor, and MUST NOT leave a partial output.

#### Scenario: ffmpeg without vidstab
- **WHEN** `--stabilize` is requested and ffmpeg has no stabilization filters
- **THEN** the file fails with a message mentioning the doctor and no output file is written

### Requirement: Source characteristics are preserved
The output SHALL keep the source resolution, frame rate, visual orientation, metadata and audio. Rotated sources MUST NOT be rotated twice.

#### Scenario: Resolution and duration
- **WHEN** a video is processed
- **THEN** the output has the same width, height and frame rate, and a duration equal within one frame

#### Scenario: Audio present
- **WHEN** the source has an audio track
- **THEN** the output has an audio track with the same content

#### Scenario: Rotated source
- **WHEN** the source carries a 90 degree rotation
- **THEN** the output displays upright exactly once, with no extra rotation

### Requirement: Progress reporting in Spanish
The stage SHALL report progress as a fraction from 0 to 1 with Spanish stage labels. With stabilization, the analysis pass covers the first 40% and the correction pass the remaining 60%.

#### Scenario: Normal run
- **WHEN** a video is processed without stabilization
- **THEN** progress rises from 0 to 1 with the label "limpiando"

#### Scenario: Stabilized run
- **WHEN** `--stabilize` is used
- **THEN** the label "analizando movimiento" covers 0 to 0.4 and "limpiando" covers 0.4 to 1

### Requirement: Cost estimate
The stage SHALL provide a relative cost estimate that grows with duration and resolution, is higher for stronger presets, and roughly doubles with stabilization.

#### Scenario: Compare estimates
- **WHEN** estimates are computed for the same video with `light`, `strong`, and `strong` plus `--stabilize`
- **THEN** each estimate is greater than the previous one

### Requirement: Cancellation stops processing
When cancellation is requested, the stage SHALL stop the running ffmpeg process promptly and propagate the cancellation without producing a final output.

#### Scenario: Ctrl+C during processing
- **WHEN** cancellation is requested while a pass is running
- **THEN** the process ends and no complete output file is left
