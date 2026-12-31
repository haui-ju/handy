# estabilizacion-de-video Specification

## Purpose

TBD - created by archiving change estabilizacion. Update Purpose after archive.

## Requirements

### Requirement: Selectable stabilization strength
The `--estabilizar` option SHALL accept `suave`, `normal`, `fuerte` and `tripode`, and MUST work in every mode (`clean`, `ai`, `fps`). The option given without a value SHALL mean `normal`. `--stabilize` SHALL remain as an alias of `--estabilizar normal`. Without any of them, no stabilization SHALL be applied.

#### Scenario: Strength given
- **WHEN** the user passes `--estabilizar fuerte`
- **THEN** the output is smoother than with `--estabilizar suave`, with the same resolution as the input

#### Scenario: Legacy flag
- **WHEN** the user passes `--stabilize`
- **THEN** the result is the same as with `--estabilizar normal`

#### Scenario: Unknown strength
- **WHEN** the user passes `--estabilizar enorme`
- **THEN** the program fails before processing with a Spanish message that lists the valid strengths

### Requirement: Strength presets map to vidstab parameters
`suave` SHALL use a short smoothing window that keeps natural pans, `normal` the current window, `fuerte` a long window, and `tripode` SHALL lock the camera to the reference frame (virtual tripod in both analysis and transform). All strengths MUST use the gaussian path optimization so a chunk can be reproduced from a slice of the analysis.

#### Scenario: Tripod
- **WHEN** the strength is `tripode`
- **THEN** the analysis runs with the tripod reference frame and the transform runs in non-relative mode

### Requirement: Motion analyzed once on the original video
The motion analysis SHALL run once over the whole original video, before any AI processing, and SHALL be stored as an ASCII `.trf` in the work folder. Strengths that share the same analysis (`suave`, `normal`, `fuerte`) SHALL reuse the same file. Frame numbering MUST match the constant frame rate used to extract chunks.

#### Scenario: Resume
- **WHEN** a run is repeated and the analysis file is already in the work folder
- **THEN** the analysis is not run again

#### Scenario: Interrupted analysis
- **WHEN** the analysis is interrupted
- **THEN** no file with the final analysis name exists and the next run analyzes again

### Requirement: Chunks are stabilized without jumps at their borders
When stabilizing by chunks, each chunk SHALL be decoded with margin frames at both sides (at least the smoothing window), SHALL receive only its slice of the analysis renumbered from 1, SHALL use the zoom computed once for the whole video, and SHALL drop the margin frames from its output. The concatenated chunks MUST be visually identical to stabilizing the whole video in one pass.

#### Scenario: Boundary continuity
- **WHEN** a video is stabilized in chunks of 10 seconds and concatenated
- **THEN** the frame-to-frame displacement around each boundary matches the one-pass result and the mean absolute pixel difference against the one-pass result is below 0.05 on a 0 to 255 scale

#### Scenario: First and last chunk
- **WHEN** the chunk is the first or the last of the video
- **THEN** no margin is requested beyond the video limits and the result equals the one-pass result

### Requirement: Minimal automatic zoom
The stabilization SHALL apply the smallest static zoom that hides the borders created by the correction, computed once for the whole video and reused for every chunk. The applied zoom percentage MUST be available to the caller.

#### Scenario: Same zoom in all chunks
- **WHEN** a video is stabilized in several chunks
- **THEN** every chunk uses the same zoom value

#### Scenario: Zoom reported
- **WHEN** the analysis finishes
- **THEN** the zoom percentage that will be applied is known and can be shown in the log and the summary

### Requirement: Correction statistics
The system SHALL estimate the motion corrected from the analysis and report the number of frames, the mean and maximum displacement in pixels, and the zoom applied, for the log and the summary.

#### Scenario: Shaky video
- **WHEN** the analysis of a shaky video is read
- **THEN** the mean displacement is greater than zero and the maximum is not smaller than the mean

#### Scenario: Still video
- **WHEN** the analysis of a still video is read
- **THEN** the mean displacement is close to zero

### Requirement: Missing stabilization support is reported clearly
If ffmpeg lacks libvidstab, the stabilization SHALL fail before processing with a Spanish message that explains the cause and suggests running the doctor, in every mode.

#### Scenario: ffmpeg without vidstab in ai mode
- **WHEN** `--estabilizar` is requested with `--mode ai` and ffmpeg has no vidstab filters
- **THEN** the file fails with a message mentioning the doctor and no work is started

### Requirement: Tope de zoom de la estabilización
Si la intensidad de estabilización elegida necesita un zoom mayor que el tope (8 % por defecto, ajustable con `--estabilizar-zoom-max`), el sistema SHALL bajar a la intensidad inmediatamente más suave hasta respetar el tope y MUST avisarlo en la terminal y en el log con la intensidad y el zoom finales.

#### Scenario: Video con paneos fuertes
- **WHEN** se procesa `end.mp4` con `--estabilizar normal` y `normal` necesita 19 % de zoom
- **THEN** se usa una intensidad más suave con zoom de 8 % o menos, y el aviso dice cuál se usó

#### Scenario: Sin tope
- **WHEN** se pasa `--estabilizar-zoom-max 30`
- **THEN** se usa la intensidad pedida aunque el zoom sea alto

#### Scenario: Ni suave cumple
- **WHEN** incluso `suave` supera el tope
- **THEN** se usa `suave` y se avisa del zoom real
